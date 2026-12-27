// SPDX-License-Identifier: GPL-3.0-or-later
#include "look.h"
#include "desktop.h"
#include "theme.h"

#include <QBuffer>
#include <QCoreApplication>
#include <QFile>
#include <QNetworkAccessManager>
#include <QNetworkDiskCache>
#include <QNetworkReply>
#include <QDateTime>
#include <QCryptographicHash>
#include <QDir>
#include <QFileInfo>
#include <QFontDatabase>
#include <QFutureWatcher>
#include <QImageReader>
#include <QJsonDocument>
#include <QJsonObject>
#include <QPainter>
#include <QPainterPath>
#include <QQmlEngine>
#include <QQuickWindow>
#include <QSGImageNode>
#include <QStandardPaths>
#include <QtConcurrentRun>
#include <QtEndian>
#include <algorithm>

/* --- Picture ---------------------------------------------------------------- */

Picture::Picture(QQuickItem *parent) : QQuickItem(parent)
{
	setFlag(ItemHasContents);
}

void Picture::setSource(const QString &source)
{
	if (source == m_source)
		return;
	m_source = source;
	emit changed();
	load();
}

void Picture::setRadius(int radius)
{
	if (radius == m_radius)
		return;
	m_radius = radius;
	emit changed();
	load();
}

void Picture::geometryChange(const QRectF &geometry, const QRectF &old)
{
	QQuickItem::geometryChange(geometry, old);
	if (geometry.size() != old.size())
		load();
}

void Picture::itemChange(ItemChange change, const ItemChangeData &data)
{
	if (change == ItemDevicePixelRatioHasChanged || (change == ItemSceneChange && data.window))
		load();
	QQuickItem::itemChange(change, data);
}

static QImage loadPicture(QIODevice *file, const QSize &size, qreal radius, bool whole)
{
	QImageReader reader(file);
	reader.setAutoTransform(true);
	QSize full = reader.size();
	if (full.isValid()) {
		if (reader.transformation() & QImageIOHandler::TransformationRotate90)
			full.transpose();
		const QSize wanted = full.scaled(size, whole ? Qt::KeepAspectRatio : Qt::KeepAspectRatioByExpanding);
		if (wanted.width() < full.width()) {
			QSize raw = wanted;
			if (reader.transformation() & QImageIOHandler::TransformationRotate90)
				raw.transpose();
			reader.setScaledSize(raw);
		}
	}
	const QImage image = reader.read();
	if (image.isNull())
		return {};
	const QSize wanted = image.size().scaled(size, whole ? Qt::KeepAspectRatio : Qt::KeepAspectRatioByExpanding);
	const QSize room = whole ? wanted : size;
	QImage out(room, QImage::Format_ARGB32_Premultiplied);
	out.fill(Qt::transparent);
	QPainter p(&out);
	p.setRenderHint(QPainter::Antialiasing);
	p.setRenderHint(QPainter::SmoothPixmapTransform);
	QPainterPath path_;
	path_.addRoundedRect(QRectF(QPointF(0, 0), room), radius, radius);
	QBrush brush(image);
	QTransform t;
	t.translate((room.width() - wanted.width()) / 2., (room.height() - wanted.height()) / 2.);
	t.scale(qreal(wanted.width()) / image.width(), qreal(wanted.height()) / image.height());
	brush.setTransform(t);
	p.fillPath(path_, brush);
	return out;
}

/* Pictures of the App Store come from the web and stay on the disk for the next time */
static QNetworkAccessManager *web()
{
	static QNetworkAccessManager *net = nullptr;
	if (!net) {
		net = new QNetworkAccessManager(qApp);
		auto *cache = new QNetworkDiskCache(net);
		cache->setCacheDirectory(QStandardPaths::writableLocation(QStandardPaths::GenericCacheLocation) + "/maxos/pictures");
		cache->setMaximumCacheSize(60 << 20);
		net->setCache(cache);
		net->setTransferTimeout(20000);
	}
	return net;
}

void Picture::load()
{
	const int job = ++m_job;
	const bool online = m_source.startsWith("https://");
	const QString path = online ? m_source : m_source.startsWith("file://") ? QUrl(m_source).toLocalFile() : Wallpaper::find(m_source);
	const QSize room = size().toSize();
	if (path.isEmpty() || room.isEmpty() || !window()) {
		if (!m_image.isNull() && path.isEmpty()) {
			m_image = {};
			m_dirty = true;
			update();
			emit readyChanged();
		}
		return;
	}
	const qreal dpr = window()->effectiveDevicePixelRatio();
	const QSize pixels(qRound(room.width() * dpr), qRound(room.height() * dpr));
	const qreal radius = m_radius * dpr;
	const bool whole = m_whole;
	if (!online) {
		show([=] {
			QFile file(path);
			return file.open(QIODevice::ReadOnly) ? loadPicture(&file, pixels, radius, whole) : QImage();
		});
		return;
	}
	QNetworkRequest request { QUrl(path) };
	request.setAttribute(QNetworkRequest::CacheLoadControlAttribute, QNetworkRequest::PreferCache);
	request.setHeader(QNetworkRequest::UserAgentHeader, "MaxOS-store/1.0");
	QNetworkReply *reply = web()->get(request);
	connect(reply, &QNetworkReply::downloadProgress, reply, [reply](qint64 got) {
		if (got > 24 << 20)
			reply->abort();
	});
	connect(reply, &QNetworkReply::finished, reply, &QObject::deleteLater);
	connect(reply, &QNetworkReply::finished, this, [=, this] {
		if (job != m_job || reply->error() != QNetworkReply::NoError)
			return;
		show([data = reply->readAll(), pixels, radius, whole] {
			QBuffer buffer;
			buffer.setData(data);
			buffer.open(QIODevice::ReadOnly);
			return loadPicture(&buffer, pixels, radius, whole);
		});
	});
}

/* Reads and scales the picture beside the window */
void Picture::show(const std::function<QImage()> &make)
{
	const int job = m_job;
	auto *watcher = new QFutureWatcher<QImage>(this);
	connect(watcher, &QFutureWatcher<QImage>::finished, this, [this, watcher, job] {
		watcher->deleteLater();
		if (job != m_job)
			return;
		m_image = watcher->result();
		m_dirty = true;
		update();
		emit readyChanged();
	});
	watcher->setFuture(QtConcurrent::run(make));
}

QSGNode *Picture::updatePaintNode(QSGNode *old, UpdatePaintNodeData *)
{
	auto *node = static_cast<QSGImageNode *>(old);
	if (m_image.isNull()) {
		delete node;
		return nullptr;
	}
	if (m_dirty || !node) {
		m_dirty = false;
		if (!node) {
			node = window()->createImageNode();
			node->setOwnsTexture(true);
			node->setFiltering(QSGTexture::Linear);
		}
		node->setTexture(window()->createTextureFromImage(m_image, QQuickWindow::TextureHasAlphaChannel));
		node->setSourceRect(QRectF(QPointF(0, 0), m_image.size()));
	}
	const qreal dpr = window()->effectiveDevicePixelRatio();
	const QSizeF size = QSizeF(m_image.size()) / dpr;
	node->setRect(qRound((width() - size.width()) / 2 * dpr) / dpr, qRound((height() - size.height()) / 2 * dpr) / dpr, size.width(), size.height());
	return node;
}

/* --- Look ------------------------------------------------------------------- */

Look *Look::instance()
{
	static Look *look = new Look;
	return look;
}

Look *Look::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

static QString ownData()
{
	return QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation);
}

QStringList Look::fonts(bool mono) const
{
	QStringList out;
	for (const QString &family : QFontDatabase::families()) {
		if (QFontDatabase::isPrivateFamily(family) || family.contains("Emoji") || family.contains("Symbols") || family.contains("Math"))
			continue;
		if (QFontDatabase::isFixedPitch(family) == mono)
			out << family;
	}
	return out;
}

static QStringList iconRoots()
{
	QStringList roots { ownData() + "/icons", QDir::homePath() + "/.icons", "/usr/local/share/icons", "/usr/share/icons" };
	if (!qEnvironmentVariable("MAXOS_DATA_DIR").isEmpty())
		roots << Theme::dataDir() + "/icons";
	return roots;
}

static QVariantList named(QMap<QString, QString> found)
{
	/* MaxOS's own first, the others by name */
	QVariantList out, others;
	for (auto it = found.constBegin(); it != found.constEnd(); ++it)
		(it.key().startsWith("MaxOS") ? out : others) << QVariantMap { { "value", it.key() }, { "text", it.value() } };
	std::sort(others.begin(), others.end(), [](const QVariant &a, const QVariant &b) {
		return a.toMap()["text"].toString().compare(b.toMap()["text"].toString(), Qt::CaseInsensitive) < 0;
	});
	return out + others;
}

static QString nameIn(const QString &index, const QString &fallback, bool *directories = nullptr)
{
	QFile file(index);
	QString name = fallback;
	if (file.open(QIODevice::ReadOnly)) {
		while (!file.atEnd()) {
			const QString line = QString::fromUtf8(file.readLine()).trimmed();
			if (line.startsWith("Name="))
				name = line.mid(5);
			else if (line.startsWith("Directories=") && directories)
				*directories = line.size() > 13;
			else if (line.startsWith("Hidden=true"))
				return {};
		}
	}
	return name;
}

QVariantList Look::iconThemes() const
{
	QMap<QString, QString> found;
	for (const QString &root : iconRoots())
		for (const QString &id : QDir(root).entryList(QDir::Dirs | QDir::NoDotAndDotDot)) {
			bool icons = false;
			const QString name = nameIn(root + "/" + id + "/index.theme", id, &icons);
			// MaxOS's own icons follow dark and light by themselves
			if (icons && !name.isEmpty() && id != "hicolor" && id != "default" && id != "MaxOS-Light" && !found.contains(id))
				found[id] = name;
		}
	return named(found);
}

QVariantList Look::cursorThemes() const
{
	QMap<QString, QString> found;
	for (const QString &root : iconRoots())
		for (const QString &id : QDir(root).entryList(QDir::Dirs | QDir::NoDotAndDotDot))
			if (id != "default" && !found.contains(id) && QFileInfo::exists(root + "/" + id + "/cursors/left_ptr"))
				found[id] = id == "MaxOS" ? "MaxOS" : id == "MaxOS-Light" ? tr("MaxOS, light") : id == "MaxOS-Dark" ? tr("MaxOS, dark")
					: nameIn(root + "/" + id + "/index.theme", id);
	return named(found);
}

QVariantList Look::soundThemes() const
{
	QMap<QString, QString> found;
	QStringList roots { ownData() + "/sounds", "/usr/share/sounds" };
	if (!qEnvironmentVariable("MAXOS_DATA_DIR").isEmpty())
		roots << Theme::dataDir() + "/sounds";
	for (const QString &root : roots)
		for (const QString &id : QDir(root).entryList(QDir::Dirs | QDir::NoDotAndDotDot))
			if (QFileInfo::exists(root + "/" + id + "/index.theme") || QDir(root + "/" + id + "/stereo").exists())
				found[id] = id == "freedesktop" ? tr("Classic") : nameIn(root + "/" + id + "/index.theme", id);
	return named(found);
}

QVariantList Look::wallpapers() const
{
	QVariantList out;
	const QString own = ownData() + "/maxos/wallpapers";
	for (const QFileInfo &f : QDir(own).entryInfoList({ "*.jpg", "*.jpeg", "*.png", "*.webp" }, QDir::Files, QDir::Time))
		out << QVariantMap { { "value", f.filePath() }, { "file", f.filePath() }, { "name", f.completeBaseName() }, { "builtin", false } };
	for (const QFileInfo &f : QDir(Theme::dataDir() + "/wallpapers").entryInfoList({ "*.jpg", "*.png", "*.webp" }, QDir::Files, QDir::Name)) {
		QString name = f.completeBaseName();
		name[0] = name[0].toUpper();
		out << QVariantMap { { "value", f.completeBaseName() }, { "file", f.filePath() }, { "name", name }, { "builtin", true } };
	}
	return out;
}

QString Look::addWallpaper(const QString &file)
{
	const QString own = ownData() + "/maxos/wallpapers";
	QDir().mkpath(own);
	const QFileInfo info(file);
	QImageReader reader(file);
	if (!reader.canRead())
		return {};
	if (info.absolutePath() == own)
		return file;
	QString target = own + "/" + info.fileName();
	for (int i = 2; QFileInfo::exists(target); i++) {
		if (QFileInfo(target).size() == info.size())
			return target;
		target = own + "/" + info.completeBaseName() + " " + QString::number(i) + "." + info.suffix();
	}
	if (!QFile::copy(file, target))
		return {};
	m_revision++;
	emit changed();
	return target;
}

void Look::removeWallpaper(const QString &file)
{
	if (file.startsWith(ownData() + "/maxos/wallpapers/")) {
		QFile::remove(file);
		m_revision++;
		emit changed();
	}
}

QStringList Look::colorsOf(const QString &wallpaper) const
{
	QImageReader reader(Wallpaper::find(wallpaper));
	reader.setScaledSize(reader.size().scaled(96, 96, Qt::KeepAspectRatio));
	const QImage image = reader.read().convertToFormat(QImage::Format_RGB32);
	if (image.isNull())
		return {};
	/* Count colors by hue; strong ones weigh more */
	double weight[24] = {}, r[24] = {}, g[24] = {}, b[24] = {};
	for (int y = 0; y < image.height(); y++) {
		const QRgb *line = reinterpret_cast<const QRgb *>(image.constScanLine(y));
		for (int x = 0; x < image.width(); x++) {
			const QColor c(line[x]);
			const double w = c.hsvSaturationF() * c.hsvSaturationF() * c.valueF();
			if (c.hsvHueF() < 0 || w < 0.05)
				continue;
			const int bin = qMin(23, int(c.hsvHueF() * 24));
			weight[bin] += w;
			r[bin] += w * c.redF();
			g[bin] += w * c.greenF();
			b[bin] += w * c.blueF();
		}
	}
	QStringList out;
	QList<int> taken;
	for (int n = 0; n < 4; n++) {
		int best = -1;
		for (int i = 0; i < 24; i++) {
			bool near = false;
			for (int t : std::as_const(taken))
				near |= qMin(qAbs(t - i), 24 - qAbs(t - i)) < 2;
			if (!near && weight[i] > 0 && (best < 0 || weight[i] > weight[best]))
				best = i;
		}
		if (best < 0)
			break;
		taken << best;
		QColor c = QColor::fromRgbF(r[best] / weight[best], g[best] / weight[best], b[best] / weight[best]);
		/* An accent has to stand out on dark glass */
		c = QColor::fromHslF(c.hslHueF(), qBound(0.55f, float(c.hslSaturationF()) * 1.2f, 0.95f), 0.70f);
		out << c.name();
	}
	return out;
}

QImage Look::cursorPicture(const QString &theme, const QString &shape, int size) const
{
	for (const QString &root : iconRoots()) {
		QFile file(root + "/" + theme + "/cursors/" + shape);
		if (!file.open(QIODevice::ReadOnly))
			continue;
		const QByteArray data = file.readAll();
		auto word = [&data](qsizetype at) { return at + 4 <= data.size() ? qFromLittleEndian<quint32>(data.constData() + at) : 0; };
		if (!data.startsWith("Xcur"))
			continue;
		quint32 best = 0, at = 0;
		for (quint32 i = 0; i < word(12) && i < 512; i++) {
			const qsizetype entry = 16 + i * 12;
			const quint32 nominal = word(entry + 4);
			if (word(entry) == 0xfffd0002 && (!best || qAbs(int(nominal) - size) < qAbs(int(best) - size))) {
				best = nominal;
				at = word(entry + 8);
			}
		}
		const quint32 width = word(at + 16), height = word(at + 20);
		if (!at || !width || !height || width > 512 || height > 512 || qsizetype(at + 36 + width * height * 4) > data.size())
			continue;
		return QImage(reinterpret_cast<const uchar *>(data.constData() + at + 36), width, height, width * 4, QImage::Format_ARGB32_Premultiplied).copy();
	}
	return {};
}

QString Look::themeFolder() const
{
	const QString own = ownData() + "/maxos/themes";
	QDir().mkpath(own);
	return own;
}

QString Look::safeName(const QString &name) const
{
	QString out = name;
	for (QChar &c : out)
		if (c.unicode() < 32 || QStringView(u"/\\\"<>").contains(c)) // see Theme::apply
			c = ' ';
	return out.trimmed().left(80);
}

QString Look::importTheme(const QString &path)
{
	QFile file(path);
	if (!file.open(QIODevice::ReadOnly))
		return {};
	const QJsonObject theme = QJsonDocument::fromJson(file.readAll()).object();
	if (theme["format"].toInt() < 1)
		return {};
	const QString target = themeFolder() + "/" + safeName(theme["name"].toString(QFileInfo(path).completeBaseName())) + ".maxtheme";
	if (QFileInfo(target).canonicalFilePath() != QFileInfo(path).canonicalFilePath()) {
		QFile::remove(target);
		if (!QFile::copy(path, target))
			return {};
	}
	m_revision++;
	emit changed();
	return target;
}

void Look::removeTheme(const QString &path)
{
	if (path.startsWith(themeFolder() + "/")) {
		QFile::remove(path);
		m_revision++;
		emit changed();
	}
}

QString Look::newVideo()
{
	QDir dir(QStandardPaths::writableLocation(QStandardPaths::MoviesLocation));
	const QString folder = tr("Screen recordings");
	if (!dir.mkpath(folder) || !dir.cd(folder))
		return QDir::homePath() + "/recording.mp4";
	return dir.filePath(tr("Recording") + QDateTime::currentDateTime().toString(" yyyy-MM-dd HHmmss") + ".mp4");
}
