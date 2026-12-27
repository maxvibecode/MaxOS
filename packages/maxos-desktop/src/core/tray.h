// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QAbstractListModel>
#include <QDBusArgument>
#include <QDBusContext>
#include <QDBusObjectPath>
#include <QDBusServiceWatcher>
#include <QIcon>
#include <QImage>
#include "qml.h"

struct TrayPicture
{
	int width = 0, height = 0;
	QByteArray pixels;
};
struct TrayTip
{
	QString icon;
	QList<TrayPicture> pictures;
	QString title, text;
};
struct MenuNode
{
	int id = 0;
	QVariantMap properties;
	QList<MenuNode> children;
};

/* One icon in the tray */
class TrayItem : public QObject
{
	Q_OBJECT
public:
	TrayItem(const QString &service, const QString &path, QObject *parent);
	QString key() const { return m_service + m_path; }
	QString service() const { return m_service; }

	QString id, title, iconName, attentionName, status = "Active", tip, menuPath, themePath;
	QImage picture, attentionPicture;
	bool menuOnly = false;

	void call(const char *method, int x, int y);
	void scroll(int delta, bool horizontal);
	QVariantList menu(int parent = 0);
	void loadMenu();
	void menuClicked(int id);
	void aboutToShow(int id);

signals:
	void changed();
	void menuChanged();

public slots:
	void refresh();

private:
	QString m_service, m_path;
	MenuNode m_menu;
	bool m_menuWatched = false;
};

/* Icons that programs put next to the clock (StatusNotifierItem) */
class Tray : public QAbstractListModel
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(int count READ rowCount NOTIFY countChanged)

public:
	static Tray *instance();
	static Tray *create(QQmlEngine *, QJSEngine *);
	int rowCount(const QModelIndex &parent = {}) const override;
	QVariant data(const QModelIndex &index, int role) const override;
	QHash<int, QByteArray> roleNames() const override;

	Q_INVOKABLE void activate(int row, int x, int y);
	Q_INVOKABLE void middle(int row, int x, int y);
	Q_INVOKABLE void scroll(int row, int delta, bool horizontal);
	/* Entries: id, label, enabled, kind, checked, icon, separator, children */
	Q_INVOKABLE void openMenu(int row, int x, int y);
	Q_INVOKABLE void menuClicked(const QString &key, int id);
	Q_INVOKABLE void menuOpened(const QString &key, int id);

	void add(const QString &service, const QString &path);
	QStringList items() const;

signals:
	void countChanged();
	void menuReady(const QString &key, const QVariantList &entries, int x, int y);

private:
	Tray();
	QList<TrayItem *> m_items;
	QDBusServiceWatcher m_services;
	friend class TrayWatcher;
};

/* The service that programs register their icons with */
class TrayWatcher : public QObject, protected QDBusContext
{
	Q_OBJECT
	Q_CLASSINFO("D-Bus Interface", "org.kde.StatusNotifierWatcher")
	Q_PROPERTY(QStringList RegisteredStatusNotifierItems READ items)
	Q_PROPERTY(bool IsStatusNotifierHostRegistered READ host)
	Q_PROPERTY(int ProtocolVersion READ version)

public:
	explicit TrayWatcher(Tray *tray);
	QStringList items() const { return m_tray->items(); }
	bool host() const { return true; }
	int version() const { return 0; }

public slots:
	Q_SCRIPTABLE void RegisterStatusNotifierItem(const QString &service);
	Q_SCRIPTABLE void RegisterStatusNotifierHost(const QString &) {}

signals:
	Q_SCRIPTABLE void StatusNotifierItemRegistered(const QString &item);
	Q_SCRIPTABLE void StatusNotifierItemUnregistered(const QString &item);
	Q_SCRIPTABLE void StatusNotifierHostRegistered();

private:
	Tray *m_tray;
};
