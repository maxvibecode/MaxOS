// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QObject>
#include <QSocketNotifier>
#include <cstdio>
#include <unistd.h>
#include "qml.h"

/* The standard input and output of a program, line by line */
class Lines : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON

public:
	using QObject::QObject;
	Q_INVOKABLE void write(const QString &line) const
	{
		puts(qPrintable(line));
		fflush(stdout);
	}
	Q_INVOKABLE void listen()
	{
		if (m_notifier)
			return;
		m_notifier = new QSocketNotifier(STDIN_FILENO, QSocketNotifier::Read, this);
		connect(m_notifier, &QSocketNotifier::activated, this, [this] {
			char data[4096];
			const ssize_t n = ::read(STDIN_FILENO, data, sizeof data);
			if (n <= 0) {
				m_notifier->setEnabled(false);
				emit ended();
				return;
			}
			m_rest.append(data, n);
			for (int i; (i = m_rest.indexOf('\n')) >= 0; m_rest.remove(0, i + 1))
				emit read(QString::fromUtf8(m_rest.left(i)));
		});
	}

signals:
	void read(const QString &line);
	void ended();

private:
	QSocketNotifier *m_notifier = nullptr;
	QByteArray m_rest;
};
