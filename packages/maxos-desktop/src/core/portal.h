// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QDBusMessage>
#include <QObject>
#include <QStringList>
#include <QVariant>
#include "qml.h"

/* Asks for a file or folder with the same dialog all programs use */
class FilePicker : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	Q_PROPERTY(QString title MEMBER m_title NOTIFY changed)
	Q_PROPERTY(QString acceptText MEMBER m_accept NOTIFY changed)
	Q_PROPERTY(QStringList filters MEMBER m_filters NOTIFY changed) // "Pictures|*.jpg *.png"
	Q_PROPERTY(QString folder MEMBER m_folder NOTIFY changed) // where to start
	Q_PROPERTY(bool pickFolder MEMBER m_pickFolder NOTIFY changed)
	Q_PROPERTY(bool multiple MEMBER m_multiple NOTIFY changed)

public:
	using QObject::QObject;
	Q_INVOKABLE void open();
	Q_INVOKABLE void save(const QString &name);

signals:
	void changed();
	void picked(const QString &file, const QStringList &files);
	void failed(const QString &message);

private slots:
	void answered(uint response, const QVariantMap &results);

private:
	void ask(const char *method, QVariantMap options);
	QString m_title, m_accept, m_folder, m_handle;
	QStringList m_filters;
	bool m_pickFolder = false, m_multiple = false;
};
