"""Accent/case-insensitive phrase matching used by the deterministic layers.

Speech-to-text often gets the spelling of short Spanish orders wrong ("abanza",
"sintate"), so matching also folds letters that sound the same and, for long
order words, accepts one wrong letter.
"""

import re
import unicodedata
from collections.abc import Iterable


def normalize(text: str) -> str:
    """'¡Párate, Duck!' -> 'parate duck'."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    without_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    decimal_points = re.sub(r"(\d),(\d)", r"\1.\2", without_accents)  # "0,5" -> "0.5"
    return " ".join(re.sub(r"[^\w\s.]|\.(?!\d)", " ", decimal_points).split())


# Letters Spanish speakers (and Whisper) mix up because they sound the same.
_SOUND_ALIKE = [
    (re.compile(r"v"), "b"),
    (re.compile(r"z|c(?=[ei])"), "s"),
    (re.compile(r"\bh"), ""),  # silent h
    (re.compile(r"ll"), "y"),
]

FUZZY_MIN_LENGTH = 7  # shorter words are too easy to confuse ("camina" / "camino")


def fold(normalized: str) -> str:
    """Spelling-insensitive form of normalized text: 'abanza' and 'avanza' -> 'abansa'."""
    for pattern, replacement in _SOUND_ALIKE:
        normalized = pattern.sub(replacement, normalized)
    return normalized


def _one_edit_apart(a: str, b: str) -> bool:
    """True when a and b differ by one inserted, deleted or replaced letter."""
    if abs(len(a) - len(b)) > 1 or a == b:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1 :] or (len(a) == len(b) and a[i + 1 :] == b[i + 1 :])


_NUMBER_WORDS = {
    "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8,
    "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15, "dieciseis": 16,
    "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20, "veintiuno": 21, "veintidos": 22,
    "veintitres": 23, "veinticuatro": 24, "veinticinco": 25, "veintiseis": 26, "veintisiete": 27, "veintiocho": 28,
    "veintinueve": 29, "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70,
    "ochenta": 80, "noventa": 90, "cien": 100, "ciento": 100, "medio": 0.5, "media": 0.5,
}  # fmt: skip
_NUMBER_WORD = "|".join(sorted(_NUMBER_WORDS, key=len, reverse=True))
# "ciento ochenta", "cuarenta y cinco", "treinta", "medio"
_NUMBER_PHRASE = re.compile(rf"\b({_NUMBER_WORD})(?:\s+y\s+({_NUMBER_WORD})|\s+({_NUMBER_WORD}))?\b")


def _number_text(value: float) -> str:
    return str(int(value)) if value == int(value) else str(value)


def words_to_numbers(normalized: str) -> str:
    """Spoken numbers to digits in normalized text: 'gira cuarenta y cinco grados' -> 'gira 45 grados'."""

    def replace(match: re.Match) -> str:
        first = _NUMBER_WORDS[match.group(1)]
        second = match.group(2) or match.group(3)
        if second is not None:
            value = _NUMBER_WORDS[second]
            if first >= 20 and first % 10 == 0 and 1 <= value <= 9 or first == 100 and 1 <= value < 100:
                return _number_text(first + value)
            return f"{_number_text(first)} {_number_text(value)}"  # two separate numbers
        return _number_text(first)

    return _NUMBER_PHRASE.sub(replace, normalized)


class PhraseMatcher:
    """Finds whole-word phrases in text, ignoring case, accents and sound-alike spelling.

    fuzzy=True also accepts one wrong letter in single words of FUZZY_MIN_LENGTH or
    more, for order keywords that speech-to-text often misspells ("sintate").
    """

    def __init__(self, phrases: Iterable[str], fuzzy: bool = False):
        folded = sorted({fold(normalize(p)) for p in phrases} - {""}, key=len, reverse=True)
        self._pattern = re.compile(r"\b(" + "|".join(re.escape(p) for p in folded) + r")\b") if folded else None
        self._fuzzy_words = [p for p in folded if " " not in p and len(p) >= FUZZY_MIN_LENGTH] if fuzzy else []

    def search(self, text: str) -> str | None:
        """The matched phrase, in folded form (see fold), or None."""
        if self._pattern is None:
            return None
        folded = fold(normalize(text))
        match = self._pattern.search(folded)
        if match:
            return match.group(1)
        for word in folded.split():
            for phrase in self._fuzzy_words:
                if _one_edit_apart(word, phrase):
                    return phrase
        return None

    def matches(self, text: str) -> bool:
        return self.search(text) is not None
