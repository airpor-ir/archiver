# Airport flight board archiver

[![Tests](https://github.com/airpor-ir/archiver/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/airpor-ir/archiver/actions/workflows/tests.yml)
[![Dataset build](https://github.com/airpor-ir/archiver/actions/workflows/dataset.yml/badge.svg?branch=main)](https://github.com/airpor-ir/archiver/actions/workflows/dataset.yml)
[![Rows in the dataset](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fdatasets-server.huggingface.co%2Fsize%3Fdataset%3DP14H%2Firan-flight-boards&query=%24.size.dataset.num_rows&label=dataset%20rows&color=brightgreen)](https://huggingface.co/datasets/P14H/iran-flight-boards)
[![Dataset on Hugging Face](https://img.shields.io/badge/Hugging%20Face-dataset-FFD21E?logo=huggingface)](https://huggingface.co/datasets/P14H/iran-flight-boards)
[![Dataset on Kaggle](https://img.shields.io/badge/Kaggle-dataset-20BEFF?logo=kaggle)](https://www.kaggle.com/datasets/erfanzadeh/iran-flight-boards)
[![Code: MIT](https://img.shields.io/badge/code-MIT-blue)](LICENSE)

The code shared by the flight board archives of Iran's airports. Each airport has its own repository in
[airpor-ir](https://github.com/airpor-ir) with its data, a README that describes the files, and short workflows that call
the ones here. The archive this grew out of is [erfnzdeh/ika-archive](https://github.com/erfnzdeh/ika-archive).

## The archives

| Airport | Archive | Board |
|---|---|---|
| Mehrabad International Airport (THR) | [thr-archive](https://github.com/airpor-ir/thr-archive) | [fids.airport.ir](https://fids.airport.ir/2/) |
| Mashhad International Airport (MHD) | [mhd-archive](https://github.com/airpor-ir/mhd-archive) | [fids.airport.ir](https://fids.airport.ir/102/) |
| Shiraz International Airport (SYZ) | [syz-archive](https://github.com/airpor-ir/syz-archive) | [fids.airport.ir](https://fids.airport.ir/1/) |
| Tabriz International Airport (TBZ) | [tbz-archive](https://github.com/airpor-ir/tbz-archive) | [fids.airport.ir](https://fids.airport.ir/103/) |
| Isfahan International Airport (IFN) | [ifn-archive](https://github.com/airpor-ir/ifn-archive) | [fids.airport.ir](https://fids.airport.ir/114/) |
| Ahvaz International Airport (AWZ) | [awz-archive](https://github.com/airpor-ir/awz-archive) | [fids.airport.ir](https://fids.airport.ir/401/) |
| Kerman International Airport (KER) | [ker-archive](https://github.com/airpor-ir/ker-archive) | [fids.airport.ir](https://fids.airport.ir/201/) |
| Bushehr Airport (BUZ) | [buz-archive](https://github.com/airpor-ir/buz-archive) | [fids.airport.ir](https://fids.airport.ir/104/) |
| Bandar Abbas International Airport (BND) | [bnd-archive](https://github.com/airpor-ir/bnd-archive) | [fids.airport.ir](https://fids.airport.ir/117/) |
| Sari Dasht-e Naz International Airport (SRY) | [sry-archive](https://github.com/airpor-ir/sry-archive) | [fids.airport.ir](https://fids.airport.ir/106/) |
| Ramsar Airport (RZR) | [rzr-archive](https://github.com/airpor-ir/rzr-archive) | [fids.airport.ir](https://fids.airport.ir/1701/) |
| Yazd Airport (AZD) | [azd-archive](https://github.com/airpor-ir/azd-archive) | [fids.airport.ir](https://fids.airport.ir/107/) |
| Kermanshah Airport (KSH) | [ksh-archive](https://github.com/airpor-ir/ksh-archive) | [fids.airport.ir](https://fids.airport.ir/111/) |
| Urmia Airport (OMH) | [omh-archive](https://github.com/airpor-ir/omh-archive) | [fids.airport.ir](https://fids.airport.ir/110/) |
| Rasht Airport (RAS) | [ras-archive](https://github.com/airpor-ir/ras-archive) | [fids.airport.ir](https://fids.airport.ir/203/) |
| Zahedan International Airport (ZAH) | [zah-archive](https://github.com/airpor-ir/zah-archive) | [fids.airport.ir](https://fids.airport.ir/109/) |
| Abadan International Airport (ABD) | [abd-archive](https://github.com/airpor-ir/abd-archive) | [fids.airport.ir](https://fids.airport.ir/301/) |
| Gorgan Airport (GBT) | [gbt-archive](https://github.com/airpor-ir/gbt-archive) | [fids.airport.ir](https://fids.airport.ir/202/) |
| Hamedan Airport (HDM) | [hdm-archive](https://github.com/airpor-ir/hdm-archive) | [fids.airport.ir](https://fids.airport.ir/112/) |
| Ardabil Airport (ADU) | [adu-archive](https://github.com/airpor-ir/adu-archive) | [fids.airport.ir](https://fids.airport.ir/113/) |
| Ilam Airport (IIL) | [iil-archive](https://github.com/airpor-ir/iil-archive) | [fids.airport.ir](https://fids.airport.ir/105/) |
| Birjand International Airport (XBJ) | [xbj-archive](https://github.com/airpor-ir/xbj-archive) | [fids.airport.ir](https://fids.airport.ir/204/) |
| Sanandaj Airport (SDG) | [sdg-archive](https://github.com/airpor-ir/sdg-archive) | [fids.airport.ir](https://fids.airport.ir/402/) |
| Shahrekord Airport (CQD) | [cqd-archive](https://github.com/airpor-ir/cqd-archive) | [fids.airport.ir](https://fids.airport.ir/108/) |
| Bojnord Airport (BJB) | [bjb-archive](https://github.com/airpor-ir/bjb-archive) | [fids.airport.ir](https://fids.airport.ir/901/) |
| Larestan Airport (LRR) | [lrr-archive](https://github.com/airpor-ir/lrr-archive) | [fids.airport.ir](https://fids.airport.ir/601/) |
| Khorramabad Airport (KHD) | [khd-archive](https://github.com/airpor-ir/khd-archive) | [fids.airport.ir](https://fids.airport.ir/701/) |
| Parsabad-Moghan Airport (PFQ) | [pfq-archive](https://github.com/airpor-ir/pfq-archive) | [fids.airport.ir](https://fids.airport.ir/702/) |
| Semnan Airport (SNX) | [snx-archive](https://github.com/airpor-ir/snx-archive) | [fids.airport.ir](https://fids.airport.ir/801/) |
| Shahroud International Airport (RUD) | [rud-archive](https://github.com/airpor-ir/rud-archive) | [fids.airport.ir](https://fids.airport.ir/802/) |
| Nowshahr Airport (NSH) | [nsh-archive](https://github.com/airpor-ir/nsh-archive) | [fids.airport.ir](https://fids.airport.ir/1201/) |
| Yasuj Airport (YES) | [yes-archive](https://github.com/airpor-ir/yes-archive) | [fids.airport.ir](https://fids.airport.ir/1001/) |
| Zanjan Airport (JWN) | [jwn-archive](https://github.com/airpor-ir/jwn-archive) | [fids.airport.ir](https://fids.airport.ir/501/) |
| Arak Airport (AJK) | [ajk-archive](https://github.com/airpor-ir/ajk-archive) | [fids.airport.ir](https://fids.airport.ir/1401/) |
| Zabol Airport (ACZ) | [acz-archive](https://github.com/airpor-ir/acz-archive) | [fids.airport.ir](https://fids.airport.ir/1501/) |
| Lamerd Airport (LFM) | [lfm-archive](https://github.com/airpor-ir/lfm-archive) | [fids.airport.ir](https://fids.airport.ir/1601/) |
| Kish International Airport (KIH) | [kih-archive](https://github.com/airpor-ir/kih-archive) | [kishairport.ir](https://kishairport.ir/flight-information) |
| Qeshm International Airport (GSM) | [gsm-archive](https://github.com/airpor-ir/gsm-archive) | [padmco.com](https://padmco.com/arrivals/) |

Three boards serve them: [fids.airport.ir](https://fids.airport.ir/) of the Iran Airports Company, and the airports' own
at Kish and Qeshm. Each has a module in [`board_archive/boards`](board_archive/boards) that says what to know about it.

## The dataset of all airports

[`dataset`](dataset) describes one dataset of all the archives, IKA's included. `dataset.yml` builds it every night from
their release files and puts it in the [`dataset` release](https://github.com/airpor-ir/archiver/releases/tag/dataset):

```text
https://github.com/airpor-ir/archiver/releases/latest/download/flights.parquet
```

`flights`, `changes`, `aircraft` and `airports` are there as `.parquet` and as `.csv`. The workflow also sends it to
[Hugging Face](https://huggingface.co/datasets/P14H/iran-flight-boards) (every night) and
[Kaggle](https://www.kaggle.com/datasets/erfanzadeh/iran-flight-boards) (every Monday). These are set for this repository:

- **Hugging Face:** the `HF_TOKEN` secret, a token that may write to the dataset, and the `HF_DATASET` variable, such as
  `name/iran-flight-boards`. The first upload creates it.
- **Kaggle:** the `KAGGLE_API_TOKEN` secret, from [kaggle.com/settings/api](https://www.kaggle.com/settings/api), and the
  `KAGGLE_DATASET` variable, such as `name/iran-flight-boards`. Then run the workflow once by hand with `kaggle_create` ticked.

## How it works

| Workflow | Runs in | When | What |
|---|---|---|---|
| `poll.yml` | each archive | every 10 minutes | reads the board, commits what changed, publishes the RSS feeds |
| `daily.yml` | each archive | after midnight in Tehran | writes the monthly `full` files, a release and the `data` branch |
| `aircraft.yml` | each archive | twice a day, after `gather.yml` | matches flights to aircraft |
| `backup.yml` | each archive | weekly, monthly | copies the archive to Software Heritage and Zenodo |
| `backup-all.yml` | here | weekly | copies all archives to the Internet Archive as one item |
| `gather.yml` | here | twice a day | writes [`legs`](legs): what adsb.lol and Flightradar24 heard of the flights on all boards |
| `dataset.yml` | here | after the daily builds | puts all archives together into one dataset and publishes it |
| `watch.yml` | here | hourly | fails if a board was hardly read in the last three hours |

The archives call the workflows on `main` here, so a change here reaches all of them at their next run.

**The trigger.** GitHub starts many scheduled runs hours late or not at all, so the Cloudflare Worker in
[`trigger`](trigger) starts all of them. It runs every minute, and [`timetable.js`](trigger/src/timetable.js) says what is
due. Only `poll.yml` and `watch.yml` have a schedule on GitHub as well, so that something still runs, and the alarm still
works, if the Worker stops. To add a job, add it to the timetable. The Worker needs a fine-grained GitHub token of the organization with **Actions: Read and
write** as its `GITHUB_TOKEN` secret. [`trigger/set-token.sh`](trigger/set-token.sh) sets it. If the token expires, `watch.yml` fails. Run `npm install` and
`npx cf deploy` in that directory after changing it or `airports.json`; `node --test trigger/trigger.test.mjs` runs its
tests.

The Worker can also start other workflows of the organization, at one minute past every hour and on the 2nd of every month
at 01:30: name them in its `HOURLY` and `MONTHLY` secrets as `repository/workflow.yml`, separated by spaces
(`npx cf workers secrets update HOURLY --worker airpor-ir-poll-trigger --type secret_text --text "..."`). The token
must reach those repositories. The Worker may make 50 requests a minute.

**Secrets**, set for the organization: `BOARD_PROXY`, an HTTP proxy in Iran (`http://user:password@host:port`), since
fids.airport.ir refuses visitors from abroad. The proxy only has to open `fids.airport.ir:443`. `ZENODO_TOKEN` and
`SWH_TOKEN` are optional, for the backups. `IA_ACCESS_KEY` and `IA_SECRET_KEY` are set for this repository only.

## Development

```bash
uv sync
uv run pytest
cd ../mhd-archive                                    # an archive, next to this repository
export PYTHONPATH=../archiver UV_PROJECT=../archiver
uv run python -m board_archive poll                  # read the board once and update the day files
uv run python -m board_archive aggregate             # rewrite the monthly full files
uv run python -m board_archive aircraft              # match the flights of the last days to aircraft
uv run python -m board_archive feeds                 # write the RSS feeds to _site/
uv run python -m board_archive verify                # check the files and that both calendars agree
uv run python -m board_archive artifacts             # write the release files to artifact/
uv run python -m board_archive backup snapshot       # write a backup snapshot to backup/
```

`uv run python -m board_archive dataset`, in this repository, writes the dataset of all airports to `_dataset/`.

The README and workflows of the archives are written from [`templates`](templates). After changing a template, or
adding an airport to [`airports.json`](airports.json), run this with all archives checked out in one directory, then
commit in each:

```bash
uv run python -m board_archive scaffold ..
```

## License

The code is under the MIT license. The dataset has [its own licenses](dataset/README.md#license). The files in `legs` come from [adsb.lol](https://www.adsb.lol/), under the
[Open Database License](https://opendatacommons.org/licenses/odbl/1-0/), and from
[Flightradar24](https://www.flightradar24.com/), under its own terms. Each line names its source.
