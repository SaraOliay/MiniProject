"""Text and token normalization shared by validation and cleaning.

Rules live here so a Persian/Arabic variant is folded the same way in every
check and in the clean file. Nothing in this module fills a missing value.
"""

from __future__ import annotations

import math
import re
from typing import Any

import pandas as pd

# Arabic Yeh and Alef Maksura fold to Persian Yeh. Arabic Kaf folds to Persian Kaf.
ARABIC_YEH = "\u064a"
ARABIC_ALEF_MAKSURA = "\u0649"
PERSIAN_YEH = "\u06cc"
ARABIC_KAF = "\u0643"
PERSIAN_KAF = "\u06a9"
TATWEEL = "\u0640"
ZWNJ = "\u200c"

_PERSIAN_DIGITS = "\u06f0\u06f1\u06f2\u06f3\u06f4\u06f5\u06f6\u06f7\u06f8\u06f9"
_ARABIC_INDIC_DIGITS = "\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669"
_LATIN_DIGITS = "0123456789"

_CHAR_MAP: dict[str, str] = {
    ARABIC_YEH: PERSIAN_YEH,
    ARABIC_ALEF_MAKSURA: PERSIAN_YEH,
    ARABIC_KAF: PERSIAN_KAF,
}
for _persian, _arabic, _latin in zip(_PERSIAN_DIGITS, _ARABIC_INDIC_DIGITS, _LATIN_DIGITS):
    _CHAR_MAP[_persian] = _latin
    _CHAR_MAP[_arabic] = _latin

TRANSLATION = str.maketrans(_CHAR_MAP)
_WHITESPACE = re.compile(r"[ \t\u00a0]+")

# Compared after casefold, so Latin tokens are stored in lower case.
TRUE_TOKENS = frozenset({"true", "1", "yes", "y", "t", "بله"})
FALSE_TOKENS = frozenset({"false", "0", "no", "n", "f", "خیر"})


def is_blank(value: Any) -> bool:
    """Return True when a cell has no usable text.

    Pandas missing values and whitespace-only strings are blank. The literal
    text ``"nan"`` is not treated as blank, because the CSV reader keeps the
    raw characters.
    """
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    try:
        if value is pd.NA:
            return True
    except TypeError:
        pass
    return str(value).strip() == ""


def normalize_digits(value: Any) -> str:
    """Strip a value and map Persian or Arabic-Indic digits to ASCII digits."""
    if is_blank(value):
        return ""
    return str(value).strip().translate(TRANSLATION)


def normalize_text(value: Any) -> str:
    """Trim text and fold Arabic letter variants into the Persian forms we keep.

    Applied mappings:

    - ``ي`` (U+064A) and ``ى`` (U+0649) become ``ی`` (U+06CC)
    - ``ك`` (U+0643) becomes ``ک`` (U+06A9)
    - Persian digits ``۰-۹`` and Arabic-Indic digits ``٠-٩`` become ``0-9``
    - tatweel ``ـ`` is removed
    - a run of spaces or tabs collapses to one space

    Leading and trailing ZWNJ (half-space) is removed. A ZWNJ inside a word
    is kept. ``آ`` / ``أ`` / ``إ`` are left unchanged, because ``آ`` is a
    normal Persian letter and folding it would change names.
    """
    if is_blank(value):
        return ""
    text = str(value).replace(TATWEEL, "").translate(TRANSLATION)
    text = text.strip().strip(ZWNJ).strip()
    return _WHITESPACE.sub(" ", text)


def parse_bool(value: Any) -> bool | None:
    """Map a repeat-offender token to True or False.

    Accepts ``true/false``, ``1/0``, ``yes/no``, ``y/n``, ``t/f`` (any Latin
    case) and the Persian words ``بله`` and ``خیر``. Blank input and any
    other token return None. Callers that must tell "missing" from "invalid"
    check :func:`is_blank` first.
    """
    if is_blank(value):
        return None
    token = str(value).strip().casefold()
    if token in TRUE_TOKENS:
        return True
    if token in FALSE_TOKENS:
        return False
    return None
