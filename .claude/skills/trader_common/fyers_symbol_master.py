"""Read FYERS' public NSE cash-market symbol master and validate tick sizes."""

import csv
import datetime
import io
import os
import urllib.error
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from trader_common import verified_https

URL = "https://public.fyers.in/sym_details/NSE_CM.csv"
HOST = "public.fyers.in"
TIMEOUT = 120
MAX_BYTES = 20 * 1024 * 1024
MAX_AGE = datetime.timedelta(days=1)
EXPECTED_COLUMNS = 21


class SymbolMasterError(Exception):
    """The FYERS symbol master was unavailable or malformed."""


def parse(data, symbol=None):
    """Parse documented headerless FYERS NSE_CM rows and optionally select one symbol."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SymbolMasterError("FYERS symbol master is not UTF-8: %s" % exc)
    selected = {}
    rows = 0
    try:
        for row in csv.reader(io.StringIO(text)):
            if not row:
                continue
            if len(row) != EXPECTED_COLUMNS:
                raise SymbolMasterError("FYERS symbol master row has %d columns; expected %d"
                                        % (len(row), EXPECTED_COLUMNS))
            ticker = row[9].strip()
            if not ticker.startswith("NSE:") or not ticker.endswith("-EQ"):
                continue
            bare = ticker[4:-3].upper()
            try:
                tick_size = Decimal(row[4].strip())
                lot_size = int(row[3])
            except (InvalidOperation, ValueError) as exc:
                raise SymbolMasterError("invalid tick size or lot size for %s: %s" % (ticker, exc))
            if not tick_size.is_finite() or tick_size <= 0 or lot_size <= 0:
                raise SymbolMasterError("invalid tick size or lot size for %s" % ticker)
            rows += 1
            selected[bare] = {
                "symbol": bare,
                "fyers_symbol": ticker,
                "name": row[1].strip(),
                "tick_size": tick_size,
                "lot_size": lot_size,
                "isin": row[5].strip(),
                "last_update": row[7].strip(),
            }
    except csv.Error as exc:
        raise SymbolMasterError("FYERS symbol master CSV is malformed: %s" % exc)
    if not rows:
        raise SymbolMasterError("FYERS symbol master contains no NSE equity rows")
    if symbol is None:
        return selected
    match = selected.get(str(symbol).upper())
    if match is None:
        raise SymbolMasterError("FYERS symbol master has no NSE cash-equity record for %s" % symbol)
    return match


def _read_fresh_cache(path, now):
    if not path:
        return None
    try:
        stat = os.stat(path)
        age = now.timestamp() - stat.st_mtime
        if age < 0 or age > MAX_AGE.total_seconds() or stat.st_size > MAX_BYTES:
            return None
        with open(path, "rb") as fh:
            data = fh.read(MAX_BYTES + 1)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise SymbolMasterError("could not read FYERS symbol cache %s: %s" % (path, exc))
    if len(data) > MAX_BYTES:
        return None
    return data


def _download():
    import urllib.request
    request = urllib.request.Request(URL, headers={"User-Agent": "day-trader-skill/2.0"})
    try:
        with verified_https.urlopen(request, timeout=TIMEOUT) as response:
            final_host = urlsplit(response.geturl()).hostname
            if final_host != HOST:
                raise SymbolMasterError("FYERS redirected symbol master to an unexpected host")
            data = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise SymbolMasterError("FYERS symbol master returned HTTP %d" % exc.code)
    except urllib.error.URLError as exc:
        raise SymbolMasterError("could not reach FYERS symbol master: %s" % exc.reason)
    except TimeoutError:
        raise SymbolMasterError("FYERS symbol master request timed out")
    if len(data) > MAX_BYTES:
        raise SymbolMasterError("FYERS symbol master exceeded the %d-byte safety limit" % MAX_BYTES)
    return data


def load(symbol, cache_path="trader/state/fyers_nse_cm.csv", now=None):
    """Return one verified instrument row, downloading and atomically caching when stale."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    data = _read_fresh_cache(cache_path, now)
    if data is None:
        data = _download()
        parse(data, symbol)
        if cache_path:
            folder = os.path.dirname(cache_path)
            if folder:
                os.makedirs(folder, exist_ok=True)
            temp = cache_path + ".tmp"
            try:
                with open(temp, "wb") as fh:
                    fh.write(data)
                os.replace(temp, cache_path)
            except OSError as exc:
                try:
                    os.remove(temp)
                except OSError:
                    pass
                raise SymbolMasterError("could not cache FYERS symbol master at %s: %s"
                                        % (cache_path, exc))
    return parse(data, symbol)
