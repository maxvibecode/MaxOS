// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QFileSystemWatcher>
#include <QHash>
#include <QObject>
#include <QStringList>
#include <QTimer>
#include <QVariant>
#include "qml.h"

struct AppAction
{
	QString id, name, icon, exec;
};

struct App
{
	QString id; // file name without .desktop
	QString path, name, genericName, comment, icon, exec, workDir, wmClass;
	QStringList categories, keywords, mimeTypes;
	QList<AppAction> actions;
	bool terminal = false, hidden = false, dbus = false;
	bool fast = false; // asks for the faster graphics card
	QString untranslatedName;
};

/* All programs on this computer, from their .desktop files */
class Apps : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(int revision READ revision NOTIFY changed)

public:
	static Apps *instance();
	static Apps *create(QQmlEngine *, QJSEngine *);

	int revision() const { return m_revision; }
	const App *find(const QString &id) const;
	/* The program a window belongs to, by the name the window reports */
	const App *match(const QString &windowId) const;

	/* Each entry: id, name, comment, icon, letter, group, isNew */
	Q_INVOKABLE QVariantList list() const;
	Q_INVOKABLE QVariantMap info(const QString &id) const;
	/* Whether a command is there, for programs without an entry in the menu */
	Q_INVOKABLE static bool has(const QString &program);
	/* Best first. Knows generic names, keywords and people's habits. */
	Q_INVOKABLE QVariantList search(const QString &text, int limit = 12) const;
	Q_INVOKABLE QStringList frequent(int limit = 6) const;
	/* Games and programs that ask for it start on the graphics card for games */
	Q_INVOKABLE bool launch(const QString &id, const QString &action = {}, const QStringList &files = {}, bool fast = false);
	/* Whether this computer has more than one graphics card to choose from */
	Q_INVOKABLE static bool severalCards();
	/* Open a file or address with its default program */
	Q_INVOKABLE void open(const QString &target);
	Q_INVOKABLE void run(const QStringList &command, const QString &directory = {});
	Q_INVOKABLE bool runLine(const QString &line);

	static QStringList parseExec(const App &app, const QString &exec, const QStringList &files);

signals:
	void changed();
	void launched(const QString &id);

private:
	explicit Apps(QObject *parent);
	void scan();
	void remember(const QString &id);
	QVariantMap describe(const App &app) const;

	QHash<QString, App> m_apps;
	QHash<QString, int> m_uses;
	QHash<QString, qint64> m_seen;
	QFileSystemWatcher m_watcher;
	QTimer m_timer;
	int m_revision = 0;
};
