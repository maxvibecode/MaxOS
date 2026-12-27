// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include "qml.h"

#include <QAbstractListModel>
#include <QFileSystemWatcher>
#include <QImage>
#include <QPoint>
#include <QPointer>
#include <QProcess>
#include <QQmlParserStatus>
#include <QQuickItem>
#include <QTimer>
#include <QWindow>

/*
 * Prepares the desktop picture: scaled once into a file with its pixels. That file is
 * mapped into memory, so the system can take the memory back whenever a program needs it.
 */
class Paper : public QObject
{
	Q_OBJECT

public:
	using QObject::QObject;
	void want(const QString &source, const QString &mode, const QColor &color, int blur, const QSize &size);
	/* Shows the picture again, for a surface that lost it */
	void again() { m_shown.clear(); }
	/* Too bright on the left side, where the icons are, for white text */
	bool bright() const { return m_bright; }

signals:
	/* PATH is the file with these pixels; without one they are only in memory */
	void ready(const QImage &image, const QString &path);

private:
	void show(const QImage &image, const QString &path);
	QString m_shown;
	bool m_bright = false, m_any = false;
};

/* The desktop picture as a part of a window: lock screen, sign-in screen, Welcome */
class Wallpaper : public QQuickItem
{
	Q_OBJECT
	QML_ELEMENT
	Q_PROPERTY(QString source MEMBER m_source WRITE setSource NOTIFY changed)
	Q_PROPERTY(QString mode MEMBER m_mode WRITE setMode NOTIFY changed) // fill, fit, stretch, center, tile
	Q_PROPERTY(QColor color MEMBER m_color NOTIFY changed)
	/* Softens the picture, for the lock screen */
	Q_PROPERTY(int blur MEMBER m_blur NOTIFY changed)

public:
	explicit Wallpaper(QQuickItem *parent = nullptr);
	void setSource(const QString &source);
	void setMode(const QString &mode);
	/* Path of a wallpaper by name or by path */
	static QString find(const QString &name);
	static QImage scaled(const QString &file, const QSize &size, const QString &mode, const QColor &color);

signals:
	void changed();

protected:
	QSGNode *updatePaintNode(QSGNode *node, UpdatePaintNodeData *) override;
	void geometryChange(const QRectF &geometry, const QRectF &old) override;
	void itemChange(ItemChange change, const ItemChangeData &data) override;
	void componentComplete() override;

private:
	void load();
	Paper m_paper;
	QString m_source, m_mode = "fill";
	QColor m_color = Qt::black;
	QImage m_image;
	int m_blur = 0;
	QTimer m_load;
	bool m_dirty = false;
};

/*
 * The wallpaper of one display as a surface of its own, below the icons. It also gets the
 * clicks on empty places. The window manager reads the picture straight from the prepared
 * file, where a normal window would hold three copies of it in memory.
 */
class Backdrop : public QWindow, public QQmlParserStatus
{
	Q_OBJECT
	QML_ELEMENT
	Q_INTERFACES(QQmlParserStatus)
	Q_PROPERTY(QScreen *display READ screen WRITE setDisplay NOTIFY screenChanged)
	Q_PROPERTY(QString source MEMBER m_source NOTIFY changed)
	Q_PROPERTY(QString mode MEMBER m_mode NOTIFY changed)
	Q_PROPERTY(QColor color MEMBER m_color NOTIFY changed)
	Q_PROPERTY(bool bright READ bright NOTIFY brightChanged)
	/* The first picture has been handed over */
	Q_PROPERTY(bool drawn MEMBER m_drawn NOTIFY drawnChanged)
	/* Gets the keys that are pressed after a click on the wallpaper */
	Q_PROPERTY(QQuickItem *keys MEMBER m_keys NOTIFY changed)

public:
	explicit Backdrop(QWindow *parent = nullptr);
	bool bright() const { return m_paper.bright(); }
	void setDisplay(QScreen *screen);
	void classBegin() override {}
	void componentComplete() override;

signals:
	void changed();
	void brightChanged();
	void drawnChanged();
	/* All in the coordinates of the display */
	void pressed(qreal x, qreal y, int button);
	void moved(qreal x, qreal y);
	void released(qreal x, qreal y, int button);
	void dropped(const QStringList &paths, bool move);

protected:
	bool event(QEvent *event) override;

private:
	void load();
	void attach(const QImage &image, const QString &path);
	Paper m_paper;
	QPointer<QQuickItem> m_keys;
	QString m_source, m_mode = "fill";
	QColor m_color = Qt::black;
	QTimer m_load;
	bool m_complete = false, m_drawn = false, m_bright = false;
};

/* Files on the desktop, each with its place in the grid */
class DesktopFiles : public QAbstractListModel
{
	Q_OBJECT
	QML_ELEMENT
	Q_PROPERTY(int count READ rowCount NOTIFY countChanged)
	Q_PROPERTY(int rows MEMBER m_rows WRITE setRows NOTIFY rowsChanged)
	Q_PROPERTY(int columns MEMBER m_columns WRITE setColumns NOTIFY rowsChanged)
	/* The part of the grid with something in it, from the top left */
	Q_PROPERTY(QSize used MEMBER m_used NOTIFY usedChanged)

public:
	explicit DesktopFiles(QObject *parent = nullptr);
	int rowCount(const QModelIndex &parent = {}) const override;
	QVariant data(const QModelIndex &index, int role) const override;
	QHash<int, QByteArray> roleNames() const override;
	void setRows(int rows);
	void setColumns(int columns);

	Q_INVOKABLE void place(int row, int cellX, int cellY);
	Q_INVOKABLE void arrange(const QString &by); // name, type or time
	Q_INVOKABLE void open(int row);
	Q_INVOKABLE bool rename(int row, const QString &name);
	Q_INVOKABLE QStringList paths(const QList<int> &rows) const;
	Q_INVOKABLE void trash(const QStringList &paths);
	Q_INVOKABLE int create(const QString &kind); // folder or text; returns its row
	Q_INVOKABLE void bring(const QStringList &paths, bool move); // copy or move files here
	Q_INVOKABLE void give(const QStringList &paths, int row, bool move); // into a folder or the trash
	Q_INVOKABLE void emptyTrash();
	/* Tells the start of the system that the desktop is there */
	Q_INVOKABLE static void ready();
	Q_INVOKABLE static QString folder();

signals:
	void countChanged();
	void rowsChanged();
	void usedChanged();
	void failed(const QString &reason);

private:
	struct Entry
	{
		QString path, name, icon, app, picture;
		bool dir = false, link = false, special = false;
		qint64 time = 0;
		QPoint cell { -1, -1 };
	};
	void scan();
	void settle();
	void measure();
	void save() const;
	void queue(const QStringList &paths, bool move, const QString &to);
	void bringNext();
	struct Way
	{
		QString from, to;
		bool move;
	};
	QList<Way> m_queue;
	QList<Entry> m_entries;
	QHash<QString, QPoint> m_saved;
	QFileSystemWatcher m_watcher;
	QTimer m_scan;
	int m_rows = 0, m_columns = 0;
	QSize m_used;
};
