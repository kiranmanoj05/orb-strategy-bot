"""Small Alpaca client: real prices, and a PAPER account only."""

import csv
import gzip
import json
import os
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from orb.market import session

DATA_URL = "https://data.alpaca.markets"
PAPER_URL = "https://paper-api.alpaca.markets"  # the live address is deliberately absent


class AlpacaError(ValueError):
    """`status` is the HTTP code, or None if no answer arrived."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # never forward the keys to another address


def _send(method: str, url: str, headers: dict, body: bytes | None) -> bytes:
    try:
        with build_opener(_NoRedirect()).open(Request(url, body, headers, method=method), timeout=20) as reply:
            return reply.read()
    except HTTPError as error:
        hints = {401: "keys were rejected", 403: "not allowed for these keys", 429: "too many requests"}
        raise AlpacaError(f"Alpaca said {error.code}: {hints.get(error.code, 'request failed')}", error.code) from None
    except (URLError, TimeoutError, OSError):
        raise AlpacaError("could not reach Alpaca") from None


class Alpaca:
    def __init__(self, key: str, secret: str, send=_send, sleep=time.sleep):
        self._headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret, "Content-Type": "application/json"}
        self._send, self._sleep = send, sleep

    @classmethod
    def from_environment(cls) -> "Alpaca":
        key, secret = os.environ.get("APCA_API_KEY_ID"), os.environ.get("APCA_API_SECRET_KEY")
        if not key or not secret:
            raise AlpacaError("set APCA_API_KEY_ID and APCA_API_SECRET_KEY in this terminal first (paper keys)")
        return cls(key, secret)

    def _read(self, url: str) -> dict | list:
        """GET is safe to repeat, so ride out short outages and rate limits."""
        for wait in (1, 5, 20, None):
            try:
                return json.loads(self._send("GET", url, self._headers, None))
            except AlpacaError as error:
                if wait is None or not (error.status is None or error.status == 429 or error.status >= 500):
                    raise
                self._sleep(wait)

    def account(self, method: str, path: str, data: dict | None = None, *, missing: bool = False):
        """Call the paper account. Anything that changes it is sent once, never repeated."""
        url = PAPER_URL + path
        try:
            if method == "GET":
                return self._read(url + ("?" + urlencode(data) if data else ""))
            reply = self._send(method, url, self._headers, json.dumps(data).encode() if data else None)
            return json.loads(reply) if reply else None
        except AlpacaError as error:
            if missing and error.status in (404, 422 if method == "DELETE" else 404):
                return None
            raise

    def minutes(self, symbol: str, start: datetime, end: datetime, feed: str):
        """Yield raw one-minute bars, oldest first."""
        query = {"timeframe": "1Min", "start": start.isoformat(), "end": end.isoformat(), "feed": feed,
                 "adjustment": "split", "limit": 10000, "sort": "asc"}
        while True:
            page = self._read(f"{DATA_URL}/v2/stocks/{symbol}/bars?{urlencode(query)}")
            yield from page.get("bars") or ()
            if not page.get("next_page_token"):
                return
            query["page_token"] = page["next_page_token"]
            self._sleep(0.35)  # free plan allows 200 requests a minute


def download(client: Alpaca, symbol: str, start: date, end: date | None, output: Path) -> int:
    """Save regular-hours minutes from every US exchange (free once 15 minutes old)."""
    yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
    end = min(end or yesterday, yesterday)
    if start > end:
        raise ValueError("start must be before end, and end must be in the past")
    if not output.name.endswith(".csv.gz"):
        raise ValueError("--output must end in .csv.gz")
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_name(output.name + ".part")
    count = 0
    first = datetime(start.year, start.month, start.day, tzinfo=timezone.utc)
    last = datetime(end.year, end.month, end.day, 23, 59, tzinfo=timezone.utc)
    with gzip.open(partial, "wt", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("ts_event", "open", "high", "low", "close", "volume", "symbol"))
        for bar in client.minutes(symbol, first, last, "sip"):
            stamp = datetime.fromisoformat(bar["t"].replace("Z", "+00:00"))
            hours = session(stamp.date())
            if hours and hours[0] <= stamp < hours[0] + timedelta(minutes=hours[1]):
                writer.writerow((bar["t"], bar["o"], bar["h"], bar["l"], bar["c"], bar["v"], symbol))
                count += 1
                if count % 50_000 == 0:
                    print(f"  {count:,} minutes, up to {stamp.date()}", flush=True)
    if not count:
        partial.unlink()
        raise ValueError("Alpaca returned no regular-hours prices for those dates")
    partial.replace(output)  # a failed download never replaces a good file
    return count
