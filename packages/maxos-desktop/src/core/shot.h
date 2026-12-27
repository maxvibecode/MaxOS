// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QHash>
#include <QImage>
#include <QQuickItem>
#include <QScreen>
#include <QVariant>
#include "qml.h"

/* Takes pictures of the displays and saves the part someone chose */
class Shooter : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	/* Visible windows, topmost first: display, x, y, width, height */
	Q_PROPERTY(QVariantList windows MEMBER m_windows NOTIFY taken)

public:
	static Shooter *instance();
	static Shooter *create(QQmlEngine *, QJSEngine *);
	/* All displays as they are now */
	Q_INVOKABLE void grab(bool pointer = false);
	/* The window in front */
	Q_INVOKABLE void grabWindow();
	/* Saves a part of a display, or all of it, and returns the new file */
	Q_INVOKABLE QString save(const QString &display, const QRectF &part = {});
	Q_INVOKABLE QString color(const QString &display, qreal x, qreal y) const;
	QImage image(const QString &display) const { return m_images.value(display); }
	static QString write(const QImage &image);

signals:
	void taken();
	void windowTaken(const QString &file); // empty when it did not work

private:
	Shooter();
	QHash<QString, QImage> m_images;
	QVariantList m_windows;
	int m_waiting = 0;
};

/* The frozen picture of a display */
class ShotPicture : public QQuickItem
{
	Q_OBJECT
	QML_ELEMENT
	Q_PROPERTY(QString display MEMBER m_display NOTIFY changed)
	Q_PROPERTY(bool small MEMBER m_small NOTIFY changed) // a preview, scaled down well

public:
	explicit ShotPicture(QQuickItem *parent = nullptr);

signals:
	void changed();

protected:
	QSGNode *updatePaintNode(QSGNode *node, UpdatePaintNodeData *) override;

private:
	QString m_display;
	bool m_dirty = true, m_small = false;
};
