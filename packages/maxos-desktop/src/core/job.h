// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QObject>
#include <QProcess>
#include <QQmlParserStatus>
#include <QStringList>
#include "qml.h"

/*
 * A command that runs beside the window: Job { command: [...]; onFinished: ... }
 * With "admin" it goes through MaxOS's helper for system settings, which asks for
 * the password when that is needed.
 */
class Job : public QObject, public QQmlParserStatus
{
	Q_OBJECT
	Q_INTERFACES(QQmlParserStatus)
	QML_ELEMENT
	Q_PROPERTY(QStringList command MEMBER m_command NOTIFY changed)
	Q_PROPERTY(bool admin MEMBER m_admin NOTIFY changed)
	Q_PROPERTY(bool running READ running NOTIFY changed)
	Q_PROPERTY(bool auto MEMBER m_auto NOTIFY changed) // start as soon as it exists
	Q_PROPERTY(QString output MEMBER m_output NOTIFY outputChanged)
	Q_PROPERTY(int code MEMBER m_code NOTIFY changed)

public:
	explicit Job(QObject *parent = nullptr);
	~Job() override;
	void classBegin() override { }
	void componentComplete() override; // now the command is known
	bool running() const { return m_process.state() != QProcess::NotRunning; }
	Q_INVOKABLE void run(const QStringList &command = {}, const QString &input = {});
	Q_INVOKABLE void stop();

signals:
	void changed();
	void outputChanged();
	void line(const QString &text);
	void finished(int code, const QString &output, const QString &error);

private:
	void read();
	QProcess m_process;
	QStringList m_command;
	QString m_output;
	QByteArray m_rest;
	QStringList m_next; // what to run once the stopped command has ended
	QString m_nextInput;
	bool m_admin = false, m_auto = false, m_stopped = false;
	int m_code = 0;
};
