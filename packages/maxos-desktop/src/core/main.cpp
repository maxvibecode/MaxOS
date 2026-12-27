// SPDX-License-Identifier: GPL-3.0-or-later
#include "apply.h"
#include "clipboard.h"
#include "consent.h"
#include "display.h"
#include "games.h"
#include "notify.h"
#include "polkit.h"
#include "shelllink.h"
#include "system.h"
#include "theme.h"

#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDBusInterface>
#include <QDBusReply>
#include <QFileInfo>
#include <QFont>
#include <QGuiApplication>
#include <QIcon>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QQuickWindow>
#include <QTimer>
#include <QTranslator>
#include <malloc.h>
#include <wayland-client-core.h>

void prepareWindowPictures();

struct Program
{
	const char *command; // name it is started with
	const char *type; // its QML file
	const char *id; // name of its .desktop file
	bool single; // starting it again shows the running one
	bool wayland; // needs the window manager's extras
};

static const Program programs[] = {
	{ "maxos-shell", "Shell", "org.maxos.Shell", true, true },
	{ "maxos-settings", "Settings", "org.maxos.Settings", true, false },
	{ "maxos-taskmanager", "TaskManager", "org.maxos.TaskManager", true, false },
	{ "maxos-calculator", "Calculator", "org.maxos.Calculator", false, false },
	{ "maxos-store", "Store", "org.maxos.Store", true, false },
	{ "maxos-installer", "Installer", "org.maxos.Installer", true, false },
	{ "maxos-welcome", "Welcome", "org.maxos.Welcome", true, false },
	{ "maxos-windows", "WindowsApps", "org.maxos.WindowsApps", true, false },
	{ "maxos-remote", "RemoteDesktop", "org.maxos.RemoteDesktop", true, false },
	{ "maxos-greeter", "Greeter", "org.maxos.Greeter", false, true },
	{ "maxos-dialog", "Dialog", "org.maxos.Dialog", false, false },
	{ "maxos-lock", "Lock", "org.maxos.Lock", false, true },
	{ "maxos-screenshot", "Screenshot", "org.maxos.Screenshot", true, true },
	{ "maxos-share", "Share", "org.maxos.Share", false, true },
};

/* Lets a second start of a program talk to the first one, and tests ask what it shows */
class Remote : public QObject
{
	Q_OBJECT
	Q_CLASSINFO("D-Bus Interface", "org.maxos.App")
public:
	using QObject::QObject;
	QObject *root = nullptr;
public slots:
	Q_SCRIPTABLE QString Status()
	{
		QVariant answer;
		if (root && root->metaObject()->indexOfMethod("status()") >= 0)
			QMetaObject::invokeMethod(root, "status", Q_RETURN_ARG(QVariant, answer));
		return answer.toString();
	}
	Q_SCRIPTABLE void Open(const QStringList &arguments) { emit opened(arguments); }
signals:
	void opened(const QStringList &arguments);
};

/* Without a desktop to talk to, Qt would end the program as if it had crashed */
static bool desktopIsThere()
{
	const QByteArray platform = qgetenv("QT_QPA_PLATFORM");
	if (!platform.isEmpty() && !platform.startsWith("wayland"))
		return true;
	wl_display *display = wl_display_connect(nullptr);
	if (display)
		wl_display_disconnect(display);
	return display || !qEnvironmentVariableIsEmpty("DISPLAY");
}

int main(int argc, char **argv)
{
	QString name = QFileInfo(QString::fromLocal8Bit(argv[0])).fileName();
	int first = 1;
	if (argc > 1 && name == "maxos-desktop")
		name = "maxos-" + QString::fromLocal8Bit(argv[first++]);
	if (name == "maxos-defaults" && argc > first) {
		QCoreApplication app(argc, argv);
		return SystemLook::writeDefaults(QString::fromLocal8Bit(argv[first])) ? 0 : 1;
	}
	const Program *program = nullptr;
	for (const Program &p : programs)
		if (name == p.command)
			program = &p;
	if (!program) {
		fprintf(stderr, "Unknown program: %s\n", qPrintable(name));
		return 1;
	}
	QStringList arguments;
	for (int i = first; i < argc; i++)
		arguments << QString::fromLocal8Bit(argv[i]);

	const bool shell = !qstrcmp(program->command, "maxos-shell");
	if (!desktopIsThere()) {
		/* The shell is started again when it loses the window manager, but at the end of a session
		   there is nothing left to do */
		if (shell)
			return 0;
		fprintf(stderr, "%s needs the MaxOS desktop, which isn't running here.\n", program->command);
		return 1;
	}

	/*
	 * The window manager does blur, shadows and motion. What is left for us are
	 * flat shapes and text, and drawing those with the processor takes about
	 * 60 MB less memory than loading a graphics driver into every program.
	 */
	if (qEnvironmentVariableIsEmpty("QT_QUICK_BACKEND"))
		qputenv("QT_QUICK_BACKEND", "software");
	qputenv("QT_WAYLAND_DISABLE_WINDOWDECORATION", "1");
	qputenv("QML_DISABLE_DISTANCEFIELD", "1");
	/* Qt asks for a color picker at every start, which would start the portal programs */
	qputenv("QT_NO_XDG_DESKTOP_PORTAL", "1");
	/* One pool for all threads, and give memory back early */
	mallopt(M_ARENA_MAX, 2);
	mallopt(M_TRIM_THRESHOLD, 128 * 1024);
	mallopt(M_MMAP_THRESHOLD, 64 * 1024);

	QGuiApplication::setDesktopFileName(program->id);
	QGuiApplication::setApplicationName(program->command);
	QGuiApplication::setApplicationVersion("1.0.0");
	/* The shell, the lock screen and the sign-in screen outlive their windows, for
	   example while no display is connected */
	QGuiApplication::setQuitOnLastWindowClosed(!program->wayland);
	QQuickWindow::setDefaultAlphaBuffer(true);
	QQuickWindow::setTextRenderType(QQuickWindow::NativeTextRendering);
	QGuiApplication app(argc, argv);
	QTranslator texts;
	if (texts.load(":/i18n/en.qm"))
		QCoreApplication::installTranslator(&texts);

	Remote remote;
	if (program->single && QDBusConnection::sessionBus().isConnected()) {
		auto bus = QDBusConnection::sessionBus();
		if (shell && !arguments.isEmpty() && !bus.interface()->isServiceRegistered(program->id)) {
			fprintf(stderr, "The taskbar and the Start menu aren't running.\n");
			return 1;
		}
		if (!bus.registerService(program->id)) {
			QDBusInterface running(program->id, "/", "org.maxos.App", bus);
			running.call("Open", arguments);
			return 0;
		}
		bus.registerObject("/", &remote, QDBusConnection::ExportScriptableSlots);
	}

	QFont font(Theme::instance()->font());
	font.setPixelSize(Theme::instance()->fontSize());
	QGuiApplication::setFont(font);

	if (shell || !qstrcmp(program->command, "maxos-screenshot") || !qstrcmp(program->command, "maxos-share"))
		prepareWindowPictures();
	if (shell || !qstrcmp(program->command, "maxos-lock") || !qstrcmp(program->command, "maxos-greeter")) // these show the keyboard layout
		ShellLink::instance()->listen();
	if (shell) {
		Displays::instance()->manage();
		Notifications::instance()->start();
		Clipboard::instance()->start();
		NightLight::instance()->start();
		Idle::instance()->start();
		Awake::instance()->start();
		Games::instance()->start();
		Session::instance()->manage();
		AuthAgent::instance()->start();
		Consent::instance()->start();
		SystemLook::instance()->start();
	}

	QQmlApplicationEngine engine;
	engine.rootContext()->setContextProperty("startArguments", arguments);
	QObject::connect(&engine, &QQmlApplicationEngine::objectCreationFailed, &app, [] { QCoreApplication::exit(1); },
		Qt::QueuedConnection);
	/* QCoreApplication::quit asks every window, and panels never close. This just ends the program. */
	QObject::connect(&engine, &QQmlApplicationEngine::quit, &app, [] { QCoreApplication::exit(0); });
	engine.loadFromModule("MaxOS", program->type);
	if (engine.rootObjects().isEmpty())
		return 1;
	QObject *root = engine.rootObjects().first();
	remote.root = root;
	QObject::connect(&remote, &Remote::opened, root, [root](const QStringList &args) {
		if (root->metaObject()->indexOfMethod("opened(QVariant)") >= 0)
			QMetaObject::invokeMethod(root, "opened", Q_ARG(QVariant, args));
		if (auto *window = qobject_cast<QQuickWindow *>(root)) {
			window->show();
			bringForward(window);
		}
	});
	/* Loading leaves a lot of short-lived memory behind */
	QTimer::singleShot(4000, &app, [&engine] {
		engine.collectGarbage();
		malloc_trim(0);
	});
	return app.exec();
}

#include "main.moc"
