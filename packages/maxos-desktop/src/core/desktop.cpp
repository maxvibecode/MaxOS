// SPDX-License-Identifier: GPL-3.0-or-later
#include "desktop.h"
#include "apps.h"
#include "finder.h"
#include "prefs.h"
#include "theme.h"

#include <LayerShellQt/window.h>
#include <QCollator>
#include <QCryptographicHash>
#include <QDateTime>
#include <QDir>
#include <QFileInfo>
#include <QGuiApplication>
#include <QImageReader>
#include <QMimeData>
#include <QPainter>
#include <QQuickWindow>
#include <QSGImageNode>
#include <QSaveFile>
#include <QStandardPaths>
#include <QSvgRenderer>
#include <QUrl>
#include <QVarLengthArray>
#include <QtConcurrent>
#include <QtWaylandClient/private/qwaylanddisplay_p.h>
#include <QtWaylandClient/private/qwaylandshm_p.h>
#include <QtWaylandClient/private/qwaylandwindow_p.h>
#include <fcntl.h>
#include <malloc.h>
#include <qpa/qplatformwindow_p.h>
#include <sys/mman.h>
#include <unistd.h>

/* --- Wallpaper --------------------------------------------------------------- */

Wallpaper::Wallpaper(QQuickItem *parent) : QQuickItem(parent)
{
	setFlag(ItemHasContents);
	m_load.setSingleShot(true);
	m_load.setInterval(30);
	connect(&m_load, &QTimer::timeout, this, &Wallpaper::load);
	connect(this, &Wallpaper::changed, &m_load, qOverload<>(&QTimer::start));
	connect(&m_paper, &Paper::ready, this, [this](const QImage &image) {
		m_image = image;
		m_dirty = true;
		update();
	});
}

void Wallpaper::setSource(const QString &source)
{
	if (source != m_source) {
		m_source = source;
		emit changed();
	}
}

void Wallpaper::setMode(const QString &mode)
{
	if (mode != m_mode) {
		m_mode = mode;
		emit changed();
	}
}

QString Wallpaper::find(const QString &name)
{
	if (name.isEmpty() || name.startsWith('/'))
		return name;
	for (const QString &dir : { Theme::dataDir() + "/wallpapers/", Theme::configDir() + "/wallpapers/" })
		for (const char *type : { "", ".jpg", ".png", ".webp", ".svg" })
			if (QFileInfo(dir + name + type).isFile())
				return dir + name + type;
	return {};
}

QImage Wallpaper::scaled(const QString &file, const QSize &size, const QString &mode, const QColor &color)
{
	QImage canvas(size, QImage::Format_RGB32);
	canvas.fill(color);
	QImageReader reader(file);
	reader.setAutoTransform(true);
	const QSize own = reader.size();
	if (file.isEmpty() || !own.isValid())
		return canvas;
	QSize target = own;
	if (mode == "fill")
		target = own.scaled(size, Qt::KeepAspectRatioByExpanding);
	else if (mode == "fit")
		target = own.scaled(size, Qt::KeepAspectRatio);
	else if (mode == "stretch")
		target = size;
	/* Large photos: let the decoder do the rough part */
	if (own.width() > target.width() * 2)
		reader.setScaledSize(target * 2);
	QImage image = reader.read();
	if (image.isNull())
		return canvas;
	QPainter p(&canvas);
	p.setRenderHint(QPainter::SmoothPixmapTransform);
	if (mode == "tile") {
		p.fillRect(canvas.rect(), QBrush(image));
	} else {
		if (image.size() != target)
			image = image.scaled(target, Qt::IgnoreAspectRatio, Qt::SmoothTransformation);
		p.drawImage((size.width() - target.width()) / 2, (size.height() - target.height()) / 2, image);
	}
	return canvas;
}

static QString cacheDir()
{
	return QStandardPaths::writableLocation(QStandardPaths::GenericCacheLocation) + "/maxos/wallpaper/";
}

/* An image whose pixels live in a file */
static QImage mapped(const QString &path, const QSize &size)
{
	auto *file = new QFile(path);
	const qsizetype bytes = qsizetype(size.width()) * size.height() * 4;
	if (!file->open(QIODevice::ReadOnly) || file->size() != bytes) {
		delete file;
		return {};
	}
	const uchar *pixels = file->map(0, bytes);
	if (!pixels) {
		delete file;
		return {};
	}
	return QImage(pixels, size.width(), size.height(), size.width() * 4, QImage::Format_RGB32,
		[](void *f) { delete static_cast<QFile *>(f); }, file);
}

/* Three passes of a running average come close to a real blur */
static QImage soften(const QImage &image, int radius)
{
	const int part = 6;
	QImage small = image.scaled(image.size() / part, Qt::IgnoreAspectRatio, Qt::SmoothTransformation).convertToFormat(QImage::Format_RGB32);
	const int r = qMax(1, radius / part);
	auto pass = [r](QRgb *line, int count, int step) {
		QVarLengthArray<QRgb, 1024> in(count);
		for (int i = 0; i < count; i++)
			in[i] = line[i * step];
		int red = 0, green = 0, blue = 0;
		auto add = [&](int i, int sign) {
			const QRgb c = in[qBound(0, i, count - 1)];
			red += sign * qRed(c);
			green += sign * qGreen(c);
			blue += sign * qBlue(c);
		};
		for (int i = -r; i <= r; i++)
			add(i, 1);
		const int n = 2 * r + 1;
		for (int i = 0; i < count; i++) {
			line[i * step] = qRgb(red / n, green / n, blue / n);
			add(i + r + 1, 1);
			add(i - r, -1);
		}
	};
	const int step = small.bytesPerLine() / 4;
	QRgb *bits = reinterpret_cast<QRgb *>(small.bits());
	for (int round = 0; round < 3; round++) {
		for (int y = 0; y < small.height(); y++)
			pass(bits + y * step, small.width(), 1);
		for (int x = 0; x < small.width(); x++)
			pass(bits + x, small.height(), step);
	}
	return small.scaled(image.size(), Qt::IgnoreAspectRatio, Qt::SmoothTransformation).convertToFormat(QImage::Format_RGB32);
}

void Paper::want(const QString &source, const QString &mode, const QColor &color, int blur, const QSize &size)
{
	const QString file = Wallpaper::find(source);
	const QString key = file + "|" + QFileInfo(file).lastModified().toString(Qt::ISODateWithMs) + "|" + mode + "|" + color.name() + "|" + QString::number(blur);
	const QString cached = cacheDir() + QCryptographicHash::hash(key.toUtf8(), QCryptographicHash::Sha1).toHex().left(16)
		+ QString("-%1x%2").arg(size.width()).arg(size.height());
	if (cached == m_shown || size.isEmpty())
		return;
	m_shown = cached;
	const QImage image = mapped(cached, size);
	if (!image.isNull()) {
		show(image, cached);
		return;
	}
	/* The first time a wallpaper is prepared, a soft preview keeps the desktop from
	   starting empty. The decoder makes the small version much faster than a full one. */
	if (!m_any) {
		QImageReader reader(file);
		const QSize small = reader.size().scaled(size / 8, Qt::KeepAspectRatioByExpanding);
		if (small.isValid()) {
			reader.setScaledSize(small);
			const QImage preview = reader.read().scaled(size, Qt::KeepAspectRatioByExpanding, Qt::SmoothTransformation);
			show(preview.copy((preview.width() - size.width()) / 2, (preview.height() - size.height()) / 2, size.width(), size.height()).convertToFormat(QImage::Format_RGB32), {});
		}
	}
	const int keep = 2 * QGuiApplication::screens().size();
	QtConcurrent::run([=] {
		QDir dir(cacheDir());
		dir.mkpath(".");
		/* Keep the newest few: one per display, and the ones before a change */
		const auto old = dir.entryInfoList(QDir::Files, QDir::Time);
		for (int i = keep; i < old.size(); i++)
			QFile::remove(old[i].filePath());
		QImage image = Wallpaper::scaled(file, size, mode, color);
		if (blur > 0)
			image = soften(image, blur);
		QSaveFile out(cached);
		if (out.open(QIODevice::WriteOnly)) {
			out.write(reinterpret_cast<const char *>(image.constBits()), image.sizeInBytes());
			if (out.commit())
				return mapped(cached, size);
		}
		return image; // no space left: use it from memory
	}).then(this, [this, cached](const QImage &image) {
		if (cached == m_shown)
			show(image, cached);
		malloc_trim(0);
	});
}

void Paper::show(const QImage &image, const QString &path)
{
	if (image.isNull())
		return;
	m_any = true;
	qint64 sum = 0;
	int count = 0;
	for (int y = 0; y < image.height(); y += 24) {
		const QRgb *line = reinterpret_cast<const QRgb *>(image.constScanLine(y));
		for (int x = 0; x < image.width() / 6; x += 24, count++)
			sum += qGray(line[x]);
	}
	m_bright = count && sum / count > 176;
	emit ready(image, path);
}

void Wallpaper::load()
{
	if (!isComponentComplete() || !window() || width() < 1 || height() < 1)
		return;
	const qreal ratio = window()->effectiveDevicePixelRatio();
	m_paper.want(m_source, m_mode, m_color, m_blur, { qRound(width() * ratio), qRound(height() * ratio) });
}

void Wallpaper::componentComplete()
{
	QQuickItem::componentComplete();
	load(); // now, so that the first picture on the screen already has it
}

void Wallpaper::geometryChange(const QRectF &geometry, const QRectF &old)
{
	QQuickItem::geometryChange(geometry, old);
	if (geometry.size() != old.size())
		m_load.start();
}

void Wallpaper::itemChange(ItemChange change, const ItemChangeData &data)
{
	QQuickItem::itemChange(change, data);
	if (change == ItemSceneChange || change == ItemDevicePixelRatioHasChanged)
		m_load.start();
}

QSGNode *Wallpaper::updatePaintNode(QSGNode *old, UpdatePaintNodeData *)
{
	auto *node = static_cast<QSGImageNode *>(old);
	if (m_image.isNull())
		return node;
	if (!node) {
		node = window()->createImageNode();
		node->setOwnsTexture(true);
		m_dirty = true;
		/* For quit-splash: the sign-in screen has something to show */
		static bool told = false;
		if (!told) {
			told = true;
			connect(window(), &QQuickWindow::frameSwapped, qApp, [] { DesktopFiles::ready(); },
				static_cast<Qt::ConnectionType>(Qt::SingleShotConnection | Qt::QueuedConnection));
		}
	}
	if (m_dirty) {
		node->setTexture(window()->createTextureFromImage(m_image, QQuickWindow::TextureIsOpaque));
		m_dirty = false;
	}
	node->setRect(boundingRect());
	return node;
}

/* --- The wallpaper as a surface of its own ------------------------------------- */

using WaylandWindow = QNativeInterface::Private::QWaylandWindow;

Backdrop::Backdrop(QWindow *parent) : QWindow(parent)
{
	setFlags(Qt::FramelessWindowHint);
	m_load.setSingleShot(true);
	m_load.setInterval(30);
	connect(&m_load, &QTimer::timeout, this, &Backdrop::load);
	connect(this, &Backdrop::changed, &m_load, qOverload<>(&QTimer::start));
	connect(&m_paper, &Paper::ready, this, &Backdrop::attach);
}

void Backdrop::componentComplete()
{
	m_complete = true;
	setGeometry(screen()->geometry()); // Qt picks the display by the position
	auto *layer = LayerShellQt::Window::get(this);
	layer->setLayer(LayerShellQt::Window::LayerBackground);
	layer->setAnchors({ LayerShellQt::Window::AnchorTop, LayerShellQt::Window::AnchorBottom,
		LayerShellQt::Window::AnchorLeft, LayerShellQt::Window::AnchorRight });
	layer->setExclusiveZone(-1);
	layer->setKeyboardInteractivity(LayerShellQt::Window::KeyboardInteractivityOnDemand);
	layer->setScope("maxos-wallpaper");
	layer->setCloseOnDismissed(false);
	create();
	if (auto *window = nativeInterface<WaylandWindow>())
		connect(window, &WaylandWindow::surfaceCreated, this, [this] { m_paper.again(); });
	show();
}

void Backdrop::setDisplay(QScreen *screen)
{
	if (!screen || screen == this->screen())
		return;
	const bool visible = isVisible();
	hide();
	setScreen(screen);
	setGeometry(screen->geometry());
	if (visible)
		show();
}

void Backdrop::load()
{
	if (m_complete && isExposed())
		m_paper.want(m_source, m_mode, m_color, 0, size() * devicePixelRatio());
}

void Backdrop::attach(const QImage &image, const QString &path)
{
	auto *window = dynamic_cast<QtWaylandClient::QWaylandWindow *>(handle());
	if (!window || !window->wlSurface()) {
		m_paper.again();
		return;
	}
	const qsizetype bytes = image.sizeInBytes();
	/* The window manager maps it for reading and writing */
	int fd = path.isEmpty() ? -1 : ::open(path.toLocal8Bit().constData(), O_RDWR | O_CLOEXEC);
	if (fd < 0) {
		fd = memfd_create("maxos-wallpaper", MFD_CLOEXEC);
		QFile file;
		if (fd < 0 || !file.open(fd, QIODevice::WriteOnly) || file.write(reinterpret_cast<const char *>(image.constBits()), bytes) != bytes) {
			if (fd >= 0)
				::close(fd);
			return;
		}
	}
	wl_shm_pool *pool = wl_shm_create_pool(window->display()->shm()->object(), fd, bytes);
	wl_buffer *buffer = wl_shm_pool_create_buffer(pool, 0, image.width(), image.height(), image.bytesPerLine(), WL_SHM_FORMAT_XRGB8888);
	wl_surface *surface = window->wlSurface();
	wl_surface_attach(surface, buffer, 0, 0);
	wl_surface_damage_buffer(surface, 0, 0, image.width(), image.height());
	wl_surface_commit(surface);
	/* Its pixels never change, so the surface keeps them without these */
	wl_buffer_destroy(buffer);
	wl_shm_pool_destroy(pool);
	::close(fd);
	if (m_bright != m_paper.bright()) {
		m_bright = m_paper.bright();
		emit brightChanged();
	}
	if (!m_drawn) {
		m_drawn = true;
		emit drawnChanged();
	}
}

bool Backdrop::event(QEvent *event)
{
	switch (event->type()) {
	case QEvent::Expose:
		load();
		break;
	case QEvent::Close: // the window manager can close it with its display
		event->ignore();
		return true;
	case QEvent::KeyPress:
	case QEvent::KeyRelease:
		return m_keys && QCoreApplication::sendEvent(m_keys, event);
	case QEvent::MouseButtonPress:
	case QEvent::MouseMove:
	case QEvent::MouseButtonRelease: {
		const auto *mouse = static_cast<QMouseEvent *>(event);
		const QPointF at = mouse->position();
		if (event->type() == QEvent::MouseButtonPress)
			emit pressed(at.x(), at.y(), mouse->button());
		else if (event->type() == QEvent::MouseButtonRelease)
			emit released(at.x(), at.y(), mouse->button());
		else if (mouse->buttons() & Qt::LeftButton)
			emit moved(at.x(), at.y());
		return true;
	}
	case QEvent::DragEnter:
	case QEvent::DragMove: {
		auto *drag = static_cast<QDropEvent *>(event);
		if (drag->mimeData()->hasUrls())
			drag->acceptProposedAction();
		else
			drag->ignore();
		return true;
	}
	case QEvent::Drop: {
		auto *drop = static_cast<QDropEvent *>(event);
		QStringList paths;
		for (const QUrl &url : drop->mimeData()->urls())
			if (url.isLocalFile())
				paths << url.toLocalFile();
		if (!paths.isEmpty())
			emit dropped(paths, drop->proposedAction() == Qt::MoveAction);
		drop->acceptProposedAction();
		return true;
	}
	default:
		break;
	}
	return QWindow::event(event);
}

/* --- Desktop icons ------------------------------------------------------------ */

QString DesktopFiles::folder()
{
	return QStandardPaths::writableLocation(QStandardPaths::DesktopLocation);
}

static QString placesPath()
{
	return Theme::configDir() + "/desktop.json";
}

DesktopFiles::DesktopFiles(QObject *parent) : QAbstractListModel(parent)
{
	QFile file(placesPath());
	if (file.open(QIODevice::ReadOnly)) {
		const QJsonObject o = QJsonDocument::fromJson(file.readAll()).object();
		for (auto it = o.begin(); it != o.end(); ++it)
			m_saved[it.key()] = QPoint(it->toArray().at(0).toInt(), it->toArray().at(1).toInt());
	}
	QDir().mkpath(folder());
	m_watcher.addPath(folder());
	const QString trash = QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation) + "/Trash/files";
	QDir().mkpath(trash);
	m_watcher.addPath(trash);
	m_scan.setSingleShot(true);
	m_scan.setInterval(120);
	connect(&m_scan, &QTimer::timeout, this, &DesktopFiles::scan);
	connect(&m_watcher, &QFileSystemWatcher::directoryChanged, &m_scan, qOverload<>(&QTimer::start));
	connect(Prefs::instance(), &Prefs::changed, &m_scan, qOverload<>(&QTimer::start));
	connect(Apps::instance(), &Apps::changed, &m_scan, qOverload<>(&QTimer::start));
	scan();
}

int DesktopFiles::rowCount(const QModelIndex &parent) const
{
	return parent.isValid() ? 0 : m_entries.size();
}

enum { NameRole = Qt::UserRole, PathRole, IconRole, DirRole, LinkRole, SpecialRole, CellXRole, CellYRole, PictureRole };

QHash<int, QByteArray> DesktopFiles::roleNames() const
{
	return { { NameRole, "name" }, { PathRole, "path" }, { IconRole, "icon" }, { DirRole, "dir" }, { LinkRole, "link" },
		{ SpecialRole, "special" }, { CellXRole, "cellX" }, { CellYRole, "cellY" }, { PictureRole, "picture" } };
}

QVariant DesktopFiles::data(const QModelIndex &index, int role) const
{
	if (index.row() < 0 || index.row() >= m_entries.size())
		return {};
	const Entry &e = m_entries[index.row()];
	switch (role) {
	case NameRole: return e.name;
	case PathRole: return e.path;
	case IconRole: return e.icon;
	case DirRole: return e.dir;
	case LinkRole: return e.link;
	case SpecialRole: return e.special;
	case CellXRole: return e.cell.x();
	case CellYRole: return e.cell.y();
	case PictureRole: return e.picture;
	}
	return {};
}

void DesktopFiles::scan()
{
	QList<Entry> found;
	const auto prefs = Prefs::instance();
	auto special = [&](const char *key, const QString &path, const QString &name, const QString &icon, bool byDefault) {
		if (!prefs->get(QString("desktop.") + key, byDefault).toBool())
			return;
		Entry e;
		e.path = path;
		e.name = name;
		e.icon = icon;
		e.special = e.dir = true;
		found << e;
	};
	special("computer", "computer:///", tr("This PC"), "computer", true);
	special("home", QDir::homePath(), tr("Home folder"), "user-home", false);
	special("network", "network:///", tr("Network"), "network-workgroup", false);
	const QString trash = QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation) + "/Trash/files";
	const bool empty = QDir(trash).isEmpty(QDir::AllEntries | QDir::Hidden | QDir::NoDotAndDotDot);
	special("trash", "trash:///", tr("Trash"), empty ? "user-trash" : "user-trash-full", true);

	if (prefs->get("desktop.files", true).toBool()) {
		QFileInfoList files = QDir(folder()).entryInfoList(QDir::AllEntries | QDir::NoDotAndDotDot | QDir::System);
		QCollator collator;
		collator.setNumericMode(true);
		std::sort(files.begin(), files.end(), [&](const QFileInfo &a, const QFileInfo &b) {
			return a.isDir() != b.isDir() ? a.isDir() : collator.compare(a.fileName(), b.fileName()) < 0;
		});
		for (const QFileInfo &f : std::as_const(files)) {
			Entry e;
			e.path = f.filePath();
			e.name = f.fileName();
			e.dir = f.isDir();
			e.link = f.isSymLink();
			e.time = f.lastModified().toSecsSinceEpoch();
			e.icon = Finder::fileIcon(f.filePath());
			if (f.suffix() == "desktop") {
				QFile file(e.path);
				if (file.open(QIODevice::ReadOnly)) {
					QString name, icon;
					const QString key = "Name[" + QLocale().name().section('_', 0, 0) + "]=";
					bool local = false;
					for (const QByteArray &raw : file.readAll().split('\n')) {
						const QString line = QString::fromUtf8(raw).trimmed();
						if (line.startsWith('[') && line != "[Desktop Entry]")
							break;
						if (line.startsWith(key)) {
							name = line.mid(key.size());
							local = true;
						} else if (line.startsWith("Name=") && !local) {
							name = line.mid(5);
						} else if (line.startsWith("Icon=")) {
							icon = line.mid(5);
						}
					}
					if (!name.isEmpty())
						e.name = name;
					if (!icon.isEmpty())
						e.icon = icon;
					e.app = f.completeBaseName();
				}
			} else if (e.icon.startsWith("image-") && f.size() < 20 * 1024 * 1024
				&& QImageReader::supportedImageFormats().contains(f.suffix().toLower().toLatin1())) {
				e.picture = e.path;
			}
			found << e;
		}
	}
	/* Everything keeps its place */
	for (Entry &e : found) {
		const QString key = e.special ? e.path : QFileInfo(e.path).fileName();
		if (m_saved.contains(key))
			e.cell = m_saved[key];
	}
	bool same = found.size() == m_entries.size();
	for (int i = 0; same && i < found.size(); i++)
		same = found[i].path == m_entries[i].path;
	if (same) {
		for (int i = 0; i < found.size(); i++)
			found[i].cell = m_entries[i].cell;
		m_entries = found;
		if (!m_entries.isEmpty())
			emit dataChanged(index(0), index(m_entries.size() - 1));
		return;
	}
	beginResetModel();
	m_entries = found;
	settle();
	endResetModel();
	emit countChanged();
}

void DesktopFiles::measure()
{
	QSize used(0, 0);
	for (const Entry &e : std::as_const(m_entries))
		used = used.expandedTo({ e.cell.x() + 1, e.cell.y() + 1 });
	if (used != m_used) {
		m_used = used;
		emit usedChanged();
	}
}

/* Give a free place to everything that has none, column by column */
void DesktopFiles::settle()
{
	if (m_rows < 1 || m_columns < 1)
		return;
	QSet<QPoint> taken;
	for (Entry &e : m_entries) {
		if (e.cell.x() >= m_columns || e.cell.y() >= m_rows || taken.contains(e.cell))
			e.cell = { -1, -1 };
		if (e.cell.x() >= 0)
			taken.insert(e.cell);
	}
	int at = 0;
	for (Entry &e : m_entries) {
		while (e.cell.x() < 0) {
			const QPoint cell(at / m_rows, at % m_rows);
			at++;
			if (!taken.contains(cell)) {
				taken.insert(cell);
				e.cell = cell;
			}
		}
	}
	measure();
}

void DesktopFiles::setRows(int rows)
{
	if (rows == m_rows || rows < 1)
		return;
	m_rows = rows;
	settle();
	emit rowsChanged();
	if (!m_entries.isEmpty())
		emit dataChanged(index(0), index(m_entries.size() - 1));
}

void DesktopFiles::setColumns(int columns)
{
	if (columns == m_columns || columns < 1)
		return;
	m_columns = columns;
	settle();
	emit rowsChanged();
	if (!m_entries.isEmpty())
		emit dataChanged(index(0), index(m_entries.size() - 1));
}

void DesktopFiles::save() const
{
	QJsonObject o;
	for (const Entry &e : m_entries)
		if (e.cell.x() >= 0)
			o[e.special ? e.path : QFileInfo(e.path).fileName()] = QJsonArray { e.cell.x(), e.cell.y() };
	QDir().mkpath(Theme::configDir());
	QSaveFile file(placesPath());
	if (file.open(QIODevice::WriteOnly)) {
		file.write(QJsonDocument(o).toJson(QJsonDocument::Compact));
		file.commit();
	}
}

void DesktopFiles::place(int row, int x, int y)
{
	if (row < 0 || row >= m_entries.size())
		return;
	const QPoint cell(qBound(0, x, m_columns - 1), qBound(0, y, m_rows - 1));
	const QPoint before = m_entries[row].cell;
	for (int i = 0; i < m_entries.size(); i++)
		if (i != row && m_entries[i].cell == cell) {
			m_entries[i].cell = before; // trade places
			emit dataChanged(index(i), index(i));
		}
	m_entries[row].cell = cell;
	measure();
	emit dataChanged(index(row), index(row));
	for (const Entry &e : std::as_const(m_entries))
		m_saved[e.special ? e.path : QFileInfo(e.path).fileName()] = e.cell;
	save();
}

void DesktopFiles::arrange(const QString &by)
{
	QCollator collator;
	collator.setNumericMode(true);
	beginResetModel();
	std::stable_sort(m_entries.begin(), m_entries.end(), [&](const Entry &a, const Entry &b) {
		if (a.special != b.special)
			return a.special;
		if (a.special)
			return false;
		if (by == "time" && a.time != b.time)
			return a.time > b.time;
		if (by == "type") {
			if (a.dir != b.dir)
				return a.dir;
			const int c = collator.compare(QFileInfo(a.path).suffix(), QFileInfo(b.path).suffix());
			if (c)
				return c < 0;
		}
		return collator.compare(a.name, b.name) < 0;
	});
	for (Entry &e : m_entries)
		e.cell = { -1, -1 };
	m_saved.clear();
	settle();
	endResetModel();
	for (const Entry &e : std::as_const(m_entries))
		m_saved[e.special ? e.path : QFileInfo(e.path).fileName()] = e.cell;
	save();
}

void DesktopFiles::open(int row)
{
	if (row < 0 || row >= m_entries.size())
		return;
	const Entry &e = m_entries[row];
	if (!e.app.isEmpty() && Apps::instance()->find(e.app))
		Apps::instance()->launch(e.app);
	else if (e.dir)
		Apps::instance()->run({ "maxos-files", e.path });
	else
		Apps::instance()->open(e.path);
}

bool DesktopFiles::rename(int row, const QString &name)
{
	if (row < 0 || row >= m_entries.size() || name.trimmed().isEmpty() || name.contains('/'))
		return false;
	const Entry &e = m_entries[row];
	const QString to = QFileInfo(e.path).path() + "/" + name.trimmed();
	if (to == e.path)
		return true;
	if (QFileInfo::exists(to)) {
		emit failed(tr("“%1” already exists.").arg(name));
		return false;
	}
	m_saved[name.trimmed()] = e.cell;
	return QFile::rename(e.path, to);
}

QStringList DesktopFiles::paths(const QList<int> &rows) const
{
	QStringList out;
	for (int row : rows)
		if (row >= 0 && row < m_entries.size() && !m_entries[row].special)
			out << m_entries[row].path;
	return out;
}

void DesktopFiles::trash(const QStringList &paths)
{
	for (const QString &path : paths)
		if (!QFile::moveToTrash(path))
			emit failed(tr("Could not move “%1” to the trash.").arg(QFileInfo(path).fileName()));
}

int DesktopFiles::create(const QString &kind)
{
	const QString base = kind == "folder" ? tr("New folder") : tr("New text file") + ".txt";
	QString name = base;
	for (int i = 2; QFileInfo::exists(folder() + "/" + name); i++)
		name = QFileInfo(base).completeBaseName() + QString(" %1").arg(i) + (kind == "folder" ? "" : ".txt");
	const QString path = folder() + "/" + name;
	if (kind == "folder")
		QDir().mkdir(path);
	else
		QFile(path).open(QIODevice::WriteOnly);
	scan();
	for (int i = 0; i < m_entries.size(); i++)
		if (m_entries[i].path == path)
			return i;
	return -1;
}

void DesktopFiles::bring(const QStringList &paths, bool move)
{
	queue(paths, move, folder());
}

void DesktopFiles::give(const QStringList &paths, int row, bool move)
{
	if (row < 0 || row >= m_entries.size())
		return;
	if (m_entries[row].special)
		trash(paths);
	else
		queue(paths, move, m_entries[row].path);
}

void DesktopFiles::queue(const QStringList &paths, bool move, const QString &to)
{
	const bool idle = m_queue.isEmpty();
	for (const QString &path : paths)
		if (path != to && !(move && QFileInfo(path).path() == to))
			m_queue << Way { path, to, move };
	if (idle)
		bringNext();
}

/* One file at a time, never over another one */
void DesktopFiles::bringNext()
{
	if (m_queue.isEmpty()) {
		scan();
		return;
	}
	const QFileInfo from(m_queue.first().from);
	const QString folder = m_queue.first().to;
	const bool move = m_queue.first().move;
	const QString base = from.isDir() ? from.fileName() : from.completeBaseName();
	const QString type = from.isDir() || from.suffix().isEmpty() ? QString() : "." + from.suffix();
	QString to = folder + "/" + from.fileName();
	for (int i = 2; QFileInfo::exists(to); i++)
		to = folder + "/" + base + QString(" (%1)").arg(i) + type;
	auto *process = new QProcess(this);
	connect(process, &QProcess::finished, this, [this, process](int code) {
		if (code)
			emit failed(QString::fromUtf8(process->readAllStandardError()).section('\n', 0, 0));
		process->deleteLater();
		m_queue.removeFirst();
		bringNext();
	});
	if (move)
		process->start("mv", { "-n", "-T", "--", from.filePath(), to });
	else
		process->start("cp", { "-r", "-n", "--reflink=auto", "-T", "--", from.filePath(), to });
}

void DesktopFiles::ready()
{
	QFile(qEnvironmentVariable("XDG_RUNTIME_DIR") + "/maxos-ready").open(QIODevice::WriteOnly);
}

void DesktopFiles::emptyTrash()
{
	QProcess::startDetached("gio", { "trash", "--empty" });
}
