// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QColor>
#include <QImage>
#include <QQuickItem>
#include "qml.h"

/*
 * Draws an icon sharply at any size and scale.
 * Names starting with "ui:" are MaxOS's own line icons and take a color. All
 * other names come from the icon theme; absolute paths work as well.
 */
class Icon : public QQuickItem
{
	Q_OBJECT
	QML_ELEMENT
	Q_PROPERTY(QString name MEMBER m_name WRITE setName NOTIFY changed)
	Q_PROPERTY(QString fallback MEMBER m_fallback NOTIFY changed)
	Q_PROPERTY(QColor color MEMBER m_color WRITE setColor NOTIFY changed)
	Q_PROPERTY(QImage image MEMBER m_image WRITE setImage RESET resetImage NOTIFY changed)
	Q_PROPERTY(int size READ size WRITE setSize NOTIFY changed)
	Q_PROPERTY(int radius MEMBER m_radius NOTIFY changed)
	Q_PROPERTY(bool found READ found NOTIFY changed)

public:
	explicit Icon(QQuickItem *parent = nullptr);
	void setName(const QString &name);
	void setColor(const QColor &color);
	void setImage(const QImage &image);
	void resetImage() { setImage({}); }
	int size() const { return qRound(implicitWidth()); }
	void setSize(int size);
	bool found() const;

	/* Also used by the config writer and for notifications */
	static QImage render(const QString &name, int pixels, const QColor &color);
	static QString lookup(const QString &name, int pixels);

signals:
	void changed();

protected:
	QSGNode *updatePaintNode(QSGNode *node, UpdatePaintNodeData *) override;
	void geometryChange(const QRectF &geometry, const QRectF &old) override;
	void itemChange(ItemChange change, const ItemChangeData &data) override;

private:
	void refresh();
	QString m_name, m_fallback;
	QColor m_color;
	QImage m_image, m_shown;
	int m_radius = 0;
	bool m_dirty = true;
};
