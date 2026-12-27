// SPDX-License-Identifier: GPL-3.0-or-later
#include "updates.h"

#include <QCoreApplication>
#include <QDir>
#include <QFile>
#include <QJsonDocument>
#include <QJsonObject>
#include <QQmlEngine>
#include <QSaveFile>
#include <QStandardPaths>

static const QString forPeople = "/run/maxos/update"; // made by tmpfiles.d, so it is always there
static const QString room = "/var/lib/maxos/updates";

static QVariantMap parse(const QString &path)
{
	QFile file(path);
	if (!file.open(QIODevice::ReadOnly))
		return {};
	return QJsonDocument::fromJson(file.readAll()).object().toVariantMap();
}

static QString seenPath()
{
	return QStandardPaths::writableLocation(QStandardPaths::GenericStateLocation) + "/maxos/update-news";
}

Updates *Updates::instance()
{
	static Updates *updates = new Updates;
	return updates;
}

Updates *Updates::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

Updates::Updates() : QObject(QCoreApplication::instance())
{
	for (QTimer *timer : { &m_news, &m_steps }) {
		timer->setSingleShot(true);
		timer->setInterval(60);
	}
	connect(&m_news, &QTimer::timeout, this, &Updates::look);
	connect(&m_steps, &QTimer::timeout, this, &Updates::read);
	connect(&m_watcher, &QFileSystemWatcher::directoryChanged, this, [this](const QString &path) {
		(path == room ? m_steps : m_news).start();
	});
	m_watcher.addPath(forPeople);
	look();
}

void Updates::look()
{
	const QVariantMap told = parse(forPeople + "/news.json");
	m_ready = told.value("ready").toBool();
	m_last = told.value("news").toMap();
	emit changed();
}

QVariantMap Updates::unseen()
{
	const qint64 time = m_last.value("time").toLongLong();
	QFile seen(seenPath());
	if (time == 0 || (seen.open(QIODevice::ReadOnly) && seen.readAll().trimmed().toLongLong() >= time))
		return {};
	QDir().mkpath(QFileInfo(seenPath()).path());
	QSaveFile file(seenPath());
	if (file.open(QIODevice::WriteOnly)) {
		file.write(QByteArray::number(time));
		file.commit();
	}
	return m_last;
}

void Updates::setFollow(bool on)
{
	if (on == m_follow)
		return;
	m_follow = on;
	if (on) {
		m_watcher.addPath(room);
		read();
	} else {
		m_watcher.removePath(room);
	}
	emit followChanged();
}

void Updates::read()
{
	const QVariantMap state = parse(room + "/state.json");
	if (state.isEmpty() || state == m_state)
		return;
	m_state = state;
	emit stateChanged();
}
