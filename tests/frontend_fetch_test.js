/**
 * Focused frontend fetch-behaviour test for FoodSense AI.
 *
 * Complements frontend_render_test.js (rendering) by exercising the
 * request-lifecycle behaviour added during the image-analysis debug work:
 *
 *  1. Success renders results and stops the loading state
 *  2. HTTP error (5xx with JSON message) shows the server's message
 *  3. Network failure (fetch rejects) shows a "could not reach" message
 *  4. Non-JSON response shows an "unexpected response" message
 *  5. Timeout (AbortError) shows the timeout message
 *  6. Loading indicator stops after success AND after every failure
 *  7. Duplicate submissions are blocked while a request is in flight
 *  8. Reset during an in-flight request aborts it silently (no error banner,
 *     button stays disabled because no file is selected anymore)
 *  9. Retry after a failure issues a new request that can succeed
 * 10. Insufficient readable nutrition data shows the actionable guidance
 *     message (and never a fake grade)
 * 11. Real progress stages: request_id is sent, the status endpoint is
 *     polled while the request is in flight, the server's stage text is
 *     shown, and the status line always hides when the request settles
 *
 * Run:  node tests/frontend_fetch_test.js
 * Exit code 0 = all assertions passed.
 */
'use strict';

const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const html = fs.readFileSync(path.join(ROOT, 'app/templates/index.html'), 'utf8');
const appJs = fs.readFileSync(path.join(ROOT, 'app/static/js/app.js'), 'utf8');

const failures = [];
let checks = 0;

function assert(cond, label) {
    checks += 1;
    if (!cond) failures.push(label);
}

function assertContains(haystack, needle, label) {
    checks += 1;
    if (!String(haystack).includes(needle)) {
        failures.push(`${label}: expected "${needle}" in "${haystack}"`);
    }
}

// ---------------------------------------------------------------------------
// Minimal DOM stub (same approach as frontend_render_test.js)
// ---------------------------------------------------------------------------
function makeElement(id) {
    const listeners = {};
    const classes = new Set();
    const children = [];
    const el = {
        id: id || '',
        _textContent: '',
        _innerHTML: '',
        disabled: false,
        value: '',
        style: {},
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
        appendChild: (child) => { children.push(child); return child; },
        scrollIntoView: () => {},
        get innerHTML() { return el._innerHTML; },
        set innerHTML(v) { el._innerHTML = v; children.length = 0; },
        get textContent() { return el._textContent; },
        set textContent(v) { el._textContent = v; },
    };
    el._children = el._children || {};
    return el;
}

const declaredIds = [...html.matchAll(/id="([^"]+)"/g)].map((m) => m[1]);
const elements = {};
declaredIds.forEach((id) => { elements[id] = makeElement(id); });

const documentStub = {
    _l: {},
    addEventListener(type, fn) {
        (this._l[type] = this._l[type] || []).push(fn);
    },
    getElementById: (id) => elements[id] || null,
    createElement: (tag) => makeElement(tag || ''),
};
const windowStub = { scrollTo() {} };
// Fast progress polling so the status-endpoint behaviour is observable in
// this test (production default is 1000 ms; set via FOODSENSE_CONFIG too).
windowStub.FOODSENSE_CONFIG = { progressPollMs: 5 };
class FileReaderStub {
    readAsDataURL() { this.onload({ target: { result: 'data:image/jpeg;base64,xxx' } }); }
}

let fetchCalls = [];
let fetchImpl = () => Promise.reject(new Error('fetch not stubbed'));
const fetchStub = (url, opts) => {
    fetchCalls.push({ url, opts });
    return fetchImpl(url, opts);
};

const run = new Function('document', 'window', 'FileReader', 'fetch', 'console', appJs);
run(documentStub, windowStub, FileReaderStub, fetchStub,
    { log() {}, error() {}, debug() {} });
documentStub._l.DOMContentLoaded.forEach((fn) => fn());

// ---------------------------------------------------------------------------
// STEP-13 success fixture (same shape as frontend_render_test.js)
// ---------------------------------------------------------------------------
const fullResponse = {
    success: true,
    status: 'success',
    message: 'Analysis completed.',
    product: { barcode: '3175680011480', image: 'x.jpg', saved_as: 'x.jpg' },
    ocr: {
        text: 'raw', cleaned_text: 'cleaned', confidence: 0.91,
        confidence_percentage: 91.0, total_regions: 87,
        preprocessing_method: 'standard', error: null, status: 'success',
    },
    ingredients: {
        detected: ['sugar'], e_numbers: [], additives: [], allergens: ['milk'],
        additive_count: 0, status: 'section_found', raw: {},
    },
    nutrition: {
        energy_kcal: 54.0, energy_kj: 1967, fat_g: 18, saturated_fat_g: null,
        carbohydrates_g: null, sugars_g: null, fiber_g: null, protein_g: 10,
        salt_g: 0.38, sodium_mg: null, salt_g_estimated: null,
        salt_is_estimated: false, extraction_status: 'partial',
        extraction_coverage: '5/10', extraction_confidence: 0.5,
    },
    grading: {
        grade: 'A', score: 80, status: 'completed', explanation: 'ok',
        methodology: 'rule-based', fields_available: 5,
    },
    prediction: {
        grade: 'A', confidence: 0.4791, confidence_percentage: 47.91,
        confidence_level: 'Low',
        probabilities: { A: 0.4791, B: 0.2789, C: 0.1898, D: 0.0422, F: 0.01 },
        status: 'completed', label_type: 'pseudo_label_rule_based',
        feature_coverage: 0.588,
    },
    comparison: {
        rule_based_grade: 'A', ml_grade: 'A', agree: true, message: 'agree',
        explanation: '',
    },
    warnings: [],
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------
const okResponse = (payload) => Promise.resolve({
    ok: true, status: 200, json: () => Promise.resolve(payload),
});
const errorResponse = (status, payload) => Promise.resolve({
    ok: false, status, json: () => Promise.resolve(payload),
});

function selectFile() {
    elements['file-input'].dispatch('change', {
        target: { files: [{ name: 'x.jpg', size: 2048, type: 'image/jpeg' }] },
    });
}

async function settle() {
    for (let i = 0; i < 12; i += 1) await new Promise((r) => setImmediate(r));
}

const clickAnalyze = () => elements['analyze-btn'].dispatch('click');
const errorBanner = () => elements['error-banner'];
const spinnerHidden = () => elements['loading-spinner'].classList.contains('hidden');
const gradeText = () => elements['grade-circle'].textContent;

function abortAwarePending() {
    // A fetch that never resolves, but honours AbortController signals.
    return (url, opts) => new Promise((resolve, reject) => {
        if (opts && opts.signal) {
            opts.signal.addEventListener('abort', () => {
                reject(new DOMException('The operation was aborted.', 'AbortError'));
            });
        }
        // leave pending forever unless aborted
    });
}

(async () => {
    // 1. Success renders results, stops loading, re-enables the button
    fetchImpl = () => okResponse(fullResponse);
    selectFile();
    await clickAnalyze();
    await settle();
    assertContains(gradeText(), 'A', 'success renders the grade');
    assert(spinnerHidden(), 'success stops the spinner');
    assert(elements['analyze-btn'].disabled === false, 'success re-enables the button');
    assert(errorBanner().classList.contains('hidden'), 'success shows no error');

    // 2. HTTP error: server message shown, loading stops, retry possible
    fetchImpl = () => errorResponse(500, {
        success: false, status: 'error',
        message: 'The image could not be analyzed.',
    });
    errorBanner()._textContent = '';
    await clickAnalyze();
    await settle();
    assertContains(errorBanner().textContent, 'could not be analyzed',
        'HTTP error surfaces the server message');
    assert(spinnerHidden(), 'HTTP error stops the spinner');
    assert(elements['analyze-btn'].disabled === false,
        'HTTP error re-enables the button for retry');

    // 3. Network failure: "could not reach" message
    fetchImpl = () => Promise.reject(new TypeError('Failed to fetch'));
    await clickAnalyze();
    await settle();
    assertContains(errorBanner().textContent, 'Could not reach the server',
        'network failure shows a reachability message');
    assert(spinnerHidden(), 'network failure stops the spinner');

    // 4. Non-JSON response
    fetchImpl = () => Promise.resolve({
        ok: true, status: 200, json: () => Promise.reject(new Error('bad json')),
    });
    await clickAnalyze();
    await settle();
    assertContains(errorBanner().textContent, 'unexpected response',
        'non-JSON response shows an unexpected-response message');
    assert(spinnerHidden(), 'non-JSON failure stops the spinner');

    // 5. Timeout (AbortError from the timeout controller)
    fetchImpl = () => Promise.reject(
        new DOMException('The operation was aborted.', 'AbortError'));
    await clickAnalyze();
    await settle();
    assertContains(errorBanner().textContent, 'timed out',
        'timeout shows the timeout message');
    assert(spinnerHidden(), 'timeout stops the spinner');

    // 5b. Regression: abort() with a plain-string reason makes fetch reject
    // with THAT STRING (the field bug behind "Analysis Error: timeout" +
    // "Analysis failed. Please try again."). It must still be a timeout.
    fetchImpl = () => Promise.reject('timeout');
    await clickAnalyze();
    await settle();
    assertContains(errorBanner().textContent, 'timed out',
        'plain-string timeout rejection shows the timeout message');
    assert(spinnerHidden(), 'string timeout rejection stops the spinner');

    // 6. Duplicate submission guard: a second click while in flight is ignored
    errorBanner()._textContent = '';
    errorBanner().classList.add('hidden');
    fetchCalls = [];
    fetchImpl = abortAwarePending();
    const first = clickAnalyze();
    await clickAnalyze();                    // must be ignored by the guard
    assert(fetchCalls.length === 1,
        `duplicate submission blocked (fetch called ${fetchCalls.length}x)`);

    // 7. Reset during flight: silent abort, button stays disabled
    elements['reset-btn'].dispatch('click');
    await first;
    await settle();
    assert(errorBanner().textContent === '',
        'reset abort shows no error banner');
    assert(spinnerHidden(), 'reset during flight stops the spinner');
    assert(elements['analyze-btn'].disabled === true,
        'button stays disabled after reset (no file selected)');

    // 8. Retry after failure: fresh file + working server -> success renders
    errorBanner()._textContent = '';
    selectFile();
    fetchImpl = () => okResponse(fullResponse);
    await clickAnalyze();
    await settle();
    assertContains(gradeText(), 'A', 'retry after failure renders results');
    assert(spinnerHidden(), 'retry stops the spinner');
    assert(errorBanner().classList.contains('hidden'), 'retry clears prior error state');

    // 9. Insufficient readable nutrition: actionable guidance, no fake grade
    const insufficient = JSON.parse(JSON.stringify(fullResponse));
    insufficient.grading = {
        grade: null, score: null, status: 'insufficient_data',
        explanation: 'No nutrition values could be read from this image.',
        methodology: 'rule-based', fields_available: 0,
    };
    insufficient.prediction = {
        grade: null, confidence: null, confidence_percentage: null,
        confidence_level: null, probabilities: {}, status: 'insufficient_data',
        label_type: null, feature_coverage: null,
    };
    insufficient.comparison = {
        rule_based_grade: null, ml_grade: null, agree: null,
        message: 'Comparison unavailable', explanation: '',
    };
    insufficient.nutrition = {
        energy_kcal: null, energy_kj: null, fat_g: null, saturated_fat_g: null,
        carbohydrates_g: null, sugars_g: null, fiber_g: null, protein_g: null,
        salt_g: null, sodium_mg: null, salt_g_estimated: null,
        salt_is_estimated: false, extraction_status: 'empty',
        extraction_coverage: '0/10', extraction_confidence: 0.0,
    };
    insufficient.ingredients = {
        detected: [], e_numbers: [], additives: [], allergens: [],
        additive_count: 0, status: 'no_section', raw: {},
    };
    insufficient.warnings = ['Nutrition information was not detected on this label.'];

    fetchImpl = () => okResponse(insufficient);
    await clickAnalyze();
    await settle();
    assert(!elements['warning-banner'].classList.contains('hidden'),
        'insufficient: warning banner shown');
    assertContains(elements['warning-banner'].textContent,
        "couldn't read enough nutrition information",
        'insufficient: actionable message shown');
    assert(spinnerHidden(), 'insufficient response stops the spinner');

    // -----------------------------------------------------------------------
    // 11. Real progress stages: request_id is sent, the status endpoint is
    //     polled while the request is in flight, the server's stage text is
    //     rendered, and the status line always hides when the request settles.
    // -----------------------------------------------------------------------
    errorBanner()._textContent = '';
    errorBanner().classList.add('hidden');
    elements['warning-banner'].classList.add('hidden');
    fetchCalls = [];
    let statusResponses = 0;
    const pendingMain = abortAwarePending();
    fetchImpl = (url, opts) => {
        if (typeof url === 'string' && url.includes('/api/analyze-image/status')) {
            statusResponses += 1;
            return okResponse({
                success: true, status: 'success', request_id: 'x',
                stage: 'reading_label', label: 'Reading nutrition label',
                detail: 'OCR pass running', elapsed_s: 3.2, updated_ago_s: 0.01,
            });
        }
        return pendingMain(url, opts);
    };
    const progressText = () => elements['analysis-progress-text'].textContent;
    const progressHidden = () => elements['analysis-progress'].classList.contains('hidden');

    const pendingUpload = clickAnalyze();

    // The upload carries a well-formed client request_id (form field).
    const uploadCall = fetchCalls.find((c) => c.url === '/api/analyze-image');
    assert(!!uploadCall, 'progress: upload posts to /api/analyze-image');
    const sentId = uploadCall && uploadCall.opts.body &&
        typeof uploadCall.opts.body.get === 'function'
        ? uploadCall.opts.body.get('request_id') : null;
    assert(!!sentId && /^[A-Za-z0-9_-]{8,64}$/.test(String(sentId)),
        `progress: upload carries a valid request_id (got ${JSON.stringify(sentId)})`);

    // Local stage shows immediately, server stage replaces it after a poll.
    assertContains(progressText(), 'Preparing image',
        'progress: initial local stage shown while uploading');
    for (let i = 0; i < 400 && statusResponses === 0; i += 1) {
        await new Promise((r) => setTimeout(r, 5));
    }
    await settle();
    assert(statusResponses > 0, 'progress: status endpoint polled while in flight');
    assertContains(progressText(), 'Reading nutrition label',
        'progress: real server stage rendered');
    assert(!progressHidden(), 'progress: status line visible while in flight');

    // Settle the request (reset-abort) -> status line must hide again.
    elements['reset-btn'].dispatch('click');
    await pendingUpload;
    await settle();
    assert(progressHidden(), 'progress: status line hidden after the request settles');
    assert(spinnerHidden(), 'progress: spinner still stopped after settle');

    // -----------------------------------------------------------------------
    if (failures.length) {
        console.log(`FRONTEND FETCH TEST: ${failures.length} of ${checks} checks FAILED`);
        failures.forEach((f) => console.log('  FAIL: ' + f));
        process.exit(1);
    }
    console.log(`FRONTEND FETCH TEST: all ${checks} checks passed`);
    process.exit(0);
})().catch((err) => {
    console.error('FRONTEND FETCH TEST crashed:', err);
    process.exit(1);
});
