// SPDX-License-Identifier: GPL-3.0-or-later
#include "portal.h"

#include <QDBusArgument>
#include <QDBusConnection>
#include <QDBusMetaType>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QDir>
#include <QRandomGenerator>
#include <QUrl>

struct Pattern
{
	uint kind = 0;
	QString text;
};
struct Filter
{
	QString name;
	QList<Pattern> patterns;
};
Q_DECLARE_METATYPE(Pattern)
Q_DECLARE_METATYPE(Filter)

QDBusArgument &operator<<(QDBusArgument &a, const Pattern &p)
{
	a.beginStructure();
	a << p.kind << p.text;
	a.endStructure();
	return a;
}
const QDBusArgument &operator>>(const QDBusArgument &a, Pattern &p)
{
	a.beginStructure();
	a >> p.kind >> p.text;
	a.endStructure();
	return a;
}
QDBusArgument &operator<<(QDBusArgument &a, const Filter &f)
{
	a.beginStructure();
	a << f.name << f.patterns;
	a.endStructure();
	return a;
}
const QDBusArgument &operator>>(const QDBusArgument &a, Filter &f)
{
	a.beginStructure();
	a >> f.name >> f.patterns;
	a.endStructure();
	return a;
}

static const char service[] = "org.freedesktop.portal.Desktop";

void FilePicker::open()
{
	QVariantMap options;
	if (m_multiple)
		options["multiple"] = true;
	if (m_pickFolder)
		options["directory"] = true;
	ask("OpenFile", options);
}

void FilePicker::save(const QString &name)
{
	ask("SaveFile", { { "current_name", name } });
}

void FilePicker::ask(const char *method, QVariantMap options)
{
	const QByteArray test = qgetenv("MAXOS_PICK"); // for automated tests
	if (!test.isEmpty()) {
		emit picked(QString::fromLocal8Bit(test), { QString::fromLocal8Bit(test) });
		return;
	}
	qDBusRegisterMetaType<Pattern>();
	qDBusRegisterMetaType<QList<Pattern>>();
	qDBusRegisterMetaType<Filter>();
	qDBusRegisterMetaType<QList<Filter>>();

	QList<Filter> filters;
	for (const QString &f : std::as_const(m_filters)) {
		Filter filter { f.section('|', 0, 0), {} };
		for (const QString &p : f.section('|', 1).split(' ', Qt::SkipEmptyParts)) {
			/* Patterns are case sensitive, file names are not to people */
			QString any;
			for (const QChar c : p)
				any += c.isLetter() ? QString("[%1%2]").arg(c.toLower()).arg(c.toUpper()) : QString(c);
			filter.patterns << Pattern { 0, any };
		}
		filters << filter;
	}
	if (!filters.isEmpty())
		options["filters"] = QVariant::fromValue(filters);
	if (!m_accept.isEmpty())
		options["accept_label"] = m_accept;
	if (!m_folder.isEmpty())
		options["current_folder"] = QFile::encodeName(m_folder) + '\0';

	auto bus = QDBusConnection::sessionBus();
	const QString token = QString("maxos%1").arg(QRandomGenerator::global()->generate());
	options["handle_token"] = token;
	const QString sender = bus.baseService().mid(1).replace('.', '_');
	m_handle = "/org/freedesktop/portal/desktop/request/" + sender + "/" + token;
	bus.connect(service, m_handle, "org.freedesktop.portal.Request", "Response", this, SLOT(answered(uint, QVariantMap)));

	auto call = QDBusMessage::createMethodCall(service, "/org/freedesktop/portal/desktop", "org.freedesktop.portal.FileChooser", method);
	call << QString() << m_title << options;
	auto *watcher = new QDBusPendingCallWatcher(bus.asyncCall(call), this);
	connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher] {
		watcher->deleteLater();
		if (watcher->isError())
			emit failed(watcher->error().message());
	});
}

void FilePicker::answered(uint response, const QVariantMap &results)
{
	QDBusConnection::sessionBus().disconnect(service, m_handle, "org.freedesktop.portal.Request", "Response", this, SLOT(answered(uint, QVariantMap)));
	if (response != 0)
		return;
	QStringList files;
	for (const QString &uri : results["uris"].toStringList())
		files << QUrl(uri).toLocalFile();
	if (!files.isEmpty())
		emit picked(files.first(), files);
}
