/* SPDX-License-Identifier: GPL-3.0-or-later
 *
 * One prompt for Bash, PowerShell and Command Prompt.
 *
 * This is a "loadable builtin": Bash itself stays as it is and loads this file when a terminal
 * opens. When Enter is pressed it looks at the line. Lines for Bash go on untouched. Lines in
 * the language of the Command Prompt become  __win 'LINE'  and PowerShell lines become
 * __posh 'LINE' , while the screen and the history keep what was typed.
 *
 * What a name means comes from windows.tsv. PowerShell runs once per terminal, beside Bash,
 * so that its variables and functions stay. It starts with the first PowerShell line.
 */
#include <config.h>
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <termios.h>
#include <unistd.h>

#include "bashansi.h"
#include "builtins.h"
#include "shell.h"
#include "common.h"

#define TABLE "/usr/share/maxos/terminal/windows.tsv"
#define PATHS "/usr/lib/maxos/maxos_paths.py"
#define OWN "/usr/lib/maxos/winbin/"
#define SESSION ". /usr/lib/maxos/powershell/session.ps1"

/* From Readline and from parts of Bash that have no header */
typedef int rl_command_func_t(int, int);
extern char *rl_line_buffer;
extern int rl_point, rl_end;
extern void rl_replace_line(const char *, int);
extern int rl_newline(int, int);
extern int rl_insert_text(const char *);
extern int rl_stuff_char(int);
extern int rl_add_defun(const char *, rl_command_func_t *, int);
extern int rl_bind_key(int, rl_command_func_t *);
extern rl_command_func_t *rl_named_function(const char *);
extern char *current_prompt_string, *ps1_prompt;
extern int executing_builtin;
extern void maybe_add_history(char *);
extern int give_terminal_to(pid_t, int);
extern pid_t shell_pgrp;
extern int shell_tty;
extern char **export_env;
extern void maybe_make_export_env(void);
extern char *find_user_command(const char *);
extern int find_reserved_word(char *);

/* ---------------------------------------------------------------- text */

typedef struct {
	char *s;
	size_t n, room;
} Text;

static void add(Text *t, const char *s, size_t n)
{
	if (t->n + n + 1 > t->room) {
		t->room = (t->n + n + 1) * 2 + 64;
		t->s = xrealloc(t->s, t->room);
	}
	memcpy(t->s + t->n, s, n);
	t->n += n;
	t->s[t->n] = 0;
}
#define adds(t, s) add(t, s, strlen(s))

static char *cut(const char *s, size_t n)
{
	char *c = xmalloc(n + 1);
	memcpy(c, s, n);
	c[n] = 0;
	return c;
}

static int blank(int c) { return c == ' ' || c == '\t'; }
static int letter(int c) { return isalpha((unsigned char)c); }
static int wordy(int c) { return isalnum((unsigned char)c) || c == '_'; }
static const char *skip(const char *s) { while (blank(*s)) s++; return s; }
static int starts(const char *s, const char *with) { return strncasecmp(s, with, strlen(with)) == 0; }
static int ends(const char *s, const char *with)
{
	size_t n = strlen(s), m = strlen(with);
	return n >= m && strcasecmp(s + n - m, with) == 0;
}

/* A drive or network path of Windows: C:\Users, C:/Users, \\server\share */
static int windows_path(const char *s)
{
	return (letter(s[0]) && s[1] == ':' && (s[2] == '\\' || (s[2] == '/' && s[3] != '/'))) || (s[0] == '\\' && s[1] == '\\' && wordy(s[2]));
}

/* The next word of a line without its quotes. Moves *at behind it. */
static char *next_word(const char **at)
{
	const char *s = skip(*at);
	Text t = { 0 };
	add(&t, "", 0);
	char quote = 0;
	for (; *s && *s != '\n'; s++) {
		if (quote) {
			if (*s == quote)
				quote = 0;
			else
				add(&t, s, 1);
		} else if (*s == '"' || *s == '\'')
			quote = *s;
		else if (blank(*s) || strchr("|&;<>", *s))
			break;
		else
			add(&t, s, 1);
	}
	*at = s;
	return t.s;
}

/* ---------------------------------------------------------------- the table of names */

typedef struct {
	char *name, kind;
} Name;
static Name *names;
static int name_count;

static int by_name(const void *a, const void *b) { return strcmp(((const Name *)a)->name, ((const Name *)b)->name); }

static void read_table(void)
{
	FILE *f = fopen(getenv("MAXSH_TABLE") ? getenv("MAXSH_TABLE") : TABLE, "re");
	char *line = NULL;
	size_t room = 0;
	if (!f)
		return;
	while (getline(&line, &room, f) > 0) {
		char *kind = strchr(line, '\t');
		if (*line == '#' || !kind)
			continue;
		*kind++ = 0;
		names = xrealloc(names, (name_count + 1) * sizeof *names);
		names[name_count].name = savestring(line);
		names[name_count++].kind = *kind; /* win both diff no open posh */
	}
	free(line);
	fclose(f);
	qsort(names, name_count, sizeof *names, by_name);
}

/* w only Windows, b the same on both, d different, n can't work, o a window, p PowerShell */
static char kind_of(const char *word)
{
	char small[64];
	size_t n = strlen(word);
	if (!n || n >= sizeof small)
		return 0;
	for (size_t i = 0; i <= n; i++)
		small[i] = tolower((unsigned char)word[i]);
	Name key = { small, 0 }, *found = bsearch(&key, names, name_count, sizeof key, by_name);
	if (!found && ends(small, ".exe")) {
		small[n - 4] = 0;
		found = bsearch(&key, names, name_count, sizeof key, by_name);
	}
	return found ? found->kind : 0;
}

/* Does Bash know this name? Our own Windows commands in PATH don't count, and neither do the
 * links that Wine installs for some of them, such as notepad: they would make a second Windows folder. */
static int known(const char *word)
{
	if (!*word)
		return 0;
#ifdef ALIAS
	char *alias = get_alias_value((char *)word);
	if (alias && !(strncmp(alias, word, strlen(word)) == 0 && !wordy(alias[strlen(word)])))
		return 1; /* but not  alias dir='dir --color' */
#endif
	if (find_function(word) || find_shell_builtin((char *)word) || find_reserved_word((char *)word) >= 0)
		return 1;
	if (strchr(word, '/'))
		return access(word, X_OK) == 0;
	char *path = find_user_command(word);
	int found = path && strncmp(path, OWN, strlen(OWN)) != 0;
	char target[8];
	if (found && kind_of(word) && readlink(path, target, sizeof target) == 4 && memcmp(target, "wine", 4) == 0)
		found = 0;
	free(path);
	return found;
}

/* ---------------------------------------------------------------- PowerShell */

static const char *verbs[] = { "add", "approve", "assert", "backup", "block", "build", "checkpoint", "clear", "close", "compare", "complete", "compress", "confirm", "connect", "convert", "convertfrom",
	"convertto", "copy", "debug", "deny", "deploy", "disable", "disconnect", "dismount", "edit", "enable", "enter", "exit", "expand", "export", "find", "foreach", "format", "get", "grant", "group", "hide", "import",
	"initialize", "install", "invoke", "join", "limit", "lock", "measure", "merge", "mount", "move", "new", "open", "optimize", "out", "ping", "pop", "protect", "publish", "push", "read", "receive", "redo",
	"register", "remove", "rename", "repair", "request", "reset", "resize", "resolve", "restart", "restore", "resume", "revoke", "save", "search", "select", "send", "set", "show", "skip", "sort", "split",
	"start", "step", "stop", "submit", "suspend", "switch", "sync", "tee", "test", "trace", "unblock", "undo", "uninstall", "unlock", "unprotect", "unpublish", "unregister", "update", "use", "wait", "watch",
	"where", "write", NULL };
/* Parameters that no Linux program has, for names that both have, as in  ls -Recurse */
static const char *parameters[] = { "-recurse", "-filter", "-include", "-exclude", "-path", "-literalpath", "-directory", "-destination", "-descending", "-property", "-erroraction", "-whatif", "-confirm",
	"-itemtype", "-value", "-uri", "-outfile", "-method", "-headers", "-seconds", "-milliseconds", "-totalcount", "-tail", "-encoding", "-computername", "-processname", "-includeusername", "-force", "-name",
	"-raw", "-hidden", "-readonly", "-attributes", "-unique", "-id", "-depth", "-file", "-first", "-last", "-verbose", NULL };
static const char *shared[] = { "ls", "dir", "cat", "type", "cp", "copy", "mv", "move", "rm", "del", "erase", "rd", "rmdir", "mkdir", "md", "ps", "kill", "sort", "sleep", "echo", "cd", "chdir", "pwd", "history",
	"curl", "wget", "tee", "man", "clear", "cls", "ren", "start", "where", "diff", "mount", "pushd", "popd", "set", NULL };
/* Bash's own words that begin or go on with something longer */
static const char *structure[] = { "for", "while", "until", "case", "do", "done", "then", "else", "elif", "fi", "esac", "if", "select", "function", "time", "coproc", "{", "}", "[[", "!", "[", "((", NULL };

static char *posh_names; /* "\nname\nname\n": variables ($name), functions and aliases made in PowerShell */

static int listed(const char *word, const char **list)
{
	for (; *list; list++)
		if (strcasecmp(word, *list) == 0)
			return 1;
	return 0;
}

static int posh_knows(const char *lead, const char *name, size_t n)
{
	if (!posh_names || !n)
		return 0;
	Text t = { 0 };
	adds(&t, "\n");
	adds(&t, lead);
	add(&t, name, n);
	adds(&t, "\n");
	int found = strcasestr(posh_names, t.s) != NULL;
	free(t.s);
	return found;
}

/* Get-Process, but not apt-get or a program with such a name */
static int cmdlet(const char *word)
{
	const char *dash = strchr(word, '-');
	if (!dash || dash == word || !letter(dash[1]))
		return 0;
	for (const char *s = word; *s; s++)
		if (!wordy(*s) && *s != '-' && *s != '\\')
			return 0;
	for (const char *s = dash + 1; *s; s++)
		if (*s == '-')
			return 0; /* add-apt-repository, update-initramfs-x */
	char *verb = cut(word, dash - word);
	int found = listed(verb, verbs) && !known(word);
	free(verb);
	return found;
}

/* A line that only PowerShell can mean, judged by its beginning */
static int posh_start(const char *s)
{
	s = skip(s);
	if (*s == '$') {
		const char *e = s + 1;
		if (*e == '{')
			return starts(e, "{env:") || starts(e, "{global:");
		if (*e == '(' || *e == '\'' || *e == '"')
			return 0;
		while (wordy(*e))
			e++;
		if (e == s + 1)
			return 0;
		if (*e == ':' && (letter(e[1]) || e[1] == '_'))
			return 1; /* $env:PATH */
		char *name = cut(s + 1, e - s - 1);
		int bash_has = find_variable(name) != NULL;
		free(name);
		if (!bash_has && posh_knows("$", s + 1, e - s - 1))
			return 1;
		const char *a = skip(e);
		if (*a == '=' || ((*a == '+' || *a == '-' || *a == '*' || *a == '/' || *a == '%') && a[1] == '=') || (a[0] == '+' && a[1] == '+') || (a[0] == '-' && a[1] == '-' && !letter(a[2])))
			return 1; /* $x = 5 */
		if (!bash_has && ((*e == '.' && letter(e[1])) || *e == '['))
			return 1; /* $x.Length */
		if (!bash_has && *a == ',')
			return 1; /* $a, $b = 1, 2 */
		return 0;
	}
	if (*s == '[' && letter(s[1])) { /* [math]::Pi, [int]"5" */
		const char *e = s + 1;
		while (wordy(*e) || strchr(".,[]", *e ? *e : 1)) {
			if (*e == ']' && *(e + 1) != ']' && *(e + 1) != '[')
				break;
			e++;
		}
		return *e == ']' && e[1] != 0 && (e[1] == ':' || e[1] == '$' || e[1] == '"' || e[1] == '\'' || e[1] == '(' || e[1] == '@' || isdigit((unsigned char)e[1]) || (e[1] == ' ' && !strchr("&|;", *skip(e + 1) ? *skip(e + 1) : ';')));
	}
	if (*s == '@')
		return s[1] == '(' || s[1] == '{' || s[1] == '\'' || s[1] == '"';
	if (*s == '&' && s[1] != '&') {
		s = skip(s + 1);
		return *s == '{' || *s == '"' || *s == '\'' || *s == '$' || *s == '.' || letter(*s);
	}
	if (*s == '.' && blank(s[1])) { /* . .\script.ps1 */
		s = skip(s + 1);
		char *file = next_word(&s);
		int yes = ends(file, ".ps1");
		free(file);
		return yes;
	}
	if (*s == '(') { /* (Get-Date).Year, (1 + 2) * 3 */
		if (s[1] == '(')
			return 0;
		const char *in = skip(s + 1);
		if (posh_start(in))
			return 1;
		char *word = next_word(&in);
		char *close = strchr(word, ')');
		if (close)
			*close = 0;
		int yes = cmdlet(word);
		free(word);
		return yes;
	}
	if (isdigit((unsigned char)*s)) { /* 5 + 3, 1..10, 2GB / 1MB */
		const char *e = s;
		char *first = next_word(&e);
		int is = known(first);
		free(first);
		if (is)
			return 0;
		e = s;
		while (isdigit((unsigned char)*e) || (*e == '.' && isdigit((unsigned char)e[1])))
			e++;
		if (starts(e, "kb") || starts(e, "mb") || starts(e, "gb") || starts(e, "tb"))
			e += 2;
		if (e[0] == '.' && e[1] == '.' && (isdigit((unsigned char)e[2]) || e[2] == '$' || e[2] == '('))
			return 1;
		e = skip(e);
		if (*e == ',' && e[1])
			return 1;
		if (strchr("+-*/%", *e ? *e : 1)) {
			e = skip(e + (*e == '-' && letter(e[1]) ? 0 : 1));
			return isdigit((unsigned char)*e) || *e == '(' || *e == '$' || starts(e, "-eq") || starts(e, "-ne") || starts(e, "-gt") || starts(e, "-lt") || starts(e, "-ge") || starts(e, "-le") || starts(e, "-b");
		}
		return *e == 0;
	}
	if (*s == '"' || *s == '\'') { /* "text".Length, "a","b" | sort */
		char q = *s;
		const char *e = s + 1;
		while (*e && *e != q)
			e++;
		if (!*e)
			return 0;
		char *text = cut(s + 1, e - s - 1);
		int runs = known(text) || access(text, F_OK) == 0 || windows_path(text) || strchr(text, '\\') != NULL;
		free(text);
		e++;
		if (runs)
			return 0;
		if (*e == '.' || *e == '[' || *e == ',')
			return 1;
		e = skip(e);
		return *e == 0 || *e == '|' || *e == ',' || (*e == '+' && blank(e[1])) || (*e == '-' && letter(e[1]) && !blank(e[2]));
	}
	/* foreach ($x in ...), if ($x) {...}, while (...), switch, try, do, function with param */
	const char *e = s;
	while (letter(*e))
		e++;
	size_t n = e - s;
	const char *a = skip(e);
	if (n == 7 && starts(s, "foreach") && (*a == '(' || starts(a, "-object")))
		return !known("foreach");
	if (((n == 2 && starts(s, "if")) || (n == 5 && starts(s, "while")) || (n == 3 && starts(s, "for")) || (n == 6 && starts(s, "switch"))) && *a == '(' && a[1] != '(')
		return n == 3 ? *skip(a + 1) == '$' || *skip(a + 1) == ';' : strchr(a, '{') != NULL && !strstr(a, "then") && !strstr(a, "; do");
	if (n == 6 && starts(s, "switch") && *a == '-')
		return 1;
	if (((n == 3 && starts(s, "try")) || (n == 2 && starts(s, "do")) || (n == 7 && starts(s, "finally"))) && *a == '{')
		return 1;
	if (n == 5 && starts(s, "param") && *a == '(')
		return 1;
	if (n == 5 && starts(s, "throw") && (*a == '"' || *a == '\'' || *a == '$'))
		return 1;
	if (((n == 5 && starts(s, "class")) || (n == 4 && starts(s, "enum")) || (n == 6 && starts(s, "filter"))) && letter(*a) && strchr(a, '{'))
		return !known(n == 5 ? "class" : n == 4 ? "enum" : "filter");
	if (n == 5 && starts(s, "using") && (starts(a, "namespace ") || starts(a, "module ")))
		return 1;
	if (n == 8 && starts(s, "function") && letter(*a)) { /* both have functions: what is in it decides */
		const char *in = strchr(a, '{');
		const char *name = a;
		while (wordy(*name))
			name++;
		if (*name == '-' || *name == ':')
			return 1; /* function Get-Weather */
		if (!in)
			return 0;
		in = skip(in + 1);
		while (*in == '\n')
			in = skip(in + 1);
		if (starts(in, "param") || starts(in, "[cmdletbinding") || starts(in, "return $") || posh_start(in))
			return 1;
		char *word = next_word(&in);
		int yes = cmdlet(word);
		free(word);
		return yes;
	}
	return 0;
}

/* ---------------------------------------------------------------- Command Prompt */

static const char *windows_names[] = { "allusersprofile", "appdata", "cd", "commonprogramfiles", "computername", "comspec", "date", "errorlevel", "homedrive", "homepath", "localappdata", "logonserver",
	"number_of_processors", "os", "path", "pathext", "processor_architecture", "programdata", "programfiles", "prompt", "public", "random", "sessionname", "systemdrive", "systemroot", "temp", "time", "tmp",
	"userdomain", "username", "userprofile", "windir", NULL };

/* %NAME% with a name that exists. Two letters at least: date +%Y%m%d is something else. */
static int percent_name(const char *s)
{
	for (; (s = strchr(s, '%')); s++) {
		const char *e = s + 1;
		while (wordy(*e))
			e++;
		if (e - s < 3 || isdigit((unsigned char)s[1]) || !(*e == '%' || (*e == ':' && strchr(e, '%'))))
			continue;
		char *name = cut(s + 1, e - s - 1);
		int yes = find_variable(name) || listed(name, windows_names);
		for (char *c = name; !yes && *c; c++)
			*c = toupper((unsigned char)*c);
		yes = yes || find_variable(name);
		free(name);
		if (yes)
			return 1;
	}
	return 0;
}

/* /s, /a:d, /s/b, /flushdns, but not /home */
static int windows_switch(const char *word)
{
	if (word[0] != '/' || !(letter(word[1]) || word[1] == '?'))
		return 0;
	for (const char *s = word + 1; *s; s++) {
		if (*s == ':')
			break;
		if (!wordy(*s) && !strchr("/?-+*", *s))
			return 0;
	}
	return access(word, F_OK) != 0;
}

static int number(const char *s)
{
	if (!isdigit((unsigned char)*s))
		return 0;
	while (isdigit((unsigned char)*s))
		s++;
	return *s == 0;
}

/* Arguments that only the Windows version of a command understands */
static int windows_words(const char *word, const char *rest)
{
	int is_echo = strcasecmp(word, "echo") == 0, found = percent_name(rest);
	char *before = savestring("");
	while (!found && *skip(rest) && *rest != '\n') {
		const char *raw = skip(rest);
		char *w = next_word(&rest);
		if (rest == raw) { /* a sign like > or < */
			rest++;
			free(w);
			continue;
		}
		if (!is_echo && *raw != '\'') {
			found = windows_switch(w) || windows_path(w);
			for (const char *b = strchr(w, '\\'); b && !found && *raw != '"'; b = strchr(b + 1, '\\'))
				found = wordy(b[1]) || b[1] == '.' || !b[1];
		}
		if (strcasecmp(word, "ping") == 0)
			found |= (number(w) && (!strcmp(before, "-n") || !strcmp(before, "-l") || (!strcmp(before, "-w") && strlen(w) > 2))) || (!strcmp(before, "-t") && !number(w)) || (!strcmp(w, "-t") && !*skip(rest));
		if (strcasecmp(word, "shutdown") == 0)
			found |= !strcmp(w, "-s") || !strcmp(w, "-a") || !strcmp(w, "-l") || !strcmp(w, "-p") || !strcmp(w, "-t") || (!strcmp(w, "-r") && !*skip(rest));
		if (strcasecmp(word, "route") == 0)
			found |= !strcasecmp(w, "print");
		if (strcasecmp(word, "net") == 0 && !*before)
			found |= listed(w, (const char *[]) { "user", "users", "localgroup", "start", "stop", "use", "share", "view", "time", "config", "statistics", "stats", "accounts", "session", "file", "helpmsg", "group", NULL });
		if (strcasecmp(word, "certutil") == 0)
			found |= !strcasecmp(w, "-hashfile") || !strcasecmp(w, "-encode") || !strcasecmp(w, "-decode") || !strcasecmp(w, "-urlcache");
		if (strcasecmp(word, "netstat") == 0)
			found |= w[0] == '-' && strchr(w, 'o') && strchr(w, 'n');
		free(before);
		before = w;
	}
	free(before);
	return found;
}

/* if exist x.txt echo yes      for %i in (*.txt) do echo %i */
static int cmd_structure(const char *word, const char *rest)
{
	if (strcasecmp(word, "for") == 0) {
		rest = skip(rest);
		return *rest == '%' || (*rest == '/' && letter(rest[1]) && strchr(rest, '%') && strchr(rest, '('));
	}
	if (strcasecmp(word, "if"))
		return 0;
	char *w = next_word(&rest);
	if (!strcasecmp(w, "/i") || !strcasecmp(w, "not")) {
		free(w);
		w = next_word(&rest);
	}
	int yes = listed(w, (const char *[]) { "exist", "defined", "errorlevel", "cmdextversion", "/i", "not", NULL });
	const char *next = skip(rest);
	if (!yes && w[0] != '[' && w[0] != '(' && !strstr(rest, "then"))
		yes = strstr(w, "==") || starts(next, "==") || ((starts(next, "equ ") || starts(next, "neq ") || starts(next, "lss ") || starts(next, "leq ") || starts(next, "gtr ") || starts(next, "geq ")));
	free(w);
	return yes;
}

/* ---------------------------------------------------------------- files */

static int is_file(const char *path)
{
	struct stat s;
	return stat(path, &s) == 0 && S_ISREG(s.st_mode);
}

/* The Linux path for what was typed, or NULL if there is no such file. For X:\ see translate(). */
static char *local_file(const char *word)
{
	char *path = savestring(word);
	for (char *c = path; *c; c++)
		if (*c == '\\')
			*c = '/';
	if (is_file(path))
		return path;
	free(path);
	return NULL;
}

/* A program or script by its name: setup.exe, .\setup, run.bat, build.sh */
static char file_kind(const char *word, char **path)
{
	static const char *runs[] = { ".bat", ".cmd", ".exe", ".msi", ".lnk", ".com", ".ps1", ".sh", NULL };
	*path = NULL;
	if (windows_path(word))
		return ends(word, ".ps1") ? 'P' : 'W';
	int has = 0;
	for (const char **r = runs; *r; r++)
		has |= ends(word, *r);
	char *found = has ? local_file(word) : NULL;
	if (!found && !strchr(word, '/') && (strchr(word, '\\') || !known(word))) {
		for (const char **r = runs; *r && !found; r++) { /* the ending may be left out, as on Windows */
			char *longer = xmalloc(strlen(word) + 5);
			sprintf(longer, "%s%s", word, *r);
			found = local_file(longer);
			free(longer);
		}
	}
	if (!found)
		return 0;
	if (ends(found, ".ps1") || ends(found, ".sh")) {
		*path = found;
		return ends(found, ".ps1") ? 'P' : access(found, X_OK) == 0 && strchr(word, '/') ? 0 : 'S';
	}
	free(found);
	return 'W';
}

/* ---------------------------------------------------------------- the decision */

/* type letter.txt      find /i "word"      sort /r list.txt: Linux has a command of that name as
 * well, but with these words it could only fail. So the Windows one is meant. */
static int only_windows(const char *word, const char *rest)
{
	static const struct {
		const char *name, *switches[12];
	} all[] = {
		{ "find", { "/i", "/v", "/c", "/n", "/off", "/offline", NULL } },
		{ "sort", { "/r", "/m", "/l", "/rec", "/t", "/o", "/c", "/unique", NULL } },
		{ "timeout", { "/t", "/nobreak", NULL } },
		{ "time", { "/t", NULL } },
		{ "fc", { "/a", "/b", "/c", "/l", "/n", "/t", "/u", "/w", NULL } },
		{ "replace", { "/a", "/p", "/r", "/s", "/u", "/w", NULL } },
	};
	int is_type = strcasecmp(word, "type") == 0, found = 0;
	while (!found && *skip(rest) && *rest != '\n') {
		const char *raw = skip(rest);
		char *w = next_word(&rest);
		if (rest == raw) {
			rest++;
			free(w);
			continue;
		}
		if (is_type) {
			char *file = w[0] == '-' || known(w) ? NULL : local_file(w);
			int stop = w[0] == '-';
			found = file || (!stop && windows_path(w));
			if (file && strchr(w, '/') && access(file, X_OK) == 0)
				found = 0; /* type /usr/bin/ls */
			free(file);
			if (stop) {
				free(w);
				break;
			}
		} else
			for (size_t i = 0; i < sizeof all / sizeof *all && !found; i++)
				found = strcasecmp(word, all[i].name) == 0 && windows_switch(w) &&
					listed(w, (const char **)all[i].switches);
		found |= strcasecmp(word, "sort") == 0 && w[0] == '/' && w[1] == '+' && isdigit((unsigned char)w[2]); /* sort /+3 */
		free(w);
	}
	return found;
}

static char *different; /* the name that means something else on Windows, for the hint afterwards */

/* One command of a line, up to the next | & ; */
static char part_kind(const char *s, int first)
{
	const char *rest = skip(s);
	if (!*rest || *rest == '#')
		return 'B';
	if (first && *rest == '@' && letter(rest[1]))
		return 'W'; /* @echo off */
	if (starts(rest, "::"))
		return 'W';
	if (posh_start(rest))
		return 'P';
	if (!first && (*rest == '%' || *rest == '?') && (blank(rest[1]) || rest[1] == '{'))
		return 'p'; /* | % { ... } and | ? { ... } */
	const char *begin = rest;
	char *word = next_word(&rest);
	char kind = kind_of(word), result = 'B', *path = NULL;
	if (!*word)
		goto done;
	if (letter(word[0]) && word[1] == ':' && !word[2]) { /* D: */
		result = 'W';
		goto done;
	}
	if ((starts(word, "cd") || starts(word, "md") || starts(word, "rd")) && (word[2] == '\\' || (word[2] == '.' && word[3] == '.')) && !known(word)) {
		result = 'W'; /* cd.. */
		goto done;
	}
	if (starts(word, "echo.") && !known(word)) {
		result = 'W';
		goto done;
	}
	if (*begin != '$' && (result = file_kind(word, &path)))
		goto done;
	result = 'B';
	if (cmd_structure(word, rest)) {
		result = 'W';
		goto done;
	}
	if (strcmp(word, "exit") == 0) {
		const char *a = skip(rest);
		result = starts(a, "/b") ? 'W' : 'B';
		goto done;
	}
	if (strcasecmp(word, "set") == 0) { /* set X=1 means nothing in Bash */
		const char *a = skip(rest);
		if (starts(a, "/a") || starts(a, "/p")) {
			result = 'W';
			goto done;
		}
		if (*a == '"')
			a++;
		const char *e = a;
		while (wordy(*e))
			e++;
		if (letter(*a) && *e == '=')
			result = 'W';
		if (result == 'W')
			goto done;
	}
	if (cmdlet(word)) {
		result = 'P';
		goto done;
	}
	int here = known(word);
	if (listed(word, shared) && (here || kind)) { /* ls -Recurse */
		const char *r = rest;
		int posh = 0;
		while (!posh && *skip(r) && *r != '\n') {
			const char *was = r;
			char *w = next_word(&r);
			if (r == was)
				r++;
			for (char *c = w; *c; c++)
				if (*c == ':')
					*c = 0;
			posh = w[0] == '-' && strlen(w) > 3 && listed(w, parameters);
			if (posh && (!strcmp(w, "-name") || !strcmp(w, "-file") || !strcmp(w, "-path") || !strcmp(w, "-depth")) && !strcasecmp(word, "find"))
				posh = 0;
			free(w);
		}
		if (posh) {
			result = 'P';
			goto done;
		}
	}
	if (kind == 'w' && (!here || windows_words(word, rest)))
		result = 'W';
	else if (kind == 'b') {
		if (strcasecmp(word, "dir") == 0) {
			const char *a = skip(rest);
			result = *a == '-' ? 'B' : 'W';
		} else
			result = !here || windows_words(word, rest) ? 'W' : 'B';
	} else if (kind == 'd') {
		result = here && !only_windows(word, rest) ? 'B' : 'W'; /* FIND in capitals is not a Linux program */
		if (result == 'B' && first) {
			free(different);
			different = savestring(word);
		}
	} else if (kind == 'o' && !here)
		result = 'W';
	else if (kind == 'p' && !here)
		result = 'P';
	else if (!here && !kind && posh_knows("", word, strlen(word)))
		result = 'P';
done:
	free(word);
	free(path);
	return result;
}

/* Goes to the end of a command. Understands quotes, $( ), ${ }, ( ) and { }. */
static const char *part_end(const char *s)
{
	char quote = 0;
	int depth = 0;
	for (; *s; s++) {
		if (quote) {
			if (*s == quote)
				quote = 0;
			else if (*s == '\\' && quote == '"' && (s[1] == '"' || s[1] == '\\'))
				s++;
		} else if (*s == '\\' && s[1] && strchr("|&;<>'\"()", s[1]))
			s++;
		else if (*s == '"' || *s == '`' || (*s == '\'' && strchr(s + 1, '\'')))
			quote = *s;
		else if (*s == '(' || *s == '{')
			depth++;
		else if ((*s == ')' || *s == '}') && depth)
			depth--;
		else if (!depth && strchr("|&;\n", *s)) {
			if (*s == '&' && s[1] == '>')
				continue; /* &> file */
			if (*s == '&' && s[-1] == '>')
				continue; /* 2>&1 */
			break;
		}
	}
	return s;
}

/* $name in a line, where only PowerShell knows the name */
static int uses_posh_variable(const char *s)
{
	int single = 0;
	for (; *s; s++) {
		if (*s == '\'')
			single = !single;
		if (*s != '$' || single || !letter(s[1]))
			continue;
		const char *e = s + 1;
		while (wordy(*e))
			e++;
		char *name = cut(s + 1, e - s - 1);
		int yes = !find_variable(name) && posh_knows("$", name, strlen(name));
		free(name);
		if (yes)
			return 1;
	}
	return 0;
}

/* Runs a program and gives back what it prints */
static char *output_of(char *const command[], size_t *size)
{
	int out[2];
	Text t = { 0 };
	add(&t, "", 0);
	if (pipe2(out, O_CLOEXEC) < 0)
		return t.s;
	sigset_t block, old;
	sigemptyset(&block);
	sigaddset(&block, SIGCHLD);
	sigprocmask(SIG_BLOCK, &block, &old);
	pid_t child = fork();
	if (child == 0) {
		dup2(out[1], 1);
		sigprocmask(SIG_SETMASK, &old, NULL);
		execv(command[0], command);
		_exit(127);
	}
	close(out[1]);
	char part[4096];
	ssize_t n;
	while ((n = read(out[0], part, sizeof part)) > 0 || (n < 0 && errno == EINTR))
		if (n > 0)
			add(&t, part, n);
	close(out[0]);
	if (child > 0)
		while (waitpid(child, NULL, 0) < 0 && errno == EINTR)
			;
	sigprocmask(SIG_SETMASK, &old, NULL);
	*size = t.n;
	return t.s;
}

/* Windows paths in a line for Bash become the paths of MaxOS. NULL if there are none. */
static char *translate(const char *line)
{
	struct { size_t at, length; } spots[64];
	char *command[64 + 3];
	int count = 0;
	command[0] = PATHS;
	command[1] = "-0";
	char quote = 0;
	for (const char *s = line; *s && count < 64;) {
		int at_start = s == line || blank(s[-1]) || strchr("=|&;<>(\n\"'", s[-1]);
		if (at_start) {
			const char *w = s;
			char q = quote;
			if ((*w == '"' || *w == '\'') && !quote)
				q = *w++;
			const char *e = w;
			while (*e && *e != '\n' && (q ? *e != q : !blank(*e) && !strchr("|&;<>()\"'`$", *e)))
				e++;
			char *text = cut(w, e - w);
			int is = windows_path(text) || (*text == '%' && percent_name(text));
			if (!is && !q && strchr(text, '\\')) { /* Documents\Work, if there is such a thing */
				char *path = savestring(text), *b = strchr(path, '\\');
				int plain = 1;
				for (; b; b = strchr(b, '\\')) {
					plain &= wordy(b[1]) || b[1] == '.' || !b[1];
					*b = '/';
				}
				char *last = strrchr(path, '/');
				is = plain && access(path, F_OK) == 0;
				if (!is && plain && last && last != path && last[1]) {
					*last = 0;
					is = access(path, F_OK) == 0 && wordy(last[1]);
				}
				free(path);
			}
			if (is) {
				size_t from = w - line, length = e - w;
				if (q && w > s) {
					from--;
					length += *e == q ? 2 : 1;
				}
				spots[count].at = from;
				spots[count].length = length;
				command[2 + count++] = text;
				s = line + from + length;
				continue;
			}
			free(text);
		}
		if (quote) {
			if (*s == quote)
				quote = 0;
		} else if (*s == '\'' || *s == '"')
			quote = *s;
		s++;
	}
	if (!count)
		return NULL;
	command[2 + count] = NULL;
	size_t size = 0;
	char *paths = output_of(command, &size), *p = paths;
	Text t = { 0 };
	add(&t, "", 0);
	size_t at = 0;
	for (int i = 0; i < count; i++) {
		add(&t, line + at, spots[i].at - at);
		if (p < paths + size && *p) {
			char *safe = sh_single_quote(p);
			int plain = 1;
			for (char *c = p; *c; c++)
				plain &= wordy(*c) || strchr("/._-+*?:@%,", *c) != NULL;
			adds(&t, plain ? p : safe);
			free(safe);
			p += strlen(p) + 1;
		} else
			add(&t, line + spots[i].at, spots[i].length);
		at = spots[i].at + spots[i].length;
		free(command[2 + i]);
	}
	adds(&t, line + at);
	free(paths);
	return t.s;
}

/* Can the Command Prompt run this part of a line just as well as Bash? */
static int same_in_both(const char *part)
{
	const char *rest = skip(part);
	char *word = next_word(&rest);
	char kind = kind_of(word);
	int is_echo = strcasecmp(word, "echo") == 0;
	free(word);
	if (!*skip(part))
		return 1;
	return (kind == 'b' || kind == 'd') && !strpbrk(part, "$'`~{") && (is_echo || *skip(rest) != '-');
}

/* Who runs this line? Gives back B, W, P or M (Bash, with parts for the Command Prompt) and the text for it. */
static char decide(const char *line, char **text)
{
	typedef struct {
		const char *at, *end;
		char kind;
	} Part;
	Part parts[64];
	const char *s = line;
	while (blank(*s) || *s == '\n')
		s++;
	*text = NULL;
	free(different);
	different = NULL;
	if (!*s || *s == '#')
		return 'B';
	int posh = posh_start(s), windows = 0, count = 0, mine = 0, structured = 0, first_structured = 0;
	for (const char *at = s; *at;) {
		const char *end = part_end(at);
		char *part = cut(at, end - at);
		const char *after = skip(part);
		char *word = next_word(&after);
		char kind;
		if (strcmp(word, "win") == 0 && *skip(after)) { /* the short prefix for the Windows version */
			const char *inner = skip(after), *rest = inner;
			char *name = next_word(&rest);
			kind = cmdlet(name) || kind_of(name) == 'p' || posh_start(inner) ? 'P' : 'W';
			if (kind == 'P' && !count && !*end)
				*text = savestring(inner);
			free(name);
		} else
			kind = part_kind(part, !count);
		if (kind == 'p') /* | % { ... } */
			kind = posh || windows ? 'P' : 'B';
		if (kind == 'S') { /* a script for Bash without the right to run */
			char *path = NULL;
			file_kind(word, &path);
			if (!count) {
				Text t = { 0 };
				char *safe = sh_single_quote(path ? path : word);
				adds(&t, "bash ");
				adds(&t, safe);
				adds(&t, after);
				adds(&t, end);
				free(safe);
				free(path);
				free(word);
				free(part);
				char *better = translate(t.s);
				*text = better ? better : t.s;
				return 'B';
			}
			free(path);
			kind = 'B';
		}
		if (kind == 'P' && !count && !*text) { /* script.ps1 alone: PowerShell wants ./script.ps1 */
			char *path = NULL;
			if (file_kind(word, &path) == 'P' && path && !strchr(path, '/')) {
				Text t = { 0 };
				adds(&t, "& './");
				adds(&t, path);
				adds(&t, "'");
				adds(&t, after);
				adds(&t, end);
				*text = t.s;
			}
			free(path);
		}
		if (kind == 'B' && listed(word, structure)) {
			structured = 1; /* for x in ...; do ...; done */
			first_structured |= !count;
		}
		posh |= kind == 'P';
		windows |= kind == 'W';
		mine |= kind == 'B' && !same_in_both(part);
		if (count < 64) {
			parts[count].at = at;
			parts[count].end = end;
			parts[count].kind = kind;
		}
		count++;
		free(word);
		free(part);
		at = end;
		while (*at && (strchr("|&;", *at) || *at == '\n' || blank(*at)))
			at++;
	}
	if (posh || (!windows && uses_posh_variable(s))) {
		if (!*text)
			*text = savestring(s);
		return 'P';
	}
	free(*text);
	*text = NULL;
	if (!windows || first_structured || count > 64) { /* our commands are in the PATH of a loop as well */
		*text = translate(line);
		return 'B';
	}
	if (!mine && !structured) {
		*text = savestring(s);
		return 'W';
	}
	/* ipconfig | awk '{ print $1 }': Bash runs it, and the Command Prompt gets its parts */
	Text t = { 0 };
	add(&t, "", 0);
	for (int i = 0; i < count; i++) {
		char *part = cut(parts[i].at, parts[i].end - parts[i].at);
		if (parts[i].kind == 'W') {
			char *safe = sh_single_quote(part);
			adds(&t, "__win ");
			adds(&t, safe);
			adds(&t, " ");
			free(safe);
		} else {
			char *better = translate(part);
			adds(&t, better ? better : part);
			free(better);
		}
		free(part);
		const char *next = i + 1 < count ? parts[i + 1].at : parts[i].end + strlen(parts[i].end);
		if (*parts[i].end == '&' && parts[i].end[1] != '&' && *skip(parts[i].end + 1)) { /* one & means "and then" on Windows */
			adds(&t, ";");
			add(&t, parts[i].end + 1, next - parts[i].end - 1);
		} else
			add(&t, parts[i].end, next - parts[i].end);
	}
	*text = t.s;
	return 'M';
}

/* Is a bracket or a quote still open? Then Enter starts a new line instead. */
static int unfinished(char kind, const char *s)
{
	int depth = 0;
	char quote = 0;
	const char *text = s;
	if (kind == 'W') {
		for (; *s; s++) {
			if (*s == '"')
				quote = !quote;
			else if (!quote && *s == '^' && s[1])
				s++;
			else if (!quote && *s == '(')
				depth++;
			else if (!quote && *s == ')')
				depth--;
		}
		const char *a = skip(text);
		size_t n = strlen(text);
		return (depth > 0 && (*a == '(' || starts(a, "if ") || starts(a, "for "))) || (n && text[n - 1] == '^');
	}
	for (; *s; s++) {
		if (quote) {
			if (*s == '`' && quote == '"' && s[1])
				s++;
			else if (*s == quote)
				quote = 0;
		} else if (*s == '@' && (s[1] == '\'' || s[1] == '"') && (s[2] == '\n' || !s[2])) {
			char close[4] = { '\n', s[1], '@', 0 };
			const char *e = strstr(s, close);
			if (!e)
				return 1; /* @' ... '@ */
			s = e + 2;
		} else if (*s == '`' && s[1])
			s++;
		else if (*s == '\'' || *s == '"')
			quote = *s;
		else if (*s == '#' && (s == text || blank(s[-1]) || s[-1] == '\n')) {
			while (s[1] && s[1] != '\n')
				s++;
		} else if (strchr("({[", *s))
			depth++;
		else if (strchr(")}]", *s))
			depth--;
	}
	size_t n = strlen(text);
	while (n && blank(text[n - 1]))
		n--;
	return quote || depth > 0 || (n && (text[n - 1] == '|' || text[n - 1] == '`'));
}

/* ---------------------------------------------------------------- Enter */

static int on_enter(int count, int key)
{
	/* Only at the first prompt: not for the second line of a loop, and not for  read -e */
	if (executing_builtin || !current_prompt_string || current_prompt_string != ps1_prompt || !rl_line_buffer || !*skip(rl_line_buffer))
		return rl_newline(count, key);
	const char *s = skip(rl_line_buffer);
	if (*s == '!' || strstr(s, "!!")) { /* !! repeats a line: see first what it was */
		rl_command_func_t *expand = rl_named_function("history-expand-line");
		if (expand)
			expand(1, 0);
	}
	char *text, *typed = savestring(rl_line_buffer);
	char kind = decide(typed, &text);
	if ((kind == 'P' || kind == 'W') && unfinished(kind, typed)) {
		rl_point = rl_end;
		rl_insert_text("\n");
	} else {
		rl_newline(count, key);
		if (text || kind != 'B') {
			Text t = { 0 };
			if (kind == 'P' || kind == 'W') {
				char *safe = sh_single_quote(text ? text : typed);
				adds(&t, kind == 'W' ? " __win " : " __posh ");
				adds(&t, safe);
				free(safe);
			} else {
				adds(&t, " ");
				adds(&t, text);
			}
			rl_replace_line(t.s, 1);
			rl_point = rl_end;
			maybe_add_history(typed);
			free(t.s);
		}
	}
	free(text);
	free(typed);
	return 0;
}

/* ---------------------------------------------------------------- the PowerShell beside Bash */

static pid_t posh;
static int to_posh = -1, from_posh = -1;
static struct winsize posh_size;
static struct termios posh_tty; /* PowerShell wants the terminal as it left it */
static int posh_tty_known;
static char *sent_env;

static void end_posh(void)
{
	if (to_posh >= 0)
		close(to_posh); /* PowerShell ends when nobody can send it lines any more */
	if (from_posh >= 0)
		close(from_posh);
	to_posh = from_posh = -1;
	posh = posh_tty_known = 0;
	free(sent_env);
	sent_env = NULL;
	free(posh_names);
	posh_names = NULL;
}

static int start_posh(void)
{
	int in[2], out[2], note[2];
	if (pipe2(in, O_CLOEXEC) < 0 || pipe2(out, O_CLOEXEC) < 0 || pipe2(note, O_CLOEXEC) < 0)
		return -1;
	/* Make sure that the numbers 8 and 9 are free in the new process */
	maybe_make_export_env();
	sigset_t block, old, none;
	sigemptyset(&none);
	sigemptyset(&block);
	sigaddset(&block, SIGCHLD);
	sigprocmask(SIG_BLOCK, &block, &old);
	pid_t child = fork();
	if (child == 0) {
		/* A grandchild has no parent in this session, so Ctrl+Z can't stop it for good */
		pid_t second = fork();
		if (second == 0) {
			setpgid(0, 0);
			for (int s = 1; s < 32; s++)
				signal(s, SIG_DFL);
			sigprocmask(SIG_SETMASK, &none, NULL);
			int a = fcntl(in[0], F_DUPFD, 20), b = fcntl(out[1], F_DUPFD, 20);
			dup2(a, 8);
			dup2(b, 9);
			close(a);
			close(b);
			char *command[] = { "pwsh", "-NoLogo", "-NoExit", "-Command", SESSION, NULL };
			setenv("POWERSHELL_TELEMETRY_OPTOUT", "1", 1);
			setenv("POWERSHELL_UPDATECHECK", "Off", 1);
			char **e = export_env;
			size_t n = 0;
			while (e && e[n])
				n++;
			char **more = xmalloc((n + 4) * sizeof *more);
			for (size_t i = 0; i < n; i++)
				more[i] = e[i];
			more[n] = "POWERSHELL_TELEMETRY_OPTOUT=1";
			more[n + 1] = "POWERSHELL_UPDATECHECK=Off";
			more[n + 2] = "MAXSH_SESSION=1";
			more[n + 3] = NULL;
			char *path = find_user_command("pwsh");
			execve(path ? path : "/usr/bin/pwsh", command, more);
			_exit(127);
		}
		if (second > 0)
			setpgid(second, second);
		if (write(note[1], &second, sizeof second) < 0)
			_exit(1);
		_exit(0);
	}
	close(in[0]);
	close(out[1]);
	close(note[1]);
	if (child < 0 || read(note[0], &posh, sizeof posh) != sizeof posh)
		posh = 0;
	close(note[0]);
	if (child > 0)
		while (waitpid(child, NULL, 0) < 0 && errno == EINTR)
			;
	sigprocmask(SIG_SETMASK, &old, NULL);
	to_posh = in[1];
	from_posh = out[0];
	return posh > 0 ? 0 : -1;
}

static const char digits[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

static void add_coded(Text *t, const char *data, size_t n)
{
	for (size_t i = 0; i < n; i += 3) {
		unsigned v = (unsigned char)data[i] << 16 | (i + 1 < n ? (unsigned char)data[i + 1] << 8 : 0) | (i + 2 < n ? (unsigned char)data[i + 2] : 0);
		char c[4] = { digits[v >> 18], digits[v >> 12 & 63], i + 1 < n ? digits[v >> 6 & 63] : '=', i + 2 < n ? digits[v & 63] : '=' };
		add(t, c, 4);
	}
	if (!n)
		add(t, "-", 1);
}

static char *decoded(const char *s, size_t *size)
{
	Text t = { 0 };
	add(&t, "", 0);
	unsigned v = 0;
	int bits = 0;
	for (; *s && *s != ' ' && *s != '\n' && *s != '='; s++) {
		const char *d = strchr(digits, *s);
		if (!d)
			continue;
		v = v << 6 | (d - digits);
		bits += 6;
		if (bits >= 8) {
			bits -= 8;
			char c = v >> bits & 255;
			add(&t, &c, 1);
		}
	}
	*size = t.n;
	return t.s;
}

/* Waits until PowerShell reports that it is ready for the next line. NULL if it has ended. */
static char *wait_posh(void)
{
	static Text got;
	for (;;) {
		char *end = got.n ? memchr(got.s, '\n', got.n) : NULL;
		if (end) {
			char *line = cut(got.s, end - got.s);
			got.n = 0;
			return line;
		}
		struct pollfd p = { from_posh, POLLIN, 0 };
		int ready = poll(&p, 1, 300);
		if (ready > 0) {
			char part[8192];
			ssize_t n = read(from_posh, part, sizeof part);
			if (n > 0) {
				add(&got, part, n);
				continue;
			}
			if (n == 0 || errno != EINTR)
				break;
		} else if (kill(posh, 0) < 0 && errno == ESRCH)
			break; /* its own background programs may still hold the pipe */
	}
	got.n = 0;
	return NULL;
}

/* The names in the environment when this terminal started: "\nHOME\nPATH\n" */
static char *at_start;

static void remember_start(void)
{
	Text names = { 0 };
	adds(&names, "\n");
	SHELL_VAR **all = all_exported_variables();
	for (int i = 0; all && all[i]; i++) {
		adds(&names, all[i]->name);
		adds(&names, "\n");
	}
	free(all);
	free(at_start);
	at_start = names.s;
}

static int was_at_start(const char *name)
{
	size_t n = strlen(name);
	for (const char *s = at_start; s && (s = strstr(s, name)); s += n)
		if (s[-1] == '\n' && s[n] == '\n')
			return 1;
	return 0;
}

/* Variables that were set at the prompt, exported or not */
static void add_variables(Text *t)
{
	static const char *own[] = { "PS1", "PS2", "PS4", "IFS", "OPTIND", "OPTERR", "COLUMNS", "LINES", "PROMPT_COMMAND", "PROMPT_DIRTRIM", "PROMPT", "MAILCHECK", "EPOCHSECONDS", "EPOCHREALTIME", "SECONDS",
		"RANDOM", "SRANDOM", "LINENO", "HOSTNAME", "HOSTTYPE", "MACHTYPE", "OSTYPE", "REPLY", "_", NULL };
	SHELL_VAR **all = all_shell_variables();
	for (int i = 0; all && all[i]; i++) {
		SHELL_VAR *v = all[i];
		if ((exported_p(v) && was_at_start(v->name)) || readonly_p(v) || array_p(v) || assoc_p(v) || function_p(v) || invisible_p(v) || !v->value || listed(v->name, own) || starts(v->name, "BASH") || starts(v->name, "HIST") || starts(v->name, "COMP") || starts(v->name, "__"))
			continue;
		adds(t, v->name);
		adds(t, "=");
		add(t, value_cell(v), strlen(value_cell(v)) + 1);
	}
	free(all);
}

static void take_over(const char *report, int *code)
{
	/* code, folder, changed environment, names, keys; all but the first coded */
	const char *part[5] = { report, "", "", "", "" };
	for (int i = 1; i < 5; i++) {
		const char *space = strchr(part[i - 1], ' ');
		if (!space)
			break;
		part[i] = space + 1;
	}
	*code = atoi(part[0]) & 255;
	if (!*code && atoi(part[0]))
		*code = 1;
	size_t size;
	char *folder = decoded(part[1], &size);
	Text script = { 0 };
	add(&script, "", 0);
	char *here = getcwd(NULL, 0);
	if (*folder && (!here || strcmp(here, folder))) {
		char *safe = sh_single_quote(folder);
		adds(&script, "builtin cd -- ");
		adds(&script, safe);
		adds(&script, "\n");
		free(safe);
	}
	free(here);
	free(folder);
	char *changes = decoded(part[2], &size);
	for (char *c = changes; c < changes + size; c += strlen(c) + 1) {
		char *value = strchr(c, '=');
		size_t n = value ? (size_t)(value - c) : strlen(c);
		int good = n > 0 && !isdigit((unsigned char)*c);
		for (size_t i = 0; i < n; i++)
			good &= wordy(c[i]);
		if (!good || !strncmp(c, "PWD=", 4) || !strncmp(c, "OLDPWD=", 7) || !strncmp(c, "_=", 2) || !strncmp(c, "SHLVL=", 6))
			continue;
		adds(&script, value ? "export " : "unset ");
		add(&script, c, n);
		if (value) {
			char *safe = sh_single_quote(value + 1);
			adds(&script, "=");
			adds(&script, safe);
			free(safe);
		}
		adds(&script, "\n");
	}
	free(changes);
	if (part[3][0] && part[3][0] != '-') {
		free(posh_names);
		posh_names = decoded(part[3], &size);
	}
	char *keys = decoded(part[4], &size); /* what was typed while PowerShell was busy */
	for (size_t i = 0; i < size; i++)
		rl_stuff_char((unsigned char)keys[i]);
	free(keys);
	if (script.n)
		parse_and_execute(script.s, "maxsh", SEVAL_NOHIST); /* frees the text */
	else
		free(script.s);
}

static int posh_builtin(WORD_LIST *list)
{
	if (!list)
		return EXECUTION_SUCCESS;
	int code = 1, tty = shell_tty >= 0 && isatty(shell_tty) && tcgetpgrp(shell_tty) == shell_pgrp;
	struct termios before;
	if (tty)
		tcgetattr(shell_tty, &before);
	if (posh && kill(posh, 0) < 0)
		end_posh();
	int fresh = !posh;
	if (fresh && start_posh() < 0) {
		builtin_error("PowerShell could not be started");
		end_posh();
		return EXECUTION_FAILURE;
	}
	void (*pipe_was)(int) = signal(SIGPIPE, SIG_IGN);
	if (tty) {
		if (posh_tty_known)
			tcsetattr(shell_tty, TCSADRAIN, &posh_tty);
		give_terminal_to(posh, 0);
	}
	char *report = fresh ? wait_posh() : savestring("");
	if (report) {
		free(report);
		struct winsize size = { 0 };
		if (tty && ioctl(shell_tty, TIOCGWINSZ, &size) == 0 && memcmp(&size, &posh_size, sizeof size)) {
			if (!fresh)
				kill(-posh, SIGWINCH);
			posh_size = size;
		}
		/* The folder, the environment if it has changed, the variables, and the line */
		Text t = { 0 };
		char *here = getcwd(NULL, 0);
		add_coded(&t, here ? here : "/", strlen(here ? here : "/"));
		free(here);
		adds(&t, " ");
		maybe_make_export_env();
		Text env = { 0 };
		add(&env, "", 0);
		for (char **e = export_env; e && *e; e++)
			if (strncmp(*e, "_=", 2))
				add(&env, *e, strlen(*e) + 1);
		Text coded = { 0 };
		add_coded(&coded, env.s, env.n);
		if (sent_env && strcmp(sent_env, coded.s) == 0)
			adds(&t, "-");
		else
			adds(&t, coded.s);
		free(sent_env);
		sent_env = coded.s;
		free(env.s);
		adds(&t, " ");
		Text variables = { 0 };
		add(&variables, "", 0);
		add_variables(&variables);
		add_coded(&t, variables.s, variables.n);
		free(variables.s);
		adds(&t, " ");
		add_coded(&t, list->word->word, strlen(list->word->word));
		adds(&t, "\n");
		size_t at = 0;
		while (at < t.n) {
			ssize_t n = write(to_posh, t.s + at, t.n - at);
			if (n < 0 && errno != EINTR)
				break;
			at += n > 0 ? n : 0;
		}
		free(t.s);
		report = wait_posh();
	}
	if (tty) {
		posh_tty_known = report && tcgetattr(shell_tty, &posh_tty) == 0;
		give_terminal_to(shell_pgrp, 0);
		tcsetattr(shell_tty, TCSADRAIN, &before);
	}
	signal(SIGPIPE, pipe_was);
	if (report) {
		if (*report)
			take_over(report, &code);
		free(report);
	} else {
		if (fresh)
			builtin_error("PowerShell ended unexpectedly");
		end_posh();
		code = fresh ? 1 : 0; /* "exit" ends it. The next line starts a new one. */
	}
	return code;
}

static char *posh_help[] = { "Runs a PowerShell line in the PowerShell of this terminal.", NULL };
struct builtin __posh_struct = { "__posh", posh_builtin, BUILTIN_ENABLED, posh_help, "__posh LINE", 0 };

/* ---------------------------------------------------------------- for scripts and tests */

/* __route LINE [KIND-VARIABLE TEXT-VARIABLE]: who would run this line? */
static int route_builtin(WORD_LIST *list)
{
	if (!list)
		return EXECUTION_FAILURE;
	if (!names)
		read_table();
	char *text, kind[2] = { 0, 0 };
	const char *line = list->word->word;
	kind[0] = decide(line, &text);
	if (list->next && list->next->next) {
		bind_variable(list->next->word->word, kind, 0);
		bind_variable(list->next->next->word->word, text ? text : (char *)line, 0);
	} else
		printf("%s %s%s\n", kind, text ? text : line, (kind[0] == 'P' || kind[0] == 'W') && unfinished(kind[0], line) ? " ..." : "");
	free(text);
	return EXECUTION_SUCCESS;
}
static char *route_help[] = { "Shows who runs a line: B Bash, W Command Prompt, P PowerShell, M Bash with Command Prompt parts.", NULL };
struct builtin __route_struct = { "__route", route_builtin, BUILTIN_ENABLED, route_help, "__route LINE [KIND TEXT]", 0 };

/* __hint CODE LINE: after "find" failed with Windows words, tells how to get the Windows version */
static int hint_builtin(WORD_LIST *list)
{
	if (list && atoi(list->word->word) != 0 && list->next && geteuid() != 0) { /* apt install x, without the right to */
		const char *rest = list->next->word->word;
		char *word = next_word(&rest), *verb = next_word(&rest);
		if ((!strcmp(word, "apt") || !strcmp(word, "apt-get")) && listed(verb, (const char *[]) { "install", "remove", "purge", "update", "upgrade", "full-upgrade", "autoremove", NULL })) {
			const char *mine = !strcmp(verb, "install") || !strcmp(verb, "remove") ? verb : !strcmp(verb, "purge") || !strcmp(verb, "autoremove") ? "remove" : "update";
			fprintf(stderr, isatty(2) ? "\033[2mThis needs administrator rights:\033[0m sudo %s   \033[2mor simply\033[0m   app %s%s\n" : "This needs administrator rights: sudo %s   or simply   app %s%s\n",
				skip(list->next->word->word), mine, strcmp(mine, "update") ? rest : "");
		}
		free(word);
		free(verb);
	}
	if (different && list && atoi(list->word->word) != 0 && list->next) {
		const char *line = skip(list->next->word->word), *rest = line;
		char *word = next_word(&rest);
		int fits = strcmp(word, different) == 0 && (windows_words(word, rest) || ((!strcasecmp(word, "find") || !strcasecmp(word, "type") || !strcasecmp(word, "fc")) && *skip(rest) && *skip(rest) != '-'));
		if (fits)
			fprintf(stderr, isatty(2) ? "\033[2mOn Linux, %s does something else. For the Windows version:\033[0m win %s\n" : "On Linux, %s does something else. For the Windows version: win %s\n", word, line);
		free(word);
	}
	free(different);
	different = NULL;
	return EXECUTION_SUCCESS;
}
static char *hint_help[] = { "Explains a failed command that means something else on Windows.", NULL };
struct builtin __hint_struct = { "__hint", hint_builtin, BUILTIN_ENABLED, hint_help, "__hint CODE LINE", 0 };

/* __maxsh: makes Enter look at the lines */
static int maxsh_builtin(WORD_LIST *list)
{
	(void)list;
	read_table();
	remember_start();
	rl_add_defun("maxsh-accept-line", on_enter, -1);
	rl_bind_key('\r', on_enter);
	rl_bind_key('\n', on_enter);
	return EXECUTION_SUCCESS;
}
static char *maxsh_help[] = { "Lets this terminal take PowerShell and Command Prompt lines.", NULL };
struct builtin __maxsh_struct = { "__maxsh", maxsh_builtin, BUILTIN_ENABLED, maxsh_help, "__maxsh", 0 };
