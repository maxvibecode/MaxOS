// SPDX-License-Identifier: GPL-3.0-or-later
#include "job.h"

#include <QFile>
#include <QTimer>
#include <unistd.h>
#include <utility>

Job::Job(QObject *parent) : QObject(parent)
{
	connect(&m_process, &QProcess::readyReadStandardOutput, this, &Job::read);
	connect(&m_process, &QProcess::stateChanged, this, &Job::changed);
	connect(&m_process, &QProcess::finished, this, [this](int code, QProcess::ExitStatus status) {
		m_stopped = false;
		if (!m_next.isEmpty()) { // nobody wants the answer of the old command any more
			m_process.readAll();
			const QStringList next = std::exchange(m_next, {});
			QTimer::singleShot(0, this, [this, next, input = std::exchange(m_nextInput, {})] { run(next, input); });
			return;
		}
		read();
		if (!m_rest.isEmpty()) {
			const QString last = QString::fromUtf8(m_rest);
			m_rest.clear();
			emit line(last);
		}
		m_code = status == QProcess::NormalExit ? code : -1;
		emit changed();
		emit finished(m_code, m_output, QString::fromUtf8(m_process.readAllStandardError()).trimmed());
	});
	connect(&m_process, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
		if (error == QProcess::FailedToStart) {
			m_code = 127;
			emit changed();
			emit finished(m_code, {}, m_process.errorString());
		}
	});
}

void Job::componentComplete()
{
	if (m_auto)
		run();
}

Job::~Job()
{
	m_process.disconnect(this);
	if (running()) {
		m_process.terminate();
		m_process.waitForFinished(300);
	}
}

void Job::run(const QStringList &command, const QString &input)
{
	if (running()) {
		if (m_stopped) { // it is on its way out
			m_next = command.isEmpty() ? m_command : command;
			m_nextInput = input;
		}
		return;
	}
	QStringList c = command.isEmpty() ? m_command : command;
	if (c.isEmpty())
		return;
	if (m_admin) {
		const QByteArray other = qgetenv("MAXOS_ADMIN");
		c.prepend(other.isEmpty() ? QStringLiteral("/usr/lib/maxos/admin") : QString::fromLocal8Bit(other));
		if (geteuid() != 0)
			c.prepend("pkexec");
	}
	m_output.clear();
	m_rest.clear();
	emit outputChanged();
	const QString program = c.takeFirst();
	m_process.start(program, c);
	if (!input.isEmpty())
		m_process.write(input.toUtf8());
	m_process.closeWriteChannel();
}

void Job::stop()
{
	if (!running())
		return;
	m_stopped = true;
	m_process.terminate();
}

void Job::read()
{
	const QByteArray data = m_process.readAllStandardOutput();
	if (data.isEmpty() || !m_next.isEmpty())
		return;
	m_output += QString::fromUtf8(data);
	emit outputChanged();
	m_rest += data;
	qsizetype end;
	while ((end = m_rest.indexOf('\n')) >= 0) {
		const QString text = QString::fromUtf8(m_rest.left(end));
		m_rest.remove(0, end + 1);
		emit line(text);
	}
}
