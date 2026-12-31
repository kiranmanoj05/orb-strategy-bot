"""One picture of a model comparison: every month, the running total, every model."""

from collections import defaultdict
from html import escape

from orb.backtest import DayResult, summarise
from orb.report import money

INK, MUTED, GRID, PLANE = "#191919", "#666666", "#e7e7e7", "#f9f9f9"
GAIN, LOSS, ZERO = (37, 125, 224), (220, 60, 61), (239, 239, 239)
MODEL, OTHER = "#257de0", "#f47230"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def monthly(results: list[DayResult]) -> dict[tuple[int, int], float]:
    totals: dict[tuple[int, int], float] = defaultdict(float)
    for r in results:
        totals[r.date.year, r.date.month] += r.pnl
    return dict(totals)


def _fill(value: float, limit: float) -> tuple[str, str]:
    strength = min(1.0, abs(value) / limit) if limit else 0.0
    end = GAIN if value > 0 else LOSS
    rgb = [round(z + (e - z) * strength) for z, e in zip(ZERO, end)]
    return "#%02x%02x%02x" % tuple(rgb), "#ffffff" if strength > 0.75 else INK


def render_comparison(title: str, subtitle: str, chosen: list[DayResult], everything: list[DayResult],
                      table: dict[tuple[str, float], tuple[float, float]], later_from, conclusion: str, note: str) -> str:
    """`table` maps (model, share kept) to (average trade, trades). `later_from` is the first
    date that played no part in choosing the version, or None if there isn't one."""
    out: list[str] = []

    def text(x, y, value, size=14, colour=INK, weight=400, anchor="start"):
        out.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{colour}" font-weight="{weight}" '
                   f'text-anchor="{anchor}">{escape(str(value))}</text>')

    def cell(x, y, w, h, value, limit, label, hover, size=13):
        fill, ink = _fill(value, limit)
        out.append(f'<g><title>{escape(hover)}</title><rect x="{x:.1f}" y="{y:.1f}" width="{w - 2:.1f}" height="{h - 2}" rx="3" fill="{fill}"/>')
        text(x + w / 2 - 1, y + h / 2 + 4, label, size, ink, anchor="middle")
        out.append("</g>")

    months = monthly(chosen)
    years = sorted({y for y, _ in months})
    text(40, 52, title, 26, weight=700)
    text(40, 78, subtitle, 14, MUTED)
    text(40, 122, f"Profit after costs, every month  ({sum(v > 0 for v in months.values())} of {len(months)} made money)", 17, weight=600)
    left, width, high = 100, 76, 34
    for i, name in enumerate([*MONTHS, "Year"]):
        text(left + i * width + (12 if i == 12 else 0) + width / 2, 148, name, 13, MUTED, anchor="middle")
    limit = sorted(abs(v) for v in months.values())[int(len(months) * 0.9)] or 1.0
    y = 158
    for year in years:
        text(40, y + 22, year, 14, weight=600)
        for month in range(1, 13):
            if (value := months.get((year, month))) is not None:
                x = left + (month - 1) * width
                cell(x, y, width, high, value, limit, money(value), f"{MONTHS[month - 1]} {year}: {money(value)}")
                if later_from and (year, month) >= (later_from.year, later_from.month):
                    out.append(f'<rect x="{x}" y="{y + high - 5}" width="{width - 2}" height="3" fill="{INK}"/>')
        total = sum(v for (yr, _), v in months.items() if yr == year)
        text(left + 12 * width + 12 + width / 2, y + 22, money(total), 14, weight=700, anchor="middle")
        y += high
    if later_from:
        out.append(f'<rect x="{left}" y="{y + 11}" width="22" height="3" fill="{INK}"/>')
        text(left + 30, y + 17, f"Underlined: from {later_from}, not used to choose this version", 13, MUTED)

    top = y + 62
    text(40, top, "Running total", 17, weight=600)
    curves = []
    for results in (chosen, everything):
        total, line = 0.0, [0.0]
        for r in results:
            total += r.pnl
            line.append(total)
        curves.append(line)
    low, peak = min(map(min, curves)), max(map(max, curves))
    span = (peak - low) or 1.0
    x0, x1, y0, y1 = 100, 900, top + 250, top + 30
    px = lambda i: x0 + (x1 - x0) * i / max(1, len(chosen))
    py = lambda v: y0 - (y0 - y1) * (v - low) / span
    raw = span / 4
    step = next(s for s in (500, 1000, 2000, 5000, 10000, 20000, 50000, 10**6, 10**9) if s >= raw)
    tick = -(-low // step) * step
    while tick <= peak:
        out.append(f'<line x1="{x0}" x2="{x1}" y1="{py(tick):.1f}" y2="{py(tick):.1f}" stroke="{"#c2c2c2" if tick == 0 else GRID}"/>')
        text(x0 - 10, py(tick) + 4, money(tick), 13, MUTED, anchor="end")
        tick += step
    for i, r in enumerate(chosen):
        if i and r.date.year != chosen[i - 1].date.year:
            text(px(i), y0 + 22, r.date.year, 13, MUTED, anchor="middle")
    if later_from:
        cut = px(next(i for i, r in enumerate(chosen) if r.date >= later_from))
        out.append(f'<line x1="{cut:.1f}" x2="{cut:.1f}" y1="{y1 - 6}" y2="{y0}" stroke="{MUTED}" stroke-dasharray="4 4"/>')
        text(cut + 6, y1 + 2, "later days", 13, MUTED)
    ends = [py(line[-1]) for line in curves]
    if abs(ends[0] - ends[1]) < 40:
        middle, sign = sum(ends) / 2, 1 if ends[0] >= ends[1] else -1
        ends = [middle + 20 * sign, middle - 20 * sign]
    for line, colour, label, end in ((curves[1], OTHER, "Every breakout", ends[1]), (curves[0], MODEL, "Selective model", ends[0])):
        points = " ".join(f"{px(i):.1f},{py(v):.1f}" for i, v in enumerate(line))
        out.append(f'<polyline points="{points}" fill="none" stroke="{colour}" stroke-width="2" stroke-linejoin="round"/>')
        out.append(f'<rect x="{x1 + 12}" y="{end - 8:.1f}" width="10" height="10" rx="2" fill="{colour}"/>')
        text(x1 + 28, end + 1, label, 14, weight=600)
        text(x1 + 28, end + 18, money(line[-1]), 13, MUTED)

    top = y0 + 72
    text(40, top, "Every model, and how picky it was", 17, weight=600)
    text(40, top + 22, "Average profit per trade on development days, with the number of trades. Averaged over four range and stop settings.", 13, MUTED)
    names, keeps = list(dict.fromkeys(m for m, _ in table)), list(dict.fromkeys(k for _, k in table))
    for i, keep in enumerate(keeps):
        text(210 + i * 200 + 100, top + 50, "Any predicted profit" if keep == 1 else f"Best {keep:.0%} only", 13, MUTED, anchor="middle")
    largest = max(abs(a) for a, n in table.values() if n >= 50) if any(n >= 50 for _, n in table.values()) else 1.0
    y = top + 60
    for name in names:
        text(40, y + 22, name.capitalize(), 14)
        for i, keep in enumerate(keeps):
            average, trades = table[name, keep]
            few = trades < 50
            cell(210 + i * 200, y, 200, high, 0 if few else average, largest,
                 "almost no trades" if few else f"{money(average)}  ({trades:,.0f} trades)", f"{name}: {money(average, 2)} a trade, {trades:,.0f} trades")
        y += high
    s = summarise(chosen)
    y += 36
    text(40, y, conclusion, 19, weight=700)
    text(40, y + 26, note, 14, MUTED)
    text(40, y + 48, f"{s.trades:,} trades on {s.days:,} days. Win rate {s.win_rate:.0%}. Worst drop {money(s.drawdown)}. Past results do not predict future profit.", 14, MUTED)
    height = y + 76
    body = "\n".join(out)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 {height}" '
            f'font-family="system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif">\n'
            f'<rect width="1120" height="{height}" fill="{PLANE}"/>\n{body}\n</svg>\n')
