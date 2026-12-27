// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QQmlParserStatus>
#include <QQuickItem>
#include <QQuickWindow>
#include <QScreen>
#include "qml.h"

struct maxos_glass_v1;

/* Marks a part of a Panel that the window manager puts blurred glass behind */
class Glass : public QQuickItem
{
	Q_OBJECT
	QML_ELEMENT
	Q_PROPERTY(int radius MEMBER m_radius NOTIFY changed)
	Q_PROPERTY(int shadow MEMBER m_shadow NOTIFY changed)
	Q_PROPERTY(int strength MEMBER m_strength NOTIFY changed)

public:
	explicit Glass(QQuickItem *parent = nullptr) : QQuickItem(parent)
	{
		connect(this, &Glass::changed, this, [this] { if (window()) window()->update(); });
	}
	int m_radius = 0, m_shadow = 0, m_strength = 100;

signals:
	void changed();
};

/* The displays, as panels need them */
class Screens : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(QList<QScreen *> list READ list NOTIFY changed)
	Q_PROPERTY(QScreen *first READ first NOTIFY changed)

public:
	explicit Screens(QObject *parent = nullptr);
	QList<QScreen *> list() const { return m_list; }
	QScreen *first() const;

signals:
	void changed();

private:
	void sort();
	QList<QScreen *> m_list;
};

/*
 * A window that belongs to the desktop itself: taskbar, menus, wallpaper.
 * Hidden panels hold no picture memory.
 */
class Panel : public QQuickWindow, public QQmlParserStatus
{
	Q_OBJECT
	QML_ELEMENT
	Q_INTERFACES(QQmlParserStatus)
	Q_PROPERTY(bool shown READ shown WRITE setShown NOTIFY shownChanged)
	Q_PROPERTY(Layer layer MEMBER m_layer NOTIFY placeChanged)
	Q_PROPERTY(int edges MEMBER m_edges NOTIFY placeChanged)
	Q_PROPERTY(int marginLeft MEMBER m_left NOTIFY placeChanged)
	Q_PROPERTY(int marginTop MEMBER m_top NOTIFY placeChanged)
	Q_PROPERTY(int marginRight MEMBER m_right NOTIFY placeChanged)
	Q_PROPERTY(int marginBottom MEMBER m_bottom NOTIFY placeChanged)
	Q_PROPERTY(int reserve MEMBER m_reserve NOTIFY placeChanged)
	Q_PROPERTY(Keyboard keyboard MEMBER m_keyboard NOTIFY placeChanged)
	Q_PROPERTY(QString scope MEMBER m_scope NOTIFY placeChanged)
	Q_PROPERTY(Appear appear MEMBER m_appear NOTIFY placeChanged)
	Q_PROPERTY(QScreen *display READ display WRITE setDisplay NOTIFY displayChanged)
	/* Only this part of it takes clicks (empty: all of it) */
	Q_PROPERTY(QRect touchable READ touchable WRITE setTouchable NOTIFY touchableChanged)
	/* The pointer or a finger is on it */
	Q_PROPERTY(bool pointed MEMBER m_pointed NOTIFY pointedChanged)
	/* Its first picture has been drawn */
	Q_PROPERTY(bool drawn MEMBER m_drawn NOTIFY drawnChanged)

public:
	enum Layer { Background, Bottom, Top, Overlay };
	Q_ENUM(Layer)
	enum Edge { TopEdge = 1, BottomEdge = 2, LeftEdge = 4, RightEdge = 8 };
	Q_ENUM(Edge)
	enum Keyboard { NoKeys, AllKeys, OnClick };
	Q_ENUM(Keyboard)
	enum Appear { Plain, Fade, SlideUp, SlideDown, SlideLeft, SlideRight, Scale };
	Q_ENUM(Appear)

	explicit Panel(QWindow *parent = nullptr);
	~Panel() override;
	bool shown() const { return m_shown; }
	void setShown(bool shown);
	QScreen *display() const { return screen(); }
	void setDisplay(QScreen *screen);
	QRect touchable() const { return m_touchable; }
	void setTouchable(const QRect &part);
	/* Where a point of an item is on the display */
	Q_INVOKABLE QPointF onDisplay(QQuickItem *item, qreal x = 0, qreal y = 0) const;

	void classBegin() override {}
	void componentComplete() override;

signals:
	void shownChanged();
	void displayChanged();
	void placeChanged();
	void drawnChanged();
	void touchableChanged();
	void pointedChanged();

protected:
	bool event(QEvent *event) override;

private:
	void place();
	void apply();
	void surfaceCreated();
	void surfaceGone();
	void sendGlass();

	bool m_complete = false, m_shown = false, m_connected = false, m_drawn = false, m_pointed = false;
	QRect m_touchable;
	Layer m_layer = Top;
	int m_edges = 0, m_left = 0, m_top = 0, m_right = 0, m_bottom = 0, m_reserve = 0;
	Keyboard m_keyboard = NoKeys;
	Appear m_appear = Fade;
	QString m_scope = "maxos";
	::maxos_glass_v1 *m_glass = nullptr;
	QList<qint32> m_sent;
};
