// SPDX-License-Identifier: GPL-3.0-or-later
#include "calc.h"

#include <QHash>
#include <QLocale>
#include <QRegularExpression>
#include <cmath>
#include <numbers>

namespace {

constexpr long double pi = std::numbers::pi_v<long double>;

struct Unit
{
	const char *id, *name, *kind;
	long double factor, offset; // base = value * factor + offset
	const char *words; // other ways to write it
};

const Unit unitTable[] = {
	{ "mm", "Millimeters", "Length", 0.001L, 0, "millimeter millimeters millimetre millimetres" },
	{ "cm", "Centimeters", "Length", 0.01L, 0, "centimeter centimeters centimetre centimetres" },
	{ "m", "Meters", "Length", 1, 0, "meter meters metre metres" },
	{ "km", "Kilometers", "Length", 1000, 0, "kilometer kilometers kilometre kilometres" },
	{ "in", "Inches", "Length", 0.0254L, 0, "inch inches" },
	{ "ft", "Feet", "Length", 0.3048L, 0, "foot feet" },
	{ "yd", "Yards", "Length", 0.9144L, 0, "yard yards" },
	{ "mi", "Miles", "Length", 1609.344L, 0, "mile miles" },
	{ "nmi", "Nautical miles", "Length", 1852, 0, "" },
	{ "mg", "Milligrams", "Weight", 1e-6L, 0, "milligram milligrams" },
	{ "g", "Grams", "Weight", 0.001L, 0, "gram grams" },
	{ "kg", "Kilograms", "Weight", 1, 0, "kilogram kilograms kilo kilos" },
	{ "t", "Metric tons", "Weight", 1000, 0, "ton tons tonne tonnes" },
	{ "oz", "Ounces", "Weight", 0.028349523125L, 0, "ounce ounces" },
	{ "lb", "Pounds", "Weight", 0.45359237L, 0, "lbs pound pounds" },
	{ "st", "Stones", "Weight", 6.35029318L, 0, "stone stones" },
	{ "C", "Celsius", "Temperature", 1, 0, "°c celsius" },
	{ "F", "Fahrenheit", "Temperature", 5.0L / 9, -160.0L / 9, "°f fahrenheit" },
	{ "K", "Kelvin", "Temperature", 1, -273.15L, "kelvin" },
	{ "ml", "Milliliters", "Volume", 0.001L, 0, "milliliter milliliters millilitre millilitres" },
	{ "l", "Liters", "Volume", 1, 0, "liter liters litre litres" },
	{ "m3", "Cubic meters", "Volume", 1000, 0, "m³" },
	{ "tsp", "Teaspoons (US)", "Volume", 0.00492892159375L, 0, "teaspoon teaspoons" },
	{ "tbsp", "Tablespoons (US)", "Volume", 0.01478676478125L, 0, "tablespoon tablespoons" },
	{ "floz", "Fluid ounces (US)", "Volume", 0.0295735295625L, 0, "" },
	{ "cup", "Cups (US)", "Volume", 0.2365882365L, 0, "cups" },
	{ "pt", "Pints (US)", "Volume", 0.473176473L, 0, "pint pints" },
	{ "gal", "Gallons (US)", "Volume", 3.785411784L, 0, "gallon gallons" },
	{ "m2", "Square meters", "Area", 1, 0, "m² sqm" },
	{ "km2", "Square kilometers", "Area", 1e6L, 0, "km²" },
	{ "ha", "Hectares", "Area", 1e4L, 0, "hectare hectares" },
	{ "ft2", "Square feet", "Area", 0.09290304L, 0, "ft² sqft" },
	{ "acre", "Acres", "Area", 4046.8564224L, 0, "acres" },
	{ "mi2", "Square miles", "Area", 2589988.110336L, 0, "mi²" },
	{ "m/s", "Meters per second", "Speed", 1, 0, "" },
	{ "km/h", "Kilometers per hour", "Speed", 1 / 3.6L, 0, "kmh kph" },
	{ "mph", "Miles per hour", "Speed", 0.44704L, 0, "" },
	{ "kn", "Knots", "Speed", 1852 / 3600.0L, 0, "knot knots" },
	{ "ms", "Milliseconds", "Time", 0.001L, 0, "millisecond milliseconds" },
	{ "s", "Seconds", "Time", 1, 0, "sec second seconds" },
	{ "min", "Minutes", "Time", 60, 0, "minute minutes" },
	{ "h", "Hours", "Time", 3600, 0, "hour hours hr hrs" },
	{ "d", "Days", "Time", 86400, 0, "day days" },
	{ "wk", "Weeks", "Time", 604800, 0, "week weeks" },
	{ "yr", "Years", "Time", 31557600, 0, "year years" },
	{ "B", "Bytes", "Data", 1, 0, "byte bytes" },
	{ "KB", "Kilobytes", "Data", 1e3L, 0, "kb" },
	{ "MB", "Megabytes", "Data", 1e6L, 0, "mb" },
	{ "GB", "Gigabytes", "Data", 1e9L, 0, "gb" },
	{ "TB", "Terabytes", "Data", 1e12L, 0, "tb" },
	{ "KiB", "Kibibytes", "Data", 1024, 0, "kib" },
	{ "MiB", "Mebibytes", "Data", 1048576, 0, "mib" },
	{ "GiB", "Gibibytes", "Data", 1073741824, 0, "gib" },
	{ "TiB", "Tebibytes", "Data", 1099511627776.0L, 0, "tib" },
	{ "J", "Joules", "Energy", 1, 0, "joule joules" },
	{ "kJ", "Kilojoules", "Energy", 1000, 0, "kj" },
	{ "cal", "Calories", "Energy", 4.184L, 0, "calorie calories" },
	{ "kcal", "Kilocalories", "Energy", 4184, 0, "" },
	{ "Wh", "Watt-hours", "Energy", 3600, 0, "wh" },
	{ "kWh", "Kilowatt-hours", "Energy", 3.6e6L, 0, "kwh" },
	{ "W", "Watts", "Power", 1, 0, "watt watts" },
	{ "kW", "Kilowatts", "Power", 1000, 0, "kilowatt kilowatts" },
	{ "hp", "Horsepower (US)", "Power", 745.69987158227022L, 0, "horsepower" },
	{ "PS", "Horsepower (metric)", "Power", 735.49875L, 0, "" },
	{ "Pa", "Pascals", "Pressure", 1, 0, "pascal pascals" },
	{ "hPa", "Hectopascals", "Pressure", 100, 0, "mbar millibar millibars" },
	{ "kPa", "Kilopascals", "Pressure", 1000, 0, "" },
	{ "bar", "Bars", "Pressure", 1e5L, 0, "bars" },
	{ "psi", "Pounds per square inch", "Pressure", 6894.757293168L, 0, "" },
	{ "atm", "Atmospheres", "Pressure", 101325, 0, "atmosphere atmospheres" },
	{ "mmHg", "Millimeters of mercury", "Pressure", 133.322387415L, 0, "torr" },
	{ "deg", "Degrees", "Angle", 1, 0, "° degree degrees" },
	{ "rad", "Radians", "Angle", 57.295779513082320876798L, 0, "radian radians" },
	{ "gon", "Gradians", "Angle", 0.9L, 0, "grad gradian gradians" },
};

const Unit *findUnit(const QString &word)
{
	for (const Unit &u : unitTable)
		if (word == QLatin1String(u.id))
			return &u;
	const QString low = word.toLower();
	for (const Unit &u : unitTable)
		if (low == QString::fromLatin1(u.id).toLower() || QString::fromUtf8(u.words).split(' ').contains(low))
			return &u;
	return nullptr;
}

long double turn(long double v, const Unit *from, const Unit *to)
{
	return (v * from->factor + from->offset - to->offset) / to->factor;
}

/* A small parser that works while it reads */
class Reader
{
public:
	Reader(const QString &text, bool degrees) : m_text(text), m_degrees(degrees) {}
	bool failed = false;

	long double all()
	{
		const long double v = sum();
		skip();
		if (m_at < m_text.size())
			failed = true;
		return v;
	}

private:
	void skip()
	{
		while (m_at < m_text.size() && m_text[m_at].isSpace())
			m_at++;
	}
	bool take(const QString &s)
	{
		skip();
		if (!m_text.mid(m_at, s.size()).compare(s, Qt::CaseInsensitive)) {
			/* A word operator must end there */
			if (s[0].isLetter() && m_at + s.size() < m_text.size() && m_text[m_at + s.size()].isLetterOrNumber())
				return false;
			m_at += s.size();
			return true;
		}
		return false;
	}
	bool anyOf(const char16_t *chars, QChar &c)
	{
		skip();
		if (m_at < m_text.size() && QStringView(chars).contains(m_text[m_at])) {
			c = m_text[m_at++];
			return true;
		}
		return false;
	}
	long double sum()
	{
		long double v = product();
		QChar c;
		while (!failed && anyOf(u"+-−", c)) {
			m_percent = false;
			long double w = product();
			/* 80 + 10% is 88 */
			if (m_percent)
				w = v * w;
			m_percent = false;
			v = c == u'+' ? v + w : v - w;
		}
		return v;
	}
	long double product()
	{
		long double v = sign();
		while (!failed) {
			QChar c;
			if (anyOf(u"*×·/÷", c)) {
				const long double w = sign();
				if (c == u'/' || c == u'÷') {
					if (w == 0)
						failed = true;
					v /= w;
				} else {
					v *= w;
				}
				m_percent = false;
			} else if (take("mod")) {
				v = std::fmod(v, sign());
				m_percent = false;
			} else if (take("of")) {
				v *= sign();
				m_percent = false;
			} else {
				/* 2pi, 3(4+5) */
				skip();
				if (m_at < m_text.size() && (m_text[m_at] == u'(' || m_text[m_at] == u'√' || m_text[m_at] == u'π' || m_text[m_at].isLetter())) {
					v *= power();
					m_percent = false;
				} else {
					break;
				}
			}
		}
		return v;
	}
	long double sign()
	{
		QChar c;
		if (anyOf(u"+-−", c))
			return c == u'+' ? sign() : -sign();
		return power();
	}
	long double power()
	{
		long double v = after();
		QChar c;
		if (take("**") || anyOf(u"^", c))
			return std::pow(v, sign());
		if (anyOf(u"²³", c))
			return c == u'²' ? v * v : v * v * v;
		return v;
	}
	long double after()
	{
		long double v = value();
		QChar c;
		while (!failed) {
			if (anyOf(u"!", c)) {
				if (v < 0 || v > 1700 || v != std::floor(v))
					failed = true;
				else
					v = std::tgamma(v + 1);
			} else if (anyOf(u"%", c)) {
				v /= 100;
				m_percent = true;
			} else if (anyOf(u"°", c)) {
				if (!m_degrees)
					v *= pi / 180;
			} else {
				break;
			}
		}
		return v;
	}
	long double value()
	{
		if (++m_depth > 200) {
			failed = true;
			return 0;
		}
		struct Leave { int &d; ~Leave() { d--; } } leave { m_depth };
		skip();
		if (m_at >= m_text.size()) {
			failed = true;
			return 0;
		}
		const QChar c = m_text[m_at];
		if (c == u'(') {
			m_at++;
			const long double v = sum();
			m_percent = false;
			skip();
			/* A missing bracket at the very end is fine */
			if (m_at < m_text.size() && !take(")"))
				failed = true;
			return v;
		}
		if (c == u'√') {
			m_at++;
			return std::sqrt(after());
		}
		if (c == u'π') {
			m_at++;
			return pi;
		}
		if (c.isDigit() || c == u'.' || c == u',')
			return number();
		if (c.isLetter())
			return word();
		failed = true;
		return 0;
	}
	long double number()
	{
		if (m_text[m_at] == u'0' && m_at + 1 < m_text.size()) {
			const QChar kind = m_text[m_at + 1].toLower();
			const int base = kind == u'x' ? 16 : kind == u'b' ? 2 : kind == u'o' ? 8 : 0;
			if (base) {
				int end = m_at + 2;
				while (end < m_text.size() && m_text[end].isLetterOrNumber())
					end++;
				bool ok = false;
				const qulonglong v = m_text.mid(m_at + 2, end - m_at - 2).toULongLong(&ok, base);
				m_at = end;
				failed |= !ok;
				return v;
			}
		}
		QString digits;
		bool point = false;
		while (m_at < m_text.size()) {
			const QChar c = m_text[m_at];
			if (c.isDigit()) {
				digits += QChar(u'0' + c.digitValue());
			} else if ((c == u'.' || c == u',') && !point && !(c == u',' && grouping())) {
				point = true;
				digits += u'.';
			} else if (c == u',' && grouping()) {
				// 1,000
			} else if (c.toLower() == u'e' && m_at + 1 < m_text.size()
				&& (m_text[m_at + 1].isDigit() || (QStringView(u"+-").contains(m_text[m_at + 1]) && m_at + 2 < m_text.size() && m_text[m_at + 2].isDigit()))) {
				digits += u'e';
				digits += m_text[++m_at];
				point = true;
			} else {
				break;
			}
			m_at++;
		}
		bool ok = true;
		const long double v = strtold(digits.toLatin1().constData(), nullptr);
		if (digits.isEmpty() || digits == ".")
			ok = false;
		failed |= !ok;
		return v;
	}
	/* Is the comma here one between groups of three digits? */
	bool grouping() const
	{
		static const bool pointIsDecimal = QLocale().decimalPoint() == ".";
		if (!pointIsDecimal || m_at + 3 >= m_text.size() || m_at == 0 || !m_text[m_at - 1].isDigit())
			return false;
		for (int i = 1; i <= 3; i++)
			if (!m_text[m_at + i].isDigit())
				return false;
		return m_at + 4 >= m_text.size() || !m_text[m_at + 4].isDigit();
	}
	long double word()
	{
		int end = m_at;
		while (end < m_text.size() && m_text[end].isLetter())
			end++;
		QString name = m_text.mid(m_at, end - m_at).toLower();
		if (name == "log" && m_text.mid(end, 1) == "2") {
			name = "log2";
			end++;
		}
		m_at = end;
		static const QHash<QString, long double> constants = {
			{ "pi", pi }, { "e", std::numbers::e_v<long double> }, { "tau", 2 * pi }, { "phi", std::numbers::phi_v<long double> },
		};
		if (constants.contains(name))
			return constants[name];
		static const QStringList functions = { "sin", "cos", "tan", "asin", "acos", "atan", "sinh", "cosh", "tanh", "ln", "log",
			"log2", "sqrt", "cbrt", "abs", "exp", "floor", "ceil", "round", "fact" };
		if (!functions.contains(name)) {
			failed = true;
			return 0;
		}
		const long double v = power();
		const long double in = m_degrees ? v * pi / 180 : v, out = m_degrees ? 180 / pi : 1;
		/* sin(180°) should be 0, not 1.2e-19 */
		auto clean = [](long double x) { return std::fabs(x) < 1e-17L ? 0 : x; };
		if (name == "sin") return clean(std::sin(in));
		if (name == "cos") return clean(std::cos(in));
		if (name == "tan") {
			if (clean(std::cos(in)) == 0)
				failed = true;
			return clean(std::tan(in));
		}
		if (name == "asin") return std::asin(v) * out;
		if (name == "acos") return std::acos(v) * out;
		if (name == "atan") return std::atan(v) * out;
		if (name == "sinh") return std::sinh(v);
		if (name == "cosh") return std::cosh(v);
		if (name == "tanh") return std::tanh(v);
		if (name == "ln") return std::log(v);
		if (name == "log") return std::log10(v);
		if (name == "log2") return std::log2(v);
		if (name == "sqrt") return std::sqrt(v);
		if (name == "cbrt") return std::cbrt(v);
		if (name == "abs") return std::fabs(v);
		if (name == "exp") return std::exp(v);
		if (name == "floor") return std::floor(v);
		if (name == "ceil") return std::ceil(v);
		if (name == "round") return std::round(v);
		return std::tgamma(v + 1);
	}

	QString m_text;
	bool m_degrees;
	int m_at = 0, m_depth = 0;
	bool m_percent = false;
};

} // namespace

QString Calc::show(long double value, bool grouped)
{
	if (std::isnan(value) || std::isinf(value))
		return {};
	if (value == 0)
		return "0";
	const long double size = std::fabs(value);
	QString s;
	if (size >= 1e16L || size < 1e-9L) {
		s = QString::asprintf("%.12Lg", value);
	} else {
		const int whole = size < 1 ? 1 : int(std::floor(std::log10(size))) + 1;
		s = QString::asprintf("%.*Lf", qBound(0, 15 - whole, 14), value);
		if (s.contains('.')) {
			while (s.endsWith('0'))
				s.chop(1);
			if (s.endsWith('.'))
				s.chop(1);
		}
		if (s == "-0")
			s = "0";
	}
	const QLocale locale;
	if (grouped && !s.contains('e')) {
		const int point = s.indexOf('.');
		int i = (point < 0 ? s.size() : point) - 3;
		const int stop = s.startsWith('-') ? 1 : 0;
		QString fraction = point < 0 ? QString() : locale.decimalPoint() + s.mid(point + 1);
		QString digits = point < 0 ? s : s.left(point);
		for (; i > stop; i -= 3)
			digits.insert(i, locale.groupSeparator());
		return digits + fraction;
	}
	return s.replace(".", locale.decimalPoint());
}

QVariantMap Calc::work(const QString &input, bool degrees)
{
	const QVariantMap no { { "ok", false } };
	QString text = input.trimmed();
	if (text.endsWith('='))
		text.chop(1);
	if (text.isEmpty() || text.size() > 400)
		return no;
	/* 5 km in miles, 100 f to c */
	static const QRegularExpression units("^(.*?)\\s*([\\p{L}°][\\p{L}/²³23]*)\\s+(?:in|to|as|into|=)\\s+([\\p{L}°][\\p{L}/²³23]*)$",
		QRegularExpression::CaseInsensitiveOption);
	const auto m = units.match(text);
	if (m.hasMatch()) {
		const Unit *from = findUnit(m.captured(2)), *to = findUnit(m.captured(3));
		if (from && to && !qstrcmp(from->kind, to->kind)) {
			Reader reader(m.captured(1).isEmpty() ? QString("1") : m.captured(1), degrees);
			const long double v = turn(reader.all(), from, to);
			if (reader.failed || std::isnan(v))
				return no;
			return { { "ok", true }, { "value", double(v) }, { "text", show(v, true) + " " + QString::fromUtf8(to->id) },
				{ "plain", show(v, false) } };
		}
	}
	Reader reader(text, degrees);
	const long double v = reader.all();
	if (reader.failed || std::isnan(v) || std::isinf(v))
		return no;
	return { { "ok", true }, { "value", double(v) }, { "text", show(v, true) }, { "plain", show(v, false) } };
}

bool Calc::looksLikeMath(const QString &text)
{
	static const QRegularExpression number("[0-9]"), sign("[-+*/^%×÷!²³√(]|\\b(in|to|of|mod|as)\\b|^[a-z0-9]+\\(");
	static const QRegularExpression only("^[-+]?[0-9.,]+$");
	return text.contains(number) && !text.contains(only) && text.contains(sign);
}

QStringList Calc::kinds() const
{
	QStringList out;
	for (const Unit &u : unitTable)
		if (!out.contains(QLatin1String(u.kind)))
			out << u.kind;
	return out;
}

QVariantList Calc::units(const QString &kind) const
{
	QVariantList out;
	for (const Unit &u : unitTable)
		if (kind == QLatin1String(u.kind))
			out << QVariantMap { { "value", u.id }, { "text", u.name } };
	return out;
}

double Calc::convert(double value, const QString &from, const QString &to) const
{
	const Unit *a = findUnit(from), *b = findUnit(to);
	return a && b ? double(turn(value, a, b)) : 0;
}
