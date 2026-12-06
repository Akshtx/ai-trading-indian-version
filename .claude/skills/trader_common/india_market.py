"""NSE cash-equity conventions shared by the standalone skill scripts."""

import datetime
import re

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30), "IST")
OPEN = datetime.time(9, 15)
CLOSE = datetime.time(15, 30)
CALENDAR_YEARS = (2026,)

NSE_HOLIDAYS = {
    "2026-01-15": "Municipal Corporation Election (Maharashtra)",
    "2026-01-26": "Republic Day",
    "2026-03-03": "Holi",
    "2026-03-26": "Shri Ram Navami",
    "2026-03-31": "Shri Mahavir Jayanti",
    "2026-04-03": "Good Friday",
    "2026-04-14": "Dr. Baba Saheb Ambedkar Jayanti",
    "2026-05-01": "Maharashtra Day",
    "2026-05-28": "Bakri Id",
    "2026-06-26": "Muharram",
    "2026-09-14": "Ganesh Chaturthi",
    "2026-10-02": "Mahatma Gandhi Jayanti",
    "2026-10-20": "Dussehra",
    "2026-11-10": "Diwali-Balipratipada",
    "2026-11-24": "Prakash Gurpurb Sri Guru Nanak Dev",
    "2026-12-25": "Christmas",
}

# The 2026 Muhurat continuous-trading session; ordinary weekends remain closed.
SPECIAL_SESSIONS = {
    "2026-11-08": (datetime.time(14, 20), datetime.time(15, 30), "Diwali Muhurat"),
}

_SYMBOL = re.compile(r"^[A-Z0-9][A-Z0-9&-]{0,19}$")


def to_ist(utc):
    """Convert an aware or naive-UTC datetime to naive IST wall time."""
    if utc.tzinfo is not None:
        utc = utc.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return utc + datetime.timedelta(hours=5, minutes=30)


def ist_to_utc(local):
    """Convert naive IST wall time to naive UTC."""
    return local - datetime.timedelta(hours=5, minutes=30)


def parse_now(text, error_cls=ValueError):
    """Parse ISO time to naive UTC; timestamps without offsets mean IST."""
    if not text:
        return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0, tzinfo=None)
    try:
        value = datetime.datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError:
        raise error_cls('--now wants an ISO time in IST (for example "2026-12-04 09:15") or UTC')
    if value.tzinfo is None:
        return ist_to_utc(value)
    return (value - value.utcoffset()).replace(tzinfo=None)


def nse_symbol(value):
    """Normalize an NSE cash symbol from bare, Yahoo, or FYERS notation."""
    value = str(value or "").strip().upper()
    if ":" in value:
        exchange, value = value.split(":", 1)
        if exchange != "NSE":
            raise ValueError("only NSE symbols are supported")
    if value.endswith(".NS"):
        value = value[:-3]
    elif value.endswith(".BO"):
        raise ValueError("BSE symbols are not supported; use an NSE symbol")
    if value.endswith("-EQ"):
        value = value[:-3]
    if not _SYMBOL.fullmatch(value):
        raise ValueError("invalid NSE cash-equity symbol: %r" % value)
    return value


def yahoo_symbol(value):
    return nse_symbol(value) + ".NS"


def fyers_symbol(value):
    return "NSE:%s-EQ" % nse_symbol(value)


def calendar_known(day):
    return day.year in CALENDAR_YEARS


def trading_day(day):
    """Return whether the date is an NSE cash trading day and the reason."""
    key = day.isoformat()
    if key in SPECIAL_SESSIONS:
        return True, SPECIAL_SESSIONS[key][2]
    if not calendar_known(day):
        return False, "NSE holiday calendar for %s is not verified" % day.year
    if day.weekday() >= 5:
        return False, "weekend"
    if key in NSE_HOLIDAYS:
        return False, "NSE holiday: " + NSE_HOLIDAYS[key]
    return True, ""


def session(day):
    """Return the verified continuous-market hours, or None if not verified/open."""
    if day.isoformat() in SPECIAL_SESSIONS:
        start, end, _ = SPECIAL_SESSIONS[day.isoformat()]
        return start, end
    ok, _ = trading_day(day)
    return (OPEN, CLOSE) if ok else None


def market_status(now_utc):
    local = to_ist(now_utc)
    day = local.date()
    _, reason = trading_day(day)
    hours = session(day)
    is_open = bool(hours and hours[0] <= local.time() < hours[1])
    if is_open:
        reason = "regular session"
    elif hours and local.time() < hours[0]:
        reason = "before the open"
    elif hours and local.time() >= hours[1]:
        reason = "after the close"
    result = {
        "now_ist": local.strftime("%Y-%m-%d %H:%M"),
        "date": day.isoformat(),
        "weekday": local.strftime("%A"),
        "calendar_known": calendar_known(day),
        "open": is_open,
        "reason": reason,
        "special_session": SPECIAL_SESSIONS.get(day.isoformat(), (None, None, None))[2],
    }
    if hours:
        result["opens"], result["closes"] = hours[0].strftime("%H:%M"), hours[1].strftime("%H:%M")
    return result
