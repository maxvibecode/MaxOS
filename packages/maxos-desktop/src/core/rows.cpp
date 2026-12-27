// SPDX-License-Identifier: GPL-3.0-or-later
#include "rows.h"

#include <algorithm>

void Rows::setList(const QVariantList &rows)
{
	if (rows == m_rows)
		return;
	for (int i = m_rows.size() - 1; i >= 0; i--)
		if (std::none_of(rows.begin(), rows.end(), [&](const QVariant &row) { return name(row) == name(m_rows[i]); })) {
			beginRemoveRows({}, i, i);
			m_rows.removeAt(i);
			endRemoveRows();
		}
	for (int i = 0; i < rows.size(); i++) {
		int old = i;
		while (old < m_rows.size() && name(m_rows[old]) != name(rows[i]))
			old++;
		if (old == m_rows.size()) {
			beginInsertRows({}, i, i);
			m_rows.insert(i, rows[i]);
			endInsertRows();
			continue;
		}
		if (old != i) {
			beginMoveRows({}, old, old, {}, i);
			m_rows.move(old, i);
			endMoveRows();
		}
		if (m_rows[i] != rows[i]) {
			m_rows[i] = rows[i];
			emit dataChanged(index(i), index(i));
		}
	}
	/* Rows with the same name twice */
	if (m_rows.size() > rows.size()) {
		beginRemoveRows({}, rows.size(), m_rows.size() - 1);
		m_rows.resize(rows.size());
		endRemoveRows();
	}
	emit listChanged();
}
