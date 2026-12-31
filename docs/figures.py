"""Draws the README figures from docs/data.js. Run: python docs/figures.py"""

import json
from datetime import date
from html import escape
from itertools import accumulate
from pathlib import Path

HERE = Path(__file__).parent
INK, MUTED, GRID, GREY, GREEN, RED, BAND = "#1c1c1c", "#626262", "#e6e6e6", "#a3a3a3", "#0b7d45", "#c4281a", "#f3f3f3"
DATA = json.loads((HERE / "data.js").read_text().removeprefix("window.ORB = ").rstrip().removesuffix(";"))
DATES = [date.fromisoformat(d) for d in DATA["dates"]]
CUT = DATA["cut"]
# The days the models were retrained: every 126 trading days.
RETRAINED = [DATES[i] for i in range(2, len(DATES), 126)]


def money(value):
    return f"{'-' if value < 0 else ''}${abs(value):,.0f}"


class Figure:
    def __init__(self, name, title, subtitle, height, width=1000):
        self.name, self.title, self.size, self.parts = name, title, (width, height), []
        self.text(40, 50, title, 24, weight=700)
        self.text(40, 76, subtitle, 15, MUTED)

    def text(self, x, y, value, size=14, colour=INK, weight=400, anchor="start"):
        self.parts.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{colour}" font-weight="{weight}" '
                          f'text-anchor="{anchor}">{escape(str(value))}</text>')

    def line(self, x0, y0, x1, y1, colour=GRID, width=1):
        self.parts.append(f'<path d="M{x0:.1f} {y0:.1f}L{x1:.1f} {y1:.1f}" stroke="{colour}" stroke-width="{width}"/>')

    def box(self, x, y, w, h, colour, radius=0):
        self.parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{radius}" fill="{colour}"/>')

    def curve(self, points, colour, width=2):
        path = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
        self.parts.append(f'<polyline points="{path}" fill="none" stroke="{colour}" stroke-width="{width}" stroke-linejoin="round"/>')

    def save(self):
        w, h = self.size
        body = "\n".join(self.parts)
        (HERE / "images" / f"{self.name}.svg").write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(self.title)}" '
            f'font-family="system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif">\n'
            f'<rect width="{w}" height="{h}" fill="#ffffff"/>\n{body}\n</svg>\n')


def trade():
    f = Figure("trade", "How one trade works", "An example of a long trade. A short is the same, upside down.", 445)
    closes = [52, 47, 55, 49, 53, 50, 56, 51, 54, 66, 70, 67, 74, 79, 76, 84, 90, 87, 95, 101, 98, 107, 113, 110, 118, 125]
    opens = [49, *closes[:-1]]
    left, step = 70, 29
    x, y = lambda i: left + i * step, lambda p: 400 - (p - 38) * 3
    high, low, entry = 60, 42, 9
    middle, end = (high + low) / 2, x(len(closes) - 1)
    f.box(left - 16, y(high), 5 * step - 1, y(low) - y(high), "#e9e9e9")
    for level in (high, low):
        f.line(left - 16, y(level), end + 20, y(level), "#bdbdbd")
    for i, (o, c) in enumerate(zip(opens, closes)):
        colour = GREEN if i == entry else INK
        # The first five candles stay inside the range they define.
        top, bottom = max(o, c) + 3, min(o, c) - 3
        if i < 5:
            top, bottom = (high if i == 2 else min(top, high)), (low if i == 1 else max(bottom, low))
        f.line(x(i), y(top), x(i), y(bottom), colour, 1.5)
        f.box(x(i) - 7, y(max(o, c)), 14, max(2, (abs(o - c)) * 3), colour, 1.5)
    f.line(x(entry), y(middle), end + 20, y(middle), RED, 2)
    f.line(end, y(closes[-1]) - 24, end, y(low), MUTED)
    f.text(left - 16, y(low) + 24, "1. First five minutes set the range", 14, weight=600)
    f.text(x(entry) + 8, y(closes[entry]) - 54, "2. Price closes outside it", 14, weight=600, anchor="end")
    f.text(x(entry) + 8, y(closes[entry]) - 35, "The models decide whether to trade", 14, MUTED, anchor="end")
    f.text(end + 28, y(middle) + 5, "3. Stop in the middle", 14, weight=600)
    f.text(end + 28, y(middle) + 24, "At most $250 at risk", 14, MUTED)
    f.text(end + 28, y(closes[-1]) + 5, "4. Sell before the close", 14, weight=600)
    f.text(end + 28, y(closes[-1]) + 24, "Or at 10 times the risk", 14, MUTED)
    f.save()


def profit():
    f = Figure("profit", "Profit over time", "Simulated on real QQQ prices, after slippage, risking $250 a trade", 500)
    x0, x1, y0, y1 = 100, 800, 440, 120
    x, y = lambda i: x0 + (x1 - x0) * i / (len(DATES) - 1), lambda v: y0 - (y0 - y1) * v / 70_000
    f.box(x(CUT), y1 - 28, x1 - x(CUT), y0 - y1 + 28, BAND)
    f.text(x(CUT) + 10, y1 - 9, "Test period", 14, MUTED, 600)
    for tick in range(0, 70_001, 10_000):
        f.line(x0, y(tick), x1, y(tick), "#bdbdbd" if tick == 0 else GRID)
        f.text(x0 - 12, y(tick) + 5, money(tick), 13, MUTED, anchor="end")
    for year in range(2019, 2027):
        f.text(x(next(i for i, d in enumerate(DATES) if d.year == year)), y0 + 26, year, 13, MUTED)
    for key, label, colour, width in (("everything", "Every breakout", GREY, 2), ("chosen", "My bot", GREEN, 2.5)):
        total = list(accumulate(DATA[key]))
        f.curve([(x(i), y(v)) for i, v in enumerate(total)], colour, width)
        f.box(x1 + 14, y(total[-1]) - 6, 10, 10, colour, 2)
        f.text(x1 + 32, y(total[-1]) + 4, label, 15, weight=600)
        f.text(x1 + 32, y(total[-1]) + 24, money(total[-1]), 14, MUTED)
    f.save()


def testing():
    f = Figure("testing", "Learn, then trade", "Each row is one retrain. The models only ever learn from days before the ones they trade.", 520)
    x0, x1, top, row = 40, 960, 134, 20
    start, finish = date(2016, 1, 4), DATES[-1]
    x = lambda d: x0 + (x1 - x0) * (d - start).days / (finish - start).days
    f.box(40, 98, 12, 12, "#cfcfcf", 2)
    f.text(60, 109, "Learn from", 14)
    f.box(160, 98, 12, 12, INK, 2)
    f.text(180, 109, "Trade, used to pick the settings", 14)
    f.box(410, 98, 12, 12, GREEN, 2)
    f.text(430, 109, "Trade, test period", 14)
    bottom = top + row * len(RETRAINED)
    for year in range(2016, 2027):
        at = x(max(start, date(year, 1, 1)))
        f.line(at, top - 6, at, bottom + 6)
        f.text(at, bottom + 26, year, 13, MUTED)
    for i, (begin, stop) in enumerate(zip(RETRAINED, [*RETRAINED[1:], finish])):
        y = top + i * row
        f.box(x0, y, x(begin) - x0 - 2, row - 7, "#cfcfcf", 2)
        split = min(max(DATES[CUT], begin), stop)
        for a, b, colour in ((begin, split, INK), (split, stop, GREEN)):
            if b > a:
                f.box(x(a), y, x(b) - x(a), row - 7, colour, 2)
    f.save()


def models():
    f = Figure("models", "The seven models and their average", "Profit from January 2019 to December 2026, using the same trading rules", 440)
    totals = sorted(((v[-1], k) for k, v in DATA["curves"].items()), reverse=True)
    x0, scale = 220, 620 / totals[0][0]
    for i, (value, name) in enumerate(totals):
        y, used = 112 + i * 38, name == "average of all"
        f.text(x0 - 16, y + 15, "Average (used)" if used else name.capitalize(), 15, weight=700 if used else 400, anchor="end")
        f.box(x0, y, value * scale, 20, GREEN if used else "#bdbdbd", 3)
        f.text(x0 + value * scale + 10, y + 15, money(value) if value else "No trades", 15, INK if used else MUTED, 700 if used else 400)
    f.line(x0, 102, x0, 112 + len(totals) * 38 - 8, "#8a8a8a")
    f.save()


if __name__ == "__main__":
    (HERE / "images").mkdir(exist_ok=True)
    for draw in (trade, profit, testing, models):
        draw()
