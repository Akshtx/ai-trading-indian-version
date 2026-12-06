"""Read-only adapters for filing data published by NSE's public website.

These endpoints are used by NSE's website but are not a documented public API.
Callers must surface source, filing time, and availability limits to users.
"""

import datetime
import json
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit

from trader_common import india_market, verified_https

SITE = "https://www.nseindia.com"
ARCHIVE_HOST = "nsearchives.nseindia.in"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
REFERER = SITE + "/"
TIMEOUT = 25


class NseFilingError(Exception):
    """A filing request failed or returned data in an unexpected format."""


def _read_url(url, referer=REFERER, allowed_hosts=None):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": referer,
        },
    )
    try:
        with verified_https.urlopen(request, timeout=TIMEOUT) as response:
            final_host = urlsplit(response.geturl()).hostname
            if final_host not in (allowed_hosts or (ARCHIVE_HOST, "www.nseindia.com", "www.nseindia.in")):
                raise NseFilingError("NSE redirected the request to an unexpected host")
            return response.read()
    except urllib.error.HTTPError as exc:
        raise NseFilingError("NSE returned HTTP %d for %s" % (exc.code, url))
    except urllib.error.URLError as exc:
        raise NseFilingError("could not reach NSE for %s: %s" % (url, exc.reason))
    except TimeoutError:
        raise NseFilingError("NSE request timed out for %s" % url)


def _api_json(path, params):
    url = SITE + "/api/" + path + "?" + urllib.parse.urlencode(params)
    try:
        raw = _read_url(url, allowed_hosts=("www.nseindia.com", "www.nseindia.in"))
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NseFilingError("NSE returned invalid JSON for %s: %s" % (url, exc))


def _date_param(value, name):
    if value in (None, ""):
        return None
    try:
        day = datetime.date.fromisoformat(str(value))
    except ValueError:
        raise NseFilingError("%s must be an ISO date (YYYY-MM-DD)" % name)
    return day.strftime("%d-%m-%Y")


def corporate_announcements(symbol, since=None, until=None):
    """Return NSE equity announcements, newest-first, for one NSE symbol."""
    symbol = india_market.nse_symbol(symbol)
    params = {"index": "equities", "symbol": symbol}
    from_date, to_date = _date_param(since, "since"), _date_param(until, "until")
    if (from_date is None) != (to_date is None):
        raise NseFilingError("since and until must be provided together")
    if from_date:
        params.update({"from_date": from_date, "to_date": to_date})
    rows = _api_json("corporate-announcements", params)
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise NseFilingError("NSE announcements response was not a list of records")
    return rows


def financial_results(symbol, since=None, until=None):
    """Return NSE quarterly equity result filings for one NSE symbol."""
    symbol = india_market.nse_symbol(symbol)
    params = {"index": "equities", "symbol": symbol, "period": "Quarterly"}
    from_date, to_date = _date_param(since, "since"), _date_param(until, "until")
    if (from_date is None) != (to_date is None):
        raise NseFilingError("since and until must be provided together")
    if from_date:
        params.update({"from_date": from_date, "to_date": to_date})
    rows = _api_json("corporates-financial-results", params)
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise NseFilingError("NSE financial-results response was not a list of records")
    return rows


def insider_disclosures(symbol):
    """Return NSE equity insider-trading filings and their XBRL links."""
    symbol = india_market.nse_symbol(symbol)
    result = _api_json(
        "corporates-pit-gg",
        {"index": "equities", "symbol": symbol},
    )
    if not isinstance(result, dict) or not isinstance(result.get("data"), list):
        raise NseFilingError("NSE insider-filings response has no data list")
    if any(not isinstance(row, dict) for row in result["data"]):
        raise NseFilingError("NSE insider-filings response contains an invalid record")
    return result["data"]


def xbrl_bytes(url):
    """Fetch an NSE XBRL attachment only from the official archive host."""
    parsed = urlsplit(str(url or ""))
    try:
        port = parsed.port
    except ValueError:
        raise NseFilingError("refusing XBRL URL with an invalid port")
    if (parsed.scheme != "https" or parsed.hostname != ARCHIVE_HOST
            or parsed.username or parsed.password or port not in (None, 443)):
        raise NseFilingError("refusing XBRL URL outside the official NSE archive host")
    return _read_url(str(url), referer=SITE + "/", allowed_hosts=(ARCHIVE_HOST,))


def parse_xbrl(data):
    """Parse an XBRL XML document, reporting malformed filings explicitly."""
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise NseFilingError("NSE XBRL filing is not valid XML: %s" % exc)


def local_name(tag):
    """Return an XML element's local name without its namespace."""
    return tag.rsplit("}", 1)[-1]
