// SPDX-License-Identifier: GPL-3.0-or-later
#include "system.h"

#include <PulseAudioQt/Client>
#include <PulseAudioQt/Context>
#include <PulseAudioQt/Server>
#include <PulseAudioQt/Sink>
#include <PulseAudioQt/SinkInput>
#include <PulseAudioQt/Source>
#include <PulseAudioQt/SourceOutput>
#include <QQmlEngine>

using namespace PulseAudioQt;

Audio *Audio::instance()
{
	static Audio *audio = new Audio;
	return audio;
}

Audio *Audio::create(QQmlEngine *, QJSEngine *)
{
	QQmlEngine::setObjectOwnership(instance(), QQmlEngine::CppOwnership);
	return instance();
}

Audio::Audio()
{
	Context::setApplicationId("org.maxos.Shell");
	m_context = Context::instance();
	m_changed.setSingleShot(true);
	m_changed.setInterval(10);
	connect(&m_changed, &QTimer::timeout, this, &Audio::changed);
	auto later = [this] { m_changed.start(); };
	connect(m_context->server(), &Server::defaultSinkChanged, this, later);
	connect(m_context->server(), &Server::defaultSourceChanged, this, later);
	connect(m_context, &Context::sinkAdded, this, [this](Sink *s) { watch(s); });
	connect(m_context, &Context::sourceAdded, this, [this](Source *s) { watch(s); });
	connect(m_context, &Context::sinkInputAdded, this, [this](SinkInput *s) { watch(s); });
	connect(m_context, &Context::sinkRemoved, this, later);
	connect(m_context, &Context::sourceRemoved, this, later);
	connect(m_context, &Context::sinkInputRemoved, this, later);
	connect(m_context, &Context::sourceOutputAdded, this, later);
	connect(m_context, &Context::sourceOutputRemoved, this, later);
	for (Sink *s : m_context->sinks())
		watch(s);
	for (Source *s : m_context->sources())
		watch(s);
	for (SinkInput *s : m_context->sinkInputs())
		watch(s);
}

void Audio::watch(VolumeObject *object)
{
	connect(object, &VolumeObject::volumeChanged, &m_changed, qOverload<>(&QTimer::start));
	connect(object, &VolumeObject::mutedChanged, &m_changed, qOverload<>(&QTimer::start));
	m_changed.start();
}

static int percent(const VolumeObject *o)
{
	return o ? qRound(100.0 * o->volume() / normalVolume()) : 0;
}

static void setPercent(VolumeObject *o, int value)
{
	if (!o)
		return;
	o->setVolume(qint64(qBound(0, value, 150)) * normalVolume() / 100);
	if (value > 0 && o->isMuted())
		o->setMuted(false);
}

Sink *Audio::sink() const { return m_context->server()->defaultSink(); }
Source *Audio::source() const { return m_context->server()->defaultSource(); }
int Audio::volume() const { return percent(sink()); }
void Audio::setVolume(int value) { setPercent(sink(), value); }
bool Audio::muted() const { return sink() && sink()->isMuted(); }
void Audio::setMuted(bool muted) { if (sink()) sink()->setMuted(muted); }
int Audio::micVolume() const { return percent(source()); }
void Audio::setMicVolume(int value) { setPercent(source(), value); }
bool Audio::micMuted() const { return source() && source()->isMuted(); }
void Audio::setMicMuted(bool muted) { if (source()) source()->setMuted(muted); }

bool Audio::micInUse() const
{
	for (const SourceOutput *o : m_context->sourceOutputs())
		if (!o->isVirtualStream() && !o->name().contains("peak", Qt::CaseInsensitive))
			return true;
	return false;
}

QString Audio::monitor() const
{
	return sink() ? sink()->name() + ".monitor" : QString();
}

QVariantList Audio::outputs() const
{
	QVariantList list;
	for (const Sink *s : m_context->sinks())
		list << QVariantMap { { "index", s->index() }, { "name", s->description() }, { "active", s == sink() },
			{ "icon", s->formFactor() } };
	return list;
}

QVariantList Audio::inputs() const
{
	QVariantList list;
	for (const Source *s : m_context->sources()) {
		if (s->name().endsWith(".monitor"))
			continue;
		list << QVariantMap { { "index", s->index() }, { "name", s->description() }, { "active", s == source() } };
	}
	return list;
}

QVariantList Audio::streams() const
{
	QVariantList list;
	for (const SinkInput *s : m_context->sinkInputs()) {
		if (s->isVirtualStream())
			continue;
		const QVariantMap p = s->client() ? s->client()->properties() : QVariantMap();
		QString name = p.value("application.name").toString();
		if (name.isEmpty())
			name = s->client() ? s->client()->name() : s->name();
		QString icon = p.value("application.icon_name").toString();
		if (icon.isEmpty())
			icon = p.value("application.process.binary").toString();
		list << QVariantMap { { "index", s->index() }, { "name", name }, { "icon", icon }, { "volume", percent(s) },
			{ "muted", s->isMuted() } };
	}
	return list;
}

void Audio::setOutput(int index)
{
	for (Sink *s : m_context->sinks())
		if (int(s->index()) == index)
			m_context->server()->setDefaultSink(s);
}

void Audio::setInput(int index)
{
	for (Source *s : m_context->sources())
		if (int(s->index()) == index)
			m_context->server()->setDefaultSource(s);
}

void Audio::setStreamVolume(int index, int value)
{
	for (SinkInput *s : m_context->sinkInputs())
		if (int(s->index()) == index)
			setPercent(s, value);
}

void Audio::setStreamMuted(int index, bool muted)
{
	for (SinkInput *s : m_context->sinkInputs())
		if (int(s->index()) == index)
			s->setMuted(muted);
}
