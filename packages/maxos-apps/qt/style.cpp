// SPDX-License-Identifier: GPL-3.0-or-later
/* The MaxOS look for programs made with Qt widgets */
#include "theme.h"

#include <QAbstractItemView>
#include <QAbstractScrollArea>
#include <QApplication>
#include <QComboBox>
#include <QDialog>
#include <QDialogButtonBox>
#include <QDockWidget>
#include <QHeaderView>
#include <QInputDevice>
#include <QLineEdit>
#include <QMainWindow>
#include <QMenu>
#include <QMenuBar>
#include <QPainter>
#include <QPainterPath>
#include <QPaintEvent>
#include <QPersistentModelIndex>
#include <QPointer>
#include <QProxyStyle>
#include <QPushButton>
#include <QScrollArea>
#include <QScrollBar>
#include <QScroller>
#include <QSpinBox>
#include <QStatusBar>
#include <QStyleFactory>
#include <QStyleOption>
#include <QStylePlugin>
#include <QTabBar>
#include <QTimer>
#include <QToolBar>
#include <QToolButton>

enum Way { Up, Down, Left, Right };

/* A phone in the list of places in Files: the first click connects it, but its folder is only known a moment
   after Files has asked for it, so nothing would open before a second click. This does the second click. */
class FirstClick : public QObject
{
	Q_OBJECT
public:
	explicit FirstClick(QAbstractItemView *view) : QObject(view), m_view(view)
	{
		connect(view, &QAbstractItemView::pressed, this, [this] { m_opened = false; });
		connect(view, &QAbstractItemView::clicked, this, &FirstClick::clicked);
		connect(view, SIGNAL(chdirRequested(int,Fm::FilePath)), this, SLOT(opened()));
		connect(&m_look, &QTimer::timeout, this, &FirstClick::look);
		m_look.setInterval(200);
	}

private slots:
	void opened()
	{
		m_opened = true;
		m_look.stop();
	}

private:
	/* What is connected has a button to eject it in the second column */
	bool connected() const { return !m_item.sibling(m_item.row(), 1).data(Qt::DecorationRole).value<QIcon>().isNull(); }
	void clicked(const QModelIndex &item)
	{
		m_look.stop();
		m_item = item;
		m_looks = 0;
		m_seen = false;
		if (!m_opened && item.column() == 0 && item.parent().isValid() && !connected())
			m_look.start();
	}
	void look()
	{
		if (!m_item.isValid() || ++m_looks > 300) {
			m_look.stop();
		} else if (connected() && m_seen) {
			m_look.stop();
			emit m_view->clicked(m_item);
		} else {
			m_seen = connected(); // Files gets one more moment to go there by itself
		}
	}

	QAbstractItemView *m_view;
	QPersistentModelIndex m_item;
	QTimer m_look;
	int m_looks = 0;
	bool m_opened = false, m_seen = false;
};

/* Pasting a file where it already is: Files says that it can't overwrite itself and asks for another name.
   People expect "Name - Copy" beside it, and nothing at all when they had cut the file. */
class PasteBeside : public QObject
{
	Q_OBJECT
public:
	explicit PasteBeside(QDialog *dialog) : QObject(dialog) { dialog->installEventFilter(this); }

protected:
	bool eventFilter(QObject *o, QEvent *e) override
	{
		if (e->type() == QEvent::Show && !m_seen) { // comes before the window is on the display
			m_seen = true;
			answer(static_cast<QDialog *>(o));
		}
		return false;
	}

private:
	static void answer(QDialog *dialog)
	{
		static QPointer<QObject> operation; // the copying that asks, and what we told it
		static QString original, given;
		static int number;
		auto *name = dialog->findChild<QLineEdit *>(QStringLiteral("fileName"));
		auto *box = dialog->findChild<QDialogButtonBox *>();
		QAbstractButton *overwrite = box ? box->button(QDialogButtonBox::Ok) : nullptr, *skip = box ? box->button(QDialogButtonBox::Ignore) : nullptr;
		if (!name || !overwrite || !skip || !dialog->parentWidget())
			return;
		const bool itself = !overwrite->isEnabled();
		if (itself) {
			operation = dialog->parent();
			original = name->text();
			number = 1;
		} else if (operation == dialog->parent() && name->text() == given) {
			number++; // there is a "Name - Copy" already
		} else {
			return;
		}
		QAbstractButton *press = skip;
		if (dialog->parentWidget()->windowTitle() != QCoreApplication::translate("Fm::FileOperationDialog", "Move files")) {
			press = nullptr;
			for (QAbstractButton *b : box->buttons())
				if (box->buttonRole(b) == QDialogButtonBox::ActionRole)
					press = b;
			int end = original.lastIndexOf('.');
			if (end > 4 && original.left(end).endsWith(QLatin1String(".tar")))
				end -= 4;
			if (end <= 0)
				end = original.size();
			given = original.left(end) + tr(" - Copy") + (number > 1 ? QStringLiteral(" (%1)").arg(number) : QString()) + original.mid(end);
		}
		if (!press)
			return;
		dialog->setAttribute(Qt::WA_DontShowOnScreen);
		QTimer::singleShot(0, dialog, [name, press, skip] {
			if (press != skip)
				name->setText(given);
			press->click();
		});
	}

	bool m_seen = false;
};

class MaxStyle : public QProxyStyle
{
	Q_OBJECT
public:
	MaxStyle() : QProxyStyle(QStyleFactory::create("Fusion"))
	{
		setObjectName("maxos");
		connect(Theme::instance(), &Theme::changed, this, [] {
			for (QWidget *w : QApplication::topLevelWidgets())
				w->update();
		});
	}

	static const Theme *look() { return Theme::instance(); }

	/* --- Drawing helpers --- */
	static void box(QPainter *p, const QRectF &r, qreal radius, const QBrush &fill, const QColor &edge = Qt::transparent)
	{
		p->save();
		p->setRenderHint(QPainter::Antialiasing);
		p->setBrush(fill);
		p->setPen(edge.alpha() ? QPen(edge, 1) : QPen(Qt::NoPen));
		p->drawRoundedRect(edge.alpha() ? r.adjusted(0.5, 0.5, -0.5, -0.5) : r, radius, radius);
		p->restore();
	}
	static void chevron(QPainter *p, const QRectF &r, Way way, const QColor &color, qreal size = 4)
	{
		p->save();
		p->setRenderHint(QPainter::Antialiasing);
		p->setPen(QPen(color, 1.5, Qt::SolidLine, Qt::RoundCap, Qt::RoundJoin));
		p->translate(r.center() + QPointF(0.5, 0.5));
		p->rotate(way == Down ? 0 : way == Left ? 90 : way == Up ? 180 : 270);
		p->drawPolyline(QPolygonF { QPointF(-size, -size / 2), QPointF(0, size / 2), QPointF(size, -size / 2) });
		p->restore();
	}
	static QColor text(const QStyleOption *o) { return o->state & State_Enabled ? look()->text() : look()->textFaint(); }
	static QColor dim(const QStyleOption *o) { return o->state & State_Enabled ? look()->textDim() : look()->textFaint(); }
	static bool main(const QStyleOption *o)
	{
		const auto *b = qstyleoption_cast<const QStyleOptionButton *>(o);
		return b && (b->features & QStyleOptionButton::DefaultButton) && (o->state & State_Enabled);
	}
	static bool glassWindow(const QWidget *w)
	{
		const QWidget *top = w ? w->window() : nullptr;
		return top && top->testAttribute(Qt::WA_TranslucentBackground) && !top->inherits("QMenu");
	}

	/* A finger moves lists and pages, as on a phone. The mouse selects and drags as always. */
	static void byFinger(QAbstractScrollArea *area)
	{
		const auto devices = QInputDevice::devices();
		if (std::none_of(devices.begin(), devices.end(), [](const QInputDevice *d) { return d->type() == QInputDevice::DeviceType::TouchScreen; }))
			return;
		if (auto *list = qobject_cast<QAbstractItemView *>(area)) {
			list->setVerticalScrollMode(QAbstractItemView::ScrollPerPixel);
			list->setHorizontalScrollMode(QAbstractItemView::ScrollPerPixel);
		}
		QScroller::grabGesture(area->viewport(), QScroller::TouchGesture);
		QScroller *scroller = QScroller::scroller(area->viewport());
		QScrollerProperties how = scroller->scrollerProperties();
		how.setScrollMetric(QScrollerProperties::HorizontalOvershootPolicy, QScrollerProperties::OvershootAlwaysOff);
		how.setScrollMetric(QScrollerProperties::VerticalOvershootPolicy, QScrollerProperties::OvershootAlwaysOff);
		how.setScrollMetric(QScrollerProperties::DragStartDistance, 0.002); // before a list thinks that a file is being dragged
		scroller->setScrollerProperties(how);
	}

	/* Files was only started because another program wants to show a file in its folder: it ends with its last window */
	void polish(QApplication *app) override
	{
		QProxyStyle::polish(app);
		if (qEnvironmentVariableIsSet("MAXOS_FOR_ONE")) {
			qunsetenv("MAXOS_FOR_ONE");
			QObject::connect(app, &QGuiApplication::lastWindowClosed, app, &QCoreApplication::quit, Qt::QueuedConnection);
		}
	}

	/* --- Widgets --- */
	using QProxyStyle::polish;
	void polish(QWidget *w) override
	{
		QProxyStyle::polish(w);
		if (qobject_cast<QAbstractButton *>(w) || qobject_cast<QComboBox *>(w) || qobject_cast<QTabBar *>(w) || qobject_cast<QScrollBar *>(w)
			|| qobject_cast<QAbstractSpinBox *>(w) || qobject_cast<QLineEdit *>(w) || w->inherits("QSlider") || w->inherits("QHeaderView"))
			w->setAttribute(Qt::WA_Hover);
		if (auto *area = qobject_cast<QAbstractItemView *>(w))
			area->viewport()->setAttribute(Qt::WA_Hover);
		if (qobject_cast<QAbstractItemView *>(w) || qobject_cast<QScrollArea *>(w))
			byFinger(static_cast<QAbstractScrollArea *>(w));
		/* Without a title, a window has the name of its program file at the top */
		if (qobject_cast<QDialog *>(w) && w->windowTitle().isEmpty() && QCoreApplication::applicationName() == QLatin1String("lxqt-archiver"))
			w->setWindowTitle(tr("Archive"));
		if (w->inherits("Fm::RenameDialog") && !w->findChild<PasteBeside *>(Qt::FindDirectChildrenOnly))
			new PasteBeside(static_cast<QDialog *>(w));
		if (w->inherits("Fm::PlacesView") && !w->findChild<FirstClick *>(Qt::FindDirectChildrenOnly))
			new FirstClick(static_cast<QAbstractItemView *>(w));
		if (qobject_cast<QMenu *>(w) || w->inherits("QComboBoxPrivateContainer") || w->inherits("QTipLabel"))
			w->setAttribute(Qt::WA_TranslucentBackground);
		else if (look()->effects() && w->isWindow() && !w->testAttribute(Qt::WA_WState_Created) && !(w->windowFlags() & Qt::FramelessWindowHint)
			&& (qobject_cast<QMainWindow *>(w) || qobject_cast<QDialog *>(w)) && !w->testAttribute(Qt::WA_PaintOnScreen)) {
			w->setAttribute(Qt::WA_TranslucentBackground);
			w->installEventFilter(this);
		}
	}
	void unpolish(QWidget *w) override
	{
		w->removeEventFilter(this);
		QProxyStyle::unpolish(w);
	}
	bool eventFilter(QObject *o, QEvent *e) override
	{
		if (e->type() == QEvent::Paint) {
			auto *w = static_cast<QWidget *>(o);
			if (w->isWindow() && w->testAttribute(Qt::WA_TranslucentBackground)) {
				QPainter p(w);
				p.setCompositionMode(QPainter::CompositionMode_Source);
				p.setClipRegion(static_cast<QPaintEvent *>(e)->region());
				p.fillRect(w->rect(), look()->window());
			}
		}
		return QProxyStyle::eventFilter(o, e);
	}

	int pixelMetric(PixelMetric m, const QStyleOption *o, const QWidget *w) const override
	{
		switch (m) {
		case PM_ButtonMargin: return 12;
		case PM_ButtonDefaultIndicator: return 0;
		case PM_ButtonShiftHorizontal:
		case PM_ButtonShiftVertical: return 0;
		case PM_ScrollBarExtent: return 12;
		case PM_ScrollBarSliderMin: return 36;
		case PM_MenuHMargin:
		case PM_MenuVMargin: return 6;
		case PM_MenuPanelWidth: return 0;
		case PM_MenuBarItemSpacing: return 2;
		case PM_MenuBarHMargin: return 6;
		case PM_MenuBarVMargin: return 4;
		case PM_MenuBarPanelWidth: return 0;
		case PM_ToolBarFrameWidth: return 0;
		case PM_ToolBarItemSpacing: return 3;
		case PM_ToolBarItemMargin: return 5;
		case PM_ToolBarSeparatorExtent: return 11;
		case PM_ToolBarHandleExtent: return 8;
		case PM_ToolBarIconSize: return 20;
		case PM_TabBarTabHSpace: return 26;
		case PM_TabBarTabVSpace: return 13;
		case PM_TabBarTabOverlap:
		case PM_TabBarBaseOverlap:
		case PM_TabBarTabShiftVertical: return 0;
		case PM_IndicatorWidth:
		case PM_IndicatorHeight:
		case PM_ExclusiveIndicatorWidth:
		case PM_ExclusiveIndicatorHeight: return 18;
		case PM_CheckBoxLabelSpacing:
		case PM_RadioButtonLabelSpacing: return 9;
		case PM_SliderThickness:
		case PM_SliderControlThickness: return 18;
		case PM_SliderLength: return 18;
		case PM_SplitterWidth:
		case PM_DockWidgetSeparatorExtent: return 7;
		case PM_HeaderMargin: return 8;
		case PM_TreeViewIndentation: return 18;
		case PM_LayoutLeftMargin:
		case PM_LayoutTopMargin:
		case PM_LayoutRightMargin:
		case PM_LayoutBottomMargin: return w && w->isWindow() ? 16 : 10;
		case PM_LayoutHorizontalSpacing:
		case PM_LayoutVerticalSpacing: return 9;
		case PM_ComboBoxFrameWidth: return 6;
		case PM_FocusFrameHMargin:
		case PM_FocusFrameVMargin: return 3;
		case PM_DefaultFrameWidth: return qobject_cast<const QAbstractScrollArea *>(w) ? 1 : 2;
		default: return QProxyStyle::pixelMetric(m, o, w);
		}
	}

	int styleHint(StyleHint h, const QStyleOption *o, const QWidget *w, QStyleHintReturn *r) const override
	{
		switch (h) {
		case SH_UnderlineShortcut: return QApplication::queryKeyboardModifiers() & Qt::AltModifier ? 1 : 0;
		case SH_EtchDisabledText:
		case SH_DitherDisabledText: return 0;
		case SH_Menu_SubMenuPopupDelay: return 120;
		case SH_Menu_Mask:
		case SH_ToolTip_Mask:
		case SH_RubberBand_Mask: return 0;
		case SH_ToolTipLabel_Opacity: return 255;
		case SH_ComboBox_Popup: return 0;
		case SH_ScrollBar_LeftClickAbsolutePosition: return 0;
		case SH_ScrollBar_ContextMenu: return 0;
		case SH_ScrollView_FrameOnlyAroundContents: return 0;
		case SH_MenuBar_AltKeyNavigation: return 1;
		case SH_DialogButtonBox_ButtonsHaveIcons: return 0;
		case SH_Table_GridLineColor: return int(look()->line().rgba());
		case SH_TabBar_Alignment: return Qt::AlignLeft;
		case SH_ToolButtonStyle: return Qt::ToolButtonIconOnly;
		default: return QProxyStyle::styleHint(h, o, w, r);
		}
	}

	QSize sizeFromContents(ContentsType t, const QStyleOption *o, const QSize &size, const QWidget *w) const override
	{
		QSize s = QProxyStyle::sizeFromContents(t, o, size, w);
		const int line = o ? o->fontMetrics.height() + 16 : 32;
		switch (t) {
		case CT_PushButton: {
			const auto *b = qstyleoption_cast<const QStyleOptionButton *>(o);
			return QSize(b && b->text.isEmpty() ? std::max(line, size.width() + 14) : std::max(84, size.width() + 28), std::max(line, size.height() + 12));
		}
		case CT_LineEdit:
		case CT_SpinBox:
		case CT_ComboBox: return QSize(s.width() + 10, std::max(line, size.height() + 8));
		case CT_ItemViewItem: return QSize(s.width() + 4, std::max(s.height() + 2, line - 6));
		case CT_HeaderSection: return QSize(s.width() + 8, std::max(s.height(), line - 2));
		case CT_MenuBarItem: return QSize(size.width() + 20, line - 4);
		case CT_ToolButton: return size + QSize(12, 12);
		case CT_TabBarTab: return QSize(s.width(), std::max(s.height(), line));
		case CT_MenuItem: {
			const auto *m = qstyleoption_cast<const QStyleOptionMenuItem *>(o);
			if (!m)
				return s;
			if (m->menuItemType == QStyleOptionMenuItem::Separator)
				return QSize(10, 9);
			int width = m->fontMetrics.horizontalAdvance(m->text.section('\t', 0, 0)) + 46 + 30;
			const int keys = m->text.contains('\t') ? m->fontMetrics.horizontalAdvance(m->text.section('\t', 1)) + 30 : 0;
			return QSize(std::max(150, width + keys), line);
		}
		default: return s;
		}
	}

	QRect subElementRect(SubElement e, const QStyleOption *o, const QWidget *w) const override
	{
		if (e == SE_LineEditContents)
			return QProxyStyle::subElementRect(e, o, w).adjusted(5, 0, -5, 0);
		if (e == SE_ProgressBarGroove || e == SE_ProgressBarContents)
			return o->rect;
		return QProxyStyle::subElementRect(e, o, w);
	}

	QRect subControlRect(ComplexControl c, const QStyleOptionComplex *o, SubControl s, const QWidget *w) const override
	{
		const QRect r = o->rect;
		if (c == CC_ScrollBar) {
			const auto *b = qstyleoption_cast<const QStyleOptionSlider *>(o);
			const bool flat = b->orientation == Qt::Horizontal;
			const int length = flat ? r.width() : r.height();
			int handle = length;
			if (b->maximum != b->minimum) {
				const qint64 range = qint64(b->maximum) - b->minimum + b->pageStep;
				handle = std::clamp(int(qint64(b->pageStep) * length / std::max<qint64>(1, range)), std::min(36, length), length);
			}
			const int start = sliderPositionFromValue(b->minimum, b->maximum, b->sliderPosition, length - handle, b->upsideDown);
			switch (s) {
			case SC_ScrollBarGroove: return r;
			case SC_ScrollBarSlider: return flat ? QRect(r.x() + start, r.y(), handle, r.height()) : QRect(r.x(), r.y() + start, r.width(), handle);
			case SC_ScrollBarSubPage: return flat ? QRect(r.x(), r.y(), start, r.height()) : QRect(r.x(), r.y(), r.width(), start);
			case SC_ScrollBarAddPage: return flat ? QRect(r.x() + start + handle, r.y(), length - start - handle, r.height())
				: QRect(r.x(), r.y() + start + handle, r.width(), length - start - handle);
			default: return {};
			}
		}
		if (c == CC_ComboBox) {
			if (s == SC_ComboBoxArrow)
				return visualRect(o->direction, r, QRect(r.right() - 27, r.y(), 26, r.height()));
			if (s == SC_ComboBoxEditField)
				return visualRect(o->direction, r, r.adjusted(9, 2, -28, -2));
		}
		if (c == CC_SpinBox) {
			const auto *b = qstyleoption_cast<const QStyleOptionSpinBox *>(o);
			const int side = b && b->buttonSymbols != QAbstractSpinBox::NoButtons ? 24 : 0;
			if (s == SC_SpinBoxUp)
				return visualRect(o->direction, r, QRect(r.right() - side, r.y() + 2, side, r.height() / 2 - 2));
			if (s == SC_SpinBoxDown)
				return visualRect(o->direction, r, QRect(r.right() - side, r.y() + r.height() / 2, side, r.height() / 2 - 2));
			if (s == SC_SpinBoxEditField)
				return visualRect(o->direction, r, r.adjusted(4, 2, -side - 2, -2));
		}
		return QProxyStyle::subControlRect(c, o, s, w);
	}

	/* --- Parts --- */
	void drawPrimitive(PrimitiveElement e, const QStyleOption *o, QPainter *p, const QWidget *w) const override
	{
		const Theme *t = look();
		const bool on = o->state & State_Enabled, hover = on && (o->state & State_MouseOver), down = o->state & State_Sunken;
		const QRectF r = o->rect;
		switch (e) {
		case PE_PanelButtonCommand: {
			const auto *b = qstyleoption_cast<const QStyleOptionButton *>(o);
			if (b && (b->features & QStyleOptionButton::Flat) && !hover && !down && !(o->state & State_On))
				return;
			if (main(o) || (o->state & State_On && on))
				return box(p, r, t->radiusM(), down ? t->accent().darker(115) : hover ? t->accent().lighter(110) : t->accent());
			return box(p, r, t->radiusM(), down ? t->cardPressed() : hover ? t->cardHover() : t->card(), t->line());
		}
		case PE_PanelButtonTool:
		case PE_IndicatorButtonDropDown:
			if (o->state & State_On)
				return box(p, r, t->radiusS(), t->alpha(t->accent(), hover ? 0.34 : 0.26));
			if (down || hover)
				return box(p, r, t->radiusS(), down ? t->cardPressed() : t->cardHover());
			return;
		case PE_FrameFocusRect:
			if (o->state & State_KeyboardFocusChange)
				box(p, r, t->radiusS(), Qt::NoBrush, t->accent());
			return;
		case PE_FrameDefaultButton: return;
		case PE_PanelLineEdit:
		case PE_FrameLineEdit: {
			const auto *f = qstyleoption_cast<const QStyleOptionFrame *>(o);
			if (e == PE_PanelLineEdit && f && f->lineWidth <= 0)
				return;
			if (w && (qobject_cast<QAbstractSpinBox *>(w->parentWidget()) || qobject_cast<QComboBox *>(w->parentWidget())))
				return;
			return box(p, r, t->radiusS() + 1, t->field(), on && o->state & State_HasFocus ? t->accent() : hover ? t->alpha(t->text(), 0.24) : t->line());
		}
		case PE_Frame:
		case PE_FrameWindow:
			if (e == PE_Frame && w && !w->inherits("QComboBoxPrivateContainer"))
				box(p, r, 2, Qt::NoBrush, t->line());
			return;
		case PE_FrameGroupBox: return box(p, r, t->radiusM(), t->card(), t->line());
		case PE_FrameTabWidget: return box(p, r, t->radiusM(), t->card(), t->line());
		case PE_FrameTabBarBase: return;
		case PE_FrameMenu:
		case PE_FrameStatusBarItem:
		case PE_PanelStatusBar:
		case PE_PanelMenuBar:
		case PE_FrameDockWidget:
		case PE_PanelToolBar: return;
		case PE_PanelMenu: {
			const QColor base = t->solid();
			const QColor lift = t->dark() ? QColor::fromRgbF(base.redF() * .94 + .06, base.greenF() * .94 + .06, base.blueF() * .94 + .06) : base;
			p->save();
			p->setCompositionMode(QPainter::CompositionMode_Source);
			p->fillRect(o->rect, Qt::transparent);
			p->restore();
			return box(p, r, t->radiusM() + 2, lift, t->alpha(t->text(), 0.16));
		}
		case PE_PanelTipLabel:
			p->save();
			p->setCompositionMode(QPainter::CompositionMode_Source);
			p->fillRect(o->rect, Qt::transparent);
			p->restore();
			return box(p, r, t->radiusS(), o->palette.toolTipBase(), t->alpha(t->text(), 0.16));
		case PE_IndicatorCheckBox:
		case PE_IndicatorItemViewItemCheck: {
			const bool mark = o->state & State_On, part = o->state & State_NoChange;
			const QRectF c(r.center().x() - 8.5, r.center().y() - 8.5, 18, 18);
			if (mark || part)
				box(p, c, 5, on ? (hover ? t->accent().lighter(110) : t->accent()) : t->textFaint());
			else
				box(p, c, 5, hover ? t->cardHover() : t->field(), t->alpha(t->text(), hover ? 0.5 : 0.34));
			p->save();
			p->setRenderHint(QPainter::Antialiasing);
			p->setPen(QPen(t->onAccent(), 2, Qt::SolidLine, Qt::RoundCap, Qt::RoundJoin));
			if (mark)
				p->drawPolyline(QPolygonF { c.topLeft() + QPointF(4.6, 9.3), c.topLeft() + QPointF(7.7, 12.4), c.topLeft() + QPointF(13.4, 5.9) });
			else if (part)
				p->drawLine(c.topLeft() + QPointF(5, 9), c.topLeft() + QPointF(13, 9));
			p->restore();
			return;
		}
		case PE_IndicatorRadioButton: {
			const QRectF c(r.center().x() - 8.5, r.center().y() - 8.5, 18, 18);
			if (o->state & State_On) {
				box(p, c, 9, on ? t->accent() : t->textFaint());
				box(p, c.adjusted(5.5, 5.5, -5.5, -5.5), 4, t->onAccent());
			} else {
				box(p, c, 9, hover ? t->cardHover() : t->field(), t->alpha(t->text(), hover ? 0.5 : 0.34));
			}
			return;
		}
		case PE_IndicatorArrowUp: return chevron(p, r, Up, dim(o));
		case PE_IndicatorArrowDown: return chevron(p, r, Down, dim(o));
		case PE_IndicatorArrowLeft: return chevron(p, r, Left, dim(o));
		case PE_IndicatorArrowRight: return chevron(p, r, Right, dim(o));
		case PE_IndicatorSpinUp: return chevron(p, r, Up, dim(o), 3.5);
		case PE_IndicatorSpinDown: return chevron(p, r, Down, dim(o), 3.5);
		case PE_IndicatorBranch:
			if (o->state & State_Children)
				chevron(p, r, o->state & State_Open ? Down : Right, dim(o), 3.6);
			return;
		case PE_IndicatorHeaderArrow: {
			const auto *h = qstyleoption_cast<const QStyleOptionHeader *>(o);
			if (h && h->sortIndicator != QStyleOptionHeader::None)
				chevron(p, r, h->sortIndicator == QStyleOptionHeader::SortUp ? Up : Down, t->accent(), 3.4);
			return;
		}
		case PE_PanelItemViewRow: return;
		case PE_PanelItemViewItem: {
			const auto *v = qstyleoption_cast<const QStyleOptionViewItem *>(o);
			if (v && v->backgroundBrush.style() != Qt::NoBrush)
				p->fillRect(o->rect, v->backgroundBrush);
			const bool chosen = o->state & State_Selected;
			if (!chosen && !hover)
				return;
			QRectF c = r.adjusted(0, 1, 0, -1);
			/* A selected row is one long shape over all its columns */
			const auto place = v ? v->viewItemPosition : QStyleOptionViewItem::OnlyOne;
			const qreal radius = t->radiusS();
			p->save();
			p->setClipRect(o->rect, Qt::IntersectClip);
			if (place == QStyleOptionViewItem::Beginning || place == QStyleOptionViewItem::Middle)
				c.setRight(c.right() + radius * 2);
			if (place == QStyleOptionViewItem::End || place == QStyleOptionViewItem::Middle)
				c.setLeft(c.left() - radius * 2);
			box(p, c, radius, chosen ? t->alpha(t->accent(), o->state & State_Active ? (hover ? 0.38 : 0.30) : 0.18) : t->card());
			p->restore();
			return;
		}
		case PE_IndicatorToolBarSeparator: {
			const QPointF c = r.center();
			p->save();
			p->setPen(QPen(t->line(), 1));
			if (o->state & State_Horizontal)
				p->drawLine(QPointF(c.x(), r.top() + 7), QPointF(c.x(), r.bottom() - 7));
			else
				p->drawLine(QPointF(r.left() + 7, c.y()), QPointF(r.right() - 7, c.y()));
			p->restore();
			return;
		}
		case PE_IndicatorToolBarHandle:
		case PE_IndicatorDockWidgetResizeHandle: return;
		case PE_IndicatorTabClose: {
			if (hover)
				box(p, r, t->radiusS(), t->cardHover());
			p->save();
			p->setRenderHint(QPainter::Antialiasing);
			p->setPen(QPen(hover ? t->text() : t->textDim(), 1.4, Qt::SolidLine, Qt::RoundCap));
			const QPointF c = r.center() + QPointF(0.5, 0.5);
			p->drawLine(c - QPointF(3.4, 3.4), c + QPointF(3.4, 3.4));
			p->drawLine(c - QPointF(3.4, -3.4), c + QPointF(3.4, -3.4));
			p->restore();
			return;
		}
		default: QProxyStyle::drawPrimitive(e, o, p, w);
		}
	}

	void drawControl(ControlElement e, const QStyleOption *o, QPainter *p, const QWidget *w) const override
	{
		const Theme *t = look();
		const bool on = o->state & State_Enabled, hover = on && (o->state & State_MouseOver);
		const QRect r = o->rect;
		switch (e) {
		case CE_PushButtonLabel:
			if (const auto *b = qstyleoption_cast<const QStyleOptionButton *>(o)) {
				QStyleOptionButton c = *b;
				c.palette.setColor(QPalette::ButtonText, main(o) || (o->state & State_On && on) ? t->onAccent() : text(o));
				QFont f = p->font();
				f.setWeight(QFont::Medium);
				p->setFont(f);
				return QProxyStyle::drawControl(e, &c, p, w);
			}
			break;
		case CE_MenuBarEmptyArea:
		case CE_ToolBar:
		case CE_HeaderEmptyArea: return;
		case CE_MenuBarItem:
			if (const auto *m = qstyleoption_cast<const QStyleOptionMenuItem *>(o)) {
				if (o->state & (State_Selected | State_Sunken) && on)
					box(p, r.adjusted(0, 1, 0, -1), t->radiusS(), t->cardHover());
				return drawItemText(p, r, Qt::AlignCenter | (styleHint(SH_UnderlineShortcut, o, w, nullptr) ? Qt::TextShowMnemonic : Qt::TextHideMnemonic),
					m->palette, on, m->text, QPalette::ButtonText);
			}
			break;
		case CE_MenuItem:
			if (const auto *m = qstyleoption_cast<const QStyleOptionMenuItem *>(o)) {
				if (m->menuItemType == QStyleOptionMenuItem::Separator) {
					p->fillRect(QRect(r.x() + 10, r.center().y(), r.width() - 20, 1), t->line());
					return;
				}
				if (o->state & State_Selected && on)
					box(p, r, t->radiusS(), t->cardHover());
				QRect left(r.x() + 10, r.y(), 20, r.height());
				if (m->checkType != QStyleOptionMenuItem::NotCheckable && m->checked) {
					p->save();
					p->setRenderHint(QPainter::Antialiasing);
					p->setPen(QPen(t->accent(), 2, Qt::SolidLine, Qt::RoundCap, Qt::RoundJoin));
					const QPointF c = QRectF(left).center();
					p->drawPolyline(QPolygonF { c + QPointF(-4.5, 0.3), c + QPointF(-1.3, 3.4), c + QPointF(4.6, -3.4) });
					p->restore();
				} else if (!m->icon.isNull()) {
					const QPixmap picture = m->icon.pixmap(QSize(18, 18), p->device()->devicePixelRatio(), on ? QIcon::Normal : QIcon::Disabled);
					drawItemPixmap(p, left, Qt::AlignCenter, picture);
				}
				const QRect words = r.adjusted(42, 0, -12, 0);
				const int flags = Qt::AlignVCenter | Qt::TextSingleLine | (styleHint(SH_UnderlineShortcut, o, w, nullptr) ? Qt::TextShowMnemonic : Qt::TextHideMnemonic);
				p->save();
				p->setFont(m->font);
				p->setPen(text(o));
				p->drawText(words, flags | Qt::AlignLeft, m->text.section('\t', 0, 0));
				p->setPen(t->textFaint());
				if (m->text.contains('\t'))
					p->drawText(words, flags | Qt::AlignRight, m->text.section('\t', 1));
				p->restore();
				if (m->menuItemType == QStyleOptionMenuItem::SubMenu)
					chevron(p, QRect(r.right() - 22, r.y(), 14, r.height()), Right, dim(o), 3.6);
				return;
			}
			break;
		case CE_TabBarTabShape:
			if (o->state & State_Selected)
				box(p, r.adjusted(2, 3, -2, -3), t->radiusS() + 1, t->cardHover(), t->line());
			else if (hover)
				box(p, r.adjusted(2, 3, -2, -3), t->radiusS() + 1, t->card());
			return;
		case CE_HeaderSection:
			if (hover)
				box(p, r.adjusted(2, 2, -2, -2), t->radiusS(), t->card());
			return;
		case CE_HeaderLabel:
			if (const auto *h = qstyleoption_cast<const QStyleOptionHeader *>(o)) {
				QStyleOptionHeader plain = *h;
				plain.palette.setColor(QPalette::ButtonText, t->textDim());
				plain.palette.setColor(QPalette::WindowText, t->textDim());
				return QProxyStyle::drawControl(e, &plain, p, w);
			}
			break;
		case CE_ProgressBarGroove: {
			const QRectF g(r.x(), r.center().y() - 3, r.width(), 7);
			return box(p, g, 3.5, t->alpha(t->text(), 0.13));
		}
		case CE_ProgressBarContents:
			if (const auto *b = qstyleoption_cast<const QStyleOptionProgressBar *>(o)) {
				const QRectF g(r.x(), r.center().y() - 3, r.width(), 7);
				if (b->maximum <= b->minimum) {
					const qreal phase = (QTime::currentTime().msecsSinceStartOfDay() % 1600) / 1600.;
					const qreal width = g.width() * 0.3;
					p->save();
					p->setClipRect(g);
					box(p, QRectF(g.x() - width + (g.width() + width) * phase, g.y(), width, g.height()), 3.5, t->accent());
					p->restore();
					return;
				}
				const qreal part = (b->progress - b->minimum) / qreal(b->maximum - b->minimum);
				if (part > 0)
					box(p, QRectF(g.x(), g.y(), std::max(g.height(), g.width() * std::min(1.0, part)), g.height()), 3.5, t->accent());
				return;
			}
			break;
		case CE_ItemViewItem:
			if (const auto *v = qstyleoption_cast<const QStyleOptionViewItem *>(o)) {
				/* A chosen row is only tinted, so its text keeps its color */
				QStyleOptionViewItem c = *v;
				for (auto group : { QPalette::Active, QPalette::Inactive })
					c.palette.setColor(group, QPalette::HighlightedText, t->text());
				return QProxyStyle::drawControl(e, &c, p, w);
			}
			break;
		case CE_ProgressBarLabel: return;
		case CE_Splitter: return;
		case CE_RubberBand: return box(p, r, 4, t->alpha(t->accent(), 0.16), t->alpha(t->accent(), 0.8));
		case CE_SizeGrip: return;
		case CE_ShapedFrame:
			if (const auto *f = qstyleoption_cast<const QStyleOptionFrame *>(o)) {
				if (f->frameShape == QFrame::HLine)
					return p->fillRect(QRect(r.x(), r.center().y(), r.width(), 1), t->line());
				if (f->frameShape == QFrame::VLine)
					return p->fillRect(QRect(r.center().x(), r.y(), 1, r.height()), t->line());
			}
			break;
		case CE_DockWidgetTitle:
			if (const auto *d = qstyleoption_cast<const QStyleOptionDockWidget *>(o)) {
				p->save();
				p->setPen(t->textDim());
				p->drawText(r.adjusted(10, 0, -30, 0), Qt::AlignVCenter | Qt::AlignLeft, d->title);
				p->restore();
				return;
			}
			break;
		default: break;
		}
		QProxyStyle::drawControl(e, o, p, w);
	}

	void drawComplexControl(ComplexControl c, const QStyleOptionComplex *o, QPainter *p, const QWidget *w) const override
	{
		const Theme *t = look();
		const bool on = o->state & State_Enabled, hover = on && (o->state & State_MouseOver);
		const QRect r = o->rect;
		switch (c) {
		case CC_ScrollBar: {
			const auto *b = qstyleoption_cast<const QStyleOptionSlider *>(o);
			if (b->maximum <= b->minimum)
				return;
			const bool held = o->state & State_Sunken, near = hover || held;
			QRectF s = subControlRect(c, o, SC_ScrollBarSlider, w);
			const qreal width = near ? 7 : 5;
			if (b->orientation == Qt::Horizontal)
				s = QRectF(s.x() + 2, s.center().y() - width / 2 + 1, s.width() - 4, width);
			else
				s = QRectF(s.center().x() - width / 2 + 1, s.y() + 2, width, s.height() - 4);
			return box(p, s, width / 2, held ? QBrush(t->accent()) : QBrush(t->alpha(t->text(), near ? 0.46 : 0.26)));
		}
		case CC_ComboBox: {
			const auto *b = qstyleoption_cast<const QStyleOptionComboBox *>(o);
			const bool focus = o->state & State_HasFocus && (b->editable || o->state & State_KeyboardFocusChange);
			if (b->frame || hover)
				box(p, r, b->editable ? t->radiusS() + 1 : t->radiusM(), b->editable ? t->field() : hover ? t->cardHover() : t->card(), focus ? t->accent() : t->line());
			return chevron(p, subControlRect(c, o, SC_ComboBoxArrow, w), Down, dim(o));
		}
		case CC_SpinBox: {
			const auto *b = qstyleoption_cast<const QStyleOptionSpinBox *>(o);
			if (b->frame)
				box(p, r, t->radiusS() + 1, t->field(), o->state & State_HasFocus ? t->accent() : hover ? t->alpha(t->text(), 0.24) : t->line());
			if (b->buttonSymbols != QAbstractSpinBox::NoButtons) {
				for (SubControl part : { SC_SpinBoxUp, SC_SpinBoxDown }) {
					const QRect a = subControlRect(c, o, part, w);
					if (o->activeSubControls == part && hover)
						box(p, QRectF(a).adjusted(2, 0, -2, 0), 4, t->cardHover());
					const bool can = b->stepEnabled & (part == SC_SpinBoxUp ? QAbstractSpinBox::StepUpEnabled : QAbstractSpinBox::StepDownEnabled);
					chevron(p, a, part == SC_SpinBoxUp ? Up : Down, on && can ? t->textDim() : t->textFaint(), 3.4);
				}
			}
			return;
		}
		case CC_Slider: {
			const auto *b = qstyleoption_cast<const QStyleOptionSlider *>(o);
			const QRectF g = QProxyStyle::subControlRect(c, o, SC_SliderGroove, w), h = QProxyStyle::subControlRect(c, o, SC_SliderHandle, w);
			const QPointF m = h.center();
			QRectF track, done;
			if (b->orientation == Qt::Horizontal) {
				track = QRectF(g.x() + 2, m.y() - 2, g.width() - 4, 4);
				done = b->upsideDown ? QRectF(QPointF(m.x(), track.y()), track.bottomRight()) : QRectF(track.topLeft(), QPointF(m.x(), track.bottom()));
			} else {
				track = QRectF(m.x() - 2, g.y() + 2, 4, g.height() - 4);
				done = b->upsideDown ? QRectF(QPointF(track.x(), m.y()), track.bottomRight()) : QRectF(track.topLeft(), QPointF(track.right(), m.y()));
			}
			box(p, track, 2, t->alpha(t->text(), 0.18));
			box(p, done, 2, on ? t->accent() : t->textFaint());
			const qreal size = o->state & State_Sunken ? 7 : hover ? 8.5 : 7.5;
			box(p, QRectF(m.x() - size, m.y() - size, size * 2, size * 2), size, on ? t->accent() : t->textFaint());
			box(p, QRectF(m.x() - size + 4, m.y() - size + 4, size * 2 - 8, size * 2 - 8), size - 4, t->dark() ? QColor("#ffffff") : t->onAccent());
			return;
		}
		case CC_GroupBox:
			if (const auto *g = qstyleoption_cast<const QStyleOptionGroupBox *>(o)) {
				if (g->subControls & SC_GroupBoxFrame && !(g->features & QStyleOptionFrame::Flat)) {
					QStyleOptionFrame f;
					f.QStyleOption::operator=(*g);
					f.rect = subControlRect(c, o, SC_GroupBoxFrame, w);
					drawPrimitive(PE_FrameGroupBox, &f, p, w);
				}
				QStyleOptionGroupBox rest = *g;
				rest.subControls &= ~SC_GroupBoxFrame;
				QFont f = p->font();
				f.setWeight(QFont::DemiBold);
				p->setFont(f);
				rest.textColor = t->text();
				return QProxyStyle::drawComplexControl(c, &rest, p, w);
			}
			break;
		case CC_ToolButton:
			if (const auto *b = qstyleoption_cast<const QStyleOptionToolButton *>(o)) {
				QStyleOptionToolButton v = *b;
				if (v.features & QStyleOptionToolButton::HasMenu && !(v.features & QStyleOptionToolButton::MenuButtonPopup))
					v.features &= ~QStyleOptionToolButton::HasMenu; // no arrow in the corner of an icon
				v.palette.setColor(QPalette::ButtonText, text(o));
				return QProxyStyle::drawComplexControl(c, &v, p, w);
			}
			break;
		default: break;
		}
		QProxyStyle::drawComplexControl(c, o, p, w);
	}
};

class MaxStylePlugin : public QStylePlugin
{
	Q_OBJECT
	Q_PLUGIN_METADATA(IID QStyleFactoryInterface_iid FILE "keys.json")
public:
	QStyle *create(const QString &key) override
	{
		return key.compare(QLatin1String("maxos"), Qt::CaseInsensitive) == 0 ? new MaxStyle : nullptr;
	}
};

#include "style.moc"
