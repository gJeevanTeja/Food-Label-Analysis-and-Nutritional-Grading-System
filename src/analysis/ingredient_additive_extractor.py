import os
import sys
import csv
import re
import unicodedata

# Add project root to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

E_NUMBER_PATTERN = re.compile(r'\be\s*-?\s*(\d{3,4}[a-z]?)\b', re.IGNORECASE)

ADDITIVE_CATEGORIES = [
    'preservative', 'emulsifier', 'color', 'colour', 'sweetener', 
    'stabilizer', 'stabiliser', 'flavor enhancer', 'flavour enhancer', 
    'antioxidant', 'thickener', 'gelling agent', 'acidity regulator'
]

ALLERGEN_TERMS = [
    'milk', 'soy', 'soya', 'wheat', 'peanut', 'nut', 'tree nut', 
    'egg', 'fish', 'shellfish', 'gluten', 'celery', 'mustard', 
    'sesame', 'lupin', 'mollusc'
]

COMMON_INGREDIENTS = [
    'sugar', 'salt', 'water', 'oil', 'fat', 'flour', 'syrup', 
    'starch', 'butter', 'cocoa', 'yeast', 'vinegar', 'spices', 
    'garlic', 'onion', 'tomato'
]

# Minimum ratio of alphabetic characters for a token to be considered real text
_MIN_ALPHA_RATIO = 0.5
# Minimum length for a token harvested from the ingredient section
_MIN_TOKEN_LEN = 3


def _strip_accents(text):
    """Normalize unicode accented characters to ASCII for fuzzy matching."""
    nfkd = unicodedata.normalize('NFKD', text)
    return ''.join(c for c in nfkd if not unicodedata.combining(c))


def _is_junk_token(token):
    """Return True if a token looks like noise (mostly non-alphabetic)."""
    if not token:
        return True
    alpha_count = sum(1 for c in token if c.isalpha())
    return (alpha_count / len(token)) < _MIN_ALPHA_RATIO

def normalize_ocr_text(text):
    if not text:
        return ""
    text = text.lower()
    # Normalize multiple spaces
    text = re.sub(r'[ \t]+', ' ', text)
    # Fix spacing around commas and colons
    text = re.sub(r'([,:;])([a-z])', r'\1 \2', text)
    # Normalize line breaks
    text = re.sub(r'\r\n', '\n', text)
    return text.strip()


def normalize_ocr_text_ascii(text):
    """Same as normalize_ocr_text but also strips accents for fuzzy header matching."""
    return _strip_accents(normalize_ocr_text(text))

def find_ingredient_section(text_normalized):
    """
    Find and return the ingredients section from normalized OCR text.
    Uses both accented and accent-stripped forms of the text to handle
    OCR artefacts and multilingual headers (French, German, Spanish, etc.).
    Returns empty string if no ingredient section is found (fallback used
    by caller).
    """
    # Accent-stripped version for fuzzy matching
    text_ascii = _strip_accents(text_normalized)

    # Ordered list of ingredient header keywords (most specific first)
    # Include common OCR typos: ingkelienis, ingrddients, ngrédients, etc.
    ingredient_indicators = [
        # English
        'ingredients', 'ingredient',
        # German
        'zutaten',
        # French (accented and de-accented)
        'ingredients', 'ingredient',  # will match after strip
        # Spanish / Italian
        'ingrediente', 'ingredientes', 'ingredienti',
        # Slavic
        'sastojci', 'sestavine',
        # Portuguese
        'ingredientes',
        # Common OCR typos
        'ingridient', 'ingridients', 'ingkelienis', 'ingredents',
        'ingrédlents', 'ingrédlent',  # l/i OCR swap: 'ingrédlents'
        'ingrddients', 'ingrédients',  # dd/é variants
        'ingrédient',  # accented (will match on non-stripped)
    ]
    # Deduplicate while preserving order
    seen_indicators = set()
    unique_indicators = []
    for ind in ingredient_indicators:
        if ind not in seen_indicators:
            seen_indicators.add(ind)
            unique_indicators.append(ind)

    start_idx = -1
    for ind in unique_indicators:
        # Try on both accent-stripped and original text
        for search_text in (text_normalized, text_ascii):
            pattern = r'\b' + re.escape(ind) + r'(s)?\b\s*:?'
            match = re.search(pattern, search_text)
            if match:
                # Map position back if we searched the ascii version
                candidate_end = match.end()
                if search_text is text_ascii:
                    # Position is valid in same-length text_ascii
                    candidate_end = match.end()
                if start_idx == -1 or match.start() < start_idx:
                    start_idx = candidate_end
                break  # found on this indicator, don't repeat on other text

    if start_idx == -1:
        # No ingredient header found — return empty (caller can fall back)
        return ""

    section = text_normalized[start_idx:]

    stop_indicators = [
        'nutrition facts', 'nutritional information', 'nutritional value',
        'valeurs nutritionnelles', 'valori nutrizionali', 'informacion nutricional',
        'allergy advice', 'allergy information',
        'store in', 'best before', 'keep refrigerated', 'storage',
        'a conserver', 'conservare', 'mindestens haltbar',
        'analyse moyenne', 'per 100g', 'per serving',
        # NOTE: 'may contain' is NOT a stop word — it often appears inline
        # within ingredients sections (e.g. allergen warnings mid-section)
    ]

    end_idx = len(section)
    # Skip first few chars to avoid stopping on 'nutrition' embedded in
    # the word 'ingredient' itself (e.g. 'nutritional' as part of header)
    search_offset = max(10, len(text_normalized) - len(section))
    search_offset = 10  # safe minimum offset past the header word

    for stop in stop_indicators:
        pattern = r'\b' + re.escape(stop) + r'\b'
        match = re.search(pattern, section[search_offset:])
        if match:
            idx = search_offset + match.start()
            if idx < end_idx:
                end_idx = idx

    return section[:end_idx].strip()

def extract_ingredient_items(section_text):
    """
    Parse ingredient items from the extracted section text.
    - Strips nutrition-facts terminology before parsing.
    - Splits on natural ingredient delimiters.
    - Rejects junk tokens (mostly numeric, mostly non-alpha, too short/long).
    - Falls back to COMMON_INGREDIENTS scan for sections with very long tokens.
    """
    if not section_text:
        return []

    # Remove nutrition-facts phrases that may leak into section if OCR misplaces them
    strict_nutrition_phrases = [
        'total fat', 'saturated fat', 'trans fat', 'polyunsaturated fat',
        'monounsaturated fat', 'dietary fiber', 'dietary fibre', 'serving size',
        'nutrition facts', 'nutritional information',
        'calories', 'protein', 'carbohydrate', 'carbohydrates',
        'sodium', 'potassium', 'cholesterol',
        # NOTE: 'sugar' and 'sugars' are NOT excluded — they are real ingredients
    ]

    clean_text = section_text
    for phrase in strict_nutrition_phrases:
        clean_text = re.sub(r'\b' + re.escape(phrase) + r'\b', ' ', clean_text, flags=re.IGNORECASE)

    # Split on commas, semicolons, bullets, newlines, or sentence-ending periods
    parts = re.split(r',\s*|;\s*|\n+|[•*]|\.\s+|\.{2,}\s*', clean_text)

    ingredients = []
    for p in parts:
        p = p.strip()
        # Strip leading/trailing punctuation/symbols
        p = re.sub(r'^[^\w]+|[^\w]+$', '', p)
        p = re.sub(r'\s+', ' ', p).strip()

        if not p:
            continue

        # Reject pure numbers
        if re.fullmatch(r'[\d\s%\.]+', p):
            continue

        # Reject tokens that start with 'ingredient' (the header itself)
        if re.match(r'^ingredient', p, re.IGNORECASE):
            continue

        # Reject junk tokens (mostly non-alphabetic) — OCR noise
        if _is_junk_token(p):
            continue

        token_len = len(p)
        if _MIN_TOKEN_LEN <= token_len <= 80:
            ingredients.append(p)
        elif token_len > 80:
            # Long blob: scan for known ingredients within it
            for ing in COMMON_INGREDIENTS:
                if re.search(r'\b' + re.escape(ing) + r'(s)?\b', p, re.IGNORECASE):
                    if ing not in ingredients:
                        ingredients.append(ing)

    # Secondary pass: ensure COMMON_INGREDIENTS present in section are captured
    for ing in COMMON_INGREDIENTS:
        if re.search(r'\b' + re.escape(ing) + r'(s)?\b', clean_text, re.IGNORECASE):
            if not any(ing == ext_ing or ing in ext_ing.split() for ext_ing in ingredients):
                ingredients.append(ing)

    # Deduplicate preserving order
    seen = set()
    final_ingredients = []
    for ing in ingredients:
        key = ing.lower()
        if key not in seen:
            seen.add(key)
            final_ingredients.append(ing)

    return final_ingredients

def extract_e_numbers(text_normalized):
    matches = E_NUMBER_PATTERN.findall(text_normalized)
    normalized = set()
    for m in matches:
        normalized.add(f"E{m.upper()}")
    return sorted(list(normalized))

def extract_additive_categories(section_text):
    if not section_text:
        return []
    detected = set()
    for cat in ADDITIVE_CATEGORIES:
        pattern = r'\b' + re.escape(cat) + r'(s)?\b'
        if re.search(pattern, section_text):
            detected.add(cat)
    return sorted(list(detected))

def extract_allergens(text_normalized):
    detected = set()
    
    tree_nuts = ['almond', 'hazelnut', 'walnut', 'cashew', 'pecan', 'macadamia', 'pistachio', 'brazil nut']
    has_tree_nut = False
    
    if 'tree nut' in text_normalized:
        has_tree_nut = True
    for tn in tree_nuts:
        if re.search(r'\b' + re.escape(tn) + r'(s)?\b', text_normalized):
            has_tree_nut = True
            break
            
    text_for_nut = text_normalized.replace('tree nut', '')
    has_generic_nut = bool(re.search(r'\bnut(s)?\b', text_for_nut))
    
    for al in ALLERGEN_TERMS:
        if al == 'tree nut':
            if has_tree_nut:
                detected.add('tree nut')
        elif al == 'nut':
            if has_generic_nut:
                detected.add('nut')
        else:
            pattern = r'\b' + re.escape(al) + r'(s|es)?\b'
            if re.search(pattern, text_normalized):
                detected.add(al)
                
    if 'soy' in detected and 'soya' in detected:
        detected.remove('soya')
        
    return sorted(list(detected))

def extract_features(text):
    """
    Main extraction function.
    1. Finds ingredient section by header (multilingual, OCR-tolerant).
    2. If no header found, falls back to scanning the full text for COMMON_INGREDIENTS
       — useful for short labels (e.g. 'barley malt extract, glucose syrup, lecithin').
    3. Always extracts E-numbers and allergens from the full text.
    """
    if not text or text.strip() == "":
        return {
            'detected_ingredients': 'No reliable ingredients detected',
            'detected_e_numbers': '',
            'detected_additive_categories': '',
            'additive_count': 0,
            'allergen_terms': '',
            'extraction_status': 'empty'
        }

    text_normalized = normalize_ocr_text(text)

    # 1. Find the ingredient section
    ingredient_section = find_ingredient_section(text_normalized)

    # 2. Extract ingredients
    detected_ingredients = extract_ingredient_items(ingredient_section)

    status = 'section_found'

    # Fallback: if no section was identified, try a parse over the full text
    # Only apply when the full text is not excessively long (avoids false positives on
    # nutrition-only labels where the word 'fat' might appear in a nutrition table)
    if not ingredient_section:
        word_count = len(text_normalized.split())
        if word_count <= 80:
            # Short text — try full parse first (handles comma-separated lists without header)
            fallback_items = extract_ingredient_items(text_normalized)
            if fallback_items:
                detected_ingredients = fallback_items
                status = 'fallback_scan'
            else:
                # Last resort: just scan for COMMON_INGREDIENTS
                common_found = []
                for ing in COMMON_INGREDIENTS:
                    if re.search(r'\b' + re.escape(ing) + r'(s)?\b', text_normalized, re.IGNORECASE):
                        common_found.append(ing)
                if common_found:
                    detected_ingredients = common_found
                    status = 'fallback_scan'
                else:
                    status = 'no_section'
        else:
            status = 'no_section'

    # 3. Detect additives (from ingredient section or full text if no section)
    additive_source = ingredient_section if ingredient_section else text_normalized
    e_numbers = extract_e_numbers(text_normalized)
    detected_categories = extract_additive_categories(additive_source)

    # 4. Detect allergens (always from full text)
    detected_allergens = extract_allergens(text_normalized)

    detected_ingredients_str = ', '.join(detected_ingredients)
    if not detected_ingredients_str:
        detected_ingredients_str = 'No reliable ingredients detected'
        if status == 'section_found':
            status = 'section_empty'

    return {
        'detected_ingredients': detected_ingredients_str,
        'detected_e_numbers': ', '.join(e_numbers),
        'detected_additive_categories': ', '.join(detected_categories),
        'additive_count': len(e_numbers),
        'allergen_terms': ', '.join(detected_allergens),
        'extraction_status': status
    }

def process_extraction(input_csv="data/processed/cleaned_text/ocr_cleaned_results.csv", 
                       output_csv="data/processed/extracted_features/ingredient_additive_results.csv"):
    if not os.path.exists(input_csv):
        print(f"Error: Input file {input_csv} not found.")
        return

    os.makedirs(os.path.dirname(output_csv), exist_ok=True)

    fieldnames = [
        "barcode",
        "image_path",
        "cleaned_text",
        "detected_ingredients",
        "detected_e_numbers",
        "detected_additive_categories",
        "additive_count",
        "allergen_terms",
        "extraction_status"
    ]

    rows = []
    processed_count = 0

    with open(input_csv, 'r', encoding='utf-8') as infile:
        reader = csv.DictReader(infile)
        for row in reader:
            if row.get("image_type") != "ingredients":
                continue
                
            processed_count += 1
            cleaned_text = row.get("cleaned_text", "")
            features = extract_features(cleaned_text)
            
            new_row = {
                "barcode": row.get("barcode", ""),
                "image_path": row.get("image_path", ""),
                "cleaned_text": cleaned_text,
                **features
            }
            rows.append(new_row)

    with open(output_csv, 'w', newline='', encoding='utf-8') as outfile:
        writer = csv.DictWriter(outfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Processed {processed_count} ingredient images.")
    print(f"Saved extracted features to: {output_csv}")

if __name__ == "__main__":
    process_extraction()
