"""Hindi verbs as students type them, in Devanagari, for a Hindi voice.

A Hindi verb has some forty everyday forms, so they are built here from the stem:
"likh" gives likho, likhna, likhunga, likhkar and the rest (`verb_forms`). `by_letters`
writes out any other word spelt as only Hindi is ("khaandaan", "jhanjhat"); without it
a Hindi voice reads the word with English sounds.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

# Stems as typed (spellings that sound the same share a stem), and as written.
_VERBS = {
    # ending in a consonant
    "atak": "अटक", "baant": "बाँट", "bach": "बच", "badal": "बदल", "badh": "बढ़", "baith": "बैठ",
    "ban": "बन", "bhaag": "भाग", "bhar": "भर", "bhej": "भेज", "bhool": "भूल", "bhul": "भूल",
    "bol": "बोल", "chah": "चाह", "chal": "चल", "chhod": "छोड़", "chun": "चुन", "daal": "डाल",
    "dar": "डर", "dekh": "देख", "dhoond": "ढूंढ", "dhoondh": "ढूंढ", "dhund": "ढूंढ",
    "dhundh": "ढूंढ", "dikh": "दिख", "ghoom": "घूम", "ghum": "घूम", "gir": "गिर", "guzar": "गुज़र",
    "haar": "हार", "hans": "हँस", "has": "हँस", "jaag": "जाग", "jaan": "जान", "jeet": "जीत",
    "jhel": "झेल", "jod": "जोड़", "kaat": "काट", "kah": "कह", "kar": "कर", "keh": "कह",
    "kheench": "खींच", "khel": "खेल", "khol": "खोल", "khul": "खुल", "lag": "लग", "likh": "लिख",
    "maan": "मान", "maang": "माँग", "maar": "मार", "mil": "मिल", "nikaal": "निकाल", "nikal": "निकल",
    "pad": "पड़", "padh": "पढ़", "pahuch": "पहुँच", "pahunch": "पहुँच", "pakad": "पकड़",
    "pehchaan": "पहचान", "pehchan": "पहचान", "pooch": "पूछ", "poochh": "पूछ", "puch": "पूछ",
    "puchh": "पूछ", "rah": "रह", "rakh": "रख", "rat": "रट", "reh": "रह", "rok": "रोक", "ruk": "रुक",
    "samajh": "समझ", "sambhaal": "संभाल", "sambhal": "संभल", "samjh": "समझ", "seekh": "सीख",
    "sikh": "सीख", "soch": "सोच", "sudhaar": "सुधार", "sudhar": "सुधर", "sun": "सुन",
    "thak": "थक", "tod": "तोड़", "utaar": "उतार", "utar": "उतर", "uth": "उठ",
    # ending in a long "aa"
    "aa": "आ", "atka": "अटका", "aazma": "आज़मा", "bacha": "बचा", "badha": "बढ़ा", "baja": "बजा",
    "bana": "बना", "banwa": "बनवा", "bata": "बता", "bhaga": "भगा", "bitha": "बिठा", "bula": "बुला",
    "chala": "चला", "chhupa": "छुपा", "chupa": "छुपा", "dikha": "दिखा", "dila": "दिला",
    "dohra": "दोहरा", "ghabra": "घबरा", "ghuma": "घुमा", "hata": "हटा", "ja": "जा", "jaa": "जा",
    "jaga": "जगा", "kama": "कमा", "karva": "करवा", "karwa": "करवा", "kha": "खा", "khaa": "खा",
    "khila": "खिला", "la": "ला", "laa": "ला", "laga": "लगा", "likhwa": "लिखवा", "mila": "मिला",
    "muskura": "मुस्कुरा", "nipta": "निपटा", "pa": "पा", "paa": "पा", "padha": "पढ़ा",
    "phaila": "फैला", "pila": "पिला", "samjha": "समझा", "sikha": "सिखा", "sula": "सुला",
    "suna": "सुना", "utha": "उठा",
}
_BOTH = {"": "", "na": "ना", "ne": "ने", "ni": "नी", "ta": "ता", "ti": "ती", "te": "ते",
         "kar": "कर", "ke": "के"}
_AFTER_CONSONANT = _BOTH | {
    "a": "ा", "i": "ी", "e": "े", "in": "ीं", "o": "ो", "iye": "िए", "iyega": "िएगा",
    "en": "ें", "ein": "ें", "un": "ूँ", "oon": "ूँ", "ega": "ेगा", "egi": "ेगी", "enge": "ेंगे",
    "engi": "ेंगी", "oge": "ोगे", "ogi": "ोगी", "unga": "ूँगा", "oonga": "ूँगा", "ungi": "ूँगी",
    "oongi": "ूँगी",
}
_AFTER_AA = _BOTH | {
    "ya": "या", "yi": "ई", "i": "ई", "ye": "ए", "e": "ए", "o": "ओ", "iye": "इए", "iyega": "इएगा",
    "en": "एँ", "ein": "एँ", "yein": "एँ", "un": "ऊँ", "oon": "ऊँ", "ega": "एगा", "yega": "एगा",
    "egi": "एगी", "yegi": "एगी", "enge": "एँगे", "yenge": "एँगे", "engi": "एँगी", "yengi": "एँगी",
    "oge": "ओगे", "ogi": "ओगी", "unga": "ऊँगा", "oonga": "ऊँगा", "ungi": "ऊँगी", "oongi": "ऊँगी",
}
# Built like a verb form, but English (or a name) in a Hinglish sentence too.
_NOT_VERBS = {"dare", "has", "jai", "lagoon", "lake", "lane", "late", "pad", "rat", "rate",
              "sikh", "todo"}


def verb_forms() -> dict[str, str]:
    """Every form of every verb above: {"likhunga": "लिखूँगा", ...}."""
    forms: dict[str, str] = {}
    for typed, stem in _VERBS.items():
        endings = _AFTER_AA if typed.endswith("a") else _AFTER_CONSONANT
        for ending, written in endings.items():
            if typed + ending not in _NOT_VERBS:
                forms.setdefault(typed + ending, stem + written)
    return forms


# As typed, what the word for one ends in instead, and how the plural is written.
_PLURALS = (("iyon", "i", "ियों"), ("iyan", "i", "ियाँ"), ("iyaan", "i", "ियाँ"), ("on", "", "ों"),
            ("ein", "", "ें"), ("on", "a", "ों"), ("on", "e", "ों"))


def plural(word: str, words: Mapping[str, str]) -> str | None:
    """"kahaniyon", "sawalon" and "kitaabein" from the listed kahani, sawal and kitaab."""
    word = word.lower()
    for typed, base, written in _PLURALS:
        one = word[: -len(typed)] + base
        if word.endswith(typed) and len(one) >= 4 and one in words:
            return (words[one][:-1] if base else words[one]) + written
    return None


# -- a word by its letters -----------------------------------------------------------------------

# Spellings English doesn't use ("backhand", "subheading" and "ghost" are English), and the
# names English says well enough.
_ONLY_HINDI = re.compile(r"^(?:bh|dh|jh|chh|kh|gh(?!ost|etto|oul|ast))|aa|jh|chh|iyon$")
_NAMES = {"aaron", "ghana", "isaac", "khan"}
_LETTERS = re.compile(r"chh|[ckgjtdpbs]h|aa|ai|au|ee|oo|[a-z]")
_CONSONANTS = {
    "k": "क", "kh": "ख", "g": "ग", "gh": "घ", "c": "क", "ch": "च", "chh": "छ", "j": "ज",
    "jh": "झ", "t": "त", "th": "थ", "d": "द", "dh": "ध", "n": "न", "p": "प", "ph": "फ",
    "b": "ब", "bh": "भ", "m": "म", "y": "य", "r": "र", "l": "ल", "v": "व", "w": "व", "s": "स",
    "sh": "श", "h": "ह", "z": "ज़", "f": "फ़", "q": "क", "x": "क्स",
}
_VOWELS = {"a": ("अ", ""), "aa": ("आ", "ा"), "i": ("इ", "ि"), "ee": ("ई", "ी"), "u": ("उ", "ु"),
           "oo": ("ऊ", "ू"), "e": ("ए", "े"), "ai": ("ऐ", "ै"), "o": ("ओ", "ो"), "au": ("औ", "ौ")}
_AT_THE_END = {"a": "aa", "i": "ee", "u": "oo"}  # "bharosa", "bhaari": long vowels
_PLURAL = (("ein", "ें"), ("on", "ों"))
_VOWEL_LETTERS = "aeiou"


def by_letters(word: str) -> str | None:
    """"bhaari" -> "भारी"; None for a word that could be English. A Hindi t or d may be
    either of two sounds that Latin letters don't tell apart: this takes the softer one."""
    word = word.lower()
    if len(word) < 4 or word in _NAMES or not _ONLY_HINDI.search(word):
        return None
    ending = ""
    for typed, written in _PLURAL:
        stem = word[: -len(typed)]
        if word.endswith(typed) and len(stem) > 2 and stem[-1] not in _VOWEL_LETTERS:
            word, ending = stem, written
            break
    letters = _LETTERS.findall(word)
    out = ""
    after_consonant = False
    for i, letter in enumerate(letters):
        last = i == len(letters) - 1 and not ending
        if letter in _VOWELS:
            own, sign = _VOWELS[_AT_THE_END.get(letter, letter) if last else letter]
            out += sign if after_consonant else own
            after_consonant = False
        elif (letter == "n" and out and not after_consonant and not last
              and i + 1 < len(letters) and letters[i + 1] in _CONSONANTS
              and letters[i + 1] not in ("n", "y", "h", "m")):
            out += "ं"  # "jhanjhat": nasal, no letter of its own
        else:
            out += ("्" if after_consonant else "") + _CONSONANTS[letter]
            after_consonant = True
    return out + ending
