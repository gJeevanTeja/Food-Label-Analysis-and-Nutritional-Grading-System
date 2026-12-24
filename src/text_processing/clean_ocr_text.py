"""
clean_ocr_text.py — OCR Text Cleaning Module for FoodSense AI
=============================================================
Cleans raw OCR output while preserving all nutritionally relevant information:
- Ingredient names
- Nutrition values and units (g, mg, kcal, kJ, %)
- E-numbers (E100, E322i, etc.)
- Allergen keywords
- Decimal numbers and useful punctuation
- Multilingual accented text (é, ü, ñ, ...)

Design rules:
- NEVER delete a token just because it looks unusual.
- No aggressive autocorrection: only a very small, documented whitelist of
  unambiguous OCR unit typos is repaired.
- Everything is deterministic and reproducible.

Cleaning pipeline (applied in this order by clean_text):
    1. normalize_unicode()               — NFKC + typographic → ASCII
    2. remove_control_characters()       — zero-width / control noise
    3. lowercase_for_processing()        — uniform downstream matching
    4. normalize_whitespace()            — tabs, runs of spaces, blank lines
    5. normalize_line_breaks()           — newlines → single space
    6. remove_ocr_garbage()              — symbols with no label meaning
    7. normalize_common_ocr_spacing()    — "Ingredients:sugar" → "Ingredients: sugar"
    8. preserve_decimal_numbers()        — "2 . 5 g" → "2.5 g"
    9. normalize_e_numbers()             — "E 322" / "E-322" → "E322"
   10. fix_common_unit_typos()           — tiny whitelist (kka → kcal)
   11. final whitespace collapse
"""

import os
import sys
import csv
import re
import logging
import unicodedata

# Add project root to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# OCR garbage symbols: characters that appear as noise in food label OCR but
# have no nutritional meaning. We intentionally preserve:
#   - alphanumeric, spaces, hyphens, dots, commas
#   - colons and semicolons (used in nutrition tables and ingredient lists)
#   - parentheses (used for additive names: "emulsifier (E322)")
#   - forward slash (used in "100g/100ml")
#   - percentages and the degree sign
#   - accented letters (normalized, never stripped)
# ---------------------------------------------------------------------------
_GARBAGE_PATTERN = re.compile(
    r'[|^~*•▪‣⁃►_=\\+{}«»<>[\]`@#$€£¥©®™§¶†‡]'
)

# Repeated punctuation that serves no purpose in a food label
_REPEATED_PUNCT_PATTERN = re.compile(r'([!?;:,\-])\1{2,}')

# Normalize multiple dashes to single (OCR sometimes produces "---")
_MULTIPLE_DASH_PATTERN = re.compile(r'-{2,}')

# Multiple dots (ellipsis-style OCR noise) — keep one space instead
_MULTIPLE_DOT_PATTERN = re.compile(r'\.{3,}')

# Zero-width and control characters that break downstream regex matching
_CONTROL_CHAR_PATTERN = re.compile(r'[\x00-\x08\x0b-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2060\ufeff]')

# Typographic characters → ASCII equivalents (content-preserving, not deletion)
_TYPGRAPHIC_MAP = str.maketrans({
    '\u2018': "'", '\u2019': "'",   # curly single quotes
    '\u201c': '"', '\u201d': '"',   # curly double quotes
    '\u2013': '-', '\u2014': '-',   # en/em dash
    '\u2022': ' ',                  # bullet
    '\u00a0': ' ',                  # non-breaking space
    '\u2044': '/',                  # fraction slash
    '\u2212': '-',                  # minus sign
    '\u2026': ' ',                  # ellipsis
})

# ---------------------------------------------------------------------------
# Conservative unit-typo whitelist.
# These tokens are unambiguous OCR mis-reads of nutrition units: they are not
# real words and never appear as ingredient names. Deliberately kept tiny —
# we do NOT autocorrect general spelling.
# ---------------------------------------------------------------------------
_UNIT_TYPOS = {
    'kka': 'kcal',
    'kca1': 'kcal',
    'kcai': 'kcal',
    'kca l': 'kcal',
}
_UNIT_TYPO_PATTERN = re.compile(
    r'\b(' + '|'.join(re.escape(k) for k in sorted(_UNIT_TYPOS, key=len, reverse=True)) + r')\b'
)


def normalize_unicode(text: str) -> str:
    """
    NFKC-normalize the text so fullwidth characters, ligatures and composed
    forms become their standard equivalents (ｇ → g, ﬁ → fi).
    Then map typographic punctuation to ASCII equivalents instead of
    deleting it (content preserving).
    """
    text = unicodedata.normalize('NFKC', text)
    return text.translate(_TYPGRAPHIC_MAP)


def remove_control_characters(text: str) -> str:
    """Strip zero-width and control characters produced by OCR engines."""
    return _CONTROL_CHAR_PATTERN.sub(' ', text)


def normalize_whitespace(text: str) -> str:
    """Replace all forms of whitespace (tabs, multiple spaces) with a single space."""
    # Normalize line endings first so we can unify them
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    # Collapse horizontal whitespace (space + tab) to single space within each line
    text = re.sub(r'[ \t]+', ' ', text)
    # Collapse multiple blank lines to one newline
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def normalize_line_breaks(text: str) -> str:
    """
    Convert line breaks to a single space for downstream processing.
    Nutrition labels rarely rely on line breaks for semantic meaning.
    """
    text = text.replace('\n', ' ')
    text = re.sub(r' {2,}', ' ', text)
    return text.strip()


def remove_ocr_garbage(text: str) -> str:
    """Remove obvious OCR garbage characters that carry no food label meaning."""
    text = _GARBAGE_PATTERN.sub(' ', text)
    # Clean up repeated punctuation (e.g. ",,,,") but keep single punctuation
    text = _REPEATED_PUNCT_PATTERN.sub(r'\1', text)
    # Normalize multiple dashes
    text = _MULTIPLE_DASH_PATTERN.sub('-', text)
    # Normalize ellipsis-style dots
    text = _MULTIPLE_DOT_PATTERN.sub(' ', text)
    return text


def normalize_e_numbers(text: str) -> str:
    """
    Put E-numbers into one canonical compact (lowercase) form so the rest of
    the cleaned text stays uniformly lowercase.
        "E 322"  → "e322"
        "E-322"  → "e322"
        "e 100a" → "e100a"
    Additive identifiers must survive cleaning intact (Step 1 requirement);
    the ingredient extractor later emits them as canonical "E322".
    """
    text = re.sub(r'\b[eE]\s*[-–]?\s*(\d{3,4}[a-zA-Z]?)\b', r'e\1', text)
    return text


def normalize_common_ocr_spacing(text: str) -> str:
    """
    Fix common OCR spacing errors on food labels:
    - Missing space after colon: "Ingredients:sugar" → "Ingredients: sugar"
    - Missing space after comma: "sugar,salt" → "sugar, salt"
    - Space before colon removed: "Ingredients : sugar" → "Ingredients: sugar"
    """
    # Ensure space after colon if immediately followed by a letter
    text = re.sub(r':([a-zA-ZÀ-ɏ])', r': \1', text)

    # Ensure space after comma if immediately followed by a letter
    text = re.sub(r',([a-zA-ZÀ-ɏ])', r', \1', text)

    # Remove space before colon (common OCR artifact)
    text = re.sub(r'\s+:', ':', text)

    return text


def preserve_decimal_numbers(text: str) -> str:
    """
    OCR sometimes inserts spaces inside decimal numbers: "2 . 5 g" → "2.5 g"
    This repairs obvious cases while not touching legitimate text.
    """
    # Pattern: digit space dot space digit → digit.digit
    text = re.sub(r'(\d)\s+\.\s+(\d)', r'\1.\2', text)
    # Pattern: digit comma digit with extra spaces (European decimals)
    text = re.sub(r'(\d)\s+,\s+(\d)', r'\1,\2', text)
    return text


def fix_common_unit_typos(text: str) -> str:
    """
    Repair the tiny whitelist of unambiguous OCR unit typos (see _UNIT_TYPOS).
    Everything else is left untouched — no general autocorrection.
    """
    return _UNIT_TYPO_PATTERN.sub(lambda m: _UNIT_TYPOS[m.group(1)], text)


def lowercase_for_processing(text: str) -> str:
    """Convert text to lowercase for uniform downstream extraction."""
    return text.lower()


def clean_text(text: str) -> str:
    """
    Master cleaning function. Applies all cleaning steps in order.

    Preserves:
    - Ingredient names (including accented: café, crème, etc.)
    - Nutrition values and units (g, mg, kcal, kJ, %)
    - E-numbers (E100, E322i, etc.)
    - Allergen keywords (milk, wheat, soy, nuts, etc.)
    - Useful punctuation (commas, colons, parentheses)
    - Decimal and fractional numbers

    Args:
        text (str): Raw OCR text.

    Returns:
        str: Cleaned text ("" for None/empty/non-string input).
    """
    if not text or not isinstance(text, str):
        return ""

    # 1. Unicode normalization + typographic → ASCII (content preserving)
    text = normalize_unicode(text)

    # 2. Remove zero-width / control characters
    text = remove_control_characters(text)

    # 3. Lowercase
    text = lowercase_for_processing(text)

    # 4. Normalize whitespace
    text = normalize_whitespace(text)

    # 5. Convert line breaks to spaces (now that they're normalized)
    text = normalize_line_breaks(text)

    # 6. Remove OCR garbage symbols
    text = remove_ocr_garbage(text)

    # 7. Fix OCR spacing errors
    text = normalize_common_ocr_spacing(text)

    # 8. Repair decimal numbers
    text = preserve_decimal_numbers(text)

    # 9. Canonical E-number form
    text = normalize_e_numbers(text)

    # 10. Conservative unit typo repair
    text = fix_common_unit_typos(text)

    # 11. Final whitespace collapse
    text = re.sub(r' {2,}', ' ', text).strip()

    return text


def count_e_numbers(text: str) -> int:
    """Count canonical E-numbers in a string (used for cleaning validation)."""
    if not text:
        return 0
    return len(re.findall(r'\be\d{3,4}[a-z]?\b', text))


def count_numbers(text: str) -> int:
    """Count numeric tokens (proxy for nutrition values)."""
    if not text:
        return 0
    return len(re.findall(r'\d+(?:[.,]\d+)?', text))


def get_cleaning_stats(original: str, cleaned: str) -> dict:
    """
    Compute simple statistics comparing original vs cleaned text.
    Useful for quality monitoring.
    """
    original_len = len(original) if original else 0
    cleaned_len = len(cleaned) if cleaned else 0

    numbers_original = count_numbers(original)
    numbers_cleaned = count_numbers(cleaned)

    e_numbers_cleaned = count_e_numbers(cleaned)

    return {
        'original_length': original_len,
        'cleaned_length': cleaned_len,
        'numbers_original': numbers_original,
        'numbers_cleaned': numbers_cleaned,
        'e_numbers_detected': e_numbers_cleaned,
        'reduction_pct': round((1 - cleaned_len / original_len) * 100, 1) if original_len > 0 else 0
    }


def process_cleaning(
    input_csv: str = "data/processed/ocr_results.csv",
    output_csv: str = "data/processed/cleaned_text/ocr_cleaned_results.csv"
) -> None:
    """
    Reads OCR results CSV, applies cleaning to each row's extracted_text,
    and writes the cleaned version to the output CSV.

    Validates:
    - Same number of rows as input
    - No rows with non-empty original text produce empty cleaned text
    - Numeric tokens and E-numbers are preserved (never destroyed)
    - Prints summary statistics
    """
    if not os.path.exists(input_csv):
        logger.error(f"Input file not found: {input_csv}")
        print(f"Error: Input file {input_csv} not found.")
        return

    os.makedirs(os.path.dirname(output_csv), exist_ok=True)

    fieldnames = [
        "barcode",
        "image_type",
        "image_path",
        "extracted_text",
        "cleaned_text",
        "average_confidence",
        "total_regions",
        "preprocessing_method",
        "status",
        "error_message"
    ]

    rows = []
    input_count = 0
    empty_after_clean = 0
    total_numbers_original = 0
    total_numbers_cleaned = 0
    total_e_original = 0
    total_e_cleaned = 0

    with open(input_csv, 'r', encoding='utf-8') as infile:
        reader = csv.DictReader(infile)
        for row in reader:
            input_count += 1
            original_text = row.get("extracted_text", "")
            cleaned = clean_text(original_text)
            row["cleaned_text"] = cleaned

            # Track validation stats
            if original_text and original_text.strip() and not cleaned.strip():
                empty_after_clean += 1
                logger.warning(
                    f"Row {input_count}: non-empty original produced empty cleaned text "
                    f"(barcode={row.get('barcode', '?')})"
                )

            stats = get_cleaning_stats(original_text, cleaned)
            total_numbers_original += stats['numbers_original']
            total_numbers_cleaned += stats['numbers_cleaned']
            total_e_original += count_e_numbers(lowercase_for_processing(original_text or ''))
            total_e_cleaned += stats['e_numbers_detected']

            # Ensure all required fieldnames are present
            new_row = {field: row.get(field, "") for field in fieldnames}
            rows.append(new_row)

    output_count = len(rows)

    with open(output_csv, 'w', newline='', encoding='utf-8') as outfile:
        writer = csv.DictWriter(outfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    # Validation summary
    rows_ok = "YES" if input_count == output_count else "NO — MISMATCH!"
    numbers_ok = "YES" if total_numbers_cleaned >= total_numbers_original * 0.99 else "NO — REVIEW"
    e_ok = "YES" if total_e_cleaned >= total_e_original else "NO — REVIEW"

    print(f"\n=== OCR Cleaning Summary ===")
    print(f"Input rows:              {input_count}")
    print(f"Output rows:             {output_count}")
    print(f"Row count match:         {rows_ok}")
    print(f"Rows with cleaning loss: {empty_after_clean}")
    print(f"Numbers preserved:       {total_numbers_cleaned}/{total_numbers_original} ({numbers_ok})")
    print(f"E-numbers preserved:     {total_e_cleaned}/{total_e_original} ({e_ok})")
    print(f"Output saved to:         {output_csv}")

    if empty_after_clean > 0:
        logger.warning(f"{empty_after_clean} rows lost content during cleaning — review!")
    if input_count != output_count:
        logger.error("Row count mismatch between input and output OCR cleaning files!")


if __name__ == "__main__":
    process_cleaning()
