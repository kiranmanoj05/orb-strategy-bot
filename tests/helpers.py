from datetime import date

from orb.market import Bar, Day

DATE = date(2026, 10, 9)


def make_day(moves, minutes=390, day=DATE):
    """Flat day at 1000 with an opening range of 990-1010, plus {minute: (o, h, l, c)}."""
    bars = []
    last = 1000
    for m in range(minutes):
        if m in moves:
            o, h, l, c = moves[m]
        elif m < 15:
            o, h, l, c = 1000, 1010, 990, 1000
        else:
            o = h = l = c = last
        last = c
        bars.append(Bar(m, o, h, l, c, 100))
    return Day(day, "MNQZ6", tuple(bars), minutes)
