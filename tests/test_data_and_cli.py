import gzip
import xml.etree.ElementTree as ET
from datetime import date, timedelta

import pytest

from orb.cli import main
from orb.data import load_csv, synthetic
from orb.market import CONTRACTS, session

MNQ = CONTRACTS["MNQ"]
HEADER = "ts_event,open,high,low,close,volume,symbol\n"


def rows(day, symbol="MNQZ6", volume=100, skip=(), price="20000.25", raw=False):
    opens, minutes = session(day)
    out = []
    for m in range(minutes):
        if m in skip:
            continue
        stamp = opens + timedelta(minutes=m)
        ts = str(int(stamp.timestamp()) * 10**9) if raw else stamp.strftime("%Y-%m-%dT%H:%M:%S.000000000Z")
        out.append(f"{ts},{price},{price},{price},{price},{volume},{symbol}\n")
    return "".join(out)


def save(tmp_path, body, name="d.csv"):
    path = tmp_path / name
    path.write_text(HEADER + body)
    return path


def test_loads_iso_and_raw_databento_formats(tmp_path):
    day = date(2026, 10, 9)
    a = load_csv(save(tmp_path, rows(day)), MNQ)
    b = load_csv(save(tmp_path, rows(day, price="20000250000000", raw=True), "raw.csv"), MNQ)
    assert a.days == b.days and len(a.days[0].bars) == 390 and a.days[0].bars[0].open == 80001


def test_reads_gzip(tmp_path):
    path = tmp_path / "d.csv.gz"
    with gzip.open(path, "wt") as handle:
        handle.write(HEADER + rows(date(2026, 10, 9)))
    assert len(load_csv(path, MNQ).days) == 1


def test_contract_changeover_uses_yesterdays_volume(tmp_path):
    body = ""
    for day, old, new in ((date(2026, 9, 14), 900, 100), (date(2026, 9, 15), 100, 900), (date(2026, 9, 16), 50, 950)):
        body += rows(day, "MNQU6", old) + rows(day, "MNQZ6", new) + rows(day, "MNQU6-MNQZ6", 9999)
    data = load_csv(save(tmp_path, body), MNQ)
    assert [d.symbol for d in data.days] == ["MNQU6", "MNQZ6"]
    assert data.skipped == ((date(2026, 9, 14), "used only to pick the active contract"),)


def test_bad_days_are_skipped_and_reported(tmp_path):
    body = (rows(date(2026, 10, 5)) + rows(date(2026, 10, 6), skip=[3])
            + rows(date(2026, 10, 7), skip=range(100, 110)) + rows(date(2026, 10, 9), skip=[200]))
    data = load_csv(save(tmp_path, body), MNQ)
    assert [d.date.day for d in data.days] == [5, 9]
    assert [(d.day, r) for d, r in data.skipped] == [
        (6, "gap in the first 30 minutes"), (7, "10 missing minutes"), (8, "no data")]


def test_early_close_and_clock_change():
    assert session(date(2026, 11, 27))[1] == 210
    assert session(date(2026, 12, 25)) is None
    assert (session(date(2026, 10, 30))[0].hour, session(date(2026, 11, 2))[0].hour) == (13, 14)


@pytest.mark.parametrize("body,message", [
    ("2026-10-09T13:30:00Z,20000.1,20000.1,20000.1,20000.1,1,MNQZ6\n", "not a valid MNQ price"),
    ("2026-10-09T13:30:00,1,1,1,1,1,MNQZ6\n", "timezone"),
    ("2026-10-09T13:30:00Z,2,1,1,2,1,MNQZ6\n", "high/low"),
    ("2026-10-09T13:30:00Z,1,1,1,1,1,MNQZ6\n" * 2, "duplicate"),
    ("2026-10-09T13:30:00Z,1,1,1,1,1,ESZ6\n", "no regular-hours MNQ data"),
])
def test_bad_data_is_rejected(tmp_path, body, message):
    with pytest.raises(ValueError, match=message):
        load_csv(save(tmp_path, body), MNQ)


def test_demo_is_repeatable_and_labelled(tmp_path, capsys):
    first, second = tmp_path / "a.svg", tmp_path / "b.svg"
    assert main(["demo", "--output", str(first)]) == 0
    assert "invented" in capsys.readouterr().out
    main(["demo", "--output", str(second)])
    assert first.read_text() == second.read_text()
    assert "DEMO: INVENTED PRICES" in first.read_text()
    ET.fromstring(first.read_text())


def test_recent_days_are_held_back_until_final(tmp_path, capsys):
    ticks = MNQ.tick_size
    body = ""
    for day in synthetic(20).days:
        opens = session(day.date)[0]
        for b in day.bars:
            stamp = (opens + timedelta(minutes=b.minute)).isoformat()
            body += f"{stamp},{b.open*ticks},{b.high*ticks},{b.low*ticks},{b.close*ticks},100,MNQ.v.0\n"
    path, sheet = save(tmp_path, body), str(tmp_path / "s.svg")
    main(["test", str(path), "--output", sheet])
    out = capsys.readouterr().out
    assert "16 development days" in out and "held back" in out
    main(["test", str(path), "--final", "--output", sheet])
    assert "4 held-back days" in capsys.readouterr().out


def test_cli_errors_are_short(tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        main(["test", str(tmp_path / "missing.csv")])
    assert stop.value.code == 2 and "Traceback" not in capsys.readouterr().err
