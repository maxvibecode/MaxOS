// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QEvent>
#include <QGuiApplication>
#include <QKeyEvent>
#include <QObject>
#include <QQmlEngine>
#include <QtQml/qqmlregistration.h>

/* Was the last thing used the keyboard or the mouse? Focus rings follow it. */
class InputWatch : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(bool keyboard MEMBER m_keyboard NOTIFY changed)

public:
	InputWatch() { qGuiApp->installEventFilter(this); }

signals:
	void changed();

protected:
	bool eventFilter(QObject *object, QEvent *event) override
	{
		if (event->type() == QEvent::KeyPress) {
			const int key = static_cast<QKeyEvent *>(event)->key();
			if (key == Qt::Key_Tab || key == Qt::Key_Backtab || (key >= Qt::Key_Left && key <= Qt::Key_Down))
				set(true);
		} else if (event->type() == QEvent::MouseButtonPress || event->type() == QEvent::TouchBegin) {
			set(false);
		}
		return QObject::eventFilter(object, event);
	}

private:
	void set(bool keyboard)
	{
		if (keyboard != m_keyboard) {
			m_keyboard = keyboard;
			emit changed();
		}
	}
	bool m_keyboard = false;
};
