---
pretty_name: Iran Airport Flight Boards
language:
- en
- fa
license:
- cc-by-4.0
- odbl
- other
task_categories:
- tabular-regression
- tabular-classification
- time-series-forecasting
tags:
- aviation
- flights
- flight-delays
- airports
- iran
- transportation
- open-data
configs:
- config_name: flights
  data_files: flights.parquet
  default: true
- config_name: changes
  data_files: changes.parquet
- config_name: aircraft
  data_files: aircraft.parquet
- config_name: airports
  data_files: airports.parquet
---

# Iran Airport Flight Boards

Every flight on the public flight boards of {{AIRPORTS}} Iranian airports, read every 10 minutes, with every change the
boards showed: new estimates, delays, cancellations, gates. The boards keep no history, so what they showed cannot be looked
up later. This dataset is that history, and it grows every day.

**So far:** {{FLIGHTS}} flights at {{ACTIVE}} airports, from {{FIRST}} to {{LAST}}. The boards of the other
airports have been empty (see [below](#before-you-use-it)).

[توضیح فارسی](#تابلوی-پرواز-فرودگاه‌های-ایران)

## Files

| Table | One row is |
|---|---|
| `flights` | a flight on one airport's board, in its last state |
| `changes` | one value that changed on the board, with the time of the reading that showed it |
| `aircraft` | the aircraft that flew a flight, where it is known. **It has other licenses** (see [License](#license)) |
| `airports` | an airport, with its board, its archive and the days covered |

`board`, `date`, `direction` and `id` together identify a flight in the first three.

```python
import pandas as pd

files = "https://github.com/airpor-ir/archiver/releases/latest/download"
flights = pd.read_parquet(f"{files}/flights.parquet")
flights["delay"] = (flights["actual"] - flights["scheduled"]).dt.total_seconds() / 60
flights.groupby("board")["delay"].describe()
```

[`example.ipynb`](https://github.com/airpor-ir/archiver/blob/main/dataset/example.ipynb) goes further.

### `flights`

| Column | Meaning |
|---|---|
| `board` | the airport whose board this is (IATA code) |
| `direction` | `arrivals` or `departures` |
| `id` | the flight on that board; not a flight number, though some boards have nothing else to use |
| `date`, `date_jalali` | the scheduled day, in the Gregorian and Jalali calendars |
| `flight_number`, `iata_code` | ICAO style (`IRB9791`) and, at IKA, IATA style (`B99791`) |
| `airline_en`, `airline_fa` | the airline |
| `airport_en`, `airport_fa` | the other end: where an arrival comes from, where a departure goes |
| `airport_two_en`, `airport_two_fa` | a second destination, at IKA |
| `terminal_en`, `terminal_fa` | the terminal, at IKA |
| `flight_type` | `domestic` or `international`, where the board says so |
| `scheduled`, `estimated`, `actual` | Tehran local time (UTC+03:30), without an offset |
| `dispatch_status_en`, `dispatch_status_fa` | `On Time`, `Delayed`, `Cancelled`, `Arrived`, `Departed`, ... |
| `remark_en`, `remark_fa` | the stage, such as `Boarding` or `Baggage Claim` |
| `board_status_en`, `board_status_fa` | the status in the board's own words (not IKA) |
| `flight_status`, `type` | as IKA's board has them |
| `gate`, `belt`, `check_in_text`, `chute_text`, `id_control` | where in the airport |
| `check_in_start`, `check_in_end`, `gate_end` | at IKA |
| `board_registration`, `board_aircraft` | the aircraft as the board names it. Only Mehrabad's (THR) are reliable |
| `first_seen` | the first reading that showed the flight |
| `last_seen`, `gone_at` | the last reading that showed it, and the first that did not. Empty while it is on the board |
| `changes` | how many times the board changed something about it |

### `changes`

| Column | Meaning |
|---|---|
| `board`, `date`, `direction`, `id` | the flight in `flights` |
| `flight_number` | ICAO style, such as `IRB9791` |
| `at` | the reading that showed the change |
| `field` | the column of `flights` that changed |
| `from`, `to` | its old and new value, as text |

### `aircraft`

| Column | Meaning |
|---|---|
| `board`, `date`, `direction`, `id` | the flight in `flights` |
| `flight_number` | ICAO style, such as `IRB9791` |
| `registration` | the tail number, such as `EP-MOH` |
| `aircraft_type` | the ICAO type code, such as `A332` |
| `icao24` | the address of the aircraft's transponder |
| `tracked_from`, `tracked_to` | when it was heard with this flight number. Empty if a board named it |
| `sources` | who named it, separated by `;`: `board THR`, `adsb.lol`, `airlabs`, `flightradar24`, `flightera` |

Nothing is guessed: a flight that no source named is missing. It is filled in a day or more after the flight.

### `airports`

| Column | Meaning |
|---|---|
| `iata`, `icao` | the airport's codes. `iata` is `board` in the other tables |
| `name_en`, `name_fa` | the airport |
| `city_en`, `city_fa` | its city, as `airport_en` and `airport_fa` name it in most cases |
| `board_url` | the board on the web |
| `archive_url` | the archive with every reading and the full history |
| `first_date`, `last_date` | the first and last day with flights here |
| `flights` | how many flights are here |

## Before you use it

- **A domestic flight is here twice**, once on each airport's board. Take only `departures` to count flights in the country.
- **`actual` is what the board says.** The airports do not say whether it is the time at the gate or on the runway, and it can
  differ between airports.
- **Readings are 10 minutes apart at best**, so `at`, `first_seen` and `gone_at` are that precise. Something that came and
  went in between is missing.
- **Coverage starts on different days.** IKA starts on 2026-12-09, the others on the evening of 2026-12-30. The first
  days are incomplete: IKA was first read at 15:00 on 2026-12-09, and has a gap of 15 hours on 2026-12-10.
- **An airport without flights here may still have some.** Some boards are empty at the source. On 2026-12-30 and 31 the
  boards of Khorramabad, Larestan, Ramsar and Yasuj were, while Mehrabad's or Mashhad's had flights to and from them. Look for
  such an airport in `airport_en` too.
- **The newest flights may not have happened yet.** Boards list flights hours ahead, so leave out rows without `actual` when
  you measure delays.
- **The boards differ.** An empty value may mean that the board does not have that column. Most have no gates or
  belts. Four systems serve them, and the README of each archive (`archive_url` in `airports`) says what to know about it.
- **Many English names are translations** by this project, since most boards are in Persian only. A name without a
  translation is empty in `_en`.
- **It is short so far.** It cannot show seasons, Nowruz or the summer peak until it has seen them.

### Good for

Delays and how they spread, how early passengers are told, the punctuality of routes and airlines, the effect of weather or
closed airspace, forecasting, teaching with real data in Persian and in the Jalali calendar.

### Not for

- Travel decisions, operations or safety. Ask the airport or the airline.
- Official statistics, or the only evidence in a complaint. It is what a public board showed, with its mistakes.
- Ranking airlines by their averages. They fly other routes at other hours; compare within the same routes.

There is no data about passengers or crew.

## License

- **`flights`, `changes`, `airports`:** [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The flights are published by
  the airports; the license covers this compilation of them, and gives no rights that belong to the airports.
- **`aircraft`: not CC BY.** Each row has the terms of its `sources`: `adsb.lol` is under the
  [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/); `airlabs`, `flightradar24` and
  `flightera` have the terms of [AirLabs](https://airlabs.co/), [Flightradar24](https://www.flightradar24.com/) and
  [Flightera](https://www.flightera.net/). `board THR` is from Mehrabad's board, like `flights`.

This project is not affiliated with the airports, the airlines or the Civil Aviation Organization.

## Citation

```bibtex
@misc{erfanzadeh_iran_flight_boards,
  author = {Erfanzadeh, Pourya},
  title  = {Iran Airport Flight Boards},
  year   = {2026},
  url    = {https://github.com/airpor-ir/archiver}
}
```

Say which day you downloaded it, since it changes daily. The part of Imam Khomeini Airport has permanent versions with
a DOI: [10.5281/zenodo.25013375](https://doi.org/10.5281/zenodo.25013375).

The dataset is on [Hugging Face](https://huggingface.co/datasets/P14H/iran-flight-boards) and
[Kaggle](https://www.kaggle.com/datasets/erfanzadeh/iran-flight-boards), and in the
[latest release](https://github.com/airpor-ir/archiver/releases/tag/dataset) on GitHub, which is updated every night.

The code, and the archive of each airport with its full history: [github.com/airpor-ir](https://github.com/airpor-ir). Delay
statistics for Imam Khomeini Airport: [airpor.ir](https://airpor.ir/). Found a mistake?
[Open an issue](https://github.com/airpor-ir/archiver/issues).

---

<div dir="rtl">

# تابلوی پرواز فرودگاه‌های ایران

همهٔ پروازهای تابلوی عمومی {{AIRPORTS}} فرودگاه ایران که هر ۱۰ دقیقه خوانده می‌شود، همراه با همهٔ تغییرهایی که تابلوها نشان
داده‌اند: زمان‌های تخمینی تازه، تأخیرها، لغوها و گیت‌ها. تابلوها گذشته را نگه نمی‌دارند و آنچه نشان داده‌اند بعداً پیدا نمی‌شود.
این مجموعه‌داده همان گذشته است و هر روز کامل‌تر می‌شود.

**تا امروز:** {{FLIGHTS}} پرواز در {{ACTIVE}} فرودگاه، از {{FIRST}} تا {{LAST}}.

## جدول‌ها

- **`flights`**: هر ردیف یک پرواز روی تابلوی یک فرودگاه، در آخرین وضعیتش
- **`changes`**: هر ردیف یک مقدار که روی تابلو عوض شده، با زمان خواندنی که آن را نشان داده
- **`aircraft`**: هواپیمای هر پرواز، اگر معلوم باشد. **مجوز این جدول فرق دارد**
- **`airports`**: فرودگاه‌ها، نشانی تابلو و آرشیو هر کدام و روزهایی که پوشش داده شده

ستون‌هایی که به `_fa` ختم می‌شوند فارسی‌اند و `date_jalali` تاریخ شمسی پرواز است. زمان‌ها به وقت تهران‌اند.

## پیش از استفاده

- **هر پرواز داخلی دو بار آمده است**، یک بار روی تابلوی مبدأ و یک بار روی تابلوی مقصد. برای شمردن پروازهای کشور فقط
  `departures` را بشمارید.
- **`actual` همان زمانی است که تابلو نشان داده.** فرودگاه‌ها نمی‌گویند این زمان مربوط به گیت است یا باند.
- **فاصلهٔ خواندن‌ها در بهترین حالت ۱۰ دقیقه است.** تغییری که بین دو خواندن آمده و رفته ثبت نشده است.
- **شروع پوشش یکسان نیست.** فرودگاه امام خمینی از ۱۸ آذر ۱۴۰۵ و بقیه از شامگاه ۹ دی ۱۴۰۵ خوانده شده‌اند و روزهای اول
  کامل نیستند.
- **فرودگاهی که اینجا پروازی ندارد، شاید در واقع پرواز داشته باشد.** تابلوی بعضی فرودگاه‌ها از اصل خالی است. مثلاً در ۹ و ۱۰ دی
  ۱۴۰۵ تابلوهای خرم‌آباد، لارستان، رامسر و یاسوج خالی بودند، در حالی که تابلوی مهرآباد یا مشهد پروازهایی به آن‌ها و از آن‌ها
  نشان می‌داد. چنین فرودگاهی را در ستون `airport_fa` هم جست‌وجو کنید.
- **تازه‌ترین پروازها شاید هنوز انجام نشده باشند.** تابلوها پروازهای چند ساعت بعد را هم نشان می‌دهند. برای محاسبهٔ تأخیر،
  ردیف‌های بدون `actual` را کنار بگذارید.
- **تابلوها با هم فرق دارند.** خانهٔ خالی ممکن است یعنی آن تابلو چنین ستونی ندارد.
- این داده آمار رسمی نیست و برای تصمیم سفر، کار عملیاتی یا ایمنی مناسب نیست. برای مقایسهٔ ایرلاین‌ها، آن‌ها را در مسیرهای
  یکسان با هم بسنجید.

## مجوز

جدول‌های `flights` و `changes` و `airports` با مجوز [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.fa) منتشر
می‌شوند: استفاده آزاد است، به شرط ذکر منبع. جدول `aircraft` این مجوز را ندارد و هر ردیفش تابع شرایط منبع خودش است که در ستون
`sources` آمده.

گردآورنده: پوریا عرفانزاده. این پروژه به فرودگاه‌ها، ایرلاین‌ها و سازمان هواپیمایی کشوری وابسته نیست.

</div>
