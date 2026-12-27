// SPDX-License-Identifier: GPL-3.0-or-later
#include "drives.h"

#include <QDir>
#include <QFileInfo>
#include <QImageReader>
#include <QLocale>
#include <QRegularExpression>
#include <QSet>
#include <QStandardPaths>
#include <QStorageInfo>
#include <grp.h>
#include <pwd.h>
#include <unistd.h>

Drives *Drives::create(QQmlEngine *, QJSEngine *)
{
	return new Drives;
}

QString Drives::size(double bytes)
{
	const char *units[] = { "B", "KB", "MB", "GB", "TB", "PB" };
	int unit = 0;
	while (bytes >= 1000 && unit < 5) {
		bytes /= 1024;
		unit++;
	}
	return QLocale().toString(bytes, 'f', bytes < 10 && unit > 1 ? 1 : 0) + " " + units[unit];
}

static QString sysText(const QString &path)
{
	QFile file(path);
	return file.open(QIODevice::ReadOnly) ? QString::fromUtf8(file.readAll()).trimmed() : QString();
}

QVariantList Drives::list() const
{
	QVariantList out;
	QSet<QString> seen;
	static const QSet<QByteArray> real { "btrfs", "ext4", "ext3", "ext2", "xfs", "f2fs", "vfat", "exfat", "ntfs", "ntfs3", "fuseblk", "ntfsplus",
		"hfsplus", "udf", "iso9660", "cifs", "smb3", "nfs", "nfs4", "fuse.sshfs" };
	for (const QStorageInfo &s : QStorageInfo::mountedVolumes()) {
		const QString device = QString::fromLocal8Bit(s.device()), path = s.rootPath();
		if (!s.isValid() || !real.contains(s.fileSystemType()) || seen.contains(device) || path.startsWith("/boot") || path.startsWith("/run/live")
			|| path.startsWith("/usr/lib") || path.startsWith("/mnt/wslg") || path.startsWith("/snap"))
			continue;
		seen << device;
		const bool system = path == "/";
		QString disk = QFileInfo(device).canonicalFilePath().section('/', -1);
		/* An encrypted drive is a layer above the real one */
		for (int i = 0; i < 4 && QDir("/sys/class/block/" + disk + "/slaves").exists(); i++) {
			const QStringList below = QDir("/sys/class/block/" + disk + "/slaves").entryList(QDir::Dirs | QDir::NoDotAndDotDot);
			if (below.isEmpty())
				break;
			disk = below.first();
		}
		QString whole = disk;
		if (QFileInfo::exists("/sys/class/block/" + disk + "/partition"))
			whole = QFileInfo(QFileInfo("/sys/class/block/" + disk).canonicalFilePath()).dir().dirName();
		const QString model = sysText("/sys/class/block/" + whole + "/device/model");
		QString name = s.name();
		if (system || name.isEmpty())
			name = system ? tr("MaxOS") : path.section('/', -1);
		out << QVariantMap { { "path", path }, { "name", name }, { "device", "/dev/" + disk }, { "model", model }, { "type", QString::fromLatin1(s.fileSystemType()) },
			{ "total", double(s.bytesTotal()) }, { "free", double(s.bytesAvailable()) }, { "system", system },
			{ "removable", sysText("/sys/class/block/" + whole + "/removable") == "1" || path.startsWith("/media") || path.startsWith("/run/media") } };
	}
	return out;
}

People *People::create(QQmlEngine *, QJSEngine *)
{
	return new People;
}

QVariantList People::list() const
{
	QVariantList out;
	QStringList admins;
	if (const group *g = getgrnam("sudo"))
		for (char **m = g->gr_mem; *m; m++)
			admins << QString::fromLocal8Bit(*m);
	setpwent();
	while (const passwd *p = getpwent()) {
		if (p->pw_uid < 1000 || p->pw_uid > 60000)
			continue;
		const QString name = QString::fromLocal8Bit(p->pw_name);
		QString picture;
		for (const QString &f : { QStringLiteral("/var/lib/maxos/faces/") + name, QString::fromLocal8Bit(p->pw_dir) + "/.face" })
			if (picture.isEmpty() && QFileInfo(f).isReadable())
				picture = f;
		const QString full = QString::fromUtf8(p->pw_gecos).section(',', 0, 0);
		out << QVariantMap { { "name", name }, { "fullName", full.isEmpty() ? name : full }, { "admin", admins.contains(name) }, { "picture", picture },
			{ "me", p->pw_uid == getuid() }, { "uid", int(p->pw_uid) } };
	}
	endpwent();
	return out;
}

QString People::shortName(const QString &fullName)
{
	QString s = fullName.section(' ', 0, 0).toLower().normalized(QString::NormalizationForm_KD);
	s.remove(QRegularExpression("[^a-z0-9_-]")).remove(QRegularExpression("^[^a-z]+"));
	return s.left(31);
}

QString People::squarePicture(const QString &file)
{
	QImageReader reader(file);
	reader.setAutoTransform(true);
	const QImage image = reader.read();
	if (image.isNull())
		return {};
	const int side = qMin(image.width(), image.height());
	const QImage square = image.copy((image.width() - side) / 2, (image.height() - side) / 2, side, side)
		.scaled(256, 256, Qt::IgnoreAspectRatio, Qt::SmoothTransformation);
	const QString dir = QStandardPaths::writableLocation(QStandardPaths::RuntimeLocation);
	const QString out = (dir.isEmpty() ? QDir::tempPath() : dir) + "/maxos-face.png";
	return square.save(out, "PNG") ? out : QString();
}
