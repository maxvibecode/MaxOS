// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QDateTime>
#include <QObject>
#include <QTimer>
#include <QVariant>
#include "qml.h"

/* Search over apps, settings, files, sums and the web, for the Start menu */
class Finder : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(QString query READ query WRITE setQuery NOTIFY queryChanged)
	/* Each: kind (app, setting, file, math, run, web), id, text, note, icon, group */
	Q_PROPERTY(QVariantList results READ results NOTIFY changed)

public:
	static Finder *instance();
	static Finder *create(QQmlEngine *, QJSEngine *);
	QString query() const { return m_query; }
	void setQuery(const QString &query);
	QVariantList results() const { return m_quick + m_files + m_last; }

	/* Pages of the Settings app: page, title, icon, group; all of them for no text */
	Q_INVOKABLE QVariantList settings(const QString &text = {}) const;
	/* Icon name and readable type of a file */
	Q_INVOKABLE static QString fileIcon(const QString &path);
	Q_INVOKABLE static QString ago(const QDateTime &time);

signals:
	void queryChanged();
	void changed();

private:
	Finder();
	void searchFiles();
	QString m_query;
	QVariantList m_quick, m_files, m_last;
	QTimer m_wait, m_forget;
	QSharedPointer<QByteArray> m_index; // all file names below the home folder
	int m_run = 0;
	bool m_busy = false;
};

/* Files that were used lately, by any program */
class Recents : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(QVariantList files MEMBER m_files NOTIFY changed) // name, path, icon, when

public:
	static Recents *instance();
	static Recents *create(QQmlEngine *, QJSEngine *);
	Q_INVOKABLE void refresh();
	Q_INVOKABLE void clear();

signals:
	void changed();

private:
	Recents() = default;
	QVariantList m_files;
	QDateTime m_read;
};
