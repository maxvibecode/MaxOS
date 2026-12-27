// SPDX-License-Identifier: GPL-3.0-or-later
#include "notify.h"
#include "apps.h"
#include "icon.h"
#include "lock.h"
#include "prefs.h"
#include "system.h"
#include "windows.h"

#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusMetaType>
#include <QFile>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QQmlEngine>
#include <QSaveFile>
#include <QUrl>

Notifications *Notifications::instance()
{
	static Notifications *n = new Notifications;
	return n;
}

Notifications *Notifications::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

Notifications::Notifications()
{
	connect(&m_tick, &QTimer::timeout, this, &Notifications::tick);
	m_tick.setInterval(250);
	connect(Prefs::instance(), &Prefs::changed, this, &Notifications::quietChanged);
}

bool Notifications::start()
{
	auto bus = QDBusConnection::sessionBus();
	bus.registerObject("/org/freedesktop/Notifications", this,
		QDBusConnection::ExportScriptableSlots | QDBusConnection::ExportScriptableSignals);
	m_share.setSingleShot(true);
	m_share.setInterval(150);
	connect(&m_share, &QTimer::timeout, this, &Notifications::share);
	connect(this, &Notifications::countChanged, &m_share, qOverload<>(&QTimer::start));
	connect(Session::instance(), &Session::lockedChanged, this, [this](bool on) {
		m_lockedAt = on ? QDateTime::currentDateTime() : QDateTime();
		share();
	});
	return bus.registerService("org.freedesktop.Notifications");
}

/* For the lock screen, see Waiting */
void Notifications::share()
{
	QJsonArray list;
	if (m_lockedAt.isValid() && !quiet() && Prefs::instance()->get("notifications.lockscreen", false).toBool())
		for (const Note &n : std::as_const(m_notes))
			if (n.time >= m_lockedAt)
				list << QJsonObject { { "app", n.app }, { "icon", n.appIcon }, { "title", n.title }, { "body", n.body },
					{ "time", n.time.toMSecsSinceEpoch() } };
	if (list.isEmpty()) {
		QFile::remove(Waiting::path());
		return;
	}
	QSaveFile file(Waiting::path());
	if (file.open(QIODevice::WriteOnly)) {
		file.write(QJsonDocument(list).toJson(QJsonDocument::Compact));
		file.commit();
	}
}

enum { IdRole = Qt::UserRole, AppRole, IconRole, TitleRole, BodyRole, ImageRole, ActionsRole, TimeRole, UrgencyRole,
	PopupRole, ProgressRole };

QHash<int, QByteArray> Notifications::roleNames() const
{
	return { { IdRole, "noteId" }, { AppRole, "app" }, { IconRole, "appIcon" }, { TitleRole, "title" }, { BodyRole, "body" },
		{ ImageRole, "image" }, { ActionsRole, "actions" }, { TimeRole, "time" }, { UrgencyRole, "urgency" },
		{ PopupRole, "popup" }, { ProgressRole, "progress" } };
}

int Notifications::rowCount(const QModelIndex &parent) const
{
	return parent.isValid() ? 0 : m_notes.size();
}

QVariant Notifications::data(const QModelIndex &index, int role) const
{
	if (!index.isValid() || index.row() >= m_notes.size())
		return {};
	const Note &n = m_notes[index.row()];
	switch (role) {
	case IdRole: return n.id;
	case AppRole: return n.app;
	case IconRole: return n.appIcon;
	case TitleRole: return n.title;
	case BodyRole: return n.body;
	case ImageRole: return n.image;
	case TimeRole: return n.time;
	case UrgencyRole: return n.urgency;
	case PopupRole: return n.popup;
	case ProgressRole: return n.progress;
	case ActionsRole: {
		QVariantList list;
		for (int i = 0; i + 1 < n.actions.size(); i += 2)
			if (n.actions[i] != "default" && !n.actions[i + 1].isEmpty())
				list << QVariantMap { { "key", n.actions[i] }, { "label", n.actions[i + 1] } };
		return list;
	}
	}
	return {};
}

int Notifications::find(uint id) const
{
	for (int i = 0; i < m_notes.size(); i++)
		if (m_notes[i].id == id)
			return i;
	return -1;
}

bool Notifications::quiet() const
{
	return Prefs::instance()->get("notifications.quiet", false).toBool();
}

void Notifications::setQuiet(bool quiet)
{
	Prefs::instance()->set("notifications.quiet", quiet);
}

/* (iiibiiay): width, height, row length, has alpha, bits, channels, pixels */
static QImage readImage(const QVariant &value)
{
	if (!value.canConvert<QDBusArgument>())
		return {};
	const QDBusArgument a = value.value<QDBusArgument>();
	if (a.currentSignature() != "(iiibiiay)")
		return {};
	int width, height, stride, bits, channels;
	bool alpha;
	QByteArray pixels;
	a.beginStructure();
	a >> width >> height >> stride >> alpha >> bits >> channels >> pixels;
	a.endStructure();
	if (width <= 0 || height <= 0 || width > 4096 || height > 4096 || bits != 8 || stride < width * channels
			|| pixels.size() < qsizetype(stride) * (height - 1) + width * channels)
		return {};
	const QImage image(reinterpret_cast<const uchar *>(pixels.constData()), width, height, stride,
		alpha ? QImage::Format_RGBA8888 : QImage::Format_RGB888);
	return image.scaled(192, 192, Qt::KeepAspectRatio, Qt::SmoothTransformation);
}

uint Notifications::Notify(const QString &app, uint replaces, const QString &icon, const QString &summary,
	const QString &body, const QStringList &actions, const QVariantMap &hints, int timeout)
{
	Note n;
	const int old = replaces ? find(replaces) : -1;
	n.id = old >= 0 ? replaces : m_next++;
	n.title = summary;
	n.body = body;
	n.actions = actions;
	n.time = QDateTime::currentDateTime();
	n.urgency = hints.value("urgency", 1).toInt();
	n.transient = hints.value("transient").toBool();
	n.resident = hints.value("resident").toBool();
	n.progress = hints.contains("value") ? hints["value"].toInt() : -1;
	n.desktop = hints.value("desktop-entry").toString();
	n.own = !calledFromDBus();

	const App *entry = Apps::instance()->match(n.desktop.isEmpty() ? app : n.desktop);
	n.app = entry ? entry->name : app;
	n.appIcon = entry && !entry->icon.isEmpty() ? entry->icon : icon;
	for (const char *key : { "image-data", "image_data", "icon_data" })
		if (n.image.isNull() && hints.contains(key))
			n.image = readImage(hints[key]);
	QString path = hints.value("image-path", hints.value("image_path")).toString();
	if (path.isEmpty() && !icon.isEmpty() && icon != n.appIcon)
		path = icon;
	if (n.image.isNull() && !path.isEmpty())
		n.image = path.startsWith("ui:") ? QImage() : Icon::render(path, 96, Qt::white);

	const QStringList muted = Prefs::instance()->get("notifications.muted").toStringList();
	const QString sender = entry ? entry->id : app;
	if (!n.own && !sender.isEmpty()) {
		/* Settings offers a switch for everyone who sent something */
		QStringList senders = Prefs::instance()->get("notifications.senders").toStringList();
		if (!senders.contains(sender) && senders.size() < 80)
			Prefs::instance()->set("notifications.senders", senders << sender);
	}
	const AppWindow *front = Windows::instance()->active();
	const bool busy = front && front->property("fullscreen").toBool() && Prefs::instance()->get("notifications.fullscreen", true).toBool();
	const bool silent = quiet() || busy || muted.contains(sender);
	n.popup = !silent || n.urgency > 1;
	const int seconds = Prefs::instance()->get("notifications.seconds", 6).toInt();
	if (n.urgency < 2 || timeout > 0)
		n.hideAt = QDateTime::currentMSecsSinceEpoch() + (timeout > 0 ? qMin(timeout, 60000) : seconds * 1000);

	if (old >= 0) {
		m_notes[old] = n;
		changedAt(old);
	} else {
		beginInsertRows({}, 0, 0);
		m_notes.prepend(n);
		endInsertRows();
		m_unseen++;
	}
	/* Keep the list at a sane length */
	while (m_notes.size() > 60)
		close(m_notes.last().id, 1);
	m_tick.start();
	emit countChanged();
	if (n.popup)
		emit arrived(n.id, n.urgency > 1, hints.value("suppress-sound").toBool() ? QString() : hints.value("sound-name", "message").toString());
	return n.id;
}

uint Notifications::tell(const QString &title, const QString &text, const QString &icon, const QVariantList &actions, const QString &picture,
	uint replaces, bool urgent)
{
	QStringList list;
	for (const QVariant &a : actions)
		list << a.toMap()["key"].toString() << a.toMap()["label"].toString();
	QVariantMap hints;
	if (!picture.isEmpty())
		hints["image-path"] = picture;
	if (urgent)
		hints["urgency"] = 2;
	return Notify("MaxOS", replaces, icon.isEmpty() ? "maxos" : icon, title, text, list, hints, -1);
}

void Notifications::tick()
{
	const qint64 now = QDateTime::currentMSecsSinceEpoch();
	bool waiting = false;
	for (int i = m_notes.size() - 1; i >= 0; i--) {
		Note &n = m_notes[i];
		if (!n.popup || !n.hideAt)
			continue;
		if (n.id == m_held) {
			n.hideAt = qMax(n.hideAt, now + 2000);
			waiting = true;
		} else if (now >= n.hideAt) {
			hidePopup(n.id);
		} else {
			waiting = true;
		}
	}
	if (!waiting)
		m_tick.stop();
}

void Notifications::changedAt(int row)
{
	emit dataChanged(index(row), index(row));
}

void Notifications::hidePopup(uint id)
{
	const int row = find(id);
	if (row < 0)
		return;
	if (m_notes[row].transient) {
		close(id, 1);
		return;
	}
	m_notes[row].popup = false;
	changedAt(row);
	emit countChanged();
}

void Notifications::holdPopup(uint id, bool hold)
{
	m_held = hold ? id : m_held == id ? 0 : m_held;
	m_tick.start();
}

void Notifications::markSeen()
{
	m_unseen = 0;
	emit countChanged();
}

void Notifications::close(uint id, uint reason)
{
	const int row = find(id);
	if (row < 0)
		return;
	beginRemoveRows({}, row, row);
	m_notes.removeAt(row);
	endRemoveRows();
	m_unseen = qMin(m_unseen, int(m_notes.size()));
	emit NotificationClosed(id, reason);
	emit countChanged();
}

QStringList Notifications::titles() const
{
	QStringList titles;
	for (const Note &note : m_notes)
		titles << note.title;
	return titles;
}

void Notifications::dismiss(uint id) { close(id, 2); }
void Notifications::CloseNotification(uint id) { close(id, 3); }

void Notifications::clear()
{
	while (!m_notes.isEmpty())
		close(m_notes.last().id, 2);
}

void Notifications::activate(uint id, const QString &action)
{
	const int row = find(id);
	if (row < 0)
		return;
	const Note n = m_notes[row];
	if (n.own) {
		/* A click on the message itself does the first thing it offers */
		emit ownAction(action == "default" ? n.actions.value(0) : action);
	} else {
		if (n.actions.contains(action))
			emit ActionInvoked(id, action);
		/* Bring the program to the front, as people expect */
		if (action == "default") {
			const App *app = Apps::instance()->match(n.desktop);
			for (AppWindow *w : Windows::instance()->list())
				if (app && w->app() == app->id) {
					w->focus();
					break;
				}
		}
	}
	if (!n.resident)
		close(id, 2);
}

QStringList Notifications::GetCapabilities()
{
	return { "actions", "body", "body-markup", "body-hyperlinks", "icon-static", "persistence", "sound" };
}

void Notifications::GetServerInformation()
{
	/* Name, vendor, version, version of the specification */
	setDelayedReply(true);
	connection().send(message().createReply(QVariantList { "MaxOS", "MaxOS", "1.0", "1.2" }));
}
