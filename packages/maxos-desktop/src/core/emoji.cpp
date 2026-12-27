// SPDX-License-Identifier: GPL-3.0-or-later
#include "emoji.h"
#include "theme.h"

#include <QFile>

QVariantList Emoji::find(int group, const QString &words) const
{
	QVariantList out;
	QFile file(Theme::dataDir() + "/emoji.txt");
	if (!file.open(QIODevice::ReadOnly))
		return out;
	const QStringList wanted = words.toLower().split(' ', Qt::SkipEmptyParts);
	while (!file.atEnd()) {
		/* group, tab, emoji, tab, name */
		const QList<QByteArray> part = file.readLine().trimmed().split('\t');
		if (part.size() < 3 || (group >= 0 && part[0].toInt() != group))
			continue;
		const QString name = QString::fromUtf8(part[2]);
		bool fits = true;
		for (const QString &w : wanted)
			fits &= name.contains(w);
		if (fits)
			out << QVariantMap { { "text", QString::fromUtf8(part[1]) }, { "name", name } };
	}
	return out;
}
