"""
nutrition_extractor.py — Nutritional Information Extraction for FoodSense AI
============================================================================
Extracts nutritional values from cleaned OCR text using regular expressions.

Supported nutrients:
    Energy:         kcal, kJ, Calories
    Fat:            total fat, fat (+ FR/DE/IT/NL equivalents)
    Saturated fat:  saturated fat, saturates (+ "dont acides gras saturés")
    Carbohydrates:  carbohydrate, carbohydrates, glucides, Kohlenhydrate
    Sugars:         sugar, sugars, sucres, Zucker
    Protein:        protein, protéines, Proteine
    Fibre/Fiber:    fiber, fibre, dietary fibre, fibres alimentaires
    Salt:           salt, sel, Salz, sal, zout
    Sodium:         sodium (+ common OCR variants)

Matching strategy:
    - Every pattern is tried on the original text first.
    - If a field is still missing, the same patterns are retried on an
      accent-stripped copy ("é" -> "e"). This is what makes French /
      Spanish / German labels readable without any autocorrection.
    - Matching is case-insensitive.
    - Fields still missing after that are tried against a STACKED-panel
      fallback for labels that print the unit with the nutrient NAME
      ("Protein (g)") and the value(s) on the following line(s)
      ("8.2 5.7 11%") — common for %GDA and columnar tables. The fallback
      only accepts a value when the expected unit is visible next to the
      keyword, so ingredient-sentence mentions of a nutrient are never
      mistaken for panel values (see _stacked_find).

Unit handling (explicit, no guessing):
    - g   patterns use a letter look-behind so "10 mg" is NEVER read as 10 g.
    - mg  values on macro nutrients are converted to grams (value / 1000).
    - kcal -> kJ :  kJ = kcal × 4.184
    - kJ  -> kcal:  kcal = kJ / 4.184
    - sodium in g is converted to mg (value × 1000).

Sodium -> salt:
    salt_g           = the value PRINTED on the label (may be empty)
    salt_g_estimated = salt_g ≈ sodium_mg × 2.5 / 1000  (derived estimate)
    The estimate is NEVER written into salt_g, so an estimated number can
    never be presented as a measured label value.

Missing values are returned as empty string (""), NOT as 0 or invented values.

Extraction status / confidence:
    extraction_coverage   "found/total" fields
    extraction_confidence coverage ratio 0.0-1.0 (how much of the panel was
                          read — NOT a measure of correctness)
    extraction_status     "success" (>=4 core fields), "partial", or "empty"
"""

import os
import sys
import csv
import re
import logging
import unicodedata

sys.path.insert(
    0,
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Core field groups (used to assess extraction coverage)
# ---------------------------------------------------------------------------
_CORE_FIELDS = [
    "energy_kcal", "fat_g", "saturated_fat_g",
    "carbohydrates_g", "sugars_g", "protein_g", "salt_g"
]

_ALL_FIELDS = [
    "energy_kj", "energy_kcal", "fat_g", "saturated_fat_g",
    "carbohydrates_g", "sugars_g", "fiber_g", "protein_g",
    "salt_g", "sodium_mg"
]

# How many core fields must be found before status becomes "success"
_CORE_SUCCESS_THRESHOLD = 4

# Gram-unit guard: prevents "10 mg" from being read as "10 g".
# The look-behind rejects a unit preceded by a letter ("mg", "kcal" ...).
_G = r"(?<![a-zA-Z])\s*g\b"
_MG = r"\s*mg\b"
_NUM = r"(\d+[.,]?\d*)"

# Salt conversion factor: NaCl mass ≈ atomic mass ratio (58.44 / 22.99) ≈ 2.54
# Rounded to 2.5, the factor commonly used in nutrition labelling.
SODIUM_TO_SALT_FACTOR = 2.5

# kcal <-> kJ
KCAL_TO_KJ = 4.184


def _strip_accents(text: str) -> str:
    """Remove diacritics for accent-insensitive pattern matching."""
    if not text:
        return text
    nfkd = unicodedata.normalize('NFKD', text)
    return ''.join(c for c in nfkd if not unicodedata.combining(c))


def _safe_float(value_str) -> float | None:
    """Parse a string to float, returning None on failure."""
    if value_str is None or value_str == "":
        return None
    try:
        return float(str(value_str).replace(",", "."))
    except (ValueError, AttributeError, TypeError):
        return None


def extract_value(patterns: list, text: str) -> str:
    """
    Try a list of regex patterns against text and return the first valid
    numeric match as a string.

    Args:
        patterns (list): List of regex pattern strings. Each must have exactly
                         one capturing group containing the numeric value.
        text (str): The text to search.

    Returns:
        str: String representation of the float value, or "" if not found.
    """
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            raw = match.group(1).replace(",", ".")
            parsed = _safe_float(raw)
            if parsed is not None and parsed >= 0:
                return str(parsed)
    return ""


def _extract_value_and_unit(patterns: list, text: str) -> tuple[str, str]:
    """
    Like extract_value, but patterns may declare a second capturing group
    holding the unit (e.g. "mg" / "g").

    Returns:
        (value_str, unit_lowercased) — ("", "") when nothing matched.
    """
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            raw = match.group(1).replace(",", ".")
            parsed = _safe_float(raw)
            if parsed is not None and parsed >= 0:
                unit = ""
                if match.lastindex and match.lastindex >= 2 and match.group(2):
                    unit = match.group(2).lower()
                return str(parsed), unit
    return "", ""


def _find(patterns: list, text: str) -> str:
    """
    Run every pattern (in priority order) against the raw text and, if it does
    not match there, against an accent-stripped copy.

    Pattern-major ordering matters: it guarantees that a specific pattern such
    as "matieres grasses" gets a chance before a generic one like "gras",
    regardless of whether the label was written with accents.

    Accent stripping never changes digits or units, so this cannot corrupt
    values — it only lets "énergie/protéines/maçã" match ASCII patterns.
    """
    stripped = _strip_accents(text)
    variants = (text,) if stripped == text else (text, stripped)

    for pattern in patterns:
        for haystack in variants:
            match = re.search(pattern, haystack, flags=re.IGNORECASE)
            if match:
                raw = match.group(1).replace(",", ".")
                parsed = _safe_float(raw)
                if parsed is not None and parsed >= 0:
                    return str(parsed)
    return ""


def _find_with_unit(patterns: list, text: str) -> tuple[str, str]:
    """_find() variant whose patterns also capture the unit (group 2)."""
    stripped = _strip_accents(text)
    variants = (text,) if stripped == text else (text, stripped)

    for pattern in patterns:
        for haystack in variants:
            match = re.search(pattern, haystack, flags=re.IGNORECASE)
            if match:
                raw = match.group(1).replace(",", ".")
                parsed = _safe_float(raw)
                if parsed is not None and parsed >= 0:
                    unit = ""
                    if match.lastindex and match.lastindex >= 2 and match.group(2):
                        unit = match.group(2).lower()
                    return str(parsed), unit
    return "", ""


# ---------------------------------------------------------------------------
# Stacked-panel fallback
# ---------------------------------------------------------------------------
# Many packaged-food %GDA / columnar panels print
#     Protein (g)
#     8.2
#     5.7
#     11%
# i.e. the UNIT lives in parentheses on the nutrient-name line and the
# values follow on the next line(s) with no unit. The same-line patterns
# above require "label ... value unit" and find nothing in such text —
# measured on a real failed phone upload (a 384-kcal %GDA panel that
# extracted 0/10 fields before this fallback existed).
#
# Safety rules — this must never INVENT a value:
#   1. The nutrient keyword must match a known panel vocabulary word.
#   2. A parenthesized token must directly follow the keyword; it must be
#      the EXPECTED unit, or an OCR-mangled 0-3 character token ("()",
#      "(n)") — anything longer (e.g. an ingredient name in parentheses)
#      rejects the match.
#   3. The value is the first bare number AFTER that parenthesized token;
#      a non-numeric token ("-", "%") rejects the row instead of jumping
#      to the next row's numbers.
#   4. An attached unit on the value itself must match the expected unit
#      (or be mg on a gram field, which converts /1000 like _find()).
#   5. The fallback only runs for fields the same-line pass MISSED, and
#      all existing sanity checks still apply afterwards.

_STACKED_FIELDS = [
    # (field, label regex, expected units, converted-to)
    ("energy_kcal", r"(?:energ\w*|calorie\w*)", ("kcal",), "kcal"),
    ("energy_kj", r"(?:energ\w*|calorie\w*)", ("kj",), "kj"),
    ("fat_g", r"total\s+fat", ("g",), "g"),
    ("saturated_fat_g", r"(?:saturated\s+fat|saturates?)", ("g",), "g"),
    ("carbohydrates_g", r"(?:carbohydrate\w*|glucides?|kohlenhydrate)",
     ("g",), "g"),
    ("sugars_g", r"(?:total\s+)?sugars?", ("g",), "g"),
    ("fiber_g", r"(?:dietary\s+)?fi(?:ber|bre)s?", ("g",), "g"),
    ("protein_g", r"(?:proteins?|proteines?|proteinas?)", ("g",), "g"),
    ("salt_g", r"(?:salt|sel|salz|zout)", ("g",), "g"),
    ("sodium_mg", r"(?:sodium|sodio|natrium)", ("mg",), "mg"),
]

# Preceding-context words that disqualify a "fat"/"sugar" match (sub-rows
# and non-panel mentions): "Saturated Fat", "Trans Fat", "Added Sugars"...
_STACKED_NEGATIVE_CONTEXT = (
    r"saturated|trans|hydrogen|added|adaed|incl|mono|poly|of\s+which"
)

# Every unit token this project understands. A short paren token that IS a
# known unit but NOT the expected one (e.g. "Sodium (g)") is a real printed
# unit, not OCR damage -> the match is declined, never reinterpreted.
_ALL_KNOWN_UNITS = {"g", "mg", "kj", "kcal", "cal", "ml", "l"}


def _stacked_find(label_pattern: str, expected_units: tuple[str, ...],
                  text: str, field: str) -> str:
    """
    Find one stacked-panel value for a nutrient, or "" when the layout
    rules above are not satisfied. Never guesses: every acceptance step
    requires printed evidence (keyword + unit token + adjacent number).
    """
    for match in re.finditer(r"\b(?:" + label_pattern + r")\b", text,
                             flags=re.IGNORECASE):
        preceding = text[max(0, match.start() - 12):match.start()].lower()
        if re.search(_STACKED_NEGATIVE_CONTEXT, preceding):
            continue

        after = text[match.end():match.end() + 40]
        paren = re.match(r"\s*\(\s*([^)]{0,4})\s*\)", after)
        if not paren:
            continue
        token = paren.group(1).strip().lower()
        if any(ch.isdigit() for ch in token):
            continue  # "(15)" is a number in parens, not a printed unit
        if token and token not in expected_units:
            if token in _ALL_KNOWN_UNITS:
                continue  # printed a DIFFERENT real unit -> decline
            if len(token) > 3:
                continue  # a word (ingredient name, qualifier), not a unit

        # OCR sometimes leaves extra mangled paren fragments between the
        # unit and the value ("-saturated fat() (n) 6.2"): skip further
        # SMALL, digit-free paren tokens, then require the number.
        rest = after[paren.end():]
        while True:
            extra = re.match(r"\s*\(\s*[^\d)]{0,4}\s*\)", rest)
            if not extra:
                break
            rest = rest[extra.end():]
        number = re.match(r"\s*(\d+(?:[.,]\d+)?)\s*(mg|g|kj|kcal)?",
                          rest, flags=re.IGNORECASE)
        if not number:
            continue  # "-", "%", or text -> never jump to another row
        value = _safe_float(number.group(1).replace(",", "."))
        if value is None or value < 0:
            continue

        attached_unit = (number.group(2) or "").lower()
        if field.endswith("_mg"):
            if attached_unit == "g":
                # The stacked value printed "g" on a mg field -> decline
                # (same-line _find_with_unit already handles that layout).
                continue
            return str(value)
        if attached_unit == "mg":
            return str(round(value / 1000.0, 6))
        if attached_unit and attached_unit not in ("g", ""):
            continue  # kJ/kcal attached to a gram field -> contradictory
        return str(value)
    return ""


def _apply_stacked_fallback(res: dict, text: str) -> None:
    """Fill only the fields the same-line pass left empty (in-place)."""
    for field, label, units, _converted in _STACKED_FIELDS:
        if res.get(field, "") != "":
            continue
        value = _stacked_find(label, units, text, field)
        if value != "":
            res[field] = value
            logger.debug(f"{field}: stacked-panel fallback -> {value}")


# ---------------------------------------------------------------------------
# Pattern library
# ---------------------------------------------------------------------------
# NOTE: every "value must be in grams" pattern ends with _G, which carries a
# letter look-behind so that "10 mg" can never be captured as "10 g".

_PATTERNS = {
    "energy_kj": [
        r"\benergy\b.{0,40}?" + _NUM + r"\s*kj\b",
        r"\benergie\b.{0,40}?" + _NUM + r"\s*kj\b",
        r"\benergia\b.{0,40}?" + _NUM + r"\s*kj\b",
        r"\bvaleur\s+[ée]n[ée]rg[ée]tique\b.{0,40}?" + _NUM + r"\s*kj\b",
        _NUM + r"\s*kj\b",                      # bare kJ value (last resort)
    ],
    "energy_kcal": [
        r"\bcalories?\b.{0,30}?" + _NUM + r"\s*kcal\b",
        r"\benergy\b.{0,30}?" + _NUM + r"\s*kcal\b",
        r"\benergie\b.{0,30}?" + _NUM + r"\s*kcal\b",
        r"\benergia\b.{0,30}?" + _NUM + r"\s*kcal\b",
        r"\bcalories?\b\s*[:\-]?\s*" + _NUM + r"\b",   # "Calories 250" (no unit)
        _NUM + r"\s*kcal\b",                    # bare kcal (last resort)
    ],
    "fat_g": [
        r"\btotal\s+fat\b.{0,20}?" + _NUM + _G,
        r"\bfat\b(?!\s*acid)(?!\s*s\s+\d)(?!\s+free).{0,20}?" + _NUM + _G,
        r"\bmatieres?\s+grasses?\b.{0,20}?" + _NUM + _G,   # FR
        r"\bgraisses?\b.{0,20}?" + _NUM + _G,              # FR
        r"\bgrassi\b.{0,20}?" + _NUM + _G,                 # IT
        r"\bfett\b.{0,20}?" + _NUM + _G,                   # DE
        r"\bvetten\b.{0,20}?" + _NUM + _G,                 # NL
        r"\bgras\b.{0,20}?" + _NUM + _G,                   # NL/ES
    ],
    "saturated_fat_g": [
        r"\bsaturated\s+fat\b.{0,30}?" + _NUM + _G,
        r"\bsaturates?\b.{0,30}?" + _NUM + _G,
        r"\bacides?\s+gras?\s+satur.{0,20}?" + _NUM + _G,   # FR full form
        r"\bsatur\w*\b.{0,30}?" + _NUM + _G,               # FR/ES/IT generic
        r"\bgras\s+satur\w*\b.{0,20}?" + _NUM + _G,        # DE/NL
        r"\bges[aä]ttigte\b.{0,20}?" + _NUM + _G,          # DE
        r"\bdonts?\s+satur\w*\b.{0,20}?" + _NUM + _G,      # FR "dont saturés"
    ],
    "carbohydrates_g": [
        r"\btotal\s+carbohydrate\b.{0,20}?" + _NUM + _G,
        r"\bcarbohydrates?\b.{0,20}?" + _NUM + _G,
        r"\bglucides?\b.{0,20}?" + _NUM + _G,              # FR
        r"\bkohlenhydrate\b.{0,20}?" + _NUM + _G,          # DE
        r"\bcarboidrati\b.{0,20}?" + _NUM + _G,            # IT
        r"\bkoolhydraten\b.{0,20}?" + _NUM + _G,           # NL
        r"\bhidratos?\s+de\s+carbono\b.{0,20}?" + _NUM + _G,  # ES
    ],
    "sugars_g": [
        r"\btotal\s+sugars?\b.{0,20}?" + _NUM + _G,
        r"\badded\s+sugars?\b.{0,20}?" + _NUM + _G,
        r"\bsugars?\b.{0,20}?" + _NUM + _G,
        r"\bsucres?\b.{0,20}?" + _NUM + _G,                # FR
        r"\bzucker\b.{0,20}?" + _NUM + _G,                 # DE
        r"\bzuccheri\b.{0,20}?" + _NUM + _G,               # IT
        r"\bsuikers\b.{0,20}?" + _NUM + _G,                # NL
        r"\baz[uú]cares?\b.{0,20}?" + _NUM + _G,           # ES
    ],
    "fiber_g": [
        r"\bdietary\s+fi(?:ber|bre)\b.{0,20}?" + _NUM + _G,
        r"\bfi(?:ber|bre)\b.{0,20}?" + _NUM + _G,
        r"\bfibres?\b.{0,20}?" + _NUM + _G,                # FR/EN
        r"\ballaststoffe\b.{0,20}?" + _NUM + _G,           # DE
        r"\bvezels\b.{0,20}?" + _NUM + _G,                 # NL
        r"\bfibra\s+diet[eé]tica\b.{0,20}?" + _NUM + _G,   # ES
    ],
    "protein_g": [
        r"\bproteins?\b.{0,20}?" + _NUM + _G,
        r"\beiwei[sß]\b.{0,20}?" + _NUM + _G,              # DE
        r"\bproteines?\b.{0,20}?" + _NUM + _G,             # FR/IT
        r"\bprote[íi]nas?\b.{0,20}?" + _NUM + _G,          # ES
        r"\beiwitten\b.{0,20}?" + _NUM + _G,               # NL
    ],
    "salt_g": [
        r"\bsalt\b.{0,20}?" + _NUM + _G,
        r"\bsel\b.{0,20}?" + _NUM + _G,                    # FR
        r"\bsalz\b.{0,20}?" + _NUM + _G,                   # DE
        r"\bzout\b.{0,20}?" + _NUM + _G,                   # NL
        r"\bsal\b.{0,20}?" + _NUM + _G,                    # ES/PT
    ],
}

# Sodium patterns carry a second group capturing the unit so the conversion
# to milligrams is decided by the printed unit, never by a magnitude guess.
_SODIUM_PATTERNS = [
    r"\bsodium\b.{0,20}?" + _NUM + r"\s*(mg|g|milligrams?|grams?)\b",
    # Common OCR typos for "sodium"
    r"\bbodlum\b.{0,20}?" + _NUM + r"\s*(mg|g|milligrams?|grams?)\b",
    r"\bsodlum\b.{0,20}?" + _NUM + r"\s*(mg|g|milligrams?|grams?)\b",
    r"\bsodum\b.{0,20}?" + _NUM + r"\s*(mg|g|milligrams?|grams?)\b",
    r"\bsodiun\b.{0,20}?" + _NUM + r"\s*(mg|g|milligrams?|grams?)\b",
    # Other languages
    r"\bnatrium\b.{0,20}?" + _NUM + r"\s*(mg|g|milligrams?|grams?)\b",
    r"\bsodio\b.{0,20}?" + _NUM + r"\s*(mg|g|milligrams?|grams?)\b",
]

# Optional mg fallback for macro nutrients (rare, but the unit is explicit)
_MG_FALLBACK_PATTERNS = {
    field: [
        r"\b" + re.escape(name) + r"\w*.{0,20}?" + _NUM + r"\s*mg\b"
    ]
    for field, name in [
        ("fat_g", "fat"),
        ("saturated_fat_g", "saturated"),
        ("carbohydrates_g", "carbohydrate"),
        ("sugars_g", "sugar"),
        ("protein_g", "protein"),
        ("fiber_g", "fiber"),
        ("salt_g", "salt"),
    ]
}


def _apply_sanity_checks(res: dict) -> dict:
    """
    Drop values that violate physical constraints of a nutrition panel.

    These are OCR-error guards, NOT corrections: an impossible value is
    discarded (set to empty = "not detected") rather than adjusted, so we
    never publish a number we cannot support.

    Rules (applied only when both sides were extracted):
        saturated fat  > total fat        -> discard saturated fat
        sugars         > carbohydrates    -> discard sugars
        any g-based macro nutrient > 100g -> discard (per-100g is capped at 100)
    """
    def _num(field):
        return _safe_float(res.get(field, ""))

    fat = _num("fat_g")
    sat = _num("saturated_fat_g")
    if fat is not None and sat is not None and sat > fat:
        logger.info(f"Sanity check: saturated_fat {sat} > fat {fat} — discarding saturated_fat_g")
        res["saturated_fat_g"] = ""

    carbs = _num("carbohydrates_g")
    sugars = _num("sugars_g")
    if carbs is not None and sugars is not None and sugars > carbs:
        logger.info(f"Sanity check: sugars {sugars} > carbohydrates {carbs} — discarding sugars_g")
        res["sugars_g"] = ""

    for field in ("fat_g", "saturated_fat_g", "carbohydrates_g", "sugars_g",
                  "fiber_g", "protein_g", "salt_g"):
        value = _num(field)
        if value is not None and value > 100:
            logger.info(f"Sanity check: {field}={value}g exceeds 100g/100g — discarding")
            res[field] = ""

    return res


def extract_nutrition(text: str) -> dict:
    """
    Extract all supported nutritional fields from cleaned OCR text.

    Per-serving vs per-100g: extraction is opportunistic — whichever value
    appears first in the text is captured. Food labels typically list
    per-100g values on European labels and per-serving on US labels.
    This limitation is documented in the output extraction_status field.

    Args:
        text (str): Cleaned OCR text.

    Returns:
        dict: Keys for all nutritional fields plus metadata:
            energy_kj, energy_kcal, fat_g, saturated_fat_g,
            carbohydrates_g, sugars_g, fiber_g, protein_g,
            salt_g, salt_g_estimated, sodium_mg,
            extraction_status (str), extraction_coverage (str),
            extraction_confidence (float)
    """
    empty_result = {field: "" for field in _ALL_FIELDS}
    empty_result["salt_g_estimated"] = ""
    empty_result["extraction_status"] = "empty"
    empty_result["extraction_coverage"] = f"0/{len(_ALL_FIELDS)}"
    empty_result["extraction_confidence"] = 0.0

    if not text or not text.strip():
        return empty_result

    # Flatten any residual newlines (cleaning should have done this already)
    text = " ".join(text.split())

    res = {}

    # ------------------------------------------------------------------
    # Energy (kJ and kcal) — with unit-aware conversions afterwards
    # ------------------------------------------------------------------
    res["energy_kj"] = _find(_PATTERNS["energy_kj"], text)
    res["energy_kcal"] = _find(_PATTERNS["energy_kcal"], text)

    # ------------------------------------------------------------------
    # Macro nutrients (explicit gram-unit guard)
    # ------------------------------------------------------------------
    for field in ("fat_g", "saturated_fat_g", "carbohydrates_g", "sugars_g",
                  "fiber_g", "protein_g", "salt_g"):
        value = _find(_PATTERNS[field], text)
        if value == "":
            # Rare alternative: the label printed the nutrient in milligrams
            mg_value = _find(_MG_FALLBACK_PATTERNS[field], text)
            if mg_value != "":
                value = str(round(_safe_float(mg_value) / 1000.0, 6))
                logger.debug(f"{field}: converted {mg_value} mg -> {value} g")
        res[field] = value

    # ------------------------------------------------------------------
    # Sodium — unit captured from the label, converted to mg
    # ------------------------------------------------------------------
    sodium_value, sodium_unit = _find_with_unit(_SODIUM_PATTERNS, text)
    if sodium_value != "":
        if sodium_unit.startswith("g"):
            res["sodium_mg"] = str(round(_safe_float(sodium_value) * 1000.0, 1))
        else:
            res["sodium_mg"] = sodium_value
    else:
        res["sodium_mg"] = ""

    # ------------------------------------------------------------------
    # Stacked-panel fallback: fill fields the same-line pass missed, using
    # labels whose unit is printed with the NAME ("Protein (g)") and whose
    # values sit on the following line(s). Runs before the derived-values
    # step so kcal -> kJ conversion also covers stacked panels.
    # ------------------------------------------------------------------
    _apply_stacked_fallback(res, text)

    # ------------------------------------------------------------------
    # Derived values (documented conversions, never silent substitutions)
    # ------------------------------------------------------------------
    # Energy: kJ <-> kcal
    if res["energy_kj"] == "" and res["energy_kcal"] != "":
        kcal_val = _safe_float(res["energy_kcal"])
        if kcal_val is not None:
            res["energy_kj"] = str(round(kcal_val * KCAL_TO_KJ, 2))
            logger.debug(f"Energy kJ derived from kcal: {res['energy_kj']} kJ")

    if res["energy_kcal"] == "" and res["energy_kj"] != "":
        kj_val = _safe_float(res["energy_kj"])
        if kj_val is not None:
            res["energy_kcal"] = str(round(kj_val / KCAL_TO_KJ, 2))
            logger.debug(f"Energy kcal derived from kJ: {res['energy_kcal']} kcal")

    # Salt estimate from sodium — kept in its OWN field so an estimate can
    # never be mistaken for the value printed on the label.
    res["salt_g_estimated"] = ""
    if res["salt_g"] == "" and res["sodium_mg"] != "":
        sodium_mg_val = _safe_float(res["sodium_mg"])
        if sodium_mg_val is not None:
            res["salt_g_estimated"] = str(
                round(sodium_mg_val * SODIUM_TO_SALT_FACTOR / 1000.0, 4)
            )
            logger.debug(
                f"Salt ESTIMATED from sodium: {res['salt_g_estimated']}g "
                f"(≈ Na {sodium_mg_val}mg × {SODIUM_TO_SALT_FACTOR} / 1000)"
            )

    # ------------------------------------------------------------------
    # Internal consistency guards (OCR-error protection)
    # ------------------------------------------------------------------
    res = _apply_sanity_checks(res)

    # ------------------------------------------------------------------
    # Extraction status and coverage
    # ------------------------------------------------------------------
    found_count = sum(1 for f in _ALL_FIELDS if res.get(f, "") != "")
    core_found = sum(1 for f in _CORE_FIELDS if res.get(f, "") != "")

    res["extraction_coverage"] = f"{found_count}/{len(_ALL_FIELDS)}"
    res["extraction_confidence"] = round(found_count / len(_ALL_FIELDS), 3)

    if found_count == 0:
        res["extraction_status"] = "empty"
    elif core_found < _CORE_SUCCESS_THRESHOLD:
        res["extraction_status"] = "partial"
    else:
        res["extraction_status"] = "success"

    return res


def process_extraction(
    input_csv: str = "data/processed/cleaned_text/ocr_cleaned_results.csv",
    output_csv: str = "data/processed/extracted_features/nutrition_results.csv",
) -> None:
    """
    Batch process: read cleaned OCR results, extract nutrition from each
    nutrition-type image, and write to output CSV.

    Validates:
    - Input file exists
    - Output row count matches processed count
    - Prints coverage statistics
    """
    if not os.path.exists(input_csv):
        logger.error(f"Input file not found: {input_csv}")
        print(f"Error: Input file {input_csv} not found.")
        return

    os.makedirs(os.path.dirname(output_csv), exist_ok=True)

    fieldnames = [
        "barcode",
        "image_path",
        "cleaned_text",
        "average_confidence",
        "energy_kj",
        "energy_kcal",
        "fat_g",
        "saturated_fat_g",
        "carbohydrates_g",
        "sugars_g",
        "fiber_g",
        "protein_g",
        "salt_g",
        "salt_g_estimated",
        "sodium_mg",
        "extraction_status",
        "extraction_coverage",
        "extraction_confidence",
    ]

    rows = []
    processed_count = 0
    success_count = 0
    partial_count = 0
    empty_count = 0
    estimated_salt_count = 0

    with open(input_csv, "r", encoding="utf-8") as infile:
        reader = csv.DictReader(infile)

        for row in reader:
            if row.get("image_type") != "nutrition":
                continue

            processed_count += 1

            cleaned_text = row.get("cleaned_text", "")
            features = extract_nutrition(cleaned_text)

            status = features.get("extraction_status", "empty")
            if status == "success":
                success_count += 1
            elif status == "partial":
                partial_count += 1
            else:
                empty_count += 1

            if features.get("salt_g_estimated", "") != "":
                estimated_salt_count += 1

            new_row = {
                "barcode": row.get("barcode", ""),
                "image_path": row.get("image_path", ""),
                "cleaned_text": cleaned_text,
                "average_confidence": row.get("average_confidence", ""),
                **features,
            }
            rows.append(new_row)

    with open(output_csv, "w", newline="", encoding="utf-8") as outfile:
        writer = csv.DictWriter(outfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    def _pct(n):
        return f"{(n / processed_count * 100):.1f}%" if processed_count else "0.0%"

    print(f"\n=== Nutrition Extraction Summary ===")
    print(f"Nutrition images processed: {processed_count}")
    print(f"  Successful extraction:    {success_count} ({_pct(success_count)})")
    print(f"  Partial extraction:       {partial_count} ({_pct(partial_count)})")
    print(f"  No data found:            {empty_count} ({_pct(empty_count)})")
    print(f"  Salt estimated from Na:   {estimated_salt_count} "
          f"(kept in salt_g_estimated, not salt_g)")
    print(f"Rows written:               {len(rows)}")
    print(f"Output saved to:            {output_csv}")

    if processed_count != len(rows):
        logger.error(
            f"Row count mismatch: processed {processed_count}, wrote {len(rows)}"
        )


if __name__ == "__main__":
    process_extraction()
