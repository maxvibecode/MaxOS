// SPDX-License-Identifier: GPL-3.0-or-later
#include "keymap.h"

#include <QDir>
#include <QFile>
#include <xkbcommon/xkbcommon-compose.h>
#include <xkbcommon/xkbcommon-keysyms.h>

/* The kernel lists the abilities of a device as numbers of 64 bits, the highest first */
static bool can(const QString &device, const char *what, int bit)
{
	QFile f(device + "/device/" + what);
	if (!f.open(QIODevice::ReadOnly))
		return false;
	const QList<QByteArray> words = f.readAll().simplified().split(' ');
	const int at = int(words.size()) - 1 - bit / 64;
	return at >= 0 && words[at].toULongLong(nullptr, 16) >> (bit % 64) & 1;
}

KeyMap::KeyMap(QObject *parent) : QObject(parent)
{
	const QDir devices("/sys/class/input");
	for (const QString &name : devices.entryList({ "event*" })) {
		const QString d = devices.filePath(name);
		bool letters = true;
		for (int key = 16; key <= 25; key++) // Q to P
			letters = letters && can(d, "capabilities/key", key);
		m_keyboard |= letters;
		m_touchscreen |= can(d, "properties", 1) && can(d, "capabilities/abs", 53); // fingers, right on the display
	}
}

KeyMap::~KeyMap() { xkb_compose_state_unref(m_compose); }

/* What is printed on a key. Accents have a sign of their own there. */
static QString sign(xkb_keysym_t sym)
{
	switch (sym) {
	case XKB_KEY_dead_grave: return "`";
	case XKB_KEY_dead_acute: return "´";
	case XKB_KEY_dead_circumflex: return "^";
	case XKB_KEY_dead_tilde: return "~";
	case XKB_KEY_dead_macron: return "¯";
	case XKB_KEY_dead_breve: return "˘";
	case XKB_KEY_dead_abovedot: return "˙";
	case XKB_KEY_dead_diaeresis: return "¨";
	case XKB_KEY_dead_abovering: return "˚";
	case XKB_KEY_dead_doubleacute: return "˝";
	case XKB_KEY_dead_caron: return "ˇ";
	case XKB_KEY_dead_cedilla: return "¸";
	case XKB_KEY_dead_ogonek: return "˛";
	}
	char text[16];
	const QString out = xkb_keysym_to_utf8(sym, text, sizeof text) > 1 ? QString::fromUtf8(text) : QString();
	return out.isEmpty() || !out.at(0).isPrint() || out.at(0).isSpace() ? QString() : out;
}

QVariantList KeyMap::rows(const QString &layout, int number) const
{
	QByteArray name = layout.section('(', 0, 0).toUtf8(), variant = layout.section('(', 1).section(')', 0, 0).toUtf8();
	if (name.isEmpty()) {
		name = qgetenv("XKB_DEFAULT_LAYOUT").split(',').value(number).trimmed();
		variant = qgetenv("XKB_DEFAULT_VARIANT").split(',').value(number).trimmed();
	}
	xkb_context *context = xkb_context_new(XKB_CONTEXT_NO_ENVIRONMENT_NAMES);
	const xkb_rule_names names = { "evdev", "pc105", name.isEmpty() ? "us" : name.constData(), variant.constData(), "" };
	xkb_keymap *map = context ? xkb_keymap_new_from_names(context, &names, XKB_KEYMAP_COMPILE_NO_FLAGS) : nullptr;
	if (context && !map) // a layout that doesn't exist
		map = xkb_keymap_new_from_names(context, nullptr, XKB_KEYMAP_COMPILE_NO_FLAGS);
	QVariantList out;
	if (map) {
		constexpr int extra = 86; // beside the left Shift. American keyboards don't have it.
		static const QList<QList<int>> codes = { // as the kernel counts them
			{ 41, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13 },
			{ 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27 },
			{ 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 43 },
			{ extra, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53 },
		};
		auto written = [map](int code, int level) {
			const xkb_keysym_t *s = nullptr;
			return xkb_keymap_key_get_syms_by_level(map, code + 8, 0, level, &s) == 1 ? s[0] : xkb_keysym_t(XKB_KEY_NoSymbol);
		};
		QStringList known; // what the other keys write
		for (const QList<int> &row : codes)
			for (int code : row)
				for (int level = 0; code != extra && level < 4; level++)
					known << sign(written(code, level));
		for (const QList<int> &row : codes) {
			QVariantList keys;
			for (int code : row) {
				QVariantList texts, syms;
				for (int level = 0; level < 4; level++) {
					const xkb_keysym_t sym = written(code, level);
					const QString text = sign(sym);
					texts << text;
					syms << (text.isEmpty() ? 0u : uint(sym));
				}
				if (code != extra || !known.contains(texts[0].toString()) || !known.contains(texts[1].toString()))
					keys << QVariantMap { { "text", texts }, { "sym", syms } };
			}
			out << QVariant(keys);
		}
	}
	xkb_keymap_unref(map);
	xkb_context_unref(context);
	return out;
}

QString KeyMap::type(uint sym)
{
	if (!m_compose) {
		if (xkb_context *context = xkb_context_new(XKB_CONTEXT_NO_FLAGS)) {
			const QByteArray lang = qgetenv("LANG");
			xkb_compose_table *table = xkb_compose_table_new_from_locale(context, lang.isEmpty() ? "C.UTF-8" : lang.constData(), XKB_COMPOSE_COMPILE_NO_FLAGS);
			m_compose = table ? xkb_compose_state_new(table, XKB_COMPOSE_STATE_NO_FLAGS) : nullptr;
			xkb_compose_table_unref(table);
			xkb_context_unref(context);
		}
	}
	char text[64] = "";
	if (m_compose && xkb_compose_state_feed(m_compose, sym) == XKB_COMPOSE_FEED_ACCEPTED) {
		switch (xkb_compose_state_get_status(m_compose)) {
		case XKB_COMPOSE_COMPOSING:
			return QString();
		case XKB_COMPOSE_COMPOSED:
			xkb_compose_state_get_utf8(m_compose, text, sizeof text);
			xkb_compose_state_reset(m_compose);
			return QString::fromUtf8(text);
		case XKB_COMPOSE_CANCELLED: // an accent and something it can't be put on: a real keyboard writes nothing either
			xkb_compose_state_reset(m_compose);
			return QString();
		case XKB_COMPOSE_NOTHING:
			break;
		}
	}
	return xkb_keysym_to_utf8(sym, text, sizeof text) > 1 ? QString::fromUtf8(text) : QString();
}

void KeyMap::forget()
{
	if (m_compose)
		xkb_compose_state_reset(m_compose);
}
