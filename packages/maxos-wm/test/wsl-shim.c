/* SPDX-License-Identifier: GPL-2.0-only
 * Makes software rendering usable inside WSL, for tests only.
 *
 * WSL's virtual graphics device creates screen buffers on its primary node only,
 * and maps them without the processor's cache, which makes reading a picture
 * back about a hundred times slower than on any real computer. Nobody else uses
 * the buffers of the program under test, so plain memory does the same job.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdarg.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/vfs.h>
#include <unistd.h>

static int go(const char *symbol, const char *path, int flags, int mode)
{
	int (*real)(const char *, int, ...) = dlsym(RTLD_NEXT, symbol);
	return real(strcmp(path, "/dev/dri/renderD128") ? path : "/dev/dri/card0", flags, mode);
}
int open(const char *path, int flags, ...)
{
	va_list a;
	va_start(a, flags);
	int mode = va_arg(a, int);
	va_end(a);
	return go("open", path, flags, mode);
}
int open64(const char *path, int flags, ...)
{
	va_list a;
	va_start(a, flags);
	int mode = va_arg(a, int);
	va_end(a);
	return go("open64", path, flags, mode);
}

static struct { off_t offset; int fd; size_t size; } known[4096];
static int count;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;

static void *map(void *address, size_t size, int prot, int flags, int fd, off_t offset)
{
	static void *(*real)(void *, size_t, int, int, int, off_t);
	if (!real)
		real = dlsym(RTLD_NEXT, "mmap64");
	struct stat s;
	struct statfs f;
	if (fd < 0 || fstat(fd, &s) != 0)
		return real(address, size, prot, flags, fd, offset);
	if (fstatfs(fd, &f) == 0 && f.f_type == 0x444d4142) /* a shared buffer */
		offset = s.st_ino;
	else if (!S_ISCHR(s.st_mode) || major(s.st_rdev) != 226)
		return real(address, size, prot, flags, fd, offset);
	pthread_mutex_lock(&lock);
	int i = 0;
	while (i < count && known[i].offset != offset)
		i++;
	if (i == count && count < 4096) {
		known[i].offset = offset;
		known[i].fd = memfd_create("buffer", MFD_CLOEXEC);
		known[i].size = 0;
		count++;
	}
	if (known[i].size < size && ftruncate(known[i].fd, size) == 0)
		known[i].size = size;
	void *result = real(address, size, prot, flags, known[i].fd, 0);
	pthread_mutex_unlock(&lock);
	return result;
}
void *mmap(void *address, size_t size, int prot, int flags, int fd, off_t offset)
{
	return map(address, size, prot, flags, fd, offset);
}
void *mmap64(void *address, size_t size, int prot, int flags, int fd, off64_t offset)
{
	return map(address, size, prot, flags, fd, offset);
}
