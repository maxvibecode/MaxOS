// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include "qml.h"
#include "qwayland-ext-data-control-v1.h"
#include "qwayland-virtual-keyboard-unstable-v1.h"

#include <QAbstractListModel>
#include <QDateTime>
#include <QImage>
#include <QTimer>
#include <QtWaylandClient/QWaylandClientExtension>

class ClipboardLink;

/* What was copied lately, by any program */
class Clipboard : public QAbstractListModel
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(int count READ rowCount NOTIFY countChanged)

public:
	static Clipboard *instance();
	static Clipboard *create(QQmlEngine *, QJSEngine *);
	void start();

	int rowCount(const QModelIndex &parent = {}) const override;
	QVariant data(const QModelIndex &index, int role) const override;
	QHash<int, QByteArray> roleNames() const override;

	Q_INVOKABLE void put(const QString &text); // copy
	Q_INVOKABLE void putPicture(const QString &file); // a PNG file
	Q_INVOKABLE void use(int row); // copy an old entry again
	Q_INVOKABLE void remove(int row);
	Q_INVOKABLE void pin(int row, bool on);
	Q_INVOKABLE void clear(); // all but pinned ones
	/* Paths of files that were copied, and if they should move */
	Q_INVOKABLE QStringList files() const;
	Q_INVOKABLE bool filesMove() const;
	Q_INVOKABLE void putFiles(const QStringList &paths, bool move);

signals:
	void countChanged();

private:
	friend class ClipboardLink;
	struct Entry
	{
		QHash<QString, QByteArray> data; // by type
		QString text;
		QImage picture; // small, for the list
		QDateTime time;
		bool pinned = false;
		quint64 id = 0;
	};
	Clipboard();
	void received(const QHash<QString, QByteArray> &data);
	void offer(const Entry &entry);
	void savePins() const;
	void trim();
	QList<Entry> m_entries; // newest first
	Entry m_now;
	ClipboardLink *m_link = nullptr;
	quint64 m_next = 1;
};

/* Types text and presses keys in the window that has the focus */
class Typist : public QWaylandClientExtensionTemplate<Typist>, public QtWayland::zwp_virtual_keyboard_manager_v1
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON

public:
	static Typist *instance();
	static Typist *create(QQmlEngine *, QJSEngine *);
	/* After the panel that asked for it is gone */
	Q_INVOKABLE void type(const QString &text, int delay = 120);
	Q_INVOKABLE void paste(int delay = 120);

private:
	Typist();
	void send(const QStringList &symbols, const QList<QPair<int, uint32_t>> &keys);
};
