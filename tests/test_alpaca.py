import json
from datetime import date, datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import pytest

from orb import alpaca
from orb.alpaca import Alpaca, AlpacaError, download
from orb.cli import main
from orb.data import load_csv
from orb.market import CONTRACTS, session
from orb.strategy import Settings, position_size

DAY = date(2026, 10, 9)


def bars(minutes, start=0):
    opens = session(DAY)[0]
    return [{"t": (opens + timedelta(minutes=start + m)).strftime("%Y-%m-%dT%H:%M:%SZ"),
             "o": 749.085, "h": 749.5, "l": 749, "c": 749.2, "v": 10} for m in range(minutes)]


class Server:
    def __init__(self, *replies):
        self.replies, self.urls = list(replies), []

    def __call__(self, method, url, headers, body):
        self.urls.append(url)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return json.dumps(reply).encode()


def client(server):
    return Alpaca("k", "s", send=server, sleep=lambda _: None)


def test_download_follows_pages_drops_extended_hours_and_loads(tmp_path):
    server = Server({"bars": bars(210, start=-10), "next_page_token": "abc"}, {"bars": bars(200, start=200)})
    path = tmp_path / "QQQ.csv.gz"
    assert download(client(server), "QQQ", DAY, DAY, path) == 390
    assert parse_qs(urlsplit(server.urls[1]).query)["page_token"] == ["abc"]
    assert parse_qs(urlsplit(server.urls[0]).query)["feed"] == ["sip"]
    day = load_csv(path, CONTRACTS["QQQ"]).days[0]
    assert len(day.bars) == 390 and day.bars[0].high == 74950


def test_short_outages_are_retried_but_bad_keys_are_not():
    server = Server(AlpacaError("down"), AlpacaError("busy", 429), {"bars": bars(1)})
    now = datetime.now(timezone.utc)
    assert len(list(client(server).minutes("QQQ", now, now, "sip"))) == 1
    server = Server(AlpacaError("no", 401), {"bars": []})
    with pytest.raises(AlpacaError):
        list(client(server).minutes("QQQ", now, now, "sip"))
    assert len(server.urls) == 1


def test_failed_download_keeps_the_old_file(tmp_path):
    path = tmp_path / "QQQ.csv.gz"
    path.write_bytes(b"good")
    server = Server({"bars": bars(5), "next_page_token": "x"}, AlpacaError("no", 403))
    with pytest.raises(AlpacaError):
        download(client(server), "QQQ", DAY, DAY, path)
    assert path.read_bytes() == b"good"


def test_missing_keys_give_a_clear_message(monkeypatch, capsys):
    monkeypatch.delenv("APCA_API_KEY_ID", raising=False)
    with pytest.raises(SystemExit):
        main(["fetch", "QQQ"])
    assert "APCA_API_KEY_ID" in capsys.readouterr().err


def test_only_the_paper_account_address_exists():
    source = open(alpaca.__file__).read()
    assert "https://paper-api.alpaca.markets" in source and "https://api.alpaca.markets" not in source


def test_share_positions_never_borrow():
    free = Settings(fee_per_side=0, slippage_ticks=0, risk_dollars=5000)
    assert position_size(75000, 74990, CONTRACTS["QQQ"], free) == 133  # $100,000 / $750
