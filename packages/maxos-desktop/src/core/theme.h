// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QColor>
#include <QFileSystemWatcher>
#include <QJsonObject>
#include <QObject>
#include <QTimer>
#include <QVariant>
#include "qml.h"

/*
 * The look of MaxOS. Everything visual comes from one JSON document:
 *   /usr/share/maxos/themes/ *.maxtheme   themes that come with MaxOS
 *   ~/.config/maxos/theme.json            the person's current setup
 * Every MaxOS program watches the second file, so a change shows everywhere at
 * once. A .maxtheme file has the same format, plus the wallpaper inside.
 */
class Theme : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON

#define VALUE(type, name) \
	Q_PROPERTY(type name READ name NOTIFY changed) \
public: \
	type name() const { return m_##name; } \
private: \
	type m_##name{};

	VALUE(bool, dark)
	VALUE(QColor, accent)
	VALUE(QColor, accent2)
	VALUE(QColor, onAccent) // text on accent
	VALUE(QColor, text)
	VALUE(QColor, textDim)
	VALUE(QColor, textFaint)
	VALUE(QColor, glass) // tint of panels, translucent when blur is on
	VALUE(QColor, glassMenu) // a little denser, for menus
	VALUE(QColor, window) // background of app windows
	VALUE(QColor, solid) // opaque base color
	VALUE(QColor, card)
	VALUE(QColor, cardHover)
	VALUE(QColor, cardPressed)
	VALUE(QColor, line)
	VALUE(QColor, shine) // light edge on top of glass
	VALUE(QColor, field)
	VALUE(QColor, danger)
	VALUE(QColor, good)
	VALUE(QColor, warn)
	VALUE(int, radius) // windows and panels
	VALUE(int, radiusM) // cards, buttons
	VALUE(int, radiusS)
	VALUE(int, shadow)
	VALUE(int, blur) // 0 to 100, for the glass protocol
	VALUE(bool, effects) // false in Lite mode
	VALUE(QString, font)
	VALUE(QString, monoFont)
	VALUE(int, fontSize) // pixels
	VALUE(int, monoSize)
	VALUE(bool, animations)
	VALUE(qreal, speed)
	VALUE(QString, iconTheme)
	VALUE(QString, cursorTheme)
	VALUE(int, cursorSize)
	VALUE(QString, soundTheme)
	VALUE(QString, wallpaper)
	VALUE(QString, wallpaperMode)
	VALUE(QString, barPosition)
	VALUE(int, barSize)
	VALUE(QString, barAlign)
	VALUE(bool, barFloating)
	VALUE(bool, barLabels)
	VALUE(bool, barAutoHide)
	VALUE(bool, barSeconds)
	VALUE(bool, clock24)
	VALUE(QString, startLayout)
	VALUE(int, startColumns)
	VALUE(bool, startRecent)
	VALUE(QString, profile) // lite, balanced or full
	VALUE(bool, waits) // glass is wanted, but until the next sign-in the window manager without it runs
#undef VALUE

public:
	explicit Theme(QObject *parent = nullptr);
	static Theme *instance();
	static Theme *create(QQmlEngine *, QJSEngine *);

	/* Duration of an animation, 0 when animations are off */
	Q_INVOKABLE int ms(int duration) const;
	/* The same color with another opacity */
	Q_INVOKABLE QColor alpha(const QColor &color, qreal opacity) const;

	/* The whole document, defaults filled in. Path is like "taskbar.size". */
	QJsonObject document() const { return m_document; }
	Q_INVOKABLE QVariant value(const QString &path) const;
	Q_INVOKABLE void set(const QString &path, const QVariant &value);

	/* Performance profile: "auto", "lite", "balanced" or "full" */
	Q_PROPERTY(QString profileSetting READ profileSetting NOTIFY changed)
	QString profileSetting() const;
	Q_INVOKABLE void setProfile(const QString &profile);
	static QString detectProfile();

	/* Themes on this computer: name, path, builtin, colors for a preview */
	Q_INVOKABLE QVariantList available() const;
	/* A .maxtheme file, with or without the shortcuts in it that start programs */
	Q_INVOKABLE bool apply(const QString &path, bool commands = false);
	/* Its "name" and those shortcuts as "commands". Empty if the file can't be used. */
	Q_INVOKABLE QVariantMap inside(const QString &path) const;
	Q_INVOKABLE bool save(const QString &path, const QString &name) const; // with the wallpaper inside

	static QString configDir();
	static QString dataDir();
	static QJsonObject defaults();

	/* Read the files again; signals changed() if anything is different */
	void reload();

signals:
	void changed();

private:
	void derive();
	void write(const QJsonObject &document);
	void watch();

	QJsonObject m_document;
	QFileSystemWatcher *m_watcher = nullptr;
	QTimer m_reload;
};
