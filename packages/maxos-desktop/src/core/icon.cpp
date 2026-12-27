// SPDX-License-Identifier: GPL-3.0-or-later
#include "icon.h"
#include "theme.h"

#include <QCache>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QHash>
#include <QIcon>
#include <QImageReader>
#include <QPainter>
#include <QPainterPath>
#include <QQuickWindow>
#include <QSGImageNode>
#include <QSvgRenderer>

static QCache<QString, QImage> &cache()
{
	static QCache<QString, QImage> images(6 * 1024); // kilobytes
	return images;
}

Icon::Icon(QQuickItem *parent) : QQuickItem(parent)
{
	setFlag(ItemHasContents);
	connect(this, &Icon::changed, this, &Icon::refresh);
	connect(Theme::instance(), &Theme::changed, this, [this] {
		if (!m_name.startsWith("ui:"))
			refresh();
	});
}

void Icon::setName(const QString &name)
{
	if (name != m_name) {
		m_name = name;
		emit changed();
	}
}

void Icon::setColor(const QColor &color)
{
	if (color != m_color) {
		m_color = color;
		emit changed();
	}
}

void Icon::setImage(const QImage &image)
{
	m_image = image;
	emit changed();
}

void Icon::setSize(int size)
{
	setImplicitSize(size, size);
	emit changed();
}

bool Icon::found() const
{
	return !m_image.isNull() || m_name.startsWith("ui:") || !lookup(m_name, 48).isEmpty();
}

void Icon::refresh()
{
	m_dirty = true;
	update();
}

void Icon::geometryChange(const QRectF &geometry, const QRectF &old)
{
	QQuickItem::geometryChange(geometry, old);
	if (geometry.size() != old.size())
		refresh();
}

void Icon::itemChange(ItemChange change, const ItemChangeData &data)
{
	if (change == ItemDevicePixelRatioHasChanged || (change == ItemSceneChange && data.window))
		refresh();
	QQuickItem::itemChange(change, data);
}

/* The theme's file for a name. Qt's own lookup ignores files without a theme. */
QString Icon::lookup(const QString &name, int pixels)
{
	if (name.isEmpty())
		return {};
	if (name.startsWith('/'))
		return QFileInfo::exists(name) ? name : QString();
	if (name.startsWith("file://"))
		return lookup(QUrl(name).toLocalFile(), pixels);

	static QString themeName;
	static QHash<QString, QString> known;
	static QStringList dirs;
	const QString theme = Theme::instance()->iconTheme();
	if (theme != themeName) {
		themeName = theme;
		known.clear();
		cache().clear();
		dirs.clear();
		QStringList roots { QDir::homePath() + "/.local/share/icons", QDir::homePath() + "/.icons",
			"/var/lib/flatpak/exports/share/icons", QDir::homePath() + "/.local/share/flatpak/exports/share/icons",
			"/usr/local/share/icons", "/usr/share/icons" };
		if (!qEnvironmentVariable("MAXOS_DATA_DIR").isEmpty())
			roots.prepend(Theme::dataDir() + "/icons");
		QStringList themes { theme }, done;
		while (!themes.isEmpty()) {
			const QString t = themes.takeFirst();
			if (done.contains(t))
				continue;
			done << t;
			for (const QString &root : std::as_const(roots)) {
				const QString base = root + "/" + t;
				QFile index(base + "/index.theme");
				if (index.open(QIODevice::ReadOnly)) {
					for (const QByteArray &line : index.readAll().split('\n'))
						if (line.startsWith("Inherits="))
							themes << QString::fromUtf8(line.mid(9)).trimmed().split(',');
				}
				if (QDir(base).exists())
					dirs << base;
			}
			if (themes.isEmpty() && !done.contains("hicolor"))
				themes << "hicolor";
		}
	}
	const QString key = name + "@" + QString::number(pixels);
	const auto it = known.constFind(key);
	if (it != known.constEnd())
		return *it;

	/* Both layouts are in use: 48x48/apps and apps/48 */
	static const QStringList kinds { "apps", "mimetypes", "places", "devices", "categories", "status", "actions",
		"emblems", "legacy", "ui" };
	QString best;
	int bestCost = INT_MAX;
	for (const QString &base : std::as_const(dirs)) {
		auto consider = [&](const QString &file, int size) {
			if (!QFileInfo::exists(file))
				return;
			const int cost = size <= 0 ? 1 : size == pixels ? 0 : size > pixels ? 2 + size - pixels : 4000 - size;
			if (cost < bestCost) {
				bestCost = cost;
				best = file;
			}
		};
		static const QList<int> sizes { 16, 22, 24, 32, 48, 64, 96, 128, 256, 512 };
		for (const QString &kind : kinds) {
			consider(base + "/scalable/" + kind + "/" + name + ".svg", 0);
			consider(base + "/" + kind + "/scalable/" + name + ".svg", 0);
			consider(base + "/symbolic/" + kind + "/" + name + ".svg", 0);
			for (const int size : sizes) {
				const QString n = QString::number(size);
				for (const char *ext : { ".png", ".svg" }) {
					consider(base + "/" + n + "x" + n + "/" + kind + "/" + name + ext, size);
					consider(base + "/" + kind + "/" + n + "/" + name + ext, size);
				}
			}
		}
		if (!best.isEmpty())
			break;
	}
	if (best.isEmpty()) {
		for (const char *ext : { ".svg", ".png", ".xpm" }) {
			const QString file = "/usr/share/pixmaps/" + name + (name.contains('.') && QFileInfo::exists("/usr/share/pixmaps/" + name) ? "" : ext);
			if (QFileInfo::exists(file)) {
				best = file;
				break;
			}
		}
	}
	known[key] = best;
	return best;
}

static QImage renderSvg(const QByteArray &data, int pixels)
{
	QSvgRenderer svg(data);
	if (!svg.isValid())
		return {};
	QImage image(pixels, pixels, QImage::Format_ARGB32_Premultiplied);
	image.fill(Qt::transparent);
	QPainter painter(&image);
	painter.setRenderHint(QPainter::Antialiasing);
	svg.setAspectRatioMode(Qt::KeepAspectRatio);
	svg.render(&painter, QRectF(0, 0, pixels, pixels));
	return image;
}

QImage Icon::render(const QString &name, int pixels, const QColor &color)
{
	if (name.isEmpty() || pixels <= 0)
		return {};
	const QString key = name + '|' + QString::number(pixels) + '|' + color.name(QColor::HexArgb);
	if (QImage *image = cache().object(key))
		return *image;

	QImage image;
	if (name.startsWith("disc:")) {
		/* "disc:#top,#bottom": a circle, because Qt Quick leaves round gradients with jagged edges */
		image = QImage(pixels, pixels, QImage::Format_ARGB32_Premultiplied);
		image.fill(Qt::transparent);
		QPainter p(&image);
		p.setRenderHint(QPainter::Antialiasing);
		QLinearGradient g(0, 0, 0, pixels);
		g.setColorAt(0, QColor(name.mid(5).section(',', 0, 0)));
		g.setColorAt(1, QColor(name.section(',', 1)));
		p.setPen(Qt::NoPen);
		p.setBrush(g);
		p.drawEllipse(image.rect());
		p.end();
		cache().insert(key, new QImage(image), qMax(1, int(image.sizeInBytes() / 1024)));
		return image;
	}
	const bool own = name.startsWith("ui:");
	const QString path = own ? Theme::dataDir() + "/icons/MaxOS/ui/" + name.mid(3) + ".svg" : lookup(name, pixels);
	const QString file = own && !QFileInfo::exists(path) ? "/usr/share/icons/MaxOS/ui/" + name.mid(3) + ".svg" : path;
	if (file.endsWith(".svg") || file.endsWith(".svgz")) {
		QFile f(file);
		if (f.open(QIODevice::ReadOnly)) {
			QByteArray data = f.readAll();
			if (own || file.endsWith("-symbolic.svg")) {
				data.replace("currentColor", color.name().toLatin1());
				if (!own)
					data.replace("#2e3436", color.name().toLatin1()).replace("#bebebe", color.name().toLatin1());
			}
			image = renderSvg(data, pixels);
			if (own && color.alphaF() < 1 && !image.isNull()) {
				QPainter p(&image);
				p.setCompositionMode(QPainter::CompositionMode_DestinationIn);
				p.fillRect(image.rect(), QColor(0, 0, 0, color.alpha()));
			}
		}
	} else if (!file.isEmpty()) {
		QImageReader reader(file);
		const QSize size = reader.size();
		if (size.isValid() && (size.width() > pixels * 2 || size.height() > pixels * 2))
			reader.setScaledSize(size.scaled(pixels * 2, pixels * 2, Qt::KeepAspectRatio));
		image = reader.read();
		if (!image.isNull() && image.size() != QSize(pixels, pixels)) {
			const QImage small = image.scaled(pixels, pixels, Qt::KeepAspectRatio, Qt::SmoothTransformation);
			image = QImage(pixels, pixels, QImage::Format_ARGB32_Premultiplied);
			image.fill(Qt::transparent);
			QPainter p(&image);
			p.drawImage((pixels - small.width()) / 2, (pixels - small.height()) / 2, small);
		}
	}
	if (!image.isNull())
		cache().insert(key, new QImage(image), qMax(1, int(image.sizeInBytes() / 1024)));
	return image;
}

QSGNode *Icon::updatePaintNode(QSGNode *old, UpdatePaintNodeData *)
{
	auto *node = static_cast<QSGImageNode *>(old);
	const qreal side = qMin(width(), height());
	if (side < 1) {
		delete node;
		m_dirty = true;
		return nullptr;
	}
	if (m_dirty || !node) {
		m_dirty = false;
		const int pixels = qRound(side * window()->effectiveDevicePixelRatio());
		if (!m_image.isNull())
			m_shown = m_image.scaled(pixels, pixels, Qt::KeepAspectRatio, Qt::SmoothTransformation);
		else {
			m_shown = render(m_name, pixels, m_color.isValid() ? m_color : QColor(Qt::white));
			if (m_shown.isNull())
				m_shown = render(m_fallback, pixels, m_color.isValid() ? m_color : QColor(Qt::white));
		}
		if (m_radius > 0 && !m_shown.isNull()) {
			QImage round(m_shown.size(), QImage::Format_ARGB32_Premultiplied);
			round.fill(Qt::transparent);
			QPainter p(&round);
			p.setRenderHint(QPainter::Antialiasing);
			const qreal r = m_radius * window()->effectiveDevicePixelRatio();
			p.setPen(Qt::NoPen);
			p.setBrush(QBrush(m_shown)); // a clip path would leave jagged edges
			p.drawRoundedRect(round.rect(), r, r);
			p.end();
			m_shown = round;
		}
		if (m_shown.isNull()) {
			delete node;
			return nullptr;
		}
		if (!node) {
			node = window()->createImageNode();
			node->setOwnsTexture(true);
		}
		node->setTexture(window()->createTextureFromImage(m_shown, QQuickWindow::TextureHasAlphaChannel));
		node->setFiltering(QSGTexture::Linear);
	}
	/* Whole pixels, so the picture is not smeared */
	const qreal dpr = window()->effectiveDevicePixelRatio();
	const QSizeF size = QSizeF(m_shown.size()) / dpr;
	node->setRect(qRound((width() - size.width()) / 2 * dpr) / dpr, qRound((height() - size.height()) / 2 * dpr) / dpr,
		size.width(), size.height());
	node->setSourceRect(QRectF(QPointF(0, 0), m_shown.size()));
	return node;
}
