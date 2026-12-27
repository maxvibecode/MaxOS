// SPDX-License-Identifier: GPL-3.0-or-later
#include "tray.h"
#include "icon.h"

#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDBusInterface>
#include <QDBusMessage>
#include <QDBusMetaType>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QDateTime>
#include <QFileInfo>
#include <QQmlEngine>
#include <QtEndian>

static const char *itemInterface = "org.kde.StatusNotifierItem";
static const char *menuInterface = "com.canonical.dbusmenu";

Q_DECLARE_METATYPE(TrayPicture)
Q_DECLARE_METATYPE(TrayTip)
Q_DECLARE_METATYPE(MenuNode)

QDBusArgument &operator<<(QDBusArgument &a, const TrayPicture &p)
{
	a.beginStructure();
	a << p.width << p.height << p.pixels;
	a.endStructure();
	return a;
}

const QDBusArgument &operator>>(const QDBusArgument &a, TrayPicture &p)
{
	a.beginStructure();
	a >> p.width >> p.height >> p.pixels;
	a.endStructure();
	return a;
}

QDBusArgument &operator<<(QDBusArgument &a, const TrayTip &t)
{
	a.beginStructure();
	a << t.icon << t.pictures << t.title << t.text;
	a.endStructure();
	return a;
}

const QDBusArgument &operator>>(const QDBusArgument &a, TrayTip &t)
{
	a.beginStructure();
	a >> t.icon >> t.pictures >> t.title >> t.text;
	a.endStructure();
	return a;
}

QDBusArgument &operator<<(QDBusArgument &a, const MenuNode &n)
{
	a.beginStructure();
	a << n.id << n.properties;
	a.beginArray(qMetaTypeId<QDBusVariant>());
	for (const MenuNode &c : n.children)
		a << QDBusVariant(QVariant::fromValue(c));
	a.endArray();
	a.endStructure();
	return a;
}

const QDBusArgument &operator>>(const QDBusArgument &a, MenuNode &n)
{
	a.beginStructure();
	a >> n.id >> n.properties;
	a.beginArray();
	while (!a.atEnd()) {
		QDBusVariant v;
		a >> v;
		MenuNode child;
		v.variant().value<QDBusArgument>() >> child;
		n.children << child;
	}
	a.endArray();
	a.endStructure();
	return a;
}

/* The largest one, up to what a taskbar needs. Pixels are ARGB in network order. */
static QImage readPictures(const QVariant &value)
{
	QList<TrayPicture> pictures;
	if (value.canConvert<QDBusArgument>())
		value.value<QDBusArgument>() >> pictures;
	const TrayPicture *best = nullptr;
	for (const TrayPicture &p : std::as_const(pictures)) {
		if (p.width <= 0 || p.height <= 0 || p.pixels.size() < qsizetype(p.width) * p.height * 4)
			continue;
		if (!best || (p.width > best->width && best->width < 48))
			best = &p;
	}
	if (!best)
		return {};
	QImage image(best->width, best->height, QImage::Format_ARGB32);
	const auto *from = reinterpret_cast<const quint32 *>(best->pixels.constData());
	for (int y = 0; y < best->height; y++) {
		auto *line = reinterpret_cast<quint32 *>(image.scanLine(y));
		for (int x = 0; x < best->width; x++)
			line[x] = qFromBigEndian(from[y * best->width + x]);
	}
	return image;
}

TrayItem::TrayItem(const QString &service, const QString &path, QObject *parent)
	: QObject(parent), m_service(service), m_path(path)
{
	auto bus = QDBusConnection::sessionBus();
	for (const char *signal : { "NewIcon", "NewAttentionIcon", "NewTitle", "NewToolTip", "NewMenu", "NewStatus" })
		bus.connect(service, path, itemInterface, signal, this, SLOT(refresh()));
	refresh();
}

void TrayItem::refresh()
{
	QDBusMessage call = QDBusMessage::createMethodCall(m_service, m_path, "org.freedesktop.DBus.Properties", "GetAll");
	call << QString(itemInterface);
	auto *watcher = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(call), this);
	connect(watcher, &QDBusPendingCallWatcher::finished, this, [this](QDBusPendingCallWatcher *w) {
		const QDBusPendingReply<QVariantMap> reply = *w;
		w->deleteLater();
		if (!reply.isValid())
			return;
		const QVariantMap p = reply.value();
		id = p["Id"].toString();
		title = p["Title"].toString();
		status = p["Status"].toString();
		iconName = p["IconName"].toString();
		attentionName = p["AttentionIconName"].toString();
		themePath = p["IconThemePath"].toString();
		picture = readPictures(p["IconPixmap"]);
		attentionPicture = readPictures(p["AttentionIconPixmap"]);
		menuOnly = p["ItemIsMenu"].toBool();
		menuPath = p["Menu"].value<QDBusObjectPath>().path();
		TrayTip t;
		if (p["ToolTip"].canConvert<QDBusArgument>())
			p["ToolTip"].value<QDBusArgument>() >> t;
		tip = t.title.isEmpty() ? title : t.title;
		if (!t.text.isEmpty())
			tip += "\n" + t.text;
		/* Programs may bring their own folder of icons */
		if (!themePath.isEmpty() && !iconName.isEmpty())
			for (const char *form : { "%1/%2.png", "%1/%2.svg", "%1/hicolor/scalable/apps/%2.svg", "%1/hicolor/24x24/apps/%2.png",
					"%1/hicolor/22x22/apps/%2.png" }) {
				const QString file = QString(form).arg(themePath, iconName);
				if (QFileInfo::exists(file)) {
					iconName = file;
					break;
				}
			}
		emit changed();
	});
}

void TrayItem::call(const char *method, int x, int y)
{
	QDBusMessage call = QDBusMessage::createMethodCall(m_service, m_path, itemInterface, method);
	call << x << y;
	QDBusConnection::sessionBus().asyncCall(call);
}

void TrayItem::scroll(int delta, bool horizontal)
{
	QDBusMessage call = QDBusMessage::createMethodCall(m_service, m_path, itemInterface, "Scroll");
	call << delta << QString(horizontal ? "horizontal" : "vertical");
	QDBusConnection::sessionBus().asyncCall(call);
}

void TrayItem::loadMenu()
{
	QDBusMessage call = QDBusMessage::createMethodCall(m_service, menuPath, menuInterface, "GetLayout");
	call << 0 << -1 << QStringList();
	auto *watcher = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(call), this);
	connect(watcher, &QDBusPendingCallWatcher::finished, this, [this](QDBusPendingCallWatcher *w) {
		const QDBusMessage reply = w->reply();
		w->deleteLater();
		if (reply.arguments().size() < 2)
			return;
		MenuNode root;
		reply.arguments()[1].value<QDBusArgument>() >> root;
		m_menu = root;
		emit menuChanged();
	});
}

static QVariantList entries(const QList<MenuNode> &nodes)
{
	QVariantList list;
	for (const MenuNode &n : nodes) {
		const QVariantMap &p = n.properties;
		if (!p.value("visible", true).toBool())
			continue;
		QVariantMap e { { "id", n.id }, { "enabled", p.value("enabled", true) } };
		e["separator"] = p.value("type").toString() == "separator";
		/* An underscore marks the access key, two are a real one */
		QString label = p.value("label").toString();
		label.replace("__", QChar(1)).remove('_').replace(QChar(1), '_');
		e["label"] = label;
		e["check"] = p.value("toggle-type").toString();
		e["checked"] = p.value("toggle-state").toInt() == 1;
		e["icon"] = p.value("icon-name").toString();
		if (p.contains("icon-data"))
			e["image"] = QImage::fromData(p.value("icon-data").toByteArray());
		e["children"] = entries(n.children);
		e["submenu"] = p.value("children-display").toString() == "submenu";
		list << e;
	}
	return list;
}

QVariantList TrayItem::menu(int)
{
	return entries(m_menu.children);
}

void TrayItem::menuClicked(int id)
{
	QDBusMessage call = QDBusMessage::createMethodCall(m_service, menuPath, menuInterface, "Event");
	call << id << QString("clicked") << QVariant::fromValue(QDBusVariant(QString()))
		<< uint(QDateTime::currentSecsSinceEpoch());
	QDBusConnection::sessionBus().asyncCall(call);
}

void TrayItem::aboutToShow(int id)
{
	QDBusMessage call = QDBusMessage::createMethodCall(m_service, menuPath, menuInterface, "AboutToShow");
	call << id;
	QDBusConnection::sessionBus().asyncCall(call);
}

/* --- The model -------------------------------------------------------------- */

Tray *Tray::instance()
{
	static Tray *tray = new Tray;
	return tray;
}

Tray *Tray::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

Tray::Tray()
{
	qDBusRegisterMetaType<TrayPicture>();
	qDBusRegisterMetaType<QList<TrayPicture>>();
	qDBusRegisterMetaType<TrayTip>();
	qDBusRegisterMetaType<MenuNode>();
	auto *watcher = new TrayWatcher(this);
	m_services.setConnection(QDBusConnection::sessionBus());
	m_services.setWatchMode(QDBusServiceWatcher::WatchForUnregistration);
	connect(&m_services, &QDBusServiceWatcher::serviceUnregistered, this, [this, watcher](const QString &service) {
		m_services.removeWatchedService(service);
		for (int i = m_items.size() - 1; i >= 0; i--) {
			if (m_items[i]->service() != service)
				continue;
			beginRemoveRows({}, i, i);
			TrayItem *item = m_items.takeAt(i);
			endRemoveRows();
			emit watcher->StatusNotifierItemUnregistered(item->key());
			item->deleteLater();
			emit countChanged();
		}
	});
}

enum { KeyRole = Qt::UserRole, IconRole, PictureRole, TipRole, StatusRole, TitleRole };

QHash<int, QByteArray> Tray::roleNames() const
{
	return { { KeyRole, "key" }, { IconRole, "icon" }, { PictureRole, "picture" }, { TipRole, "tip" },
		{ StatusRole, "status" }, { TitleRole, "title" } };
}

int Tray::rowCount(const QModelIndex &parent) const
{
	return parent.isValid() ? 0 : m_items.size();
}

QVariant Tray::data(const QModelIndex &index, int role) const
{
	if (!index.isValid() || index.row() >= m_items.size())
		return {};
	const TrayItem *t = m_items[index.row()];
	const bool attention = t->status == "NeedsAttention" && (!t->attentionName.isEmpty() || !t->attentionPicture.isNull());
	switch (role) {
	case KeyRole: return t->key();
	case IconRole: return attention ? t->attentionName : t->iconName;
	case PictureRole: return attention ? t->attentionPicture : t->iconName.isEmpty() ? t->picture : QImage();
	case TipRole: return t->tip;
	case StatusRole: return t->status;
	case TitleRole: return t->title.isEmpty() ? t->id : t->title;
	}
	return {};
}

void Tray::add(const QString &service, const QString &path)
{
	for (const TrayItem *t : std::as_const(m_items))
		if (t->key() == service + path)
			return;
	m_services.addWatchedService(service);
	auto *item = new TrayItem(service, path, this);
	beginInsertRows({}, m_items.size(), m_items.size());
	m_items << item;
	endInsertRows();
	connect(item, &TrayItem::changed, this, [this, item] {
		const int row = m_items.indexOf(item);
		if (row >= 0)
			emit dataChanged(index(row), index(row));
	});
	emit countChanged();
}

QStringList Tray::items() const
{
	QStringList list;
	for (const TrayItem *t : m_items)
		list << t->key();
	return list;
}

void Tray::activate(int row, int x, int y)
{
	if (row < 0 || row >= m_items.size())
		return;
	if (m_items[row]->menuOnly)
		openMenu(row, x, y);
	else
		m_items[row]->call("Activate", x, y);
}

void Tray::middle(int row, int x, int y)
{
	if (row >= 0 && row < m_items.size())
		m_items[row]->call("SecondaryActivate", x, y);
}

void Tray::scroll(int row, int delta, bool horizontal)
{
	if (row >= 0 && row < m_items.size())
		m_items[row]->scroll(delta, horizontal);
}

void Tray::openMenu(int row, int x, int y)
{
	if (row < 0 || row >= m_items.size())
		return;
	TrayItem *item = m_items[row];
	if (item->menuPath.isEmpty() || item->menuPath == "/" || item->menuPath == "/NO_DBUSMENU") {
		item->call("ContextMenu", x, y);
		return;
	}
	item->aboutToShow(0);
	disconnect(item, &TrayItem::menuChanged, this, nullptr);
	connect(item, &TrayItem::menuChanged, this, [this, item, x, y] {
		disconnect(item, &TrayItem::menuChanged, this, nullptr);
		emit menuReady(item->key(), item->menu(), x, y);
	});
	item->loadMenu();
}

void Tray::menuClicked(const QString &key, int id)
{
	for (TrayItem *t : std::as_const(m_items))
		if (t->key() == key)
			t->menuClicked(id);
}

void Tray::menuOpened(const QString &key, int id)
{
	for (TrayItem *t : std::as_const(m_items))
		if (t->key() == key)
			t->aboutToShow(id);
}

TrayWatcher::TrayWatcher(Tray *tray) : QObject(tray), m_tray(tray)
{
	auto bus = QDBusConnection::sessionBus();
	bus.registerObject("/StatusNotifierWatcher", this, QDBusConnection::ExportScriptableSlots
		| QDBusConnection::ExportScriptableSignals | QDBusConnection::ExportAllProperties);
	bus.registerService("org.kde.StatusNotifierWatcher");
}

void TrayWatcher::RegisterStatusNotifierItem(const QString &name)
{
	/* Either a bus name or an object path of the caller */
	const bool path = name.startsWith('/');
	const QString service = path || !name.contains('.') ? message().service() : name;
	const QString object = path ? name : QString("/StatusNotifierItem");
	m_tray->add(service, object);
	emit StatusNotifierItemRegistered(service + object);
}
