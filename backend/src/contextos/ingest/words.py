"""Turning text into words Kubo can compare: the smallest part of the sorter."""

from __future__ import annotations

import functools
import re
import unicodedata
from collections import Counter

# Word writes "ti" and "tt" with one odd letter in many PDFs: "allocaƟon", "waƟng".
_FIXES = str.maketrans({"Ɵ": "ti", "Ʃ": "tt", "’": "", "‘": "", "'": "", "&": " and "})
_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9+#]*")
_WORD = re.compile(r"[a-z]{3,20}")

# Words of any question paper, any college and any sentence: they say nothing about the subject.
_COMMON = frozenset("""
the and for are with that this from have has was were will can may not but its his her their our
your you all any each which when what where who how why into onto over under than then them they
these those there here been being also such more most some other only very same own just about
between through during before after above below both few one two three four five six seven eight
nine ten first second third fourth fifth sixth seventh eighth
university college institute institution department engineering technology student semester module
unit chapter page mark question answer explain define write following example examination exam note
full choosing max maximum time hour hrs usn course code credit teaching week total cie see scheme
syllabus objective outcome subject assignment submission date name section download use using used
vtu www com http https edu org computer science degree model paper set year academic study material
solution suitable neat diagram draw brief briefly discuss list show find given give let consider
differentiate describe illustrate state type different various
""".split())


def plain(text: str) -> str:
    """The text with a PDF's odd letters made ordinary: "deﬁne" -> "define"."""
    return unicodedata.normalize("NFKC", text.translate(_FIXES))


def stem(word: str) -> str:
    """One form for a word and its plural: "networks" -> "network", "queries" -> "query"."""
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("sses"):
        return word[:-2]
    if word.endswith("s") and len(word) > 3 and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def tokens(text: str) -> list[str]:
    """The words of a name or a line as written: "Maths_With_python" -> Maths, With, python."""
    return _TOKEN.findall(plain(text))


def key(text: str) -> str:
    """A name in the form used to compare names: "Networks & Security" -> "network and security"."""
    return " ".join(stem(t.lower()) for t in tokens(text))


# What a page of college work is called.
_PAGES = frozenset("""
assignment experiment lab laboratory lecture lesson manual notebook practical problem project
question quiz record report roll sheet test theory tutorial viva internal marks numerical program
output input result aim apparatus procedure observation conclusion introduction definition theorem
proof formula advantages disadvantages application applications features types
""".split())


@functools.lru_cache(maxsize=1)
def _known() -> frozenset[str]:
    from contextos.ingest.courses import COURSES

    said = {w for c in COURSES for t in (c.words, c.name, *c.aliases) for w in t.lower().split()}
    return frozenset(stem(w) for w in said | _COMMON | _PAGES if w.isalpha())


def legible(text: str) -> bool:
    """False for what a scan reader makes of handwriting: "Lvaud)on P71vtuplg cdLlnJ"."""
    found = [t for t in plain(text).split() if any(c.isalpha() for c in t)]
    words = [w for t in found if (w := t.strip(".,:;()[]{}\"'!?-*|")).isalpha()]
    known = sum(stem(w.lower()) in _known() for w in words if len(w) > 2)
    if known >= max(2, 0.13 * len(found)):
        return True
    # Another language, or a page of symbols: at least its words look like words.
    shaped = sum(w.isupper() or w[1:].islower() or len(w) == 1 for w in words)
    return len(found) >= 30 and shaped >= 0.85 * len(found)


def telling(text: str) -> Counter[str]:
    """How often each word that could tell a subject apart is in the text."""
    found = (stem(w) for w in _WORD.findall(plain(text).lower()))
    return Counter(w for w in found if len(w) > 2 and w not in _COMMON and stem(w) not in _COMMON)
