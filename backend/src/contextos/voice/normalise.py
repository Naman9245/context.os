"""How Kubo says things: written text turned into what a person says (F1.7).

Every voice speaks the output of `normalise`, so dates, times, course codes and
file names come out the way a student would say them, whichever engine talks:

    Sat, Dec 5, 2026        ->  Saturday, the fifth of December
    due in 5 days, 23:59    ->  due in five days, by the end of the day
    BCS403, DBMS            ->  B C S four zero three, D B M S
    Module3_final(2).pdf    ->  Module three final
    2/3 done                ->  two of three done

Hinglish in Latin letters ("Haan, ho gaya!") is left as written for a voice that
handles code-mixing; for a Hindi voice, `normalise(..., hindi=True)` writes the
Hindi words in Devanagari (`to_devanagari`) and leaves the English ones alone.
The student's own pronunciations ("Kubo", a professor's name) go first.

Pure Python and quick: it runs on every sentence Kubo says.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from datetime import date

from contextos.voice.hindi import by_letters, plural, verb_forms

# -- numbers -------------------------------------------------------------------

_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
         "fourteen fifteen sixteen seventeen eighteen nineteen").split()
_TENS = ("", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")


def _rest(n: int) -> str:
    """What follows "thousand" or "lakh": " and five", " two hundred", or nothing."""
    if n == 0:
        return ""
    return (" and " if n < 100 else " ") + number_words(n)


def number_words(n: int) -> str:
    """12 -> "twelve", 105 -> "one hundred and five", 150000 -> "one lakh fifty
    thousand": Indian English, with lakh and crore above a hundred thousand."""
    if n < 0:
        return "minus " + number_words(-n)
    if n < 20:
        return _ONES[n]
    if n < 100:
        tens, ones = divmod(n, 10)
        return _TENS[tens] + (" " + _ONES[ones] if ones else "")
    if n < 1000:
        hundreds, rest = divmod(n, 100)
        return _ONES[hundreds] + " hundred" + (" and " + number_words(rest) if rest else "")
    if n < 100_000:
        thousands, rest = divmod(n, 1000)
        return number_words(thousands) + " thousand" + _rest(rest)
    if n < 10_000_000:
        lakhs, rest = divmod(n, 100_000)
        return number_words(lakhs) + " lakh" + _rest(rest)
    crores, rest = divmod(n, 10_000_000)
    return number_words(crores) + " crore" + _rest(rest)


_IRREGULAR = {"one": "first", "two": "second", "three": "third", "five": "fifth",
              "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}


def ordinal_words(n: int) -> str:
    """5 -> "fifth", 21 -> "twenty first", 100 -> "one hundredth"."""
    head, space, last = number_words(n).rpartition(" ")
    if last in _IRREGULAR:
        last = _IRREGULAR[last]
    elif last.endswith("y"):
        last = last[:-1] + "ieth"
    else:
        last += "th"
    return head + space + last


def year_words(y: int) -> str:
    """2026 -> "twenty twenty six", 2005 -> "two thousand and five"."""
    if 2000 <= y <= 2009 or not 1100 <= y <= 2099:
        return number_words(y)
    high, low = divmod(y, 100)
    if low == 0:
        return number_words(high) + " hundred"
    if low < 10:
        return number_words(high) + " oh " + _ONES[low]
    return number_words(high) + " " + number_words(low)


def digit_words(digits: str) -> str:
    """"403" -> "four zero three": codes and long numbers are read digit by digit."""
    return " ".join(_ONES[int(c)] for c in digits if c.isdigit())


def spell(letters: str) -> str:
    """"DBMS" -> "D B M S". A lone A would be read as the word "a", so it is "ay"."""
    return " ".join("ay" if c in "Aa" else c.upper() for c in letters if c.isalpha())


# -- clean-up ----------------------------------------------------------------------

_URL = re.compile(r"https?://\S+|www\.\S+", re.I)
_EMOJI = re.compile(r"[\U0001F000-\U0001FAFF☀-➿️‍]")


def _clean(text: str) -> str:
    """No links, emoji, Markdown, bullets or fancy quotes: none of it is said aloud."""
    t = _URL.sub("", text)
    t = _EMOJI.sub("", t)
    t = re.sub(r"`+", "", t)
    t = re.sub(r"(?<!\w)(\*\*|\*)(?=\S)(.+?)(?<=\S)\1(?!\w)", r"\2", t)  # **bold**, *italic*
    t = re.sub(r"^[ \t]*(?:#+|[-*•→>]|\d+[.)])[ \t]+", "", t, flags=re.M)  # headings, bullets
    t = re.sub(r"[“”\"]", "", t)
    t = re.sub(r"[‘’]", "'", t)
    t = re.sub(r"[•→✓✕·|]", " ", t)
    t = re.sub(r"\s*\n+\s*", ". ", t)
    t = re.sub(r"\s*\.(\s*\.)+", ".", t)
    t = re.sub(r"([!?:;,])\s*\.", r"\1", t)
    return re.sub(r"[ \t]{2,}", " ", t).strip()


# -- the student's pronunciations and common abbreviations ---------------------------

def _apply_words(text: str, words: Mapping[str, str]) -> str:
    """Replace whole words or phrases, longest first, ignoring case."""
    for written in sorted(words, key=len, reverse=True):
        if not written.strip():
            continue
        said = words[written]
        pattern = re.compile(rf"(?<!\w){re.escape(written.strip())}(?!\w)", re.I)
        text = pattern.sub(lambda _m, s=said: s, text)
    return text


_Rule = tuple[re.Pattern[str], str | Callable[[re.Match[str]], str]]

_ABBREVIATIONS: list[_Rule] = [
    (re.compile(r"\be\.g\.(?=\s|$|,)", re.I), "for example"),
    (re.compile(r"\bi\.e\.(?=\s|$|,)", re.I), "that is"),
    (re.compile(r"\betc\b\.?", re.I), "etcetera"),
    (re.compile(r"\bvs\.?(?=\s)(?!\s+code\b)", re.I), "versus"),  # but "VS Code" is an app
    (re.compile(r"\bw\.r\.t\.?(?=\s|$)", re.I), "with respect to"),
    (re.compile(r"\bapprox\.(?=\s)", re.I), "about"),
    (re.compile(r"\bDr\.(?=\s)"), "Doctor"),
    (re.compile(r"\bProf\.(?=\s)"), "Professor"),
    (re.compile(r"\bMrs\.(?=\s)"), "Missus"),
    (re.compile(r"\bMr\.(?=\s)"), "Mister"),
    (re.compile(r"\bMs\.(?=\s)"), "Miz"),
    (re.compile(r"\bNo\.\s*(?=\d)"), "number "),
    (re.compile(r"\b(?:pg|p)\.\s*(?=\d)", re.I), "page "),
    (re.compile(r"\bCh\.\s*(?=\d)"), "chapter "),
    (re.compile(r"\bQ(?=\d+\b)"), "question "),
    (re.compile(r"\band/or\b", re.I), "and or"),
    (re.compile(r"\bw/o\b", re.I), "without"),
    # Folders and lists: "Semester 3/DBMS/Notes" -> "Semester 3, DBMS, Notes"
    (re.compile(r"(?<=[A-Za-z0-9)])\s*[/\\]\s*(?=[A-Za-z])|(?<=[A-Za-z])\s*[/\\]\s*(?=\d)"),
     ", "),
    (re.compile(r"(?<=\w)\s*&\s*(?=\w)"), " and "),
    (re.compile(r"#(?=\d)"), "number "),
    (re.compile(r"(?<=\d)\s*(?:x|×)\s*(?=\d)"), " times "),
    (re.compile(r"(?<=\d)\s*\+\s*(?=\d)"), " plus "),
    (re.compile(r"(?<=\d)\s*=\s*(?=\d)"), " equals "),
    (re.compile(r"(?<!\w)(\d+)\s*(hrs?|mins?|secs?)\b", re.I),
     lambda m: f"{m[1]} " + {"h": "hour", "m": "minute", "s": "second"}[m[2][0].lower()]
     + ("" if m[1] == "1" else "s")),
]


def _abbreviations(text: str) -> str:
    for pattern, said in _ABBREVIATIONS:
        text = pattern.sub(said, text)
    return text


# -- file names ------------------------------------------------------------------------

_EXTENSIONS = ("pdf|docx?|pptx?|xlsx?|odt|ods|odp|txt|csv|rtf|md|jpe?g|png|gif|webp|heic|"
               "zip|rar|7z|mp3|mp4|wav|m4a|py|ipynb|java|cpp|js|html")
_FILE = re.compile(
    rf"(?<![\w/\\])(?P<name>[\w()\[\]+&'-]+(?:\.[\w()\[\]+&'-]+)*)\.(?:{_EXTENSIONS})\b", re.I)
# A course code: BCS403, CS101A, 21CS42 (letters in capitals)
_CODE_TOKEN = re.compile(r"^(?:\d{2})?[A-Z]{2,5}\d{2,4}[A-Z]{0,2}$")
_LETTER_DIGIT = re.compile(r"(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])(?!(?:st|nd|rd|th)\b)")


def _split_token(token: str) -> str:
    """"Module3" -> "Module 3", "LabManual" -> "Lab Manual"; codes stay whole."""
    if _CODE_TOKEN.match(token):
        return token
    # "DBMSNotes" -> "DBMS Notes", but "PDFs" is one word
    token = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z]{2})", " ", token)
    return _LETTER_DIGIT.sub(" ", token)


def speakable_filename(name: str) -> str:
    """"Module3_final(2)" -> "Module 3 final": no copy numbers, separators or
    run-together words."""
    s = re.sub(r"\(\s*(?:\d+|copy)\s*\)|\[\s*\d+\s*\]", " ", name, flags=re.I)
    s = re.sub(r"(?i)(?:^|(?<=[\s_-]))copy(?:\s*of)?(?=$|[\s_-])", " ", s)
    s = s.replace("&", " and ")
    s = re.sub(r"[_.+()\[\]-]+", " ", s)
    s = re.sub(r"(?i)\bv(\d+)\b", r"version \1", s)
    return " ".join(_split_token(t) for t in s.split())


def _files(text: str) -> str:
    return _FILE.sub(lambda m: speakable_filename(m["name"]), text)


# -- dates -------------------------------------------------------------------------------

MONTHS = ("January February March April May June July August September October November "
          "December").split()
WEEKDAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
_MONTH = {m.lower(): i + 1 for i, m in enumerate(MONTHS)}
_MONTH |= {m[:3].lower(): i + 1 for i, m in enumerate(MONTHS)} | {"sept": 9}
_WEEKDAY = {d.lower(): d for d in WEEKDAYS} | {d[:3].lower(): d for d in WEEKDAYS}
_WEEKDAY |= {"tues": "Tuesday", "thur": "Thursday", "thurs": "Thursday"}
_MON = "|".join(sorted(_MONTH, key=len, reverse=True))
_WD = "|".join(sorted(_WEEKDAY, key=len, reverse=True))
_YEAR = r"(?:19|20)\d{2}"

_DATE_MONTH_DAY = re.compile(
    rf"\b(?:(?P<wd>{_WD})\.?,?\s+)?(?P<mon>{_MON})\.?\s+(?P<day>\d{{1,2}})(?:st|nd|rd|th)?\b"
    rf"(?:,?\s+(?P<year>{_YEAR})\b)?", re.I)
_DATE_DAY_MONTH = re.compile(
    rf"\b(?:(?P<wd>{_WD})\.?,?\s+)?(?:the\s+)?(?P<day>\d{{1,2}})(?:st|nd|rd|th)?(?:\s+of)?"
    rf"\s+(?P<mon>{_MON})\b(?:\.?,?\s+(?P<year>{_YEAR})\b)?", re.I)
_DATE_ISO = re.compile(rf"\b(?P<year>{_YEAR})-(?P<m>\d{{1,2}})-(?P<d>\d{{1,2}})\b(?!-)")
_DATE_NUMERIC = re.compile(
    rf"\b(?P<a>\d{{1,2}})(?P<sep>[/.-])(?P<b>\d{{1,2}})(?P=sep)(?P<year>{_YEAR}|\d{{2}})\b"
    rf"(?![/.-]\d)")
_DATE_SHORT = re.compile(
    r"\b(?P<lead>on|by|due|till|until|before|after|from)\s+(?P<a>\d{1,2})/(?P<b>\d{1,2})\b"
    r"(?![/.\d])", re.I)


def _keep_year(d: date, today: date) -> bool:
    """A date this year or in the coming months is said without its year."""
    return d.year != today.year and not -31 <= (d - today).days <= 300


def say_date(d: date, *, today: date, weekday: str | None = None,
             with_year: bool = True) -> str:
    """"Saturday, the fifth of December" (the year only when it is not this one)."""
    out = f"the {ordinal_words(d.day)} of {MONTHS[d.month - 1]}"
    if with_year and _keep_year(d, today):
        out += " " + year_words(d.year)
    return f"{weekday}, {out}" if weekday else out


def _dates(text: str, today: date, date_order: str) -> str:
    def build(m: re.Match[str], year: int | None, month: int, day: int,
              weekday: str | None = None) -> str:
        try:
            d = date(year or today.year, month, day)
        except ValueError:
            return m[0]  # not a real date: say it as written
        return say_date(d, today=today, weekday=weekday, with_year=year is not None)

    def named(m: re.Match[str]) -> str:
        mon = m["mon"]
        if mon.lower() == "may" and mon[0] == "m":
            return m[0]  # "may" the verb, not the month
        weekday = _WEEKDAY[m["wd"].lower()] if m["wd"] else None
        year = int(m["year"]) if m["year"] else None
        return build(m, year, _MONTH[mon.lower()], int(m["day"]), weekday)

    def numeric(m: re.Match[str]) -> str:
        groups = m.groupdict()
        if groups.get("sep") == "." and len(groups["year"]) == 2:
            return m[0]  # 1.2.30 is a version number, not a date
        a, b = int(m["a"]), int(m["b"])
        day, month = (b, a) if date_order == "MDY" else (a, b)
        year = int(groups["year"]) if groups.get("year") else None
        if year is not None and year < 100:
            year += 2000
        said = build(m, year, month, day)
        if said == m[0] or not groups.get("lead"):
            return said
        return f"{m['lead']} {said}"

    text = _DATE_MONTH_DAY.sub(named, text)
    text = _DATE_DAY_MONTH.sub(named, text)
    text = _DATE_ISO.sub(lambda m: build(m, int(m["year"]), int(m["m"]), int(m["d"])), text)
    text = _DATE_NUMERIC.sub(numeric, text)
    return _DATE_SHORT.sub(numeric, text)


# -- times -------------------------------------------------------------------------------

_LEAD = r"(?P<lead>\b(?:at|by)\s+|,\s*)?"
_AMPM = r"(?:\s*(?P<ampm>[ap])\.?\s?m\b)"
_TIME_COLON = re.compile(
    rf"{_LEAD}(?<![\d:.])(?P<h>[01]?\d|2[0-4]):(?P<m>[0-5]\d)(?::[0-5]\d)?(?![\d:]){_AMPM}?",
    re.I)
_TIME_DOT = re.compile(rf"{_LEAD}\b(?P<h>1[0-2]|0?[1-9])\.(?P<m>[0-5]\d){_AMPM}", re.I)
_TIME_HOUR = re.compile(rf"{_LEAD}\b(?P<h>1[0-2]|0?[1-9]){_AMPM}", re.I)


def say_time(hour: int, minute: int, ampm: str | None = None, *,
             twenty_four: bool = False) -> str:
    """10:30 -> "ten thirty", 14:00 -> "two p m", 23:59 -> "the end of the day"."""
    if ampm:
        h24 = (0 if hour == 12 else hour) + (12 if ampm.lower() == "p" else 0)
    else:
        h24 = hour
    if (h24, minute) in ((23, 59), (24, 0)):
        return "the end of the day"
    if (h24, minute) == (0, 0):
        return "midnight"
    if (h24, minute) == (12, 0):
        return "noon"
    words = number_words(h24 % 12 or 12)
    if minute:
        words += (" oh " + _ONES[minute]) if minute < 10 else " " + number_words(minute)
    if ampm or twenty_four or h24 >= 13 or h24 == 0:
        return words + (" a m" if h24 < 12 else " p m")
    return words if minute else words + " o'clock"


def _times(text: str) -> str:
    def said(m: re.Match[str]) -> str:
        groups = m.groupdict()
        minute = int(groups["m"]) if groups.get("m") else 0
        # 09:30 is a 24-hour time: morning. 9:30 could be either.
        twenty_four = len(m["h"]) == 2 and m["h"].startswith("0")
        words = say_time(int(m["h"]), minute, m["ampm"], twenty_four=twenty_four)
        lead = m["lead"] or ""
        if words == "the end of the day" and lead:
            # "due in 5 days, 23:59" / "submit at 23:59" -> "by the end of the day"
            return (", " if lead.startswith(",") else "") + "by " + words
        return lead + words

    text = _TIME_COLON.sub(said, text)
    text = _TIME_DOT.sub(said, text)
    return _TIME_HOUR.sub(said, text)


# -- amounts, codes, acronyms and numbers --------------------------------------------------

_PROGRESS = re.compile(
    r"\b(?P<a>\d+)\s*/\s*(?P<b>\d+)(?=\s+(?:done|complete|completed|finished|steps?|tasks?|"
    r"left|marks?|questions?|answered|submitted|files?)\b)", re.I)
_RUPEES = re.compile(r"(?:₹|\bRs\.?|\bINR)\s?(?P<n>\d[\d,]*)(?:\.(?P<p>\d{1,2}))?", re.I)
_DOLLARS = re.compile(r"\$\s?(?P<n>\d[\d,]*)(?:\.(?P<p>\d{1,2}))?")
_PERCENT = re.compile(r"(?P<n>\d+(?:\.\d+)?)\s?%")
_CODE = re.compile(r"\b(?P<pre>\d{2})?(?P<letters>[A-Z]{2,5})(?P<digits>\d{2,4})"
                   r"(?P<post>[A-Z]{0,2})\b")
_TOKEN = re.compile(r"[A-Za-z0-9]+")
_ACRONYM = re.compile(r"\b(?P<word>[A-Z]{2,7})(?P<plural>s|'s)?\b")
_ORDINAL = re.compile(r"\b(?P<n>\d+)(?:st|nd|rd|th)\b", re.I)
_DECIMAL = re.compile(r"(?<![\d.])(?P<n>\d+)\.(?P<f>\d+)(?![\d.])")
_GROUPED = re.compile(r"(?<![\d,])\d{1,3}(?:,\d{2,3})+(?![\d,])")
_INTEGER = re.compile(r"(?<![\w.])\d+(?!\w)")
_RATIO = re.compile(r"(?<=\d)\s*/\s*(?=\d)")

# All-caps words said as words, not letter by letter.
SAY_AS_WORD = {
    "OK": "okay", "GATE": "gate", "NEET": "neet", "CAT": "cat", "NASA": "nasa",
    "ISRO": "isro", "RAM": "ram", "ROM": "rom", "LAN": "lan", "WAN": "wan", "SIM": "sim",
    "PIN": "pin", "JSON": "jason", "AJAX": "ajax", "BITS": "bits", "KUBO": "Kubo",
    "IIIT": "triple I T", "IEEE": "I triple E", "WWW": "triple W", "COVID": "covid",
    "WIFI": "wifi",
}
# All-caps English words, usually written that way for emphasis.
_COMMON_CAPS = set("""
    NO NOT YES AND OR BUT THE FOR TO OF IN ON AT BY IS IT BE DO GO ALL ANY ONLY VERY NEW NOW
    DUE LATE TODAY TOMORROW NOTE NOTES TIP TIPS FIRST LAST NEXT DONE TODO URGENT FREE BEST MUST
    STOP START OPEN CLOSE HELP WARNING ERROR PLEASE THANKS HI HELLO HEY WOW SURE GOOD GREAT NICE
    WELL REALLY ALSO JUST STILL ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE TEN WEEK DAY DAYS
    MORE MOST LESS WHAT WHEN WHERE WHO WHY HOW THIS THAT THESE THOSE YOUR MY ME WE YOU HE SHE
    THEY THEM US OUR HAS HAVE HAD WAS WERE ARE AM WILL CAN SHOULD KEY BIG TOP END
""".split())


def _say_code(m: re.Match[str]) -> str:
    parts = [digit_words(m["pre"])] if m["pre"] else []
    parts += [spell(m["letters"]), digit_words(m["digits"])]
    if m["post"]:
        parts.append(spell(m["post"]))
    return " ".join(parts)


def _pronounceable(word: str) -> bool:
    vowels = sum(c in "AEIOU" for c in word) + sum(c == "Y" for c in word[1:])
    return vowels >= 2 and not re.search(r"[^AEIOUY]{4}", word)


def _say_acronym(m: re.Match[str]) -> str:
    word, plural = m["word"], m["plural"] or ""
    if word in SAY_AS_WORD:
        said = SAY_AS_WORD[word]
    elif word in _COMMON_CAPS:
        return m[0].lower()
    elif len(word) >= 5 and _pronounceable(word):
        said = word.capitalize()  # UNESCO, IGNOU, NOTES: said as words
    else:
        said = spell(word)
    return said + ("'s" if plural else "")


def _money(m: re.Match[str], unit: str, cents: str) -> str:
    n = int(m["n"].replace(",", ""))
    out = f"{number_words(n)} {unit}{'' if n == 1 else 's'}"
    if m["p"] and int(m["p"]):
        out += f" and {number_words(int(m['p'].ljust(2, '0')))} {cents}"
    return out


def _numbers(text: str) -> str:
    text = _ORDINAL.sub(lambda m: ordinal_words(int(m["n"])), text)
    text = _DECIMAL.sub(lambda m: f"{number_words(int(m['n']))} point {digit_words(m['f'])}",
                        text)
    text = _GROUPED.sub(lambda m: number_words(int(m[0].replace(",", ""))), text)
    text = _RATIO.sub(" of ", text)

    def integer(m: re.Match[str]) -> str:
        s = m[0]
        if len(s) >= 7 or (len(s) > 1 and s.startswith("0")):
            return digit_words(s)  # phone and roll numbers, "007"
        return number_words(int(s))

    return _INTEGER.sub(integer, text)


# -- Hinglish ----------------------------------------------------------------------------------

# Hindi words as students type them in Latin letters, and in Devanagari. English
# words are left alone: Hinglish voices read them as English.
HINDI_WORDS: dict[str, str] = {
    "haan": "हाँ", "han": "हाँ", "haa": "हाँ", "nahi": "नहीं", "nahin": "नहीं", "nhi": "नहीं",
    "nai": "नहीं", "na": "ना", "kya": "क्या", "hai": "है", "hain": "हैं", "ho": "हो",
    "hoga": "होगा", "hogi": "होगी", "honge": "होंगे", "hua": "हुआ", "hui": "हुई", "hue": "हुए",
    "tha": "था", "thi": "थी", "gaya": "गया", "gayi": "गई", "gai": "गई", "gaye": "गए",
    "diya": "दिया", "diye": "दिए", "kiya": "किया", "kiye": "किए", "ki": "की", "ka": "का",
    "ke": "के", "ko": "को", "se": "से", "mein": "में", "me": "में", "pe": "पे", "par": "पर",
    "tak": "तक", "bhi": "भी", "toh": "तो", "to": "तो", "main": "मैं", "mai": "मैं",
    "mujhe": "मुझे", "mera": "मेरा", "meri": "मेरी", "mere": "मेरे", "hum": "हम",
    "humein": "हमें", "hame": "हमें", "tum": "तुम", "tumhe": "तुम्हें", "tumhein": "तुम्हें",
    "tumhara": "तुम्हारा", "aap": "आप", "aapka": "आपका", "aapko": "आपको", "apna": "अपना",
    "apni": "अपनी", "apne": "अपने", "yeh": "यह", "ye": "ये", "woh": "वो", "wo": "वो",
    "vo": "वो", "is": "इस", "us": "उस", "isko": "इसको", "usko": "उसको", "ise": "इसे",
    "isse": "इससे", "koi": "कोई", "kuch": "कुछ", "kuchh": "कुछ", "sab": "सब", "sabse": "सबसे",
    "sabhi": "सभी", "kaun": "कौन", "kab": "कब", "kahan": "कहाँ", "kaha": "कहा",
    "kaise": "कैसे", "kaisa": "कैसा", "kyun": "क्यों", "kyu": "क्यों", "kyon": "क्यों",
    "kitna": "कितना", "kitne": "कितने", "kitni": "कितनी", "jo": "जो", "jab": "जब",
    "ab": "अब", "abhi": "अभी", "phir": "फिर", "fir": "फिर", "aur": "और", "ya": "या",
    "lekin": "लेकिन", "bas": "बस", "sirf": "सिर्फ़", "bahut": "बहुत", "bohot": "बहुत",
    "bahot": "बहुत", "thoda": "थोड़ा", "thodi": "थोड़ी", "zyada": "ज़्यादा", "jyada": "ज़्यादा",
    "kam": "कम", "accha": "अच्छा", "acha": "अच्छा", "achha": "अच्छा", "acchi": "अच्छी",
    "achhi": "अच्छी", "theek": "ठीक", "thik": "ठीक", "sahi": "सही", "galat": "गलत",
    "arre": "अरे", "yaar": "यार", "yar": "यार", "ji": "जी", "shukriya": "शुक्रिया",
    "dhanyavaad": "धन्यवाद", "namaste": "नमस्ते", "chalo": "चलो", "aaj": "आज", "kal": "कल",
    "parso": "परसों", "parson": "परसों", "subah": "सुबह", "shaam": "शाम", "sham": "शाम",
    "raat": "रात", "dopahar": "दोपहर", "din": "दिन", "hafte": "हफ़्ते", "hafta": "हफ़्ता",
    "mahina": "महीना", "mahine": "महीने", "saal": "साल", "baje": "बजे", "ghante": "घंटे",
    "ghanta": "घंटा", "jaldi": "जल्दी", "der": "देर", "pehle": "पहले", "baad": "बाद",
    "kholo": "खोलो", "khol": "खोल", "khola": "खोला", "kholna": "खोलना", "band": "बंद",
    "karo": "करो", "kar": "कर", "karna": "करना", "karke": "करके", "kardo": "कर दो",
    "do": "दो", "dena": "देना", "de": "दे", "dedo": "दे दो", "chalao": "चलाओ",
    "chala": "चला", "chalana": "चलाना", "bajao": "बजाओ", "lagao": "लगाओ",
    "dikhao": "दिखाओ", "dikha": "दिखा", "batao": "बताओ", "bata": "बता", "bolo": "बोलो",
    "bol": "बोल", "suno": "सुनो", "dekho": "देखो", "dekh": "देख", "padho": "पढ़ो",
    "padh": "पढ़", "likho": "लिखो", "likh": "लिख", "bhejo": "भेजो", "bhej": "भेज",
    "dhundo": "ढूंढो", "dhoondo": "ढूंढो", "dhundho": "ढूंढो", "dhoondho": "ढूंढो",
    "dhund": "ढूंढ", "jao": "जाओ", "ja": "जा", "aao": "आओ", "ruko": "रुको", "ruk": "रुक",
    "hatao": "हटाओ", "rakho": "रखो", "rakh": "रख", "samjhao": "समझाओ", "samjha": "समझा",
    "yaad": "याद", "dilao": "दिलाओ", "dila": "दिला", "mila": "मिला", "mili": "मिली",
    "mile": "मिले", "chahiye": "चाहिए", "sakta": "सकता", "sakti": "सकती", "sakte": "सकते",
    "raha": "रहा", "rahi": "रही", "rahe": "रहे", "neeche": "नीचे", "niche": "नीचे",
    "upar": "ऊपर", "aage": "आगे", "peeche": "पीछे", "piche": "पीछे", "andar": "अंदर",
    "bahar": "बाहर", "wala": "वाला", "wali": "वाली", "wale": "वाले", "kaam": "काम",
    "cheez": "चीज़", "baat": "बात", "gaana": "गाना", "gaane": "गाने", "padhai": "पढ़ाई",
    "ek": "एक", "baar": "बार", "naam": "नाम", "matlab": "मतलब", "samay": "समय",
    "waqt": "वक़्त", "chhutti": "छुट्टी", "pakka": "पक्का", "bilkul": "बिल्कुल",
    # What Kubo itself says when it answers in Hinglish.
    "hoon": "हूँ", "hun": "हूँ", "hu": "हूँ", "tu": "तू", "tujhe": "तुझे", "tera": "तेरा",
    "teri": "तेरी", "tere": "तेरे", "tumhari": "तुम्हारी", "tumhare": "तुम्हारे", "tumse": "तुमसे",
    "tumne": "तुमने", "maine": "मैंने", "hamara": "हमारा", "hamari": "हमारी", "hamare": "हमारे",
    "humne": "हमने", "aapki": "आपकी", "aapke": "आपके", "aapne": "आपने", "uska": "उसका",
    "uski": "उसकी", "uske": "उसके", "unka": "उनका", "unki": "उनकी", "unke": "उनके", "iska": "इसका",
    "iski": "इसकी", "iske": "इसके", "isme": "इसमें", "ismein": "इसमें", "usme": "उसमें",
    "usmein": "उसमें", "inme": "इनमें", "inmein": "इनमें", "usse": "उससे", "jisme": "जिसमें",
    "jiska": "जिसका", "khud": "ख़ुद", "kisi": "किसी", "kisko": "किसको", "kiska": "किसका",
    "kiski": "किसकी", "kiske": "किसके", "kaunsa": "कौनसा", "konsa": "कौनसा", "kaunsi": "कौनसी",
    "kaunse": "कौनसे", "dono": "दोनों", "sabko": "सबको", "dusra": "दूसरा", "doosra": "दूसरा",
    "dusri": "दूसरी", "doosri": "दूसरी", "dusre": "दूसरे", "pehla": "पहला", "pehli": "पहली",
    "agla": "अगला", "agli": "अगली", "agle": "अगले", "pichla": "पिछला", "pichli": "पिछली",
    "pichle": "पिछले", "hona": "होना", "hone": "होने", "hota": "होता", "hoti": "होती",
    "hote": "होते", "hokar": "होकर", "karta": "करता", "karti": "करती", "karte": "करते",
    "karne": "करने", "karni": "करनी", "karein": "करें", "karen": "करें", "karenge": "करेंगे",
    "karega": "करेगा", "karegi": "करेगी", "karoge": "करोगे", "jana": "जाना", "jaana": "जाना",
    "jane": "जाने", "jaane": "जाने", "jata": "जाता", "jaata": "जाता", "jati": "जाती",
    "jaati": "जाती", "jate": "जाते", "jaate": "जाते", "jaye": "जाए", "jayega": "जाएगा",
    "jaayega": "जाएगा", "jayegi": "जाएगी", "jaayegi": "जाएगी", "jayenge": "जाएंगे", "aana": "आना",
    "aane": "आने", "aata": "आता", "aati": "आती", "aate": "आते", "aaya": "आया", "aayi": "आई",
    "aaye": "आए", "aayega": "आएगा", "aayegi": "आएगी", "aa": "आ", "le": "ले", "lo": "लो",
    "li": "ली", "liya": "लिया", "liye": "लिए", "lena": "लेना", "lene": "लेने", "leta": "लेता",
    "leti": "लेती", "lete": "लेते", "lekar": "लेकर", "di": "दी", "dene": "देने", "deta": "देता",
    "deti": "देती", "dete": "देते", "denge": "देंगे", "laga": "लगा", "lagi": "लगी",
    "lagta": "लगता", "lagti": "लगती", "lagte": "लगते", "chal": "चल", "chalta": "चलता",
    "chalti": "चलती", "chalte": "चलते", "chalega": "चलेगा", "chalna": "चलना", "rakhna": "रखना",
    "raho": "रहो", "rehna": "रहना", "rehta": "रहता", "rehti": "रहती", "rehte": "रहते",
    "rahega": "रहेगा", "rahegi": "रहेगी", "bolna": "बोलना", "bolte": "बोलते", "batana": "बताना",
    "bataya": "बताया", "sun": "सुन", "suna": "सुना", "sunao": "सुनाओ", "sunna": "सुनना",
    "dekha": "देखा", "dekhi": "देखी", "dekhna": "देखना", "dekhte": "देखते", "padha": "पढ़ा",
    "padhna": "पढ़ना", "padhne": "पढ़ने", "padhte": "पढ़ते", "likha": "लिखा", "likhna": "लिखना",
    "samajh": "समझ", "samjho": "समझो", "samajhna": "समझना", "soch": "सोच", "socho": "सोचो",
    "sochna": "सोचना", "seekh": "सीख", "seekho": "सीखो", "seekhna": "सीखना", "pucho": "पूछो",
    "poocho": "पूछो", "puchho": "पूछो", "poochho": "पूछो", "puchna": "पूछना", "poochna": "पूछना",
    "milna": "मिलना", "milta": "मिलता", "milti": "मिलती", "milte": "मिलते", "milega": "मिलेगा",
    "milegi": "मिलेगी", "milenge": "मिलेंगे", "milo": "मिलो", "khelo": "खेलो", "khelna": "खेलना",
    "khana": "खाना", "khaya": "खाया", "khao": "खाओ", "piyo": "पियो", "so": "सो", "sona": "सोना",
    "utho": "उठो", "uthna": "उठना", "bhool": "भूल", "bhul": "भूल", "banao": "बनाओ", "bana": "बना",
    "dhundna": "ढूंढना", "dhoondhna": "ढूंढना", "kholne": "खोलने", "chalane": "चलाने",
    "khatam": "ख़त्म", "khatm": "ख़त्म", "shuru": "शुरू", "madad": "मदद", "koshish": "कोशिश",
    "nikal": "निकल", "jaag": "जाग", "thak": "थक", "thaka": "थका", "thaki": "थकी", "thake": "थके",
    "ghabrao": "घबराओ", "dijiye": "दीजिए", "kijiye": "कीजिए", "bataiye": "बताइए",
    "chaliye": "चलिए", "badhiya": "बढ़िया", "badiya": "बढ़िया", "mast": "मस्त", "ekdum": "एकदम",
    "ekdam": "एकदम", "haal": "हाल", "khaas": "ख़ास", "khas": "ख़ास", "chhota": "छोटा",
    "chota": "छोटा", "chhoti": "छोटी", "choti": "छोटी", "chhote": "छोटे", "bada": "बड़ा",
    "badi": "बड़ी", "bade": "बड़े", "naya": "नया", "nayi": "नई", "naye": "नए", "purana": "पुराना",
    "purani": "पुरानी", "purane": "पुराने", "lamba": "लंबा", "lambi": "लंबी", "lambe": "लंबे",
    "poora": "पूरा", "pura": "पूरा", "poori": "पूरी", "puri": "पूरी", "mushkil": "मुश्किल",
    "aasan": "आसान", "asaan": "आसान", "aasaan": "आसान", "zaroor": "ज़रूर", "jaroor": "ज़रूर",
    "zarur": "ज़रूर", "zaroori": "ज़रूरी", "jaruri": "ज़रूरी", "zaruri": "ज़रूरी",
    "shayad": "शायद", "sach": "सच", "waise": "वैसे", "vaise": "वैसे", "jaise": "जैसे",
    "jaisa": "जैसा", "jaisi": "जैसी", "aise": "ऐसे", "aisa": "ऐसा", "aisi": "ऐसी", "itna": "इतना",
    "itni": "इतनी", "itne": "इतने", "jitna": "जितना", "kabhi": "कभी", "hamesha": "हमेशा",
    "roz": "रोज़", "tabhi": "तभी", "yahan": "यहाँ", "yaha": "यहाँ", "wahan": "वहाँ",
    "waha": "वहाँ", "vahan": "वहाँ", "yahin": "यहीं", "yahi": "यही", "wahi": "वही",
    "wahin": "वहीं", "kahin": "कहीं", "idhar": "इधर", "udhar": "उधर", "saath": "साथ",
    "sath": "साथ", "bina": "बिना", "wajah": "वजह", "kyunki": "क्योंकि", "kyuki": "क्योंकि",
    "isliye": "इसलिए", "agar": "अगर", "magar": "मगर", "warna": "वरना", "varna": "वरना",
    "taaki": "ताकि", "mat": "मत", "ne": "ने", "bhai": "भाई", "behen": "बहन", "dost": "दोस्त",
    "doston": "दोस्तों", "ghar": "घर", "paisa": "पैसा", "paise": "पैसे", "sawal": "सवाल",
    "sawaal": "सवाल", "jawab": "जवाब", "jawaab": "जवाब", "kitab": "किताब", "kitaab": "किताब",
    "dimag": "दिमाग", "dimaag": "दिमाग", "dil": "दिल", "neend": "नींद", "aaram": "आराम",
    "araam": "आराम", "khayal": "ख़याल", "khyal": "ख़याल", "dhyan": "ध्यान", "dhyaan": "ध्यान",
    "mehnat": "मेहनत", "himmat": "हिम्मत", "taiyari": "तैयारी", "tayyari": "तैयारी",
    "taiyaar": "तैयार", "taiyar": "तैयार", "tayyar": "तैयार", "khush": "ख़ुश", "maza": "मज़ा",
    "mazaa": "मज़ा", "mazedaar": "मज़ेदार", "pareshan": "परेशान", "chinta": "चिंता",
    "fikar": "फ़िकर", "fikr": "फ़िक्र", "dar": "डर", "akela": "अकेला", "duniya": "दुनिया",
    "zindagi": "ज़िंदगी", "chai": "चाय", "paani": "पानी", "pani": "पानी", "tareekh": "तारीख",
    "tarikh": "तारीख", "arey": "अरे", "arrey": "अरे", "oye": "ओए", "teen": "तीन", "chaar": "चार",
    "paanch": "पाँच", "panch": "पाँच", "saat": "सात", "aath": "आठ", "nau": "नौ",
    # Everyday words around them. Verbs come from voice/hindi.py.
    "aadha": "आधा", "aadhe": "आधे", "aadhi": "आधी", "aajkal": "आजकल", "aakhir": "आख़िर",
    "aakhri": "आख़िरी", "aakhiri": "आख़िरी", "akhri": "आख़िरी", "aam": "आम", "aankh": "आँख",
    "aankhein": "आँखें", "aankhen": "आँखें", "aasani": "आसानी", "aawaz": "आवाज़", "achhe": "अच्छे",
    "acche": "अच्छे", "ache": "अच्छे", "aksar": "अक्सर", "alag": "अलग", "andhera": "अंधेरा",
    "antar": "अंतर", "asal": "असल", "asar": "असर", "asli": "असली", "awaaz": "आवाज़",
    "awaz": "आवाज़", "baaki": "बाकी", "baki": "बाकी", "baare": "बारे", "baarish": "बारिश",
    "barish": "बारिश", "baccha": "बच्चा", "bachcha": "बच्चा", "bacche": "बच्चे", "bachche": "बच्चे",
    "badhai": "बधाई", "balki": "बल्कि", "barabar": "बराबर", "bees": "बीस", "behtar": "बेहतर",
    "bhaiya": "भैया", "bhaari": "भारी", "bharosa": "भरोसा", "bhookh": "भूख", "bhukh": "भूख",
    "bukhar": "बुख़ार", "cheezein": "चीज़ें", "cheezen": "चीज़ें", "cheezon": "चीज़ों", "chhe": "छह",
    "chuka": "चुका", "chuke": "चुके", "chuki": "चुकी", "chup": "चुप", "dabba": "डिब्बा",
    "dabbe": "डिब्बे", "dard": "दर्द", "das": "दस", "dhai": "ढाई", "dheere": "धीरे", "dhire": "धीरे",
    "dher": "ढेर", "didi": "दीदी", "dinon": "दिनों", "dobara": "दोबारा", "doon": "दूँ",
    "dega": "देगा", "degi": "देगी", "doge": "दोगे", "dunga": "दूँगा", "doonga": "दूँगा",
    "dungi": "दूँगी", "doongi": "दूँगी", "doosre": "दूसरे", "darr": "डर", "dur": "दूर",
    "farak": "फ़र्क", "fark": "फ़र्क", "fatafat": "फटाफट", "filhaal": "फ़िलहाल", "filhal": "फ़िलहाल",
    "galti": "गलती", "garam": "गरम", "garmi": "गर्मी", "gehra": "गहरा", "gehre": "गहरे",
    "gehri": "गहरी", "ghanton": "घंटों", "hal": "हल", "halanki": "हालाँकि", "halka": "हल्का",
    "halke": "हल्के", "halki": "हल्की", "har": "हर", "hazaar": "हज़ार", "hazar": "हज़ार",
    "hissa": "हिस्सा", "hisse": "हिस्से", "hoge": "होगे", "hoke": "होके", "intezaar": "इंतज़ार",
    "intezar": "इंतज़ार", "intazaar": "इंतज़ार", "intzaar": "इंतज़ार", "jaankari": "जानकारी",
    "jankari": "जानकारी", "jabki": "जबकि", "jagah": "जगह", "jai": "जय", "jama": "जमा",
    "janna": "जानना", "janta": "जानता", "jante": "जानते", "janti": "जानती", "jara": "ज़रा",
    "jarurat": "ज़रूरत", "josh": "जोश", "kaafi": "काफ़ी", "kafi": "काफ़ी", "kaaran": "कारण",
    "kahani": "कहानी", "kahi": "कहीं", "kamaal": "कमाल", "kamal": "कमाल", "kareeb": "करीब",
    "khaali": "ख़ाली", "khali": "ख़ाली", "khaaskar": "ख़ासकर", "khoob": "ख़ूब", "khushi": "ख़ुशी",
    "kismat": "किस्मत", "lagbhag": "लगभग", "lega": "लेगा", "legi": "लेगी", "lenge": "लेंगे",
    "loge": "लोगे", "logon": "लोगों", "lunga": "लूँगा", "loonga": "लूँगा", "lungi": "लूँगी",
    "loongi": "लूँगी", "maa": "माँ", "maaf": "माफ़", "mann": "मन", "mausam": "मौसम", "nashta": "नाश्ता",
    "pachaas": "पचास", "pachas": "पचास", "pachees": "पच्चीस", "pachis": "पच्चीस", "panna": "पन्ना",
    "panne": "पन्ने", "pareshani": "परेशानी", "pasand": "पसंद", "pata": "पता", "peena": "पीना",
    "peete": "पीते", "phulka": "फुल्का", "raasta": "रास्ता", "rasta": "रास्ता", "ratta": "रट्टा",
    "rona": "रोना", "rone": "रोने", "roshni": "रोशनी", "saans": "साँस", "saara": "सारा",
    "saare": "सारे", "saari": "सारी", "sare": "सारे", "sau": "सौ", "sardi": "सर्दी", "seedha": "सीधा",
    "seedhe": "सीधे", "seedhi": "सीधी", "sehat": "सेहत", "shabash": "शाबाश", "shabaash": "शाबाश",
    "shandaar": "शानदार", "shaandaar": "शानदार", "sone": "सोने", "sote": "सोते", "soya": "सोया",
    "soye": "सोए", "taaza": "ताज़ा", "taaze": "ताज़े", "tarah": "तरह", "tareeka": "तरीका",
    "tareeke": "तरीके", "tarika": "तरीका", "tarike": "तरीके", "tees": "तीस", "thakaan": "थकान",
    "thakan": "थकान", "thand": "ठंड", "thanda": "ठंडा", "thandi": "ठंडी", "tukda": "टुकड़ा",
    "tukde": "टुकड़े", "tukdon": "टुकड़ों", "turant": "तुरंत", "udaharan": "उदाहरण", "ulta": "उल्टा",
    "umeed": "उम्मीद", "ummeed": "उम्मीद", "utna": "उतना", "utne": "उतने", "utni": "उतनी",
    "waah": "वाह", "wah": "वाह", "walon": "वालों",
    "wapas": "वापस", "vapas": "वापस", "zabardast": "ज़बरदस्त", "zara": "ज़रा", "zaroorat": "ज़रूरत",
    "zarurat": "ज़रूरत", "zyadatar": "ज़्यादातर", "jyadatar": "ज़्यादातर", "somvaar": "सोमवार",
    "somwar": "सोमवार", "mangalvaar": "मंगलवार", "mangalwar": "मंगलवार", "budhvaar": "बुधवार",
    "budhwar": "बुधवार", "guruvaar": "गुरुवार", "guruwar": "गुरुवार", "shukravaar": "शुक्रवार",
    "shukrawar": "शुक्रवार", "shanivaar": "शनिवार", "shaniwar": "शनिवार", "ravivaar": "रविवार",
    "raviwar": "रविवार", "itwaar": "इतवार", "itwar": "इतवार",
}
_LISTED = dict(HINDI_WORDS)
for _typed, _written in verb_forms().items():
    HINDI_WORDS.setdefault(_typed, _written)
# Also English words, names or too short to tell: they count only next to clear Hindi.
_AMBIGUOUS = {"main", "is", "us", "to", "me", "do", "ja", "de", "na", "ab", "kam", "band",
              "din", "par", "jab", "ho", "ye", "wo", "vo", "han", "bol", "dekh", "der", "ya",
              "hum", "mila", "mile", "sham", "matlab", "jo", "koi",
              "hun", "hu", "tu", "aa", "le", "lo", "li", "di", "ne", "so", "sun", "mat", "mast",
              "teen", "dar", "dil", "bina", "chai", "bana", "milo", "maza", "khas", "karen",
              "jane", "laga", "puri", "pani", "nau", "khush", "bade", "badi", "tera",
              "ache", "banana", "bees", "chup", "das", "didi", "doge", "dur", "garam", "hal",
              "har", "jai", "jama", "jara", "josh", "kamal", "khushi", "loge", "lungi", "mann",
              "pata", "rona", "roshni", "sare", "sau", "tees", "wah", "zara"}
_STRONG = {w for w in HINDI_WORDS if w in _LISTED or len(w) >= 6} - _AMBIGUOUS
_LATIN_WORD = re.compile(r"[A-Za-z]+")
# Two words English spells the same: "sab log" is people, "jab ... tab" is then.
_PEOPLE = re.compile(r"\b(hum|tum|aap|sab|kuch|kai|do|woh|wo|yeh|ye|bahut|saare|jo|baaki) log\b",
                     re.I)
_THEN = re.compile(r"\btab\b(?=.*\bjab\b| (?:tak|bhi|hi)\b)", re.I)
_WHEN_THEN = re.compile(r"(\bjab\b.*)\btab\b", re.I)
# "pata" is "known" ("pata nahi"), but after a verb it is "able to" ("nahi kar pata").
_ABLE = re.compile(r"\b(aa|badh|bol|chal|de|dekh|ho|ja|kar|le|likh|mil|padh|rakh|samajh|so|sun|"
                   r"uth) pata\b", re.I)
# "tumhara hi wait tha": "only", not a hello. A hello starts its sentence.
_ONLY = re.compile(r"(?<=[a-zऀ-ॿ] )hi\b")
# Said "Koo-bo"; English voices read "Kubo" as "Kyoo-bo".
_OWN_NAME = re.compile(r"\bkubo\b", re.I)


def is_hinglish(text: str) -> bool:
    """True when the text is Hindi in Latin letters ("DBMS ke notes kholo", "Thank you,
    yaar!"), not English with a stray Hindi-looking word."""
    words = [w.lower() for w in _LATIN_WORD.findall(text)]
    strong = sum(w in _STRONG for w in words)
    known = sum(w in HINDI_WORDS for w in words)
    return strong >= 2 or (strong == 1 and (len(words) <= 3 or
                                            known >= max(2, 0.3 * len(words))))


def to_devanagari(text: str) -> str:
    """"Haan, ho gaya! DBMS ke notes khol diye." -> "हाँ, हो गया! DBMS के notes खोल दिए.":
    the Hindi words in Devanagari for a Hindi voice, the English ones as written."""
    def written(m: re.Match[str]) -> str:
        return (HINDI_WORDS.get(m[0].lower()) or plural(m[0], _LISTED) or by_letters(m[0])
                or m[0])

    text = _ABLE.sub(r"\1 पाता", _PEOPLE.sub(r"\1 लोग", text))
    text = _WHEN_THEN.sub(r"\1तब", _THEN.sub("तब", text))
    text = _LATIN_WORD.sub(written, text)
    return _OWN_NAME.sub("कूबो", _ONLY.sub("ही", text))


# -- all together ---------------------------------------------------------------------------------

def normalise(text: str, *, today: date | None = None, date_order: str = "DMY",
              pronunciations: Mapping[str, str] | None = None, hindi: bool = False) -> str:
    """What Kubo says for `text`. `hindi=True` is for a Hindi voice: numbers stay as
    digits (a Hindi voice reads them in Hindi) and Hinglish goes to Devanagari."""
    today = today or date.today()
    t = _clean(text)
    if pronunciations:
        t = _apply_words(t, pronunciations)
    t = _abbreviations(t)
    t = _files(t)
    t = _dates(t, today, date_order)
    t = _times(t)
    t = _PROGRESS.sub(lambda m: f"{number_words(int(m['a']))} of {number_words(int(m['b']))}",
                      t)
    t = _RUPEES.sub(lambda m: _money(m, "rupee", "paise"), t)
    t = _DOLLARS.sub(lambda m: _money(m, "dollar", "cents"), t)
    t = _PERCENT.sub(lambda m: f"{m['n']} percent", t)
    t = _TOKEN.sub(lambda m: _split_token(m[0]), t)  # "Unit5" -> "Unit 5"; codes stay
    t = _CODE.sub(_say_code, t)
    t = _ACRONYM.sub(_say_acronym, t)
    t = to_devanagari(t) if hindi else _OWN_NAME.sub("Koobo", _numbers(t))
    t = re.sub(r"\s+([,.!?;:])", r"\1", t)
    return re.sub(r"\s{2,}", " ", t).strip()


def prepare(text: str, pronunciations: Mapping[str, str] | None = None) -> str:
    """The first steps of `normalise` (clean-up, the student's pronunciations,
    abbreviations), so a reply can be split into sentences safely: no "Dr." or
    "e.g." left to look like the end of one."""
    t = _clean(text)
    if pronunciations:
        t = _apply_words(t, pronunciations)
    return _abbreviations(t)


def split_sentences(text: str, *, first_max: int = 80) -> list[str]:
    """Sentences to speak one by one, so the first can play while the rest are made.
    A long first sentence is cut at a comma: the first sound comes sooner."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?।])\s+", text) if p.strip()]
    if parts and len(parts[0]) > first_max:
        m = re.search(r"[,;:]\s", parts[0][20:])
        if m:
            cut = 20 + m.end()
            parts[0:1] = [parts[0][:cut].strip(), parts[0][cut:].strip()]
    return parts


def split_phrases(sentence: str, *, longest: int = 45, shortest: int = 14) -> list[str]:
    """A long sentence in pieces, cut at its commas, for a voice that needs about as long to
    make speech as to say it: a pause at a comma sounds natural, a long gap before the next
    sentence doesn't."""
    if len(sentence) <= longest:
        return [sentence]
    out: list[str] = []
    for piece in re.split(r"(?<=[,;:])\s+", sentence):
        if out and (len(out[-1]) < shortest or len(piece) < shortest):
            out[-1] += f" {piece}"  # "Arre," is no phrase by itself
        else:
            out.append(piece)
    return out
