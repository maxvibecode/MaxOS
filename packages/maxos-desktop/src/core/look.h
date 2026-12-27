// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <functional>
#include <QImage>
#include <QObject>
#include <QQuickItem>
#include <QVariant>
#include "qml.h"

/* A picture file with rounded corners, loaded beside the window's own work */
class Picture : public QQuickItem
{
	Q_OBJECT
	QML_ELEMENT
	Q_PROPERTY(QString source MEMBER m_source WRITE setSource NOTIFY changed)
	Q_PROPERTY(int radius MEMBER m_radius WRITE setRadius NOTIFY changed)
	Q_PROPERTY(bool whole MEMBER m_whole NOTIFY changed) // show all of it instead of filling the space
	Q_PROPERTY(bool ready READ ready NOTIFY readyChanged)

public:
	explicit Picture(QQuickItem *parent = nullptr);
	void setSource(const QString &source);
	void setRadius(int radius);
	bool ready() const { return !m_image.isNull(); }

signals:
	void changed();
	void readyChanged();

protected:
	QSGNode *updatePaintNode(QSGNode *node, UpdatePaintNodeData *) override;
	void geometryChange(const QRectF &geometry, const QRectF &old) override;
	void itemChange(ItemChange change, const ItemChangeData &data) override;

private:
	void load();
	void show(const std::function<QImage()> &make);
	QString m_source;
	int m_radius = 0, m_job = 0;
	bool m_whole = false, m_dirty = false;
	QImage m_image;
};

/* What there is to choose from: fonts, icons, pointers, sounds, wallpapers */
class Look : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(int revision MEMBER m_revision NOTIFY changed)

public:
	static Look *instance();
	static Look *create(QQmlEngine *, QJSEngine *);

	Q_INVOKABLE static QString newVideo(); // name for a screen recording
	Q_INVOKABLE QStringList fonts(bool mono) const;
	Q_INVOKABLE QVariantList iconThemes() const; // value, text
	Q_INVOKABLE QVariantList cursorThemes() const;
	Q_INVOKABLE QVariantList soundThemes() const;
	Q_INVOKABLE QVariantList wallpapers() const; // value, file, name, builtin
	Q_INVOKABLE QString addWallpaper(const QString &file);
	Q_INVOKABLE void removeWallpaper(const QString &file);
	/* The strongest colors of a picture, for the accent */
	Q_INVOKABLE QStringList colorsOf(const QString &wallpaper) const;
	Q_INVOKABLE QImage cursorPicture(const QString &theme, const QString &shape, int size) const;
	Q_INVOKABLE QString importTheme(const QString &file); // its new path, or empty
	Q_INVOKABLE void removeTheme(const QString &path);
	Q_INVOKABLE QString themeFolder() const;
	Q_INVOKABLE QString safeName(const QString &name) const;

signals:
	void changed();

private:
	Look() = default;
	int m_revision = 0;
};
