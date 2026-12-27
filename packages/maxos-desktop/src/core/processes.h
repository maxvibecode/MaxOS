// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QAbstractListModel>
#include <QElapsedTimer>
#include <QHash>
#include <QQuickPaintedItem>
#include <QTimer>
#include <QVariant>
#include "qml.h"

/* What the computer as a whole is doing. Measures only while someone looks. */
class Meter : public QObject
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(bool active MEMBER m_active WRITE setActive NOTIFY activeChanged)
	/* id, kind (cpu, memory, disk, net, gpu), name, detail, value (0 to 1), text,
	   history, history2, top (value at the upper edge), facts (label, value) */
	Q_PROPERTY(QVariantList list READ list NOTIFY sampled)
	Q_PROPERTY(QList<qreal> cores MEMBER m_cores NOTIFY sampled)
	Q_PROPERTY(qreal cpu MEMBER m_cpu NOTIFY sampled)
	Q_PROPERTY(qreal memory MEMBER m_memory NOTIFY sampled)
	Q_PROPERTY(qreal disk MEMBER m_disk NOTIFY sampled) // bytes a second, all drives

public:
	static Meter *instance();
	static Meter *create(QQmlEngine *, QJSEngine *);
	void setActive(bool active);
	QVariantList list() const;

signals:
	void activeChanged();
	void sampled();

private:
	struct Series
	{
		QString id, kind, name, detail, text;
		qreal value = 0, top = 1;
		QList<qreal> history, history2;
		QVariantList facts;
		quint64 last[3] = {};
		bool seen = false, fresh = true;
	};
	Meter();
	void sample();
	void sampleCpu();
	void sampleMemory();
	void sampleDisks(double seconds);
	void sampleNetwork(double seconds);
	void sampleGraphics();
	Series &series(const QString &id, const QString &kind, const QString &name);
	static void push(QList<qreal> &history, qreal value);
	QList<Series> m_series;
	QTimer m_timer;
	QElapsedTimer m_clock;
	QList<qreal> m_cores;
	QList<std::pair<quint64, quint64>> m_coreTimes;
	QString m_temperature;
	qreal m_cpu = 0, m_memory = 0, m_disk = 0;
	bool m_active = false;
};

/* Running programs, together with the helpers they started */
class Processes : public QAbstractListModel
{
	Q_OBJECT
	QML_ELEMENT
	QML_SINGLETON
	Q_PROPERTY(QString sort MEMBER m_sort NOTIFY orderChanged) // name, cpu, memory, disk, gpu
	Q_PROPERTY(bool down MEMBER m_down NOTIFY orderChanged)
	Q_PROPERTY(QString filter MEMBER m_filter NOTIFY orderChanged)
	Q_PROPERTY(bool everything MEMBER m_everything NOTIFY orderChanged) // one row for each process
	Q_PROPERTY(int count READ rowCount NOTIFY sampled)
	Q_PROPERTY(int total MEMBER m_total NOTIFY sampled)
	Q_PROPERTY(int threads MEMBER m_threads NOTIFY sampled)
	Q_PROPERTY(bool hasGraphics MEMBER m_hasGraphics NOTIFY sampled)

public:
	static Processes *instance();
	static Processes *create(QQmlEngine *, QJSEngine *);
	int rowCount(const QModelIndex &parent = {}) const override;
	QVariant data(const QModelIndex &index, int role) const override;
	QHash<int, QByteArray> roleNames() const override;

	Q_INVOKABLE void toggle(const QString &key);
	Q_INVOKABLE void end(const QString &key, bool force = false); // asks nicely first
	Q_INVOKABLE void setPriority(const QString &key, int nice);
	Q_INVOKABLE QVariantMap details(const QString &key) const;

signals:
	void orderChanged();
	void sampled();
	void refused(const QString &name); // it belongs to the system or to someone else

private:
	struct Process
	{
		int pid = 0, parent = 0, threads = 0, nice = 0;
		uint uid = 0;
		QString name, command, exe, user;
		char state = 'S';
		quint64 ticks = 0, started = 0, io = 0, gpuTime = 0;
		qreal cpu = 0, disk = 0, gpu = 0;
		qint64 memory = 0;
		QList<int> gpuFiles;
		bool seen = false;
	};
	struct Row
	{
		QString key, name, icon, app, state, user;
		int pid = 0, count = 1, level = 0, threads = 0;
		bool open = false, isApp = false, section = false;
		qreal cpu = 0, disk = 0, gpu = 0;
		qint64 memory = 0;
	};
	Processes();
	void sample();
	void build();
	QList<int> pids(const QString &key) const;
	QHash<int, Process> m_processes;
	QHash<QString, QList<int>> m_groups;
	QList<Row> m_rows;
	QSet<QString> m_open;
	QElapsedTimer m_clock;
	quint64 m_cpuTicks = 0;
	QString m_sort = "memory", m_filter;
	bool m_down = true, m_everything = false, m_hasGraphics = false;
	int m_total = 0, m_threads = 0, m_round = 0;
};

/* A line that moves along, with a filled area below it */
class Graph : public QQuickPaintedItem
{
	Q_OBJECT
	QML_ELEMENT
	Q_PROPERTY(QList<qreal> values MEMBER m_values NOTIFY changed)
	Q_PROPERTY(QList<qreal> second MEMBER m_second NOTIFY changed)
	Q_PROPERTY(qreal peak MEMBER m_top NOTIFY changed)
	Q_PROPERTY(QColor color MEMBER m_color NOTIFY changed)
	Q_PROPERTY(QColor grid MEMBER m_grid NOTIFY changed)
	Q_PROPERTY(int points MEMBER m_points NOTIFY changed)

public:
	explicit Graph(QQuickItem *parent = nullptr);
	void paint(QPainter *painter) override;

signals:
	void changed();

private:
	QList<qreal> m_values, m_second;
	qreal m_top = 1;
	QColor m_color = Qt::white, m_grid = Qt::transparent;
	int m_points = 60;
};
