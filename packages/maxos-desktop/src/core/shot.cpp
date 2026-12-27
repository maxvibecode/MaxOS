// SPDX-License-Identifier: GPL-3.0-or-later
#include "shot.h"
#include "shelllink.h"
#include "windows.h"

#include <QDateTime>
#include <QDir>
#include <QGuiApplication>
#include <QQmlEngine>
#include <QQuickWindow>
#include <QSGImageNode>
#include <QStandardPaths>
#include <QTimer>

Shooter *Shooter::instance()
{
	static Shooter *shooter = new Shooter;
	return shooter;
}

Shooter *Shooter::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

Shooter::Shooter()
{
	ShellLink::instance()->listen();
	connect(ShellLink::instance(), &ShellLink::windowPlace, this, [this](const QString &display, const QRect &r) {
		m_windows << QVariantMap { { "display", display }, { "x", r.x() }, { "y", r.y() }, { "width", r.width() }, { "height", r.height() } };
	});
}

void Shooter::grab(bool pointer)
{
	m_images.clear();
	m_windows.clear();
	ShellLink::instance()->listPlaces();
	const auto screens = QGuiApplication::screens();
	m_waiting = screens.size();
	for (QScreen *screen : screens) {
		const QString name = screen->name();
		takePicture(screen, pointer, [this, name](const QImage &image) {
			if (!image.isNull())
				m_images[name] = image.convertToFormat(QImage::Format_RGB32);
			if (--m_waiting == 0)
				emit taken();
		});
	}
}

void Shooter::grabWindow()
{
	AppWindow *front = Windows::instance()->active();
	if (!front && !Windows::instance()->list().isEmpty())
		front = Windows::instance()->list().first();
	takePicture(front, [this](const QImage &image) { emit windowTaken(image.isNull() ? QString() : write(image)); });
}

QString Shooter::write(const QImage &image)
{
	QDir dir(QStandardPaths::writableLocation(QStandardPaths::PicturesLocation));
	if (!dir.mkpath(tr("Screenshots")) || !dir.cd(tr("Screenshots")))
		return {};
	const QString name = tr("Screenshot") + QDateTime::currentDateTime().toString(" yyyy-MM-dd HHmmss");
	QString file = dir.filePath(name + ".png");
	for (int i = 2; QFile::exists(file); i++)
		file = dir.filePath(QString("%1 (%2).png").arg(name).arg(i));
	return image.save(file, "PNG", 60) ? file : QString();
}

QString Shooter::save(const QString &display, const QRectF &part)
{
	const QImage whole = image(display);
	if (whole.isNull())
		return {};
	QScreen *screen = nullptr;
	for (QScreen *s : QGuiApplication::screens())
		if (s->name() == display)
			screen = s;
	const qreal scale = screen && screen->size().width() ? qreal(whole.width()) / screen->size().width() : 1;
	const QRect pixels = part.isEmpty() ? whole.rect()
		: QRectF(part.x() * scale, part.y() * scale, part.width() * scale, part.height() * scale).toRect().intersected(whole.rect());
	return pixels.isEmpty() ? QString() : write(whole.copy(pixels));
}

QString Shooter::color(const QString &display, qreal x, qreal y) const
{
	const QImage whole = image(display);
	return whole.valid(int(x), int(y)) ? QColor(whole.pixel(int(x), int(y))).name() : QString();
}

ShotPicture::ShotPicture(QQuickItem *parent) : QQuickItem(parent)
{
	setFlag(ItemHasContents);
	connect(this, &ShotPicture::changed, this, [this] { m_dirty = true; update(); });
	connect(Shooter::instance(), &Shooter::taken, this, [this] { m_dirty = true; update(); });
}

QSGNode *ShotPicture::updatePaintNode(QSGNode *old, UpdatePaintNodeData *)
{
	auto *node = static_cast<QSGImageNode *>(old);
	const QImage image = Shooter::instance()->image(m_display);
	if (image.isNull() || width() < 1) {
		delete node;
		return nullptr;
	}
	if (!node) {
		node = window()->createImageNode();
		node->setOwnsTexture(true);
		m_dirty = true;
	}
	if (m_dirty) {
		const QSize size = (boundingRect().size() * window()->effectiveDevicePixelRatio()).toSize();
		node->setTexture(window()->createTextureFromImage(m_small ? image.scaled(size, Qt::IgnoreAspectRatio, Qt::SmoothTransformation) : image));
		m_dirty = false;
	}
	node->setRect(boundingRect());
	node->setSourceRect(QRectF(QPointF(0, 0), node->texture()->textureSize()));
	return node;
}
