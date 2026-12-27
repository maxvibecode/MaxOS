// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QAbstractListModel>
#include <QVariantList>
#include "qml.h"

/*
 * A list whose rows stay when it is renewed: Rows { key: "name"; list: Network.networks }
 * A plain list as a model makes every row anew at each change. A half-typed password, a slider
 * that is being dragged or a pressed button would be gone, just because a signal got weaker.
 */
class Rows : public QAbstractListModel
{
	Q_OBJECT
	QML_ELEMENT
	Q_PROPERTY(QString key MEMBER m_key) // what tells the rows apart
	Q_PROPERTY(QVariantList list READ list WRITE setList NOTIFY listChanged)

public:
	using QAbstractListModel::QAbstractListModel;
	QVariantList list() const { return m_rows; }
	void setList(const QVariantList &rows);
	int rowCount(const QModelIndex &parent = {}) const override { return parent.isValid() ? 0 : m_rows.size(); }
	QVariant data(const QModelIndex &index, int) const override { return m_rows.value(index.row()); }
	/* The only role, so delegates have it as modelData, the same as with a plain list */
	QHash<int, QByteArray> roleNames() const override { return { { Qt::UserRole, "row" } }; }

signals:
	void listChanged();

private:
	QVariant name(const QVariant &row) const { return row.toMap().value(m_key); }
	QString m_key;
	QVariantList m_rows;
};
