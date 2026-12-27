// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QDBusMessage>
#include <QObject>
#include <QVariantMap>
#include <functional>
#include "qml.h"

/*
 * What other programs may do. They ask through the desktop portal, for example for the
 * camera or a picture of the screen, and the person decides, one question at a time.
 * The portal remembers the answers; Settings shows them and can change them.
 */
class Consent : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(bool active READ active NOTIFY changed)
	Q_PROPERTY(QVariantMap question READ question NOTIFY changed) // app, icon, title, text, details, yes, no, picture
	Q_PROPERTY(bool sharing READ sharing WRITE setSharing NOTIFY sharingChanged) // a program sees the screen

public:
	struct Question
	{
		QVariantMap words;
		QString handle; // the portal can take the question back under this name
		QDBusMessage call;
		std::function<void()> agreed;
	};

	static Consent *instance();
	static Consent *create(QQmlEngine *, QJSEngine *);
	void start();
	bool active() const { return !m_questions.isEmpty(); }
	QVariantMap question() const { return m_questions.isEmpty() ? QVariantMap() : m_questions.first().words; }
	bool sharing() const { return m_sharing; }
	void setSharing(bool on);
	void ask(const Question &question);
	void withdraw(const QString &handle);

	Q_INVOKABLE void answer(bool yes);
	Q_INVOKABLE void stopSharing();
	/* The answers until now: table, id, app, on */
	Q_INVOKABLE QVariantList answers() const;
	Q_INVOKABLE void change(const QVariantMap &answer, bool on);

signals:
	void changed();
	void sharingChanged();

private:
	Consent() = default;
	void finish(uint code);
	QList<Question> m_questions;
	bool m_sharing = false;
};
