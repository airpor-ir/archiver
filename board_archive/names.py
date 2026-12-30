"""English names for what the boards write in Persian only.

fids.airport.ir and Kish write the same names with different letters (Arabic and Persian yeh and kaf),
spaces and suffixes, so names are looked up by :func:`key`. A name that is missing here is stored with ``en``
set to ``null`` and reported by ``poll``; the Persian name is always stored as the board has it.
"""

from __future__ import annotations

import re

_LETTERS = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه", "أ": "ا", "إ": "ا", "آ": "ا"})


def clean(text: str | None) -> str:
    """A text on one line without the spaces around it."""
    return " ".join((text or "").split())


def key(text: str | None) -> str:
    """What two spellings of the same Persian name have in common."""
    return re.sub(r"[\s\u200c\u200f\u200e_-]+", "", (text or "").translate(_LETTERS))


# Persian name: (English name, IATA code). The code tells which airport's board has the other end of a flight.
_CITIES = {
    "تهران": ("Tehran", "THR"), "مهرآباد": ("Tehran", "THR"), "مشهد": ("Mashhad", "MHD"), "کیش": ("Kish", "KIH"),
    "اهواز": ("Ahvaz", "AWZ"), "شیراز": ("Shiraz", "SYZ"), "عسلویه": ("Asaluyeh", "PGU"), "تبریز": ("Tabriz", "TBZ"),
    "اصفهان": ("Isfahan", "IFN"), "یزد": ("Yazd", "AZD"), "کرمان": ("Kerman", "KER"), "آبادان": ("Abadan", "ABD"),
    "بندرعباس": ("Bandar Abbas", "BND"), "بوشهر": ("Bushehr", "BUZ"), "زاهدان": ("Zahedan", "ZAH"),
    "ماهشهر": ("Mahshahr", "MRX"), "بندر ماهشهر": ("Mahshahr", "MRX"), "گرگان": ("Gorgan", "GBT"),
    "اردبیل": ("Ardabil", "ADU"), "قشم": ("Qeshm", "GSM"), "کرمانشاه": ("Kermanshah", "KSH"),
    "ارومیه": ("Urmia", "OMH"), "بیرجند": ("Birjand", "XBJ"), "چابهار": ("Chabahar", "ZBR"),
    "کنارک": ("Chabahar", "ZBR"), "ایلام": ("Ilam", "IIL"), "رشت": ("Rasht", "RAS"), "جهرم": ("Jahrom", "JAR"),
    "لارستان": ("Larestan", "LRR"), "لار": ("Larestan", "LRR"), "یاسوج": ("Yasuj", "YES"),
    "گچساران": ("Gachsaran", "GCH"), "بجنورد": ("Bojnord", "BJB"), "رفسنجان": ("Rafsanjan", "RJN"),
    "ایرانشهر": ("Iranshahr", "IHR"), "سیرجان": ("Sirjan", "SYJ"), "رامسر": ("Ramsar", "RZR"),
    "طبس": ("Tabas", "TCX"), "جیرفت": ("Jiroft", "JYR"), "خرم‌آباد": ("Khorramabad", "KHD"),
    "فرودگاه امام خمینی": ("Tehran Imam Khomeini", "IKA"), "امام خمینی": ("Tehran Imam Khomeini", "IKA"),
    "ساری": ("Sari", "SRY"), "همدان": ("Hamedan", "HDM"), "سنندج": ("Sanandaj", "SDG"),
    "شهرکرد": ("Shahrekord", "CQD"), "پارس‌آباد": ("Parsabad", "PFQ"), "پارس‌آباد مغان": ("Parsabad", "PFQ"),
    "پارس‌آبادمغان": ("Parsabad", "PFQ"), "سمنان": ("Semnan", "SNX"), "شاهرود": ("Shahroud", "RUD"),
    "نوشهر": ("Nowshahr", "NSH"), "زنجان": ("Zanjan", "JWN"), "اراک": ("Arak", "AJK"), "زابل": ("Zabol", "ACZ"),
    "لامرد": ("Lamerd", "LFM"), "بم": ("Bam", "BXR"), "سبزوار": ("Sabzevar", "AFZ"), "دزفول": ("Dezful", "DEF"),
    "کاشان": ("Kashan", "KKS"), "مراغه": ("Maragheh", "ACP"), "خوی": ("Khoy", "KHY"), "فسا": ("Fasa", "FAZ"),
    "جاسک": ("Jask", "JSK"), "خارک": ("Khark", "KHK"), "خارگ": ("Khark", "KHK"), "لاوان": ("Lavan", "LVP"),
    "سیری": ("Sirri", "SXI"), "ابوموسی": ("Abu Musa", "AEU"), "بندرلنگه": ("Bandar Lengeh", "BDH"),
    "سرخس": ("Sarakhs", "CKT"), "جم": ("Jam", "KNR"), "امیدیه": ("Omidiyeh", "OMI"), "کلاله": ("Kalaleh", "KLM"),
    "ماکو": ("Maku", "IMQ"), "قزوین": ("Qazvin", "GZW"), "پیام": ("Payam", "PYK"),
    "نجف": ("Najaf", "NJF"), "بغداد": ("Baghdad", "BGW"), "بصره": ("Basra", "BSR"), "اربیل": ("Erbil", "EBL"),
    "سلیمانیه": ("Sulaymaniyah", "ISU"), "استانبول": ("Istanbul", "IST"), "آنکارا": ("Ankara", "ESB"),
    "آنتالیا": ("Antalya", "AYT"), "ازمیر": ("Izmir", "ADB"), "وان": ("Van", "VAN"), "دبی": ("Dubai", "DXB"),
    "شارجه": ("Sharjah", "SHJ"), "ابوظبی": ("Abu Dhabi", "AUH"), "دوحه": ("Doha", "DOH"),
    "مسقط": ("Muscat", "MCT"), "کویت": ("Kuwait", "KWI"), "بحرین": ("Bahrain", "BAH"), "دمام": ("Dammam", "DMM"),
    "جده": ("Jeddah", "JED"), "مدینه": ("Medina", "MED"), "ریاض": ("Riyadh", "RUH"), "دمشق": ("Damascus", "DAM"),
    "بیروت": ("Beirut", "BEY"), "کابل": ("Kabul", "KBL"), "هرات": ("Herat", "HEA"), "قندهار": ("Kandahar", "KDH"),
    "مزارشریف": ("Mazar-i-Sharif", "MZR"), "کراچی": ("Karachi", "KHI"), "لاهور": ("Lahore", "LHE"),
    "کویته": ("Quetta", "UET"), "اسلام‌آباد": ("Islamabad", "ISB"), "باکو": ("Baku", "GYD"),
    "تفلیس": ("Tbilisi", "TBS"), "ایروان": ("Yerevan", "EVN"), "مسکو": ("Moscow", "MOW"),
    "دوشنبه": ("Dushanbe", "DYU"), "تاشکند": ("Tashkent", "TAS"), "عشق‌آباد": ("Ashgabat", "ASB"),
    "پکن": ("Beijing", "PEK"), "گوانگجو": ("Guangzhou", "CAN"), "شانگهای": ("Shanghai", "PVG"),
    "دهلی": ("Delhi", "DEL"), "بمبئی": ("Mumbai", "BOM"), "کوالالامپور": ("Kuala Lumpur", "KUL"),
    "بانکوک": ("Bangkok", "BKK"),
}  # fmt: skip

# Persian name (without "airline" and "air" at its ends): (English name, the ICAO code).
_AIRLINES = {
    "ایران ایر": ("Iran Air", "IRA"), "هما": ("Iran Air", "IRA"), "ایران ایرتور": ("Iran Airtour", "IRB"),
    "آسمان": ("Iran Aseman Airlines", "IRC"), "ماهان": ("Mahan Air", "IRM"), "ساها": ("Saha Airlines", "IRZ"),
    "زاگرس": ("Zagros Airlines", "IZG"), "کیش": ("Kish Air", "KIS"), "کارون": ("Karun Airlines", "KRU"),
    "معراج": ("Meraj Airlines", "MRJ"), "قشم": ("Qeshm Air", "QSM"), "سپهران": ("Sepehran Airlines", "SHI"),
    "تابان": ("Taban Air", "TBN"), "آتا": ("ATA Airlines", "TBZ"), "وارش": ("Varesh Airlines", "VRH"),
    "کاسپین": ("Caspian Airlines", "CPN"), "پویا": ("Pouya Air", "PYA"), "پارس": ("Pars Air", "PRS"),
    "آوا": ("Ava Airlines", "AXV"), "فلای پرشیا": ("FlyPersia", "FPI"), "فلای کیش": ("Fly Kish", "TKN"),
    "یزد": ("Yazd Airways", "DZD"), "رایمون": ("Raimon Air", "RAI"), "آساجت": ("AsaJet", "SJT"),
    "جی اسکای": ("Jsky", "ISP"), "مهر": ("Mehr Airways", "MEH"), "اروان": ("Air1Air", "INA"),
    "اطلس": ("Atlas Air", "ATS"), "نسیم": ("Nasim Air", "NSN"), "لاد": ("Lad Airways", "LMB"),
    "لادایرویز": ("Lad Airways", "LMB"), "چابهار": ("Chabahar Airlines", "IRU"), "سروش": ("Soroush Air", "SHR"),
    "عراقی": ("Iraqi Airways", "IAW"), "سلام": ("Salam Air", "OMS"), "آریانا": ("Ariana Afghan Airlines", "AFG"),
    "کام": ("Kam Air", "KMF"), "ترکیش": ("Turkish Airlines", "THY"), "فلای دبی": ("flydubai", "FDB"),
    "قطر": ("Qatar Airways", "QTR"), "العربیه": ("Air Arabia", "ABY"), "پگاسوس": ("Pegasus Airlines", "PGT"),
}  # fmt: skip

CITIES = {key(name): value for name, value in _CITIES.items()}
AIRLINES = {key(name): value[0] for name, value in _AIRLINES.items()}
AIRLINES_BY_CODE = {code: name for name, code in _AIRLINES.values()}


def city(fa: str | None) -> str | None:
    found = CITIES.get(key(fa))
    return found[0] if found else None


def city_code(fa: str | None) -> str | None:
    """The IATA code of a city the board names."""
    found = CITIES.get(key(fa))
    return found[1] if found else None


def airline(fa: str | None, flight_number: str | None = None) -> str | None:
    """The airline's English name, by its Persian name or else by the letters of its flight number."""
    name = key(fa)
    shorter = re.sub(r"^(هواپیمایی)|(ایر|ایرلاین|ایرلاینز)$", "", name)
    code = (flight_number or "")[:3].upper()
    return AIRLINES.get(name) or AIRLINES.get(shorter) or AIRLINES_BY_CODE.get(code)
