// SPDX-License-Identifier: GPL-3.0-or-later
#include "prefs.h"
#include "theme.h"

#include <QCoreApplication>
#include <QDir>
#include <QFile>
#include <QJsonDocument>
#include <QQmlEngine>
#include <QJSValue>
#include <QSaveFile>

static QString path()
{
	return Theme::configDir() + "/settings.json";
}

Prefs *Prefs::instance()
{
	static Prefs *prefs = new Prefs(QCoreApplication::instance());
	return prefs;
}

Prefs *Prefs::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

Prefs::Prefs(QObject *parent) : QObject(parent)
{
	QDir().mkpath(Theme::configDir());
	m_watcher.addPath(Theme::configDir());
	m_timer.setSingleShot(true);
	m_timer.setInterval(40);
	connect(&m_timer, &QTimer::timeout, this, &Prefs::reload);
	connect(&m_watcher, &QFileSystemWatcher::directoryChanged, &m_timer, qOverload<>(&QTimer::start));
	reload();
}

void Prefs::reload()
{
	QJsonObject document;
	/* Defaults for every new user, then what this person chose */
	for (const QString &name : { Theme::dataDir() + "/settings.json", path() }) {
		QFile file(name);
		if (!file.open(QIODevice::ReadOnly))
			continue;
		const QJsonObject part = QJsonDocument::fromJson(file.readAll()).object();
		for (auto it = part.begin(); it != part.end(); ++it) {
			if (it->isObject() && document.value(it.key()).isObject()) {
				QJsonObject merged = document.value(it.key()).toObject();
				const QJsonObject inner = it->toObject();
				for (auto i = inner.begin(); i != inner.end(); ++i)
					merged[i.key()] = i.value();
				document[it.key()] = merged;
			} else {
				document[it.key()] = it.value();
			}
		}
	}
	if (document == m_document)
		return;
	m_document = document;
	m_revision++;
	emit changed();
}

QVariant Prefs::get(const QString &path, const QVariant &fallback) const
{
	QJsonValue v = m_document;
	for (const QString &key : path.split('.')) {
		v = v.toObject().value(key);
		if (v.isUndefined())
			return fallback;
	}
	return v.toVariant();
}

static QJsonValue withValue(const QJsonValue &object, const QStringList &path, const QJsonValue &value)
{
	if (path.isEmpty())
		return value;
	QJsonObject o = object.toObject();
	o[path.first()] = withValue(o.value(path.first()), path.mid(1), value);
	return o;
}

/* Lists and objects from QML arrive as a QJSValue, which QJsonValue::fromVariant() alone turns into null */
QJsonValue Prefs::json(const QVariant &value)
{
	return QJsonValue::fromVariant(value.metaType() == QMetaType::fromType<QJSValue>() ? value.value<QJSValue>().toVariant() : value);
}

void Prefs::set(const QString &name, const QVariant &value)
{
	QJsonObject own;
	QFile file(path());
	if (file.open(QIODevice::ReadOnly))
		own = QJsonDocument::fromJson(file.readAll()).object();
	own = withValue(own, name.split('.'), json(value)).toObject();
	QSaveFile out(path());
	if (out.open(QIODevice::WriteOnly)) {
		out.write(QJsonDocument(own).toJson());
		out.commit();
	}
	reload();
}
