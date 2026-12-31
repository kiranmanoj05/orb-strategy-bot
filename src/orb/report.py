"""The results sheet: one SVG image that opens in any browser or README."""

from html import escape

from orb.backtest import DayResult, Stats
from orb.challenge import ChallengeReport

INK, MUTED, LINE, PANEL = "#14213d", "#5c677d", "#d9dee7", "#ffffff"
COLOURS = {"passed": "#1b7f5c", "failed": "#c8453b", "unfinished": "#a9b2c0"}


def money(value: float, places: int = 0) -> str:
    return f"{'-' if value < 0 else ''}${abs(value):,.{places}f}"


def verdict(stats: Stats, stressed: Stats) -> str:
    if stats.trades < 100:
        return "Not enough trades to judge"
    if stats.net <= 0:
        return "Loses money after costs"
    if stats.low <= 0:
        return "Profit could just be luck"
    if stressed.net <= 0:
        return "Profit disappears if costs double"
    return "Promising: now check unseen data"


def render(title: str, subtitle: str, results: list[DayResult], stats: Stats, stressed: Stats | None,
           report: ChallengeReport, synthetic: bool, conclusion: str | None = None) -> str:
    out = []

    def text(x, y, value, size=16, colour=INK, weight=400, anchor="start"):
        out.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{colour}" font-weight="{weight}" '
                   f'text-anchor="{anchor}">{escape(str(value))}</text>')

    def panel(x, y, w, h):
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{PANEL}" stroke="{LINE}"/>')

    text(40, 58, title, 28, weight=700)
    text(40, 86, subtitle, 15, MUTED)
    if synthetic:
        out.append('<rect x="860" y="34" width="300" height="36" rx="6" fill="#fff0c2"/>')
        text(1010, 58, "DEMO: INVENTED PRICES", 16, "#7a5200", 700, "middle")

    panel(40, 110, 360, 300)
    text(64, 146, f"{report.rules.name} challenge", 16, MUTED)
    rate = report.pass_rate
    text(64, 226, "n/a" if rate is None else f"{rate:.0%}", 76, weight=700)
    text(64, 256, "of finished attempts passed", 16, MUTED)
    counts, total, x = report.counts, len(report.attempts), 64.0
    for name, colour in COLOURS.items():
        width = 312 * counts[name] / total
        out.append(f'<rect x="{x:.1f}" y="280" width="{width:.1f}" height="16" fill="{colour}"/>')
        x += width
    for i, (name, colour) in enumerate(COLOURS.items()):
        y = 328 + i * 26
        out.append(f'<rect x="64" y="{y - 11}" width="12" height="12" rx="2" fill="{colour}"/>')
        text(86, y, name.capitalize(), 15)
        days = report.typical_days(name)
        text(376, y, f"{counts[name]}" + (f"  (typically {days} days)" if days and name != "unfinished" else ""),
             15, MUTED, anchor="end")

    panel(420, 110, 740, 300)
    text(444, 146, "Profit after costs", 16, MUTED)
    curve, running = [0.0], 0.0
    for result in results:
        running += result.pnl
        curve.append(running)
    low, high = min(curve), max(curve)
    span = (high - low) or 1.0
    left, right, top, bottom = 520, 1136, 170, 372
    px = lambda i: left + (right - left) * i / max(1, len(curve) - 1)
    py = lambda v: bottom - (bottom - top) * (v - low) / span
    marks = [high, low] + ([0.0] if min(high, -low) > span * 0.1 else [])
    for value in marks:
        out.append(f'<line x1="{left}" x2="{right}" y1="{py(value):.1f}" y2="{py(value):.1f}" stroke="{LINE}"/>')
        text(left - 10, round(py(value) + 5, 1), money(value), 13, MUTED, anchor="end")
    points = " ".join(f"{px(i):.1f},{py(v):.1f}" for i, v in enumerate(curve))
    out.append(f'<polyline points="{points}" fill="none" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>')
    text(left, 397, results[0].date, 13, MUTED)
    text(right, 397, results[-1].date, 13, MUTED, anchor="end")

    factor = "n/a" if stats.profit_factor is None else f"{stats.profit_factor:.2f}"
    cells = (("Net profit", money(stats.net)), ("Trades", f"{stats.trades:,}"),
             ("Win rate", f"{stats.win_rate:.0%}"), ("Average trade", money(stats.expectancy, 2)),
             ("Profit factor", factor), ("Worst drop", money(stats.drawdown)),
             ("If costs double", money(stressed.net)) if stressed else ("Losing streak", stats.losing_streak))
    panel(40, 430, 1120, 110)
    for i, (label, value) in enumerate(cells):
        text(64 + i * 156, 470, label, 14, MUTED)
        text(64 + i * 156, 506, value, 25, weight=700)

    panel(40, 560, 1120, 100)
    text(64, 601, f"Verdict: {conclusion or verdict(stats, stressed)}", 22, weight=700)
    text(64, 634, "Past results do not predict future profit. Attempts start on every trading day, so they overlap.", 14, MUTED)
    body = "\n".join(out)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 690" '
            f'font-family="system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif">\n'
            f'<rect width="1200" height="690" fill="#f3f5f9"/>\n{body}\n</svg>\n')
