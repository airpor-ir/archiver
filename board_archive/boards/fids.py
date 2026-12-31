"""The board of the Iran Airports Company, https://fids.airport.ir, which has one page for each airport.

The page holds up to four tables: ``input`` and ``output`` (domestic arrivals and departures), and at some
airports ``internal`` and ``external`` (international arrivals and departures). They list the
flights from about 12 hours ago, also those that are done, to about 18 hours ahead.

What to know about it:

- **The date column is wrong.** On Wednesday 2026-12-30 it gave tomorrow's flights, called Thursday, the date
  2027-01-01, and today's international flights too. The weekday next to the scheduled time is right, so the
  date is worked out from that (see :func:`scheduled_at`) and the column is not used.
- **The day before is cleared after midnight**, also flights that are still delayed: at 02:21 on 2026-12-31 no
  flight of 2026-12-30 was left on any of the boards. Those never show how they ended.
- **Flights have no id**, so the archive makes one from the flight number (see ``store.assign_ids``).
- It is in Persian only. English names come from ``names``.
- A status holds several parts, with their times: ``تخمین نشست 12:40 | نشست12:39 | پایان دریافت بار``. The "actual
  time" column repeats the first of those times, which may be the estimate, so the times come from the status.
- A field without a value sometimes shows its name in the template, such as ``$register``.
- **It refuses visitors from outside Iran** (HTTP 403, "Access denied"), so the workflows read it through the
  proxy in ``BOARD_PROXY``. Kish and Qeshm do not mind.
- An airport number that does not exist gives a page without any table.
"""

from __future__ import annotations

import html
import os
import re
from datetime import datetime, timedelta

from ..airports import Airport
from ..flight import Board, Record, Row, bilingual, clock, local, make_record, near
from ..http import LayoutError, fetch
from ..names import airline, city, clean, key

TABLES = {
    "input": ("arrivals", "domestic"),
    "output": ("departures", "domestic"),
    "internal": ("arrivals", "international"),
    "external": ("departures", "international"),
}

# Monday is 0, as in date.weekday().
WEEKDAYS = {
    key(name): number
    for number, name in enumerate(("دوشنبه", "سه شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"))
}  # fmt: skip
WEEKDAYS[key("پنج شنبه")] = 3
WEEKDAYS[key("آدینه")] = 4

# The parts of a status: what the archive calls it, and which time comes with it.
STATUSES = {
    key(fa): (en, time)
    for fa, en, time in (
        ("طبق برنامه", "On Time", None),
        ("تاخیردارد", "Delayed", "estimated"),
        ("باطل شد", "Cancelled", None),  # its time is when that was announced
        ("پروازکرد", "Departed", "actual"),
        ("نشست", "Arrived", "actual"),
    )
}
REMARKS = {
    key(fa): (en, time)
    for fa, en, time in (
        ("تخمین نشست", "Estimated Landing", "estimated"),
        ("اعلام ورود", "Arrival Announced", None),
        ("دریافت بار", "Baggage Claim", None),
        ("پایان دریافت بار", "Baggage Claim Closed", None),
        ("پذیرش مسافر", "Check-in Now", None),
        ("پایان پذیرش مسافر", "Check-in Closed", None),
        ("ورود به سالن بازرسی", "Security Check", None),
        ("در حال سوار شدن", "Boarding", None),
        ("آماده پرواز", "Ready to Depart", None),
    )
}


def read(airport: Airport, moment: datetime, timeout: float = 30.0) -> Board:
    return fetch(airport.page, lambda text: parse(text, moment), timeout=timeout, proxy=os.environ.get("BOARD_PROXY") or None)


def parse(text: str, moment: datetime) -> Board:
    """The flights on a page that was read at ``moment`` (Tehran time)."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    board: Board = {"arrivals": [], "departures": []}
    found = set()
    # Each table is looked for between the start of its tab and that of the next one.
    tabs = list(re.finditer(r'<div id="(\w+)" class="tabcontent">', text))
    for number, tab in enumerate(tabs):
        if tab[1] not in TABLES:
            continue
        end = tabs[number + 1].start() if number + 1 < len(tabs) else len(text)
        table = re.search(r"<table.*?</table>", text[tab.end() : end], flags=re.S)
        if not table:
            raise LayoutError(f"the tab {tab[1]} has no table")
        found.add(tab[1])
        direction, flight_type = TABLES[tab[1]]
        for body in re.findall(r"<tr[^>]*>(.*?)</tr>", table[0], flags=re.S):
            cells = _cells(body)
            if cells:
                board[direction].append(Row(None, _record(direction, flight_type, cells, moment)))
    if not {"input", "output"} <= found:
        raise LayoutError("the page has no flight tables")
    return board


def _cells(body: str) -> dict[str, str]:
    """The cells of a row by their class. The one without a class, the registration, is ``""``."""
    cells = {}
    for attributes, content in re.findall(r"<td([^>]*)>(.*?)</td>", body, flags=re.S):
        name = re.search(r'class="([^"]*)"', attributes)
        value = clean(html.unescape(re.sub(r"<[^>]+>", " ", content)))
        # A template variable without a value, such as $register.
        cells[name[1] if name else ""] = "" if value.startswith("$") else value
    return cells


def scheduled_at(text: str, moment: datetime) -> datetime:
    """The date and time of ``چهارشنبه 10:05``: that weekday nearest to the reading."""
    at = clock(text)
    day = WEEKDAYS.get(key(re.sub(r"[\d:]+", "", text)))
    if at is None or day is None:
        raise LayoutError(f"not a weekday and a time: {text!r}")
    today = moment.date()
    offset = (day - today.weekday() + 3) % 7 - 3  # -3 to 3
    return datetime.combine(today + timedelta(days=offset), at)


def _record(direction: str, flight_type: str, cells: dict[str, str], moment: datetime) -> Record:
    try:
        scheduled = scheduled_at(cells["cell-day"], moment)
        number = cells["cell-fno"].upper()
        airport = cells["cell-orig" if direction == "arrivals" else "cell-dest"]
        name, status = cells["cell-airline"], cells["cell-status"]
    except KeyError as error:
        raise LayoutError(f"a flight has no {error} cell") from None
    if not number:
        raise LayoutError("a flight has no number")
    values = parse_status(status, scheduled)
    if not values.get("estimated") and not values.get("actual"):
        # The column still has the last estimate when the status has moved on to, say, "ready to depart".
        column = cells.get("cell-aircraft3") or cells.get("cell-dateTime2") or cells.get("cell-dateTime3")
        values["estimated"] = near(scheduled, clock(column))
    if direction == "arrivals":
        values["belt"] = cells.get("cell-aircraft2")
    else:
        values["check_in_text"] = cells.get("cell-counter")
    return make_record(
        direction,
        flight_number=number,
        airline=bilingual(airline(name, number), name),
        airport=bilingual(city(airport), airport),
        flight_type=flight_type,
        scheduled=local(scheduled),
        board_registration=registration(cells.get("")),
        board_aircraft=cells.get("cell-aircraft"),
        **values,
    )


def registration(text: str | None) -> str | None:
    """``EPJIA`` as it is painted on the aircraft, ``EP-JIA``."""
    text = (text or "").upper()
    return re.sub(r"^EP(?=[A-Z]{3}$)", "EP-", text) or None


def parse_status(text: str, scheduled: datetime) -> Record:
    """A status as the fields of a record. The last part of each kind is the current one."""
    values: Record = {"board_status": bilingual(None, text)}
    for part in filter(None, map(clean, text.split("|"))):
        words = clean(re.sub(r"\d{1,2}:\d{2}(:\d{2})?", "", part))
        for field, vocabulary in (("dispatch_status", STATUSES), ("remark", REMARKS)):
            if key(words) in vocabulary:
                en, time = vocabulary[key(words)]
                values[field] = bilingual(en, words)
                if time and clock(part):
                    values[time] = near(scheduled, clock(part))
                break
        else:
            values["remark"] = bilingual(None, words)
    return values
