// SPDX-License-Identifier: GPL-3.0-or-later
#include "clipboard.h"
#include "prefs.h"
#include "windows.h"

#include <QFile>
#include <QBuffer>
#include <QDir>
#include <QElapsedTimer>
#include <QGuiApplication>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QQmlEngine>
#include <QSaveFile>
#include <QSocketNotifier>
#include <QStandardPaths>
#include <QUrl>
#include <fcntl.h>
#include <sys/mman.h>
#include <unistd.h>

static struct ::wl_seat *seat()
{
	auto *wayland = qGuiApp->nativeInterface<QNativeInterface::QWaylandApplication>();
	return wayland ? wayland->seat() : nullptr;
}

/* Types worth keeping, the best first */
static const QStringList textTypes = { "text/plain;charset=utf-8", "UTF8_STRING", "text/plain", "STRING", "TEXT" };
static const QStringList keptTypes = { "text/uri-list", "x-special/gnome-copied-files", "text/html", "image/png" };
static const qsizetype largest = 8 * 1024 * 1024;

/* --- The protocol's side ----------------------------------------------------- */

class Offer : public QtWayland::ext_data_control_offer_v1
{
public:
	Offer(struct ::ext_data_control_offer_v1 *o) : QtWayland::ext_data_control_offer_v1(o) {}
	~Offer() override { destroy(); }
	QStringList types;

protected:
	void ext_data_control_offer_v1_offer(const QString &type) override { types << type; }
};

/* Hands out what we put on the clipboard */
class Source : public QtWayland::ext_data_control_source_v1
{
public:
	Source(struct ::ext_data_control_source_v1 *s, const QHash<QString, QByteArray> &data)
		: QtWayland::ext_data_control_source_v1(s), m_data(data)
	{
		for (auto it = data.begin(); it != data.end(); ++it) {
			offer(it.key());
			if (it.key() == textTypes[0])
				for (const QString &other : textTypes.mid(1))
					offer(other);
		}
		offer("application/x-maxos-clipboard");
	}

protected:
	void ext_data_control_source_v1_send(const QString &type, int32_t fd) override
	{
		QByteArray bytes = m_data.value(type);
		if (bytes.isNull() && textTypes.contains(type))
			bytes = m_data.value(textTypes[0]);
		/* The reader may be slow or never come: write from a helper that can wait */
		auto *left = new QByteArray(bytes);
		fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK);
		auto *ready = new QSocketNotifier(fd, QSocketNotifier::Write);
		QObject::connect(ready, &QSocketNotifier::activated, ready, [=] {
			const ssize_t n = left->isEmpty() ? 0 : write(fd, left->constData(), left->size());
			if (n > 0)
				left->remove(0, n);
			if ((n < 0 && errno != EAGAIN) || left->isEmpty()) {
				ready->setEnabled(false);
				close(fd);
				delete left;
				ready->deleteLater();
			}
		});
	}
	void ext_data_control_source_v1_cancelled() override
	{
		destroy();
		delete this;
	}

private:
	QHash<QString, QByteArray> m_data;
};

/* Reads all wanted types of one offer, without ever blocking */
class Transfer : public QObject
{
public:
	Transfer(QSharedPointer<Offer> offer, const QStringList &types, std::function<void(QHash<QString, QByteArray>)> done, QObject *parent)
		: QObject(parent), m_offer(offer), m_left(types), m_done(done)
	{
		m_limit.setSingleShot(true);
		m_limit.setInterval(5000);
		connect(&m_limit, &QTimer::timeout, this, &Transfer::next);
		next();
	}
	~Transfer() override { end(); }

private:
	void end()
	{
		m_limit.stop();
		if (m_ready) {
			m_ready->setEnabled(false);
			m_ready->deleteLater();
			m_ready = nullptr;
			close(m_fd);
		}
	}
	void next()
	{
		end();
		if (m_left.isEmpty()) {
			m_done(m_data);
			deleteLater();
			return;
		}
		m_type = m_left.takeFirst();
		int fds[2];
		if (pipe2(fds, O_CLOEXEC | O_NONBLOCK) < 0) {
			next();
			return;
		}
		m_offer->receive(m_type, fds[1]);
		/* The other side must get our request before we close our copy */
		if (auto *wayland = qGuiApp->nativeInterface<QNativeInterface::QWaylandApplication>())
			wl_display_flush(wayland->display());
		close(fds[1]);
		m_fd = fds[0];
		m_bytes.clear();
		m_ready = new QSocketNotifier(m_fd, QSocketNotifier::Read, this);
		connect(m_ready, &QSocketNotifier::activated, this, &Transfer::read);
		m_limit.start();
	}
	void read()
	{
		char part[65536];
		const ssize_t n = ::read(m_fd, part, sizeof part);
		if (n > 0) {
			m_bytes.append(part, n);
			if (m_bytes.size() <= largest)
				return;
			m_bytes.clear(); // too large to keep
		} else if (n < 0 && errno == EAGAIN) {
			return;
		}
		if (!m_bytes.isEmpty())
			m_data[m_type] = m_bytes;
		next();
	}
	QSharedPointer<Offer> m_offer;
	QStringList m_left;
	std::function<void(QHash<QString, QByteArray>)> m_done;
	QHash<QString, QByteArray> m_data;
	QString m_type;
	QByteArray m_bytes;
	QSocketNotifier *m_ready = nullptr;
	QTimer m_limit;
	int m_fd = -1;
};

class ClipboardLink : public QWaylandClientExtensionTemplate<ClipboardLink>, public QtWayland::ext_data_control_manager_v1
{
	Q_OBJECT
public:
	explicit ClipboardLink(Clipboard *clipboard) : QWaylandClientExtensionTemplate(1), q(clipboard)
	{
		initialize();
		if (isActive() && seat())
			m_device = new Device(get_data_device(seat()), this);
	}
	void put(const QHash<QString, QByteArray> &data)
	{
		if (m_device)
			m_device->set_selection((new Source(create_data_source(), data))->object());
	}

private:
	class Device : public QtWayland::ext_data_control_device_v1
	{
	public:
		Device(struct ::ext_data_control_device_v1 *d, ClipboardLink *l) : QtWayland::ext_data_control_device_v1(d), link(l) {}

	protected:
		void ext_data_control_device_v1_data_offer(struct ::ext_data_control_offer_v1 *id) override
		{
			auto *offer = new Offer(id);
			offers[id] = QSharedPointer<Offer>(offer);
		}
		void ext_data_control_device_v1_selection(struct ::ext_data_control_offer_v1 *id) override
		{
			link->selected(offers.take(id));
		}
		void ext_data_control_device_v1_primary_selection(struct ::ext_data_control_offer_v1 *id) override { offers.remove(id); }

	private:
		ClipboardLink *link;
		QHash<struct ::ext_data_control_offer_v1 *, QSharedPointer<Offer>> offers;
	};

	void selected(const QSharedPointer<Offer> &offer)
	{
		delete m_transfer;
		if (!offer) {
			/* The program that copied has quit: keep its content available */
			if (!q->m_now.data.isEmpty())
				put(q->m_now.data);
			return;
		}
		if (offer->types.contains("application/x-maxos-clipboard"))
			return; // our own
		/* Password managers mark what nobody should remember */
		if (offer->types.contains("x-kde-passwordManagerHint")) {
			q->m_now = {};
			return;
		}
		QStringList wanted;
		for (const QString &t : textTypes)
			if (offer->types.contains(t)) {
				wanted << t;
				break;
			}
		for (const QString &t : keptTypes)
			if (offer->types.contains(t))
				wanted << t;
		if (wanted.isEmpty())
			return;
		m_transfer = new Transfer(offer, wanted, [this](const QHash<QString, QByteArray> &data) { q->received(data); }, this);
	}

	Clipboard *q;
	Device *m_device = nullptr;
	QPointer<Transfer> m_transfer;
};

/* --- The list ---------------------------------------------------------------- */

static QString pinsPath()
{
	return QStandardPaths::writableLocation(QStandardPaths::GenericStateLocation) + "/maxos/clipboard.json";
}

Clipboard *Clipboard::instance()
{
	static Clipboard *clipboard = new Clipboard;
	return clipboard;
}

Clipboard *Clipboard::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

Clipboard::Clipboard()
{
	QFile file(pinsPath());
	if (file.open(QIODevice::ReadOnly)) {
		for (const QJsonValue v : QJsonDocument::fromJson(file.readAll()).array()) {
			Entry e;
			e.text = v.toString();
			e.data[textTypes[0]] = e.text.toUtf8();
			e.pinned = true;
			e.id = m_next++;
			m_entries << e;
		}
	}
}

void Clipboard::start()
{
	if (!m_link)
		m_link = new ClipboardLink(this);
}

int Clipboard::rowCount(const QModelIndex &parent) const
{
	return parent.isValid() ? 0 : m_entries.size();
}

enum { TextRole = Qt::UserRole, PictureRole, PinnedRole, FilesRole, WhenRole };

QHash<int, QByteArray> Clipboard::roleNames() const
{
	return { { TextRole, "text" }, { PictureRole, "picture" }, { PinnedRole, "pinned" }, { FilesRole, "files" }, { WhenRole, "time" } };
}

QVariant Clipboard::data(const QModelIndex &index, int role) const
{
	if (index.row() < 0 || index.row() >= m_entries.size())
		return {};
	const Entry &e = m_entries[index.row()];
	switch (role) {
	case TextRole: return e.text.left(600);
	case PictureRole: return e.picture;
	case PinnedRole: return e.pinned;
	case FilesRole: return e.data.contains("text/uri-list");
	case WhenRole: return e.time;
	}
	return {};
}

void Clipboard::received(const QHash<QString, QByteArray> &data)
{
	Entry e;
	for (auto it = data.begin(); it != data.end(); ++it) {
		if (textTypes.contains(it.key())) {
			QString text = QString::fromUtf8(*it);
			e.text = text;
			e.data[textTypes[0]] = *it;
		} else {
			e.data[it.key()] = *it;
		}
	}
	if (e.data.contains("text/uri-list")) {
		QStringList names;
		for (const QByteArray &line : e.data["text/uri-list"].split('\n'))
			if (!line.trimmed().isEmpty() && !line.startsWith('#'))
				names << QUrl(QString::fromUtf8(line.trimmed())).fileName();
		e.text = names.join(", ");
	} else if (e.data.contains("image/png")) {
		const QImage image = QImage::fromData(e.data["image/png"], "PNG");
		if (image.isNull())
			e.data.remove("image/png");
		else
			e.picture = image.scaled(560, 200, Qt::KeepAspectRatio, Qt::SmoothTransformation);
	}
	if (e.picture.isNull() && e.text.trimmed().isEmpty())
		return;
	e.time = QDateTime::currentDateTime();
	m_now = e;
	if (!Prefs::instance()->get("clipboard.history", true).toBool())
		return;
	for (int i = 0; i < m_entries.size(); i++) {
		if (m_entries[i].data == e.data || (e.picture.isNull() && m_entries[i].picture.isNull() && m_entries[i].text == e.text)) {
			e.pinned = m_entries[i].pinned;
			beginRemoveRows({}, i, i);
			m_entries.removeAt(i);
			endRemoveRows();
			break;
		}
	}
	e.id = m_next++;
	beginInsertRows({}, 0, 0);
	m_entries.prepend(e);
	endInsertRows();
	trim();
	emit countChanged();
}

/* At most 30 entries and 24 MB */
void Clipboard::trim()
{
	qsizetype bytes = 0;
	int kept = 0;
	for (int i = 0; i < m_entries.size(); i++) {
		for (const QByteArray &b : std::as_const(m_entries[i].data))
			bytes += b.size();
		kept++;
		if (!m_entries[i].pinned && i > 0 && (kept > 30 || bytes > 24 * 1024 * 1024)) {
			beginRemoveRows({}, i, i);
			m_entries.removeAt(i--);
			endRemoveRows();
		}
	}
}

void Clipboard::offer(const Entry &entry)
{
	m_now = entry;
	if (m_link)
		m_link->put(entry.data);
}

void Clipboard::putPicture(const QString &file)
{
	QFile picture(file);
	if (!picture.open(QIODevice::ReadOnly) || picture.size() > 64 * 1024 * 1024)
		return;
	start();
	received({ { "image/png", picture.readAll() } });
	offer(m_now);
}

void Clipboard::put(const QString &text)
{
	start();
	const QHash<QString, QByteArray> data { { textTypes[0], text.toUtf8() } };
	received(data);
	offer(m_now);
}

void Clipboard::use(int row)
{
	if (row < 0 || row >= m_entries.size())
		return;
	Entry e = m_entries[row];
	if (row > 0) {
		beginMoveRows({}, row, row, {}, 0);
		m_entries.move(row, 0);
		endMoveRows();
	}
	offer(e);
}

void Clipboard::remove(int row)
{
	if (row < 0 || row >= m_entries.size())
		return;
	beginRemoveRows({}, row, row);
	const bool pinned = m_entries.takeAt(row).pinned;
	endRemoveRows();
	if (pinned)
		savePins();
	emit countChanged();
}

void Clipboard::pin(int row, bool on)
{
	if (row < 0 || row >= m_entries.size())
		return;
	m_entries[row].pinned = on;
	emit dataChanged(index(row), index(row));
	savePins();
}

void Clipboard::savePins() const
{
	QJsonArray list;
	for (const Entry &e : m_entries)
		if (e.pinned && e.picture.isNull())
			list << e.text;
	QDir().mkpath(QFileInfo(pinsPath()).path());
	QSaveFile file(pinsPath());
	if (file.open(QIODevice::WriteOnly)) {
		file.setPermissions(QFile::ReadOwner | QFile::WriteOwner);
		file.write(QJsonDocument(list).toJson());
		file.commit();
	}
}

void Clipboard::clear()
{
	for (int i = m_entries.size() - 1; i >= 0; i--)
		if (!m_entries[i].pinned) {
			beginRemoveRows({}, i, i);
			m_entries.removeAt(i);
			endRemoveRows();
		}
	emit countChanged();
}

QStringList Clipboard::files() const
{
	QStringList out;
	for (const QByteArray &line : m_now.data.value("text/uri-list").split('\n')) {
		const QUrl url(QString::fromUtf8(line.trimmed()));
		if (url.isLocalFile())
			out << url.toLocalFile();
	}
	return out;
}

bool Clipboard::filesMove() const
{
	return m_now.data.value("x-special/gnome-copied-files").startsWith("cut");
}

void Clipboard::putFiles(const QStringList &paths, bool move)
{
	QByteArray uris, special = move ? "cut" : "copy";
	for (const QString &p : paths) {
		const QByteArray uri = QUrl::fromLocalFile(p).toEncoded();
		uris += uri + "\r\n";
		special += "\n" + uri;
	}
	start();
	received({ { "text/uri-list", uris }, { "x-special/gnome-copied-files", special },
		{ textTypes[0], paths.join("\n").toUtf8() } });
	offer(m_now);
}

/* --- Typing ------------------------------------------------------------------- */

Typist *Typist::instance()
{
	static Typist *typist = new Typist;
	return typist;
}

Typist *Typist::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

Typist::Typist() : QWaylandClientExtensionTemplate(1)
{
	initialize();
}

/* A keyboard whose keys carry exactly the characters we need */
static QByteArray keymap(const QStringList &symbols)
{
	QByteArray codes, keys;
	for (int i = 0; i < symbols.size(); i++) {
		codes += "<K" + QByteArray::number(i + 1) + "> = " + QByteArray::number(i + 9) + ";\n";
		keys += "key <K" + QByteArray::number(i + 1) + "> {[" + symbols[i].toLatin1() + "]};\n";
	}
	return "xkb_keymap {\nxkb_keycodes \"maxos\" {\nminimum = 8;\nmaximum = 255;\n" + codes + "};\n"
		"xkb_types \"maxos\" { include \"complete\" };\nxkb_compatibility \"maxos\" { include \"complete\" };\n"
		"xkb_symbols \"maxos\" {\n" + keys + "};\n};\n";
}

/* Each key: number of the symbol, and the modifiers held down */
void Typist::send(const QStringList &symbols, const QList<QPair<int, uint32_t>> &keys)
{
	if (!isActive() || !seat())
		return;
	QtWayland::zwp_virtual_keyboard_v1 keyboard(create_virtual_keyboard(seat()));
	const QByteArray map = keymap(symbols) + '\0';
	const int fd = memfd_create("maxos-keymap", MFD_CLOEXEC);
	if (fd < 0 || write(fd, map.constData(), map.size()) != map.size())
		return;
	keyboard.keymap(1 /* XKB v1 */, fd, map.size());
	close(fd);
	uint32_t time = 0;
	for (const auto &key : keys) {
		if (key.second)
			keyboard.modifiers(key.second, 0, 0, 0);
		keyboard.key(time++, key.first + 1, 1);
		keyboard.key(time++, key.first + 1, 0);
		if (key.second)
			keyboard.modifiers(0, 0, 0, 0);
	}
	if (auto *wayland = qGuiApp->nativeInterface<QNativeInterface::QWaylandApplication>())
		wl_display_roundtrip(wayland->display());
	keyboard.destroy();
}

void Typist::type(const QString &text, int delay)
{
	QTimer::singleShot(delay, this, [this, text] {
		QStringList symbols;
		QList<QPair<int, uint32_t>> keys;
		for (const char32_t c : text.toUcs4()) {
			const QString symbol = c == U'\n' ? QString("Return") : c == U'\t' ? QString("Tab") : "U" + QString::number(c, 16).rightJustified(4, '0').toUpper();
			int at = symbols.indexOf(symbol);
			if (at < 0) {
				if (symbols.size() >= 240) {
					send(symbols, keys);
					symbols.clear();
					keys.clear();
				}
				at = symbols.size();
				symbols << symbol;
			}
			keys << qMakePair(at, 0u);
		}
		send(symbols, keys);
	});
}

void Typist::paste(int delay)
{
	QTimer::singleShot(delay, this, [this] {
		constexpr uint32_t shift = 1, control = 4;
		const AppWindow *window = Windows::instance()->active();
		const QString id = window ? window->windowId().toLower() : QString();
		const bool terminal = id.contains("term") || id == "foot" || id.contains("konsole") || id == "alacritty" || id == "kitty";
		send({ "v" }, { qMakePair(0, terminal ? control | shift : control) });
	});
}

#include "clipboard.moc"
