/**
 * Frontend render test for FoodSense AI — user-friendly results dashboard.
 *
 * Runs the real app/static/js/app.js against the real app/templates/index.html
 * markup inside a minimal DOM stub, feeds it API responses in the STEP-13
 * schema, and asserts what the user actually sees:
 *
 *  1. Overall health score: circular grade badge, health score /100,
 *     consumer status line, explanation from real values, A–F scale
 *  2. "What's in 100 g" nutrient rows (values, bars, status pills;
 *     nulls render "Not detected", never 0)
 *  3. Good / Watch out insight cards (neutral text when unsupported)
 *  4. Recommendation + score drivers from documented thresholds
 *  5. Diabetes accordion (cautious wording, honest missing-data fallback)
 *  6. Heart-health accordion (cautious wording, honest fallback)
 *  7. Ingredients & allergens accordion (no-terms vs insufficient,
 *     non-detection disclaimer)
 *  8. Incomplete-analysis state for missing data — no fabricated score
 *  9. Technical details (OCR confidence, raw text, ML probabilities,
 *     rule-vs-ML comparison) are NOT in the visible UI — only in the hidden
 *     debug panel
 * 10. No medical diagnosis/safety claims in any rendered text
 * 11. Accordions toggle (aria-expanded + panel visibility), reset clears
 * 12. API/network/non-JSON errors surface as a friendly banner
 *
 * Run:  node tests/frontend_render_test.js
 * Exit code 0 = all assertions passed.
 */
'use strict';

const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const html = fs.readFileSync(path.join(ROOT, 'app/templates/index.html'), 'utf8');
const appJs = fs.readFileSync(path.join(ROOT, 'app/static/js/app.js'), 'utf8');

let failures = [];
let checks = 0;

function assert(cond, label) {
    checks += 1;
    if (!cond) failures.push(label);
}

function assertEq(actual, expected, label) {
    checks += 1;
    if (actual !== expected) {
        failures.push(`${label}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
    }
}

// ---------------------------------------------------------------------------
// Minimal DOM stub
// ---------------------------------------------------------------------------
function makeElement(id) {
    const listeners = {};
    const classes = new Set();
    const children = [];
    const el = {
        id: id || '',
        _textContent: '',
        _innerHTML: '',
        className: '',
        value: '',
        src: '',
        disabled: false,
        style: {},
        children,
        get textContent() {
            return el._textContent;
        },
        set textContent(v) {
            // real DOM always stores a string
            el._textContent = (v === null || v === undefined) ? '' : String(v);
        },
        classList: {
            add: (...c) => c.forEach((x) => classes.add(x)),
            remove: (...c) => c.forEach((x) => classes.delete(x)),
            contains: (c) => classes.has(c),
            toggle: (c) => (classes.has(c) ? classes.delete(c) : classes.add(c)),
        },
        addEventListener: (type, fn) => {
            (listeners[type] = listeners[type] || []).push(fn);
        },
        dispatch: (type, event) => {
            const fns = listeners[type] || [];
            let last;
            for (const fn of fns) last = fn(event || {});
            return last;
        },
        querySelector: (sel) => {
            el._children = el._children || {};
            if (!el._children[sel]) el._children[sel] = makeElement(`${id} ${sel}`);
            return el._children[sel];
        },
        appendChild: (child) => {
            children.push(child);
            return child;
        },
        scrollIntoView: () => {},
        get innerHTML() {
            return el._innerHTML;
        },
        set innerHTML(v) {
            el._innerHTML = v;
            children.length = 0;
        },
    };
    return el;
}

const declaredIds = [...html.matchAll(/id="([^"]+)"/g)].map((m) => m[1]);
const elements = {};
declaredIds.forEach((id) => {
    elements[id] = makeElement(id);
});

// Seed each element's classList from the real markup (the stub starts empty,
// but static classes like "hidden" drive real rendering behaviour).
{
    const tagRe = /<[^>]+>/g;
    let tm;
    while ((tm = tagRe.exec(html)) !== null) {
        const idM = /id="([^"]+)"/.exec(tm[0]);
        const clsM = /class="([^"]+)"/.exec(tm[0]);
        if (idM && clsM && elements[idM[1]]) {
            clsM[1].split(/\s+/).forEach((c) => c && elements[idM[1]].classList.add(c));
        }
    }
}

const unknownLookups = [];
const documentStub = {
    addEventListener: (type, fn) => {
        documentStub._listeners = documentStub._listeners || {};
        (documentStub._listeners[type] = documentStub._listeners[type] || []).push(fn);
    },
    getElementById: (id) => {
        if (!elements[id]) {
            unknownLookups.push(id);
            elements[id] = makeElement(id);
        }
        return elements[id];
    },
    createElement: (tag) => makeElement(`<${tag}>`),
    _fire: (type) => ((documentStub._listeners || {})[type] || []).forEach((fn) => fn()),
};

const windowStub = { scrollTo: () => {} };

class FileReaderStub {
    readAsDataURL() {
        if (this.onload) this.onload({ target: { result: 'data:image/jpeg;base64,TEST' } });
    }
}

let fetchImpl = () => Promise.reject(new Error('fetch not stubbed'));
const fetchStub = (...args) => fetchImpl(...args);

// Evaluate the real frontend script against the stubs
const run = new Function('document', 'window', 'FileReader', 'fetch', 'console', appJs);
run(documentStub, windowStub, FileReaderStub, fetchStub, { log() {}, error() {}, debug() {} });
documentStub._fire('DOMContentLoaded');

// ---------------------------------------------------------------------------
// API fixtures (STEP-13 schema — same shape the backend returns)
// ---------------------------------------------------------------------------
const fullResponse = {
    success: true,
    status: 'success',
    message: 'Analysis completed.',
    product: { barcode: '3175680011480', image: '3175680011480_nutrition.jpg', saved_as: 'x.jpg' },
    ocr: {
        text: 'raw ocr text',
        cleaned_text: 'cleaned ocr text',
        confidence: 0.91,
        confidence_percentage: 91.0,
        total_regions: 87,
        preprocessing_method: 'standard',
        error: null,
        status: 'success',
    },
    ingredients: {
        detected: ['sugar', 'cocoa'],
        e_numbers: ['E330'],
        additives: ['Acidity regulators'],
        allergens: ['milk', 'soy'],
        additive_count: 1,
        status: 'section_found',
        raw: {},
    },
    nutrition: {
        energy_kcal: 54.0,
        energy_kj: 1967,
        fat_g: 18,
        saturated_fat_g: null,
        carbohydrates_g: null,
        sugars_g: null,
        fiber_g: null,
        protein_g: 10,
        salt_g: 0.38,
        sodium_mg: null,
        salt_g_estimated: null,
        salt_is_estimated: false,
        extraction_status: 'partial',
        extraction_coverage: '5/10',
        extraction_confidence: 0.5,
    },
    grading: {
        grade: 'A',
        score: 80,
        status: 'completed',
        explanation: 'Moderate salt (0.380g); Contains 1 additive(s) (-2 pts); Good protein source (10.0g).',
        methodology: 'project-specific rule-based grading (not medically authoritative)',
        fields_available: 5,
    },
    prediction: {
        grade: 'A',
        confidence: 0.4791,
        confidence_percentage: 47.91,
        confidence_level: 'Low',
        probabilities: { A: 0.4791, B: 0.2789, C: 0.1898, D: 0.0422, F: 0.01 },
        status: 'completed',
        label_type: 'pseudo_label_rule_based',
        feature_coverage: 0.588,
    },
    comparison: {
        rule_based_grade: 'A',
        ml_grade: 'A',
        agree: true,
        message: 'Rule-based and ML predictions agree.',
        explanation: 'Both methods were applied to the same extracted values.',
    },
    warnings: [
        'Prediction confidence is low because the available training data is limited.',
        'No reliable ingredient list was detected on this label.',
    ],
};

const insufficientResponse = JSON.parse(JSON.stringify(fullResponse));
insufficientResponse.grading = {
    grade: null,
    score: null,
    status: 'insufficient_data',
    explanation: 'No nutrition values could be read from this image.',
    methodology: 'project-specific rule-based grading (not medically authoritative)',
    fields_available: 0,
};
insufficientResponse.prediction = {
    grade: null,
    confidence: null,
    confidence_percentage: null,
    confidence_level: null,
    probabilities: {},
    status: 'insufficient_data',
    label_type: null,
    feature_coverage: null,
};
insufficientResponse.comparison = {
    rule_based_grade: null,
    ml_grade: null,
    agree: null,
    message: 'Comparison unavailable — one of the two grades is missing.',
    explanation: '',
};
insufficientResponse.nutrition = {
    energy_kcal: null, energy_kj: null, fat_g: null, saturated_fat_g: null,
    carbohydrates_g: null, sugars_g: null, fiber_g: null, protein_g: null,
    salt_g: null, sodium_mg: null, salt_g_estimated: null, salt_is_estimated: false,
    extraction_status: 'empty', extraction_coverage: '0/10', extraction_confidence: 0.0,
};
insufficientResponse.ingredients = {
    detected: [], e_numbers: [], additives: [], allergens: [],
    additive_count: 0, status: 'no_section', raw: {},
};
insufficientResponse.warnings = ['Nutrition information was not detected on this label.'];

// Partial table + developer-style warnings that must be filtered out
const partialResponse = JSON.parse(JSON.stringify(fullResponse));
partialResponse.warnings = [
    'Only part of the nutrition table could be read — coverage 5/10.',
    'Rule-based and ML predictions differ.',
    'No reliable ingredient list was detected on this label.',
    'Prediction confidence is low because the available training data is limited.',
];

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------
function setFetch(handler) {
    fetchImpl = handler;
}

function okResponse(payload) {
    return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve(payload),
    });
}

async function uploadAndAnalyze() {
    const fakeFile = { name: '3175680011480_nutrition.jpg', size: 1024 * 512, type: 'image/jpeg' };
    elements['file-input'].dispatch('change', { target: { files: [fakeFile] } });
    const p = elements['analyze-btn'].dispatch('click');
    await (p && p.then ? p : Promise.resolve());
    await new Promise((r) => setImmediate(r));
}

function resetResults() {
    ['grade-circle', 'health-score', 'grade-status', 'grade-summary',
        'recommendation-text', 'diabetes-text', 'heart-text',
        'insight-good-text', 'insight-watch-text'].forEach((id) => {
        elements[id].textContent = '';
    });
    ['why-list', 'nutrient-rows', 'grade-scale'].forEach((id) => {
        elements[id].innerHTML = '';
    });
    elements['tech-details'].innerHTML = '';
    elements['error-banner'].classList.add('hidden');
    elements['warning-banner'].classList.add('hidden');
    elements['results-warnings'].classList.add('hidden');
    elements['results-warnings-list'].innerHTML = '';
    elements['results-section'].classList.add('hidden');
    elements['incomplete-state'].classList.add('hidden');
}

const listOf = (id) => elements[id].children.map((c) => `${c.className}:${c.textContent}`).join('|');

/** All text a user could see, including dynamically built list items. */
function collectText(el) {
    let t = `${el.textContent} ${el.innerHTML} `;
    (el.children || []).forEach((c) => { t += collectText(c); });
    return t;
}
const visibleText = () => declaredIds
    .filter((id) => id !== 'tech-details')
    .map((id) => collectText(elements[id]))
    .join(' ');

// ---------------------------------------------------------------------------
// Static markup: technical UI must not exist in the result page
// ---------------------------------------------------------------------------
const removedIds = [
    'rule-grade', 'rule-score', 'rule-explanation', 'rule-status',
    'ml-grade', 'ml-confidence', 'ml-confidence-badge', 'ml-confidence-bar',
    'ml-label-type', 'ml-coverage', 'ml-probabilities',
    'cmp-rule-grade', 'cmp-ml-grade', 'cmp-symbol', 'cmp-message', 'cmp-explanation',
    'ocr-confidence', 'ocr-regions', 'ocr-preprocessing', 'ocr-status',
    'ocr-raw-text', 'ocr-cleaned-text', 'nutrition-meta',
    'nut-energy-kj', 'nut-sodium', 'det-additives-count', 'det-additives', 'det-e-numbers',
];
removedIds.forEach((id) => {
    assert(!html.includes(`id="${id}"`), `removed technical id absent from markup: ${id}`);
});
[
    'View Raw OCR Text', 'View Cleaned OCR Text', 'OCR Quality', 'ML Prediction',
    'Rule-Based Grade', 'Rule vs ML', 'Class probabilities',
].forEach((snippet) => {
    assert(!html.includes(snippet), `removed technical snippet absent from markup: "${snippet}"`);
});

// Old dashboard DOM (superseded by the results-page redesign) must be gone
[
    'food-grade', 'overall-assessment', 'overall-summary', 'overall-status-pill',
    'sum-calories', 'sum-salt', 'concerns-list', 'positives-list', 'why-grade',
    'rec-factors-list', 'rec-action-guidance', 'nutrition-insufficient',
    'health-assessment', 'disclaimer-text', 'results-top-bar',
].forEach((id) => {
    assert(!html.includes(`id="${id}"`), `legacy results id absent from markup: ${id}`);
});

// Required results-page sections exist (reference: Desktop results page.pdf)
[
    'class="rs-wordmark"', 'Scan another label',
    'What\'s in 100 g', 'id="grade-circle"', 'id="grade-scale"',
    'id="insight-good-text"', 'id="insight-watch-text"',
    'What should I do?',
    'For people with diabetes', 'For heart health',
    'Ingredients &amp; allergens', 'How is this score calculated?',
    'For information only. Not medical advice.',
    'id="incomplete-state"',
].forEach((snippet) => {
    assert(html.includes(snippet), `results-page section present: "${snippet}"`);
});

// Demo-mode labelling must exist and start hidden (sample data is never
// presented unlabelled as a real analysis)
assert(elements['demo-banner'].classList.contains('hidden'), 'demo banner hidden by default');
assert(html.includes('not the result of a real label analysis'), 'demo banner wording in markup');

// ---------------------------------------------------------------------------
// Test 1: full successful analysis -> friendly dashboard
// ---------------------------------------------------------------------------
(async () => {
    resetResults();
    setFetch(() => okResponse(fullResponse));
    await uploadAndAnalyze();

    // A. Overall health score (circular badge, score, status, explanation)
    assertEq(elements['grade-circle'].textContent, 'A', 'grade badge shows A');
    assertEq(elements['health-score'].textContent, 'Health score 80 / 100', 'health score out of 100');
    assertEq(elements['grade-status'].textContent, 'Good choice', 'consumer status line for grade A');
    assertEq(
        elements['grade-summary'].textContent,
        'Moderately high in salt, but a good source of protein. A good choice as part of a balanced diet.',
        'explanation built from the actual extracted values'
    );
    assertEq(elements['ai-assisted-note'].classList.contains('hidden'), false, 'small "AI-assisted analysis used" note shown when ML ran');
    assert(html.includes('AI-assisted analysis used.'), 'AI note wording in markup');

    // Grade scale: A–F segments with the current grade highlighted
    assertEq(elements['grade-scale'].children.length, 5, 'five grade-scale segments');
    assertEq(elements['grade-scale'].children[0].textContent, 'A \u00b7 You are here', 'current segment labelled "You are here"');
    assert(elements['grade-scale'].children[0].className.includes('is-current'), 'current segment highlighted');
    assertEq(elements['grade-scale'].children[1].textContent, 'B', 'segment B');
    assertEq(elements['grade-scale'].children[4].textContent, 'F', 'segment F (project grades A\u2013F)');
    assert(elements['grade-scale-text'].textContent.includes('Grade A'), 'scale described for screen readers');
    assertEq(elements['incomplete-state'].classList.contains('hidden'), true, 'no incomplete state on success');

    // B. "What's in 100 g" nutrient rows (name | value | bar | status pill)
    assertEq(elements['nutrient-rows'].children.length, 8, 'eight nutrient rows');
    const cells = (i) => elements['nutrient-rows'].children[i].children.map((c) => c.textContent);
    const pill = (i) => elements['nutrient-rows'].children[i].children[3];
    assertEq(cells(0)[0], 'Saturated fat', 'row 1 name');
    assertEq(cells(0)[1], 'Not detected', 'missing saturated fat shows "Not detected"');
    assertEq(pill(0).textContent, 'Not detected', 'missing saturated fat pill');
    assertEq(cells(1)[0], 'Calories', 'row 2 name');
    assertEq(cells(1)[1], '54 kcal', 'calories value');
    assertEq(pill(1).textContent, 'Low', 'calories <= 400 -> Low');
    assertEq(pill(1).className, 'rs-pill pill-low', 'low pill styling (colour + text label)');
    assertEq(cells(2)[1], '0.38 g', 'salt value');
    assertEq(pill(2).textContent, 'Medium', 'salt 0.38 > 0.3 g -> Medium');
    assertEq(pill(2).className, 'rs-pill pill-medium', 'medium pill styling');
    assertEq(cells(5)[0], 'Protein', 'row 6 name');
    assertEq(cells(5)[1], '10 g', 'protein value');
    assertEq(pill(5).textContent, 'Good', 'protein > 5 g -> Good');
    assertEq(pill(5).className, 'rs-pill pill-good', 'good pill styling');
    assertEq(
        elements['nutrient-rows'].children[5].children[2].children[0].style.width, '50%',
        'protein bar fill from documented thresholds'
    );
    assertEq(pill(7).textContent, 'Not graded', 'total fat has no documented threshold');
    const rowValues = elements['nutrient-rows'].children.map((r) => r.children[1].textContent);
    assert(!rowValues.includes('0 g') && !rowValues.includes('0 kcal'), 'missing values are never rendered as 0');
    assertEq(elements['salt-estimate-note'].textContent, '', 'no salt estimate note when salt was printed');

    // C. Good / Watch out insight cards from real values
    assertEq(elements['insight-good-text'].textContent, 'Good protein source (10 g).', 'Good card from real values');
    assertEq(elements['insight-watch-text'].textContent, 'Medium salt.', 'Watch out card from real values');

    // D. One concise recommendation
    assertEq(
        elements['recommendation-text'].textContent,
        'A balanced choice \u2014 suitable as part of your regular diet.',
        'grade A recommendation'
    );

    // E. Diabetes accordion (sugars + carbs missing -> honest fallback)
    assertEq(
        elements['diabetes-text'].textContent,
        'Diabetes-related assessment cannot be determined from the available label information.',
        'diabetes fallback when sugar/carbs missing'
    );
    assertEq(elements['diabetes-status-pill'].textContent, 'Insufficient information', 'diabetes inline status');
    assert(elements['diabetes-status-pill'].className.includes('status-insufficient'), 'diabetes status class');

    // E. Heart-health accordion (salt present, sat fat missing)
    assert(elements['heart-text'].textContent.includes('0.38 g salt per 100 g'), 'heart text uses extracted salt value');
    assert(elements['heart-text'].textContent.includes('may want to consider'), 'heart text uses cautious wording');
    assert(elements['heart-text'].textContent.includes('Based on the available label information.'), 'heart text scoped to label data');
    assertEq(elements['heart-status-pill'].textContent, 'Review nutritional values', 'heart inline status');

    // Footer disclaimer (concise, consumer-facing)
    assert(html.includes('For information only. Not medical advice.'), 'concise disclaimer present');
    assert(html.includes('healthcare professional'), 'disclaimer points to healthcare professionals');

    // E. Ingredients & allergens accordion
    assertEq(elements['det-ingredients'].textContent, 'sugar, cocoa', 'ingredients joined');
    assert(elements['det-additives-line'].textContent.includes('E330'), 'additive line includes E-number');
    assertEq(elements['det-allergens'].textContent, 'milk, soy', 'allergens joined');
    assert(elements['allergen-note'].textContent.includes('check the product packaging'), 'allergen re-check note');

    // E. Score drivers inside "How is this score calculated?"
    assertEq(elements['why-list'].children.length, 3, 'three score-driver reasons rendered');
    assert(listOf('why-list').includes('concern:Moderate salt (0.380g)'), 'concern reason with value');
    assert(listOf('why-list').includes('concern:Contains 1 additive(s)'), 'additive reason without score arithmetic');
    assert(listOf('why-list').includes('positive:Good protein source (10.0g)'), 'positive reason with value');
    assert(!listOf('why-list').includes('pts'), 'no score arithmetic shown');

    // Technical details hidden, not in visible UI
    assertEq(elements['tech-details'].classList.contains('hidden'), true, 'technical panel is hidden');
    assertEq(elements['tech-details'].children.length, 9, 'technical lines captured for debugging');
    const techText = elements['tech-details'].children.map((c) => c.textContent).join('|');
    assert(techText.includes('47.91'), 'ML confidence kept in hidden panel');
    assert(techText.includes('OCR confidence: 91%'), 'OCR confidence kept in hidden panel');
    assert(techText.includes('standard'), 'preprocessing method kept in hidden panel');
    assert(techText.includes('raw ocr text'), 'raw OCR text kept in hidden panel');
    assert(techText.includes('Rule vs ML'), 'comparison kept in hidden panel');

    const visible = visibleText();
    assert(!visible.includes('47.91'), 'ML probability/confidence NOT in visible UI');
    assert(!visible.includes('raw ocr text'), 'raw OCR text NOT in visible UI');
    assert(!visible.includes('cleaned ocr text'), 'cleaned OCR text NOT in visible UI');
    assert(!visible.includes('standard'), 'preprocessing method NOT in visible UI');
    assert(!visible.includes('pseudo label'), 'training label details NOT in visible UI');
    assert(!visible.includes('OCR confidence'), 'OCR confidence NOT in visible UI');
    assert(!visible.includes('Rule-based and ML'), 'rule-vs-ML comparison NOT in visible UI');
    assert(!visible.includes('91'), 'OCR stats NOT in visible UI');

    // API warnings that are developer-facing are filtered out
    assertEq(elements['results-warnings'].classList.contains('hidden'), true, 'developer-only warnings filtered (banner hidden)');

    // 10. No medical claims anywhere in the rendered dashboard
    const medSafe = visibleText();
    assert(!/safe for diabetics|diabetics can eat|safe for heart|replaces? (a )?(doctor|dietitian)|diagnos/i.test(medSafe),
        'no diagnosis/safety claims rendered');

    assert(!elements['results-section'].classList.contains('hidden'), 'results section shown');
    assertEq(elements['error-banner'].classList.contains('hidden'), true, 'no error banner on success');

    // ------------------------------------------------------------------
    // Test 1b: accordions toggle (panel visibility + aria-expanded)
    // ------------------------------------------------------------------
    assertEq(elements['diabetes-panel'].classList.contains('hidden'), true, 'diabetes panel starts collapsed');
    elements['diabetes-toggle'].dispatch('click');
    assertEq(elements['diabetes-panel'].classList.contains('hidden'), false, 'click opens the diabetes panel');
    elements['diabetes-toggle'].dispatch('click');
    assertEq(elements['diabetes-panel'].classList.contains('hidden'), true, 'second click closes the diabetes panel');
    elements['ingredients-toggle'].dispatch('click');
    assertEq(elements['ingredients-panel'].classList.contains('hidden'), false, 'ingredients panel opens');

    // ------------------------------------------------------------------
    // Test 2: reset button clears the dashboard
    // ------------------------------------------------------------------
    elements['reset-btn'].dispatch('click');
    assert(elements['results-section'].classList.contains('hidden'), 'reset hides results section');
    assertEq(elements['why-list'].children.length, 0, 'reset clears score-driver list');
    assertEq(elements['nutrient-rows'].children.length, 0, 'reset clears nutrient rows');
    assertEq(elements['grade-scale'].children.length, 0, 'reset clears the grade scale');
    assertEq(elements['grade-circle'].textContent, '\u2014', 'reset empties the grade badge');
    assertEq(elements['recommendation-text'].textContent, '\u2014', 'reset empties the recommendation');
    assertEq(elements['tech-details'].children.length, 0, 'reset clears hidden technical panel');
    assert(elements['results-warnings'].classList.contains('hidden'), 'reset hides warnings');
    assertEq(elements['ingredients-panel'].classList.contains('hidden'), true, 'reset collapses an open accordion');

    // ------------------------------------------------------------------
    // Test 3: insufficient data -> N/A + insufficient messages everywhere
    // ------------------------------------------------------------------
    resetResults();
    setFetch(() => okResponse(insufficientResponse));
    await uploadAndAnalyze();

    assertEq(elements['grade-circle'].textContent, '\u2014', 'insufficient: grade badge is an em dash, not a grade');
    assertEq(elements['health-score'].textContent, 'Health score unavailable', 'insufficient: no score shown');
    assert(!elements['health-score'].textContent.includes('100'), 'insufficient: no /100 score fabricated');
    assertEq(elements['grade-status'].textContent, 'Not enough information', 'insufficient: honest status line');
    assertEq(
        elements['grade-summary'].textContent,
        'Insufficient label information for a complete assessment.',
        'insufficient: score explanation'
    );
    assertEq(elements['grade-scale'].children.length, 5, 'insufficient: scale still rendered');
    assert(
        elements['grade-scale'].children.every((c) => !c.className.includes('is-current')),
        'insufficient: no "You are here" segment without a grade'
    );
    assertEq(elements['ai-assisted-note'].classList.contains('hidden'), true, 'insufficient: AI note hidden');
    assert(!elements['incomplete-state'].classList.contains('hidden'), 'insufficient: incomplete-analysis state shown');

    // Nutrient rows: every value "Not detected" — never zeros
    const insValues = elements['nutrient-rows'].children.map((r) => r.children[1].textContent);
    assertEq(elements['nutrient-rows'].children.length, 8, 'insufficient: rows still rendered');
    assert(insValues.every((v) => v === 'Not detected'), 'insufficient: every nutrient shows "Not detected"');
    assert(!insValues.includes('0 g'), 'insufficient: missing values are never 0 g');
    assert(
        elements['nutrient-rows'].children.every((r) => r.children[3].textContent === 'Not detected'),
        'insufficient: every status pill says "Not detected"'
    );

    // Insight cards fall back to neutral explanations (no invented positives)
    assertEq(
        elements['insight-good-text'].textContent,
        'No positive factor could be confirmed from the values detected on this label.',
        'insufficient: neutral Good card'
    );
    assertEq(
        elements['insight-watch-text'].textContent,
        'No high values were detected in the analysed nutrients.',
        'insufficient: neutral Watch out card'
    );

    // Recommendation asks for a better photo instead of advising
    assert(
        elements['recommendation-text'].textContent.startsWith('We couldn\u2019t read enough'),
        'insufficient: recommendation requests a clearer photo'
    );

    assertEq(
        elements['diabetes-text'].textContent,
        'Diabetes-related assessment cannot be determined from the available label information.',
        'insufficient: diabetes fallback'
    );
    assertEq(
        elements['heart-text'].textContent,
        'Heart-health-related assessment cannot be determined from the available label information.',
        'insufficient: heart fallback'
    );
    assertEq(elements['why-list'].children.length, 1, 'insufficient: one score-driver entry');
    assert(
        listOf('why-list').includes('plain:Insufficient label information for a complete assessment.'),
        'insufficient: reasons state insufficiency'
    );
    assertEq(elements['det-ingredients'].textContent, 'Ingredient information could not be reliably extracted from this image.', 'insufficient: ingredient fallback');
    assertEq(elements['det-allergens'].textContent, 'Insufficient information — no ingredient or allergen text could be read from this label.', 'insufficient: allergen fallback distinguishes missing ingredient text');
    assert(elements['allergen-note'].textContent.includes('does not mean the product is allergen-free'), 'allergen fallback is not read as allergen-free');
    assert(!elements['warning-banner'].classList.contains('hidden'), 'insufficient: warning banner shown');
    assert(!elements['results-warnings'].classList.contains('hidden'), 'insufficient: user note banner shown');
    const insNotes = elements['results-warnings-list'].children.map((c) => c.textContent).join('|');
    assert(insNotes.includes('No nutrition values were detected'), 'insufficient: user-facing note wording');

    // ------------------------------------------------------------------
    // Test 4: user-facing notes filter (technical warnings dropped)
    // ------------------------------------------------------------------
    resetResults();
    setFetch(() => okResponse(partialResponse));
    await uploadAndAnalyze();

    assert(!elements['results-warnings'].classList.contains('hidden'), 'partial table note shown');
    assertEq(elements['results-warnings-list'].children.length, 1, 'only the user-relevant note is shown');
    const notes = elements['results-warnings-list'].children.map((c) => c.textContent).join('|');
    assert(notes.includes('Only part of the nutrition table'), 'partial-table note wording');
    assert(!notes.includes('ML'), 'ML disagreement note filtered');
    assert(!notes.includes('Prediction'), 'prediction-confidence note filtered');

    // Low OCR confidence -> image quality tip WITHOUT any number
    elements['results-warnings'].classList.add('hidden');
    elements['results-warnings-list'].innerHTML = '';
    const lowOcr = JSON.parse(JSON.stringify(partialResponse));
    lowOcr.ocr.confidence = 0.55;
    lowOcr.warnings = [];
    resetResults();
    setFetch(() => okResponse(lowOcr));
    await uploadAndAnalyze();
    const tip = elements['results-warnings-list'].children.map((c) => c.textContent).join('|');
    assert(tip.includes('clearer, straight-facing image'), 'low-quality image tip shown');
    assert(!/\d+\.\d+%/.test(tip), 'image tip contains no confidence numbers');

    // ------------------------------------------------------------------
    // Test 4b: readable ingredients but NO allergen terms -> explicit
    //          "No allergen terms detected" (distinct from insufficient),
    //          conservative warning preserved.
    // ------------------------------------------------------------------
    const noAllergenHits = JSON.parse(JSON.stringify(fullResponse));
    noAllergenHits.ingredients = {
        detected: ['sugar', 'cocoa'],
        e_numbers: [],
        additives: [],
        allergens: [],
        additive_count: 0,
        status: 'section_found',
        raw: {},
    };
    resetResults();
    setFetch(() => okResponse(noAllergenHits));
    await uploadAndAnalyze();
    assertEq(elements['det-allergens'].textContent, 'No allergen terms detected on this label.', 'no allergen hits: explicit status wording');
    assert(elements['allergen-note'].textContent.includes('does not mean the product is allergen-free'), 'no allergen hits: conservative warning kept');
    assertEq(elements['det-ingredients'].textContent, 'sugar, cocoa', 'no allergen hits: ingredients still displayed');

    // ------------------------------------------------------------------
    // Test 4c: nutrition-panel leakage defence — items that look like
    //          panel rows (numbers with units / percentages) are dropped,
    //          genuine ingredient names survive.
    // ------------------------------------------------------------------
    const leaky = JSON.parse(JSON.stringify(fullResponse));
    leaky.ingredients = {
        detected: ['Sugar', '0.39mg', 'Vitamin B12 0.39mg', '23%', 'Cocoa'],
        e_numbers: [],
        additives: [],
        allergens: [],
        additive_count: 0,
        status: 'fallback_scan',
        raw: {},
    };
    resetResults();
    setFetch(() => okResponse(leaky));
    await uploadAndAnalyze();
    assertEq(elements['det-ingredients'].textContent, 'Sugar, Cocoa', 'panel-row fragments filtered, real ingredients kept');

    // ------------------------------------------------------------------
    // Test 5: HTTP error from API -> friendly banner, no crash
    // ------------------------------------------------------------------
    resetResults();
    setFetch(() => Promise.resolve({
        ok: false,
        status: 400,
        json: () => Promise.resolve({ success: false, status: 'error', message: 'Unsupported file type. Use JPG, JPEG, PNG, or WEBP.' }),
    }));
    await uploadAndAnalyze();
    assertEq(elements['error-banner'].textContent, 'Unsupported file type. Use JPG, JPEG, PNG, or WEBP.', 'API error message shown');
    assert(!elements['error-banner'].classList.contains('hidden'), 'error banner visible');
    assert(elements['results-section'].classList.contains('hidden'), 'results hidden on API error');

    // ------------------------------------------------------------------
    // Test 6: network failure / non-JSON body -> friendly message
    // ------------------------------------------------------------------
    resetResults();
    setFetch(() => Promise.reject(new Error('Failed to fetch')));
    await uploadAndAnalyze();
    assert(elements['error-banner'].textContent.length > 0, 'network error produces a message');
    assert(!elements['error-banner'].classList.contains('hidden'), 'network error banner visible');

    resetResults();
    setFetch(() => Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.reject(new Error('bad json')),
    }));
    await uploadAndAnalyze();
    assert(elements['error-banner'].textContent.includes('unexpected response'), 'non-JSON body handled');
    assert(!elements['error-banner'].classList.contains('hidden'), 'non-JSON error banner visible');

    // Every getElementById must map to a real id in index.html
    assertEq(unknownLookups.length, 0, `no lookups for missing ids (found: ${unknownLookups.join(', ')})`);

    // ------------------------------------------------------------------
    if (failures.length) {
        console.error(`\nFRONTEND RENDER TEST: ${failures.length}/${checks} checks FAILED`);
        failures.forEach((f) => console.error('  FAIL: ' + f));
        process.exit(1);
    }
    console.log(`FRONTEND RENDER TEST: all ${checks} checks passed`);
})().catch((err) => {
    console.error('FRONTEND RENDER TEST crashed:', err);
    process.exit(1);
});
