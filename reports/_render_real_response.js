/**
 * _render_real_response.js — renders a REAL /api/analyze-image response
 * (captured by reports/_live_e2e.py --dump) through the actual
 * app/static/js/app.js in the same minimal DOM stub used by
 * tests/frontend_render_test.js, and asserts what a user would see.
 *
 * Usage:  node reports/_render_real_response.js reports/_real_response_sample.json
 * Exit code 0 = all checks passed.
 */
'use strict';

const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const RESPONSE_PATH = process.argv[2] || path.join(__dirname, '_real_response_sample.json');

const html = fs.readFileSync(path.join(ROOT, 'app/templates/index.html'), 'utf8');
const appJs = fs.readFileSync(path.join(ROOT, 'app/static/js/app.js'), 'utf8');
const realResponse = JSON.parse(fs.readFileSync(RESPONSE_PATH, 'utf8'));

let failures = [];
let checks = 0;
const assert = (cond, label) => { checks += 1; if (!cond) failures.push(label); };
const assertEq = (actual, expected, label) => {
    checks += 1;
    if (actual !== expected) failures.push(`${label}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
};

// --- Minimal DOM stub (same contract as frontend_render_test.js) ---
function makeElement(id) {
    const listeners = {};
    const classes = new Set();
    const children = [];
    const el = {
        id: id || '', _textContent: '', _innerHTML: '', className: '', value: '', src: '',
        disabled: false, style: {}, children,
        get textContent() { return el._textContent; },
        set textContent(v) { el._textContent = (v === null || v === undefined) ? '' : String(v); },
        classList: {
            add: (...c) => c.forEach((x) => classes.add(x)),
            remove: (...c) => c.forEach((x) => classes.delete(x)),
            contains: (c) => classes.has(c),
            toggle: (c) => (classes.has(c) ? classes.delete(c) : classes.add(c)),
        },
        addEventListener: (type, fn) => { (listeners[type] = listeners[type] || []).push(fn); },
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
        appendChild: (child) => { children.push(child); return child; },
        scrollIntoView: () => {},
        get innerHTML() { return el._innerHTML; },
        set innerHTML(v) { el._innerHTML = v; children.length = 0; },
    };
    return el;
}

const declaredIds = [...html.matchAll(/id="([^"]+)"/g)].map((m) => m[1]);
const elements = {};
declaredIds.forEach((id) => { elements[id] = makeElement(id); });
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

const documentStub = {
    addEventListener: (type, fn) => {
        documentStub._listeners = documentStub._listeners || {};
        (documentStub._listeners[type] = documentStub._listeners[type] || []).push(fn);
    },
    getElementById: (id) => {
        if (!elements[id]) elements[id] = makeElement(id);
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

const run = new Function('document', 'window', 'FileReader', 'fetch', 'console', appJs);
run(documentStub, windowStub, FileReaderStub, fetchStub, { log() {}, error() {}, debug() {} });
documentStub._fire('DOMContentLoaded');

function okResponse(payload) {
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(payload) });
}

async function uploadAndAnalyze() {
    const fakeFile = { name: 'real_label.jpg', size: 1024 * 20, type: 'image/jpeg' };
    elements['file-input'].dispatch('change', { target: { files: [fakeFile] } });
    const p = elements['analyze-btn'].dispatch('click');
    await (p && p.then ? p : Promise.resolve());
    await new Promise((r) => setImmediate(r));
}

function collectText(el) {
    let t = `${el.textContent} ${el.innerHTML} `;
    (el.children || []).forEach((c) => { t += collectText(c); });
    return t;
}
const visibleText = () => declaredIds
    .filter((id) => id !== 'tech-details')
    .map((id) => collectText(elements[id]))
    .join(' ');

(async () => {
    console.log(`Rendering REAL response: ${path.basename(RESPONSE_PATH)}`);
    console.log(`  product image: ${realResponse.product && realResponse.product.image}`);
    console.log(`  grading: ${JSON.stringify(realResponse.grading)}`);
    fetchImpl = () => okResponse(realResponse);
    await uploadAndAnalyze();

    const g = realResponse.grading || {};
    const nut = realResponse.nutrition || {};

    // 1. Results section visible, grade rendered from the real response
    assert(!elements['results-section'].classList.contains('hidden'), 'results section shown');
    assertEq(elements['food-grade'].textContent, g.grade || 'N/A', 'grade rendered from real grading.grade');
    assert(elements['overall-assessment'].textContent.length > 0, 'overall assessment rendered');

    // 2. Real nutrition values with units; nulls are N/A, never 0
    const val = (v, unit) => (v === null || v === undefined ? 'N/A' : `${parseFloat(v.toFixed(2))}${unit}`);
    assertEq(elements['sum-calories'].textContent, val(nut.energy_kcal, ' kcal'), 'calories from real response');
    assertEq(elements['sum-fat'].textContent, val(nut.fat_g, ' g'), 'fat from real response');
    assertEq(elements['sum-sat-fat'].textContent, nut.saturated_fat_g === null ? 'N/A' : val(nut.saturated_fat_g, ' g'),
        'null saturated fat renders N/A');
    if (nut.salt_g === null) assertEq(elements['sum-salt'].textContent, 'N/A', 'null salt renders N/A');

    // 3. Condition sections populated from real values
    assert(elements['diabetes-text'].textContent.length > 20, 'diabetes section populated');
    assert(elements['heart-text'].textContent.length > 20, 'heart section populated');
    assert(['status-moderation', 'status-caution', 'status-insufficient']
        .some((c) => elements['diabetes-status-pill'].className.includes(c)), 'diabetes pill has a real status class');
    assert(['status-moderation', 'status-caution', 'status-insufficient']
        .some((c) => elements['heart-status-pill'].className.includes(c)), 'heart pill has a real status class');

    // 4. Ingredients / allergens honest fallbacks for this response
    const ing = realResponse.ingredients || {};
    if (!ing.detected || ing.detected.length === 0) {
        assertEq(elements['det-ingredients'].textContent,
            'Ingredient information could not be reliably extracted from this image.',
            'empty ingredients -> honest fallback');
    }
    if (!ing.allergens || ing.allergens.length === 0) {
        assert(/Insufficient information|No allergen terms detected/.test(elements['det-allergens'].textContent),
            'empty allergens -> distinguished status');
        assert(elements['allergen-note'].textContent.includes('does not mean the product is allergen-free'),
            'allergen conservative warning present');
    }

    // 5. Recommendation populated
    assert(elements['recommendation-text'].textContent.length > 10, 'recommendation rendered');
    assert(!elements['recommendation-card'].classList.contains('hidden'), 'recommendation card visible');

    // 6. No technical strings in the visible page
    const visible = visibleText();
    const ocr = realResponse.ocr || {};
    if (ocr.cleaned_text) assert(!visible.includes(ocr.cleaned_text.slice(0, 40)), 'cleaned OCR text NOT visible');
    if (realResponse.prediction && realResponse.prediction.probabilities) {
        assert(!visible.includes(JSON.stringify(realResponse.prediction.probabilities)), 'ML probabilities NOT visible');
    }
    assert(!visible.includes('OCR confidence'), 'OCR confidence NOT visible');
    assert(!visible.includes('Rule-based and ML'), 'rule-vs-ML comparison NOT visible');

    // 7. Demo banner not shown for a real analysis
    assert(elements['demo-banner'].classList.contains('hidden'), 'demo banner hidden for real analysis');

    // 8. Static disclosure notes present on the page
    assert(html.includes('docs/grading_methodology.md'), 'threshold provenance referenced');
    assert(html.includes('check the basis shown on the physical package'), 'per-serving caveat present');

    if (failures.length) {
        console.error(`\nREAL RESPONSE RENDER: ${failures.length}/${checks} checks FAILED`);
        failures.forEach((f) => console.error('  FAIL: ' + f));
        process.exit(1);
    }
    console.log(`REAL RESPONSE RENDER: all ${checks} checks passed`);
})().catch((err) => {
    console.error('REAL RESPONSE RENDER crashed:', err);
    process.exit(1);
});
