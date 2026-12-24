document.addEventListener('DOMContentLoaded', () => {
    const dropZone = document.getElementById('drop-zone');
    const fileInput = document.getElementById('file-input');
    const browseBtn = document.getElementById('browse-btn');
    const previewArea = document.getElementById('preview-area');
    const imagePreview = document.getElementById('image-preview');
    const fileName = document.getElementById('file-name');
    const fileSize = document.getElementById('file-size');
    const removeBtn = document.getElementById('remove-btn');
    const analyzeBtn = document.getElementById('analyze-btn');
    const btnText = analyzeBtn ? analyzeBtn.querySelector('.btn-text') : null;
    const spinner = document.getElementById('loading-spinner');
    const resetBtn = document.getElementById('reset-btn');
    const resetTopBtn = document.getElementById('reset-top-btn');

    const resultsSection = document.getElementById('results-section');
    const errorBanner = document.getElementById('error-banner');
    const warningBanner = document.getElementById('warning-banner');
    const resultsWarnings = document.getElementById('results-warnings');
    const resultsWarningsList = document.getElementById('results-warnings-list');
    const techDetails = document.getElementById('tech-details');

    const resultFilename = document.getElementById('result-filename');
    const diabetesStatusPill = document.getElementById('diabetes-status-pill');
    const heartStatusPill = document.getElementById('heart-status-pill');
    const demoBanner = document.getElementById('demo-banner');

    // Results-page elements (redesigned dashboard)
    const gradeCircle = document.getElementById('grade-circle');
    const healthScore = document.getElementById('health-score');
    const gradeStatus = document.getElementById('grade-status');
    const gradeSummary = document.getElementById('grade-summary');
    const gradeScale = document.getElementById('grade-scale');
    const gradeScaleText = document.getElementById('grade-scale-text');
    const nutrientRows = document.getElementById('nutrient-rows');
    const insightGoodText = document.getElementById('insight-good-text');
    const insightWatchText = document.getElementById('insight-watch-text');
    const recommendationText = document.getElementById('recommendation-text');
    const incompleteState = document.getElementById('incomplete-state');

    // Element references used by dashboard lists
    const whyList = document.getElementById('why-list');

    let currentFile = null;

    // Analysis request state: one request at a time, cancellable on reset,
    // with a hard timeout so the UI never hangs in "Analyzing..." forever.
    // The timeout is configurable (window.FOODSENSE_CONFIG.analysisTimeoutMs)
    // and defaults to 4 minutes — sized above the measured worst-case server
    // time (OCR time budget 90 s + queueing + preprocessing on this machine).
    const DEFAULT_ANALYSIS_TIMEOUT_MS = 240000; // 4 minutes
    const ANALYSIS_TIMEOUT_MS =
        (window.FOODSENSE_CONFIG &&
            Number(window.FOODSENSE_CONFIG.analysisTimeoutMs)) ||
        DEFAULT_ANALYSIS_TIMEOUT_MS;
    // How often the browser asks the backend for the REAL pipeline stage of
    // the in-flight request (no fabricated percentages).
    const PROGRESS_POLL_MS = 1000;
    let analysisInFlight = false;
    let activeAbortController = null;
    let abortedByUser = false;
    let progressPollTimer = null;

    // Real progress reporting ------------------------------------------------
    const progressEl = document.getElementById('analysis-progress');
    const progressText = document.getElementById('analysis-progress-text');

    /** Show a progress stage (empty string hides the status line). */
    function setProgressStage(text) {
        if (progressText) progressText.textContent = text || '';
        if (progressEl) {
            if (text) progressEl.classList.remove('hidden');
            else progressEl.classList.add('hidden');
        }
    }

    function stopProgressPoll() {
        if (progressPollTimer) {
            clearInterval(progressPollTimer);
            progressPollTimer = null;
        }
    }

    /**
     * Poll GET /api/analyze-image/status for the real backend stage while
     * the upload is in flight. Best-effort only: any failure keeps the last
     * known stage — the analysis itself never depends on polling.
     */
    function startProgressPoll(requestId, signal) {
        stopProgressPoll();
        let inFlight = false;
        progressPollTimer = setInterval(async () => {
            if (inFlight) return;
            inFlight = true;
            try {
                const res = await fetch(
                    '/api/analyze-image/status?request_id=' +
                    encodeURIComponent(requestId),
                    { signal }
                );
                if (res && res.ok) {
                    const data = await res.json();
                    if (data && data.success && data.label) {
                        setProgressStage(
                            data.detail ? data.label + ' — ' + data.detail : data.label
                        );
                    }
                }
            } catch (err) {
                // Polling is cosmetic; ignore aborts/network hiccups.
            } finally {
                inFlight = false;
            }
        }, PROGRESS_POLL_MS);
    }

    // The status line starts hidden (matches the server's idle state).
    setProgressStage('');

    // ------------------------------------------------------------------
    // File Selection & Drag-and-Drop Logic
    // ------------------------------------------------------------------
    if (browseBtn) {
        browseBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            fileInput.click();
        });
    }

    if (dropZone) {
        dropZone.addEventListener('click', (e) => {
            if (e.target !== browseBtn) fileInput.click();
        });

        dropZone.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                fileInput.click();
            }
        });

        dropZone.addEventListener('dragover', (e) => {
            e.preventDefault();
            dropZone.classList.add('dragover');
        });

        dropZone.addEventListener('dragleave', () => dropZone.classList.remove('dragover'));

        dropZone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropZone.classList.remove('dragover');
            if (e.dataTransfer && e.dataTransfer.files.length) {
                handleFile(e.dataTransfer.files[0]);
            }
        });
    }

    if (fileInput) {
        fileInput.addEventListener('change', (e) => {
            if (e.target.files && e.target.files.length) {
                handleFile(e.target.files[0]);
            }
        });
    }

    if (removeBtn) removeBtn.addEventListener('click', resetUI);
    if (resetBtn) resetBtn.addEventListener('click', resetUI);
    if (resetTopBtn) resetTopBtn.addEventListener('click', resetUI);

    function handleFile(file) {
        const validTypes = ['image/jpeg', 'image/jpg', 'image/png', 'image/webp'];
        if (!validTypes.includes(file.type)) {
            showError('Unsupported file type. Please upload a JPG, JPEG, PNG, or WEBP image.');
            return;
        }

        if (file.size > 10 * 1024 * 1024) {
            showError('File is too large. Maximum size is 10 MB.');
            return;
        }

        currentFile = file;
        // A new selection invalidates any analysis still in flight.
        if (analysisInFlight && activeAbortController) {
            abortedByUser = true;
            activeAbortController.abort('new-file');
        }
        hideAlerts();
        if (resultsSection) resultsSection.classList.add('hidden');

        const reader = new FileReader();
        reader.onload = (e) => {
            if (imagePreview) imagePreview.src = e.target.result;
            if (dropZone) dropZone.classList.add('hidden');
            if (previewArea) previewArea.classList.remove('hidden');
            if (fileName) fileName.textContent = file.name;
            if (fileSize) fileSize.textContent = (file.size / (1024 * 1024)).toFixed(2) + ' MB';
            if (analyzeBtn) analyzeBtn.disabled = false;
        };
        reader.readAsDataURL(file);
    }

    function resetUI() {
        // Cancel any in-flight analysis so a late response cannot render
        // results for a file the user already removed.
        if (analysisInFlight && activeAbortController) {
            abortedByUser = true;
            activeAbortController.abort('reset');
        }

        currentFile = null;
        if (fileInput) fileInput.value = '';
        if (dropZone) dropZone.classList.remove('hidden');
        if (previewArea) previewArea.classList.add('hidden');
        if (imagePreview) imagePreview.src = '';
        if (analyzeBtn) analyzeBtn.disabled = true;
        if (resultsSection) resultsSection.classList.add('hidden');
        setProgressStage('');
        hideAlerts();

        clearList(whyList);
        resetDashboard();

        if (techDetails) techDetails.innerHTML = '';
        if (resultsWarnings) resultsWarnings.classList.add('hidden');
        if (resultsWarningsList) resultsWarningsList.innerHTML = '';
        if (demoBanner) demoBanner.classList.add('hidden');

        if (window && typeof window.scrollTo === 'function') {
            window.scrollTo({ top: 0, behavior: 'smooth' });
        }
    }

    function hideAlerts() {
        if (errorBanner) errorBanner.classList.add('hidden');
        if (warningBanner) warningBanner.classList.add('hidden');
    }

    function showError(msg) {
        if (errorBanner) {
            errorBanner.textContent = msg;
            errorBanner.classList.remove('hidden');
        }
    }

    function showWarning(msg) {
        if (warningBanner) {
            warningBanner.textContent = msg;
            warningBanner.classList.remove('hidden');
        }
    }

    // ------------------------------------------------------------------
    // Analysis API Fetch Logic
    // ------------------------------------------------------------------
    if (analyzeBtn) {
        analyzeBtn.addEventListener('click', async () => {
            if (!currentFile || analysisInFlight) return; // one request at a time

            analysisInFlight = true;
            abortedByUser = false;
            const controller = new AbortController();
            activeAbortController = controller;
            // Unique id for THIS request: the backend records its real
            // pipeline stage under it, and we poll that status endpoint
            // while the upload is in flight (real stages, no percentages).
            const requestId =
                'r' + Date.now().toString(36) +
                Math.random().toString(36).slice(2, 12);
            // Record WHY the abort happened before aborting. abort() with a
            // string reason makes fetch reject with that plain string, which
            // is not an AbortError object — relying on the rejection shape
            // alone misclassified timeouts (seen in the field as
            // "Analysis Error: timeout" + a generic failure message).
            let timedOut = false;
            const timeoutId = setTimeout(() => {
                timedOut = true;
                controller.abort();
            }, ANALYSIS_TIMEOUT_MS);

            analyzeBtn.disabled = true;
            if (btnText) btnText.textContent = 'Analyzing...';
            if (spinner) spinner.classList.remove('hidden');
            setProgressStage('Preparing image');
            startProgressPoll(requestId, controller.signal);
            hideAlerts();
            if (resultsSection) resultsSection.classList.add('hidden');
            if (resultsWarnings) resultsWarnings.classList.add('hidden');

            const formData = new FormData();
            formData.append('image', currentFile);
            formData.append('request_id', requestId);

            // 'request' until the response arrived — lets the catch block
            // tell a network failure (TypeError from fetch) apart from a
            // rendering error after a successful response.
            let phase = 'request';

            try {
                const response = await fetch('/api/analyze-image', {
                    method: 'POST',
                    body: formData,
                    signal: controller.signal
                });

                let data = null;
                try {
                    data = await response.json();
                } catch (parseError) {
                    throw new Error('The server returned an unexpected response. Please try again.');
                }

                if (!response.ok) {
                    throw new Error(data.message || 'Server error occurred.');
                }

                if (!data.success) {
                    throw new Error(data.message || 'Analysis failed.');
                }

                phase = 'render';
                populateResults(data);
            } catch (error) {
                if (abortedByUser) {
                    // The user cancelled via Reset/Remove/new file — no error.
                } else if (timedOut ||
                           (error && error.name === 'AbortError') ||
                           error === 'timeout') {
                    // The request exceeded ANALYSIS_TIMEOUT_MS. The server may
                    // still be finishing in the background (it cannot be
                    // cancelled mid-OCR), so say that honestly.
                    showError('The analysis timed out after 4 minutes. ' +
                        'The server may still be processing this image — please try again in a moment.');
                } else if (error instanceof TypeError && phase === 'request') {
                    // fetch() itself failed: server down, offline, DNS, CORS...
                    console.error('Analysis Error:', error);
                    showError('Could not reach the server. Check that it is running, then try again.');
                } else {
                    console.error('Analysis Error:', error);
                    showError(error.message || 'Analysis failed. Please try again.');
                }
            } finally {
                clearTimeout(timeoutId);
                stopProgressPoll();
                setProgressStage('');
                analysisInFlight = false;
                activeAbortController = null;
                // Re-enable only when a file is still selected (a reset during
                // the request must leave the button disabled).
                analyzeBtn.disabled = !currentFile;
                if (btnText) btnText.textContent = 'Analyze Image';
                if (spinner) spinner.classList.add('hidden');
            }
        });
    }

    // ------------------------------------------------------------------
    // Rendering Helpers
    // ------------------------------------------------------------------
    const NA = 'N/A';

    /** Never render null/undefined/''/NaN — always N/A or the value. */
    function display(value, unit = '') {
        if (value === null || value === undefined || value === '') return NA;
        if (typeof value === 'number' && Number.isNaN(value)) return NA;
        if (typeof value === 'number' && !Number.isInteger(value)) {
            return parseFloat(value.toFixed(2)) + unit;
        }
        return value + unit;
    }

    /** "6.3 g" style value, 2 decimals max; used in consideration texts. */
    function grams(value) {
        if (typeof value !== 'number' || Number.isNaN(value)) return NA;
        return parseFloat(value.toFixed(2)) + ' g';
    }

    function setText(id, text) {
        const el = document.getElementById(id);
        if (el) el.textContent = text;
    }

    function clearList(list) {
        if (list) list.innerHTML = '';
    }

    /** Append one item to a marker list (marker: 'positive' | 'concern' | 'plain'). */
    function addListItem(listId, text, marker) {
        const list = document.getElementById(listId);
        if (!list) return;
        const li = document.createElement('li');
        li.textContent = text;
        if (marker === 'positive') li.className = 'marker-positive';
        else if (marker === 'concern') li.className = 'marker-concern';
        else li.className = 'marker-plain';
        list.appendChild(li);
    }

    // ------------------------------------------------------------------
    // Documented Project Thresholds (docs/grading_methodology.md)
    // ------------------------------------------------------------------
    const T = {
        sugarHigh: 22, sugarMod: 10,
        satHigh: 5, satMod: 1.5,
        saltHigh: 1.5, saltMod: 0.3,
        kcalHigh: 400,
        fiberGood: 3, fiberExcellent: 6,
        proteinGood: 5, proteinExcellent: 10,
    };

    // Consumer-facing status lines per grade (documented scoring rules:
    // A/B good, C occasional, D/F consider an alternative).
    const GRADE_STATUS = {
        A: 'Good choice',
        B: 'Good choice',
        C: 'Okay now and then',
        D: 'Consider an alternative',
        F: 'Consider an alternative',
    };

    // Closing sentence for the score-card summary, per grade band.
    const GRADE_CLOSING = {
        A: 'A good choice as part of a balanced diet.',
        B: 'A good choice as part of a balanced diet.',
        C: 'Enjoy a small portion occasionally.',
        D: 'Consider a lower-fat or lower-sugar alternative.',
        F: 'Consider a lower-fat or lower-sugar alternative.',
    };

    const INSUFFICIENT = 'Insufficient label information for a complete assessment.';

    /**
     * Filter internal developer warnings so only user-actionable tips appear.
     */
    function userFacingNotes(data) {
        const notes = [];
        const warnings = Array.isArray(data.warnings) ? data.warnings : [];
        warnings.forEach((raw) => {
            const w = String(raw);
            if (/rule-based|ml |ml\b|machine learning|prediction|confidence|too few|disagree/i.test(w)) return;
            if (/no reliable ingredient list/i.test(w)) return;   // handled in ingredients panel
            if (/only part of the nutrition table/i.test(w)) {
                notes.push('Only part of the nutrition table could be read — some values may be missing.');
                return;
            }
            if (/nutrition information was not detected/i.test(w)) {
                notes.push('No nutrition values were detected on this label.');
                return;
            }
            if (/ocr problem/i.test(w)) {
                notes.push('Some text on the image could not be read. Try a clearer, straight-facing image.');
            }
        });
        const ocr = data.ocr || {};
        if (typeof ocr.confidence === 'number' && ocr.confidence > 0 && ocr.confidence < 0.70) {
            notes.push('For a more complete analysis, try a clearer, straight-facing image.');
        }
        return notes;
    }

    function showResultsWarnings(warnings) {
        if (!resultsWarnings || !resultsWarningsList) return;
        if (!warnings || !warnings.length) {
            resultsWarnings.classList.add('hidden');
            resultsWarningsList.innerHTML = '';
            return;
        }
        resultsWarningsList.innerHTML = '';
        warnings.forEach((w) => {
            const li = document.createElement('li');
            li.textContent = w;
            resultsWarningsList.appendChild(li);
        });
        resultsWarnings.classList.remove('hidden');
    }

    // ------------------------------------------------------------------
    // Nutrient rows (Section B) — statuses from the project's documented
    // thresholds only. Missing values are shown as "Not detected", never 0.
    // ------------------------------------------------------------------
    // kind 'low-good'  : low is favourable (sat fat, calories, salt, sugars)
    // kind 'high-good' : high is favourable (fibre, protein)
    // kind 'info'      : no documented threshold (carbohydrates, total fat)
    const NUTRIENT_ROWS = [
        { key: 'sat',     label: 'Saturated fat',  unit: ' g',    kind: 'low-good',  bands: [T.satMod, T.satHigh],        ref: T.satHigh },
        { key: 'kcal',    label: 'Calories',       unit: ' kcal', kind: 'low-good',  bands: [null, T.kcalHigh],           ref: T.kcalHigh },
        { key: 'salt',    label: 'Salt',           unit: ' g',    kind: 'low-good',  bands: [T.saltMod, T.saltHigh],      ref: T.saltHigh },
        { key: 'sugars',  label: 'Sugars',         unit: ' g',    kind: 'low-good',  bands: [T.sugarMod, T.sugarHigh],    ref: T.sugarHigh },
        { key: 'fiber',   label: 'Fibre',          unit: ' g',    kind: 'high-good', bands: [T.fiberGood, T.fiberExcellent], ref: T.fiberExcellent },
        { key: 'protein', label: 'Protein',        unit: ' g',    kind: 'high-good', bands: [T.proteinGood, T.proteinExcellent], ref: T.proteinExcellent },
        { key: 'carbs',   label: 'Carbohydrates',  unit: ' g',    kind: 'info',      bands: null, ref: null },
        { key: 'fat',     label: 'Total fat',      unit: ' g',    kind: 'info',      bands: null, ref: null },
    ];

    /** Status + colour + bar fill for one nutrient value (or "missing"). */
    function nutrientStatus(row, value) {
        if (value === null) return { label: 'Not detected', cls: 'pill-neutral', fill: '', pct: 0 };
        if (row.kind === 'info') return { label: 'Not graded', cls: 'pill-neutral', fill: '', pct: 0 };
        const pct = Math.min(100, Math.round((value / (2 * row.ref)) * 100));
        if (row.kind === 'low-good') {
            const [med, high] = row.bands;
            if (med === null) {
                // Single documented threshold (calories): > 400 kcal is high
                return value <= high
                    ? { label: 'Low', cls: 'pill-low', fill: 'fill-low', pct }
                    : { label: 'High', cls: 'pill-high', fill: 'fill-high', pct };
            }
            if (value <= med) return { label: 'Low', cls: 'pill-low', fill: 'fill-low', pct };
            if (value <= high) return { label: 'Medium', cls: 'pill-medium', fill: 'fill-medium', pct };
            return { label: 'High', cls: 'pill-high', fill: 'fill-high', pct };
        }
        // kind 'high-good': bigger values are favourable
        const [good, excellent] = row.bands;
        if (value > excellent) return { label: 'Excellent', cls: 'pill-excellent', fill: 'fill-favourable', pct };
        if (value > good) return { label: 'Good', cls: 'pill-good', fill: 'fill-favourable', pct };
        return { label: 'Low', cls: 'pill-neutral', fill: 'fill-low', pct };
    }

    /** Render the "What's in 100 g" rows from extracted values. */
    function buildNutrientRows(n, saltInfo) {
        if (!nutrientRows) return;
        nutrientRows.innerHTML = '';
        NUTRIENT_ROWS.forEach((row) => {
            let value = n[row.key];
            let checkValue = false;
            if (row.key === 'salt' && value === null && saltInfo) {
                // Salt was not printed; the API's sodium-derived estimate is
                // shown, clearly marked as "Check value" (not presented as a
                // printed label value).
                value = saltInfo.value;
                checkValue = saltInfo.estimated;
            }

            const st = nutrientStatus(row, value);

            const rowEl = document.createElement('div');
            rowEl.className = 'rs-nutrient-row';

            const name = document.createElement('span');
            name.className = 'rs-nutrient-name';
            name.textContent = row.label;

            const val = document.createElement('span');
            val.className = 'rs-nutrient-value';
            if (value === null) {
                val.className = 'rs-nutrient-value is-missing';
                val.textContent = 'Not detected';
            } else {
                val.textContent = display(value, row.unit);
            }

            const bar = document.createElement('span');
            bar.className = 'rs-bar';
            bar.setAttribute && bar.setAttribute('aria-hidden', 'true');
            const fill = document.createElement('span');
            fill.className = 'rs-bar-fill' + (st.fill ? ' ' + st.fill : '');
            fill.style.width = (value === null ? 0 : st.pct) + '%';
            bar.appendChild(fill);

            const pill = document.createElement('span');
            pill.className = 'rs-pill ' + (checkValue ? 'pill-check' : st.cls);
            pill.textContent = checkValue ? 'Check value' : st.label;

            rowEl.appendChild(name);
            rowEl.appendChild(val);
            rowEl.appendChild(bar);
            rowEl.appendChild(pill);
            nutrientRows.appendChild(rowEl);
        });
    }

    /** Build the A–F scale segments and highlight the current grade. */
    function buildGradeScale(grade) {
        if (!gradeScale) return;
        gradeScale.innerHTML = '';
        ['A', 'B', 'C', 'D', 'F'].forEach((g) => {
            const seg = document.createElement('span');
            const current = grade === g;
            // Set className directly so both the real DOM and the test stub
            // see the "is-current" highlight class.
            seg.className = 'rs-scale-seg seg-' + g.toLowerCase() + (current ? ' is-current' : '');
            if (current) {
                seg.textContent = g + ' \u00b7 You are here';
            } else {
                seg.textContent = g;
            }
            gradeScale.appendChild(seg);
        });
        if (gradeScaleText) {
            gradeScaleText.textContent = grade
                ? 'Grade ' + grade + ' on the A (best) to F (worst) scale.'
                : 'No grade available for this label.';
        }
    }

    /** "a, b and c" style list joining for headline sentences. */
    function joinList(items) {
        if (items.length <= 1) return items.join('');
        return items.slice(0, -1).join(', ') + ' and ' + items[items.length - 1];
    }

    /**
     * Concise score-card explanation built only from detected values:
     * e.g. "High in saturated fat and calories, but a great source of
     * fibre. Enjoy a small portion occasionally."
     */
    function buildHeadlineSummary(n, grade) {
        const highs = [];
        const mediums = [];
        if (n.sat !== null) {
            if (n.sat > T.satHigh) highs.push('saturated fat');
            else if (n.sat > T.satMod) mediums.push('saturated fat');
        }
        if (n.sugars !== null) {
            if (n.sugars > T.sugarHigh) highs.push('sugars');
            else if (n.sugars > T.sugarMod) mediums.push('sugars');
        }
        if (n.salt !== null) {
            if (n.salt > T.saltHigh) highs.push('salt');
            else if (n.salt > T.saltMod) mediums.push('salt');
        }
        if (n.kcal !== null && n.kcal > T.kcalHigh) highs.push('calories');

        const positives = [];
        if (n.fiber !== null) {
            if (n.fiber > T.fiberExcellent) positives.push('a great source of fibre');
            else if (n.fiber > T.fiberGood) positives.push('a good source of fibre');
        }
        if (n.protein !== null) {
            if (n.protein > T.proteinExcellent) positives.push('a great source of protein');
            else if (n.protein > T.proteinGood) positives.push('a good source of protein');
        }

        const closing = GRADE_CLOSING[grade] || '';
        let lead = '';
        if (highs.length && positives.length) {
            lead = 'High in ' + joinList(highs) + ', but ' + joinList(positives) + '.';
        } else if (highs.length) {
            lead = 'High in ' + joinList(highs) + '.';
        } else if (mediums.length && positives.length) {
            lead = 'Moderately high in ' + joinList(mediums) + ', but ' + joinList(positives) + '.';
        } else if (mediums.length) {
            lead = 'Moderately high in ' + joinList(mediums) + '.';
        } else if (positives.length) {
            lead = joinList(positives).replace(/^a /, 'A ') +
                ' with no high values detected.';
        } else {
            lead = 'No high values were detected in the analysed nutrients.';
        }
        return (lead + ' ' + closing).trim();
    }

    /**
     * Section C insight cards. Returns neutral explanations when no insight
     * is supported by the detected values — never invents a positive.
     */
    function buildInsights(n) {
        const good = [];
        if (n.fiber !== null && n.fiber > T.fiberExcellent) {
            good.push('Excellent fibre (' + grams(n.fiber) + ') supports digestive health.');
        } else if (n.fiber !== null && n.fiber > T.fiberGood) {
            good.push('Good fibre content (' + grams(n.fiber) + ').');
        }
        if (n.protein !== null && n.protein > T.proteinExcellent) {
            good.push('Excellent protein source (' + grams(n.protein) + ').');
        } else if (n.protein !== null && n.protein > T.proteinGood) {
            good.push('Good protein source (' + grams(n.protein) + ').');
        }
        if (n.sugars !== null && n.sat !== null && n.salt !== null &&
            n.sugars <= T.sugarMod && n.sat <= T.satMod && n.salt <= T.saltMod) {
            good.push('Sugars, saturated fat and salt are all within the low range.');
        }

        const watch = [];
        NUTRIENT_ROWS.filter((r) => r.kind === 'low-good').forEach((row) => {
            const st = nutrientStatus(row, n[row.key]);
            if (st.label === 'High' || st.label === 'Medium') {
                watch.push(st.label + ' ' + row.label.toLowerCase());
            }
        });

        return {
            good: good.length
                ? good.join(' ')
                : 'No positive factor could be confirmed from the values detected on this label.',
            watch: watch.length
                ? watch.join(', ') + '.'
                : 'No high values were detected in the analysed nutrients.',
        };
    }

    /**
     * Section D — one concise, practical recommendation from the detected
     * values and documented thresholds. No medical claims.
     */
    function buildRecommendation(n, grade) {
        if (!grade) {
            return 'We couldn\u2019t read enough of this label to make a recommendation \u2014 try a clearer, straight-facing photo of the nutrition table.';
        }
        // Worst offender drives the wording (documented thresholds).
        const drivers = [];
        if (n.sat !== null && n.sat > T.satHigh) drivers.push(['saturated-fat', 3]);
        if (n.sugars !== null && n.sugars > T.sugarHigh) drivers.push(['sugar', 3]);
        if (n.salt !== null && n.salt > T.saltHigh) drivers.push(['salt', 3]);
        if (n.kcal !== null && n.kcal > T.kcalHigh) drivers.push(['calorie', 2]);
        if (n.sat !== null && n.sat > T.satMod) drivers.push(['saturated-fat', 2]);
        if (n.sugars !== null && n.sugars > T.sugarMod) drivers.push(['sugar', 2]);
        if (n.salt !== null && n.salt > T.saltMod) drivers.push(['salt', 2]);
        drivers.sort((a, b) => b[1] - a[1]);
        const top = drivers.length ? drivers[0][0] : null;

        if (['A', 'B'].includes(grade)) {
            return 'A balanced choice \u2014 suitable as part of your regular diet.';
        }
        if (grade === 'C') {
            return top
                ? 'Keep portions small, or pick a lower-' + top + ' alternative.'
                : 'Keep portions small, or compare with a similar product with better values.';
        }
        // D / F
        return top
            ? 'Consider a lower-' + top + ' alternative more often, and keep this product occasional.'
            : 'Consider a similar product with better nutrition values, and keep this product occasional.';
    }

    /** Build reason lines from the deterministic rule grader explanation. */
    function buildReasons(grading) {
        if (!grading.grade) return [{ text: INSUFFICIENT, marker: 'plain' }];
        const raw = (grading.explanation || '').trim();
        if (!raw || /^no significant/i.test(raw)) {
            return [{
                text: 'No significant positive or negative factors were detected from the available label information.',
                marker: 'plain',
            }];
        }
        return raw.split(';')
            .map((s) => s.trim().replace(/\.$/, '').replace(/\s*\(-?[\d.]+ pts\)\s*$/, ''))
            .filter(Boolean)
            .map((text) => {
                let marker = 'plain';
                if (/^(high|moderate|contains)/i.test(text)) marker = 'concern';
                else if (/^(excellent|good)/i.test(text)) marker = 'positive';
                return { text, marker };
            });
    }

    /** Diabetes suitability evaluation — cautious, informational, never diagnostic. */
    function evaluateDiabetes(n) {
        if (n.sugars === null && n.carbs === null) {
            return {
                status: 'Insufficient information',
                className: 'status-insufficient',
                text: 'Diabetes-related assessment cannot be determined from the available label information.'
            };
        }

        let facts;
        if (n.sugars !== null && n.carbs !== null) {
            facts = 'Contains ' + grams(n.sugars) + ' sugars and ' + grams(n.carbs) + ' carbohydrates per 100 g.';
        } else if (n.sugars !== null) {
            facts = 'Contains ' + grams(n.sugars) + ' sugars per 100 g (carbohydrate value was not detected on this label).';
        } else {
            facts = 'Contains ' + grams(n.carbs) + ' carbohydrates per 100 g (sugar value was not detected on this label).';
        }

        let status = 'May fit in moderation';
        let className = 'status-moderation';
        let guidance;

        if (n.sugars !== null && n.sugars > T.sugarHigh) {
            status = 'Use caution';
            className = 'status-caution';
            guidance = 'This is a high-sugar value by the project grading thresholds. People managing diabetes may want to consider portion size and lower-sugar alternatives.';
        } else if (n.sugars !== null && n.sugars > T.sugarMod) {
            status = 'May fit in moderation';
            className = 'status-moderation';
            guidance = 'People managing diabetes may want to consider portion size and lower-sugar alternatives.';
        } else {
            status = 'May fit in moderation';
            className = 'status-moderation';
            guidance = 'People managing diabetes may want to consider portion size and overall carbohydrate intake.';
        }

        return {
            status,
            className,
            text: facts + ' ' + guidance + ' Based on the available label information.'
        };
    }

    /** Heart-health suitability evaluation — cautious, informational, never diagnostic. */
    function evaluateHeartHealth(n) {
        if (n.sat === null && n.fat === null && n.salt === null) {
            return {
                status: 'Insufficient information',
                className: 'status-insufficient',
                text: 'Heart-health-related assessment cannot be determined from the available label information.'
            };
        }

        // Printed salt is screened; a sodium-derived estimate is disclosed but not screened.
        const saltEstimateNote = (n.salt === null && n.saltEstimated)
            ? ' Salt was not printed on the label; the estimated salt figure shown in the nutrition summary is derived from sodium and is not used for this screening.'
            : '';

        let status = 'Review nutritional values';
        let className = 'status-moderation';
        let text = '';

        if (n.sat !== null) {
            text = 'This product contains ' + grams(n.sat) + ' saturated fat per 100 g' +
                (n.salt !== null ? ' and ' + grams(n.salt) + ' salt per 100 g' : '') + '. ' + saltEstimateNote;
            if (n.sat > T.satHigh) {
                status = 'Compare alternatives';
                className = 'status-caution';
                text += 'People managing heart-related dietary restrictions may want to limit foods high in saturated fat and consider lower-saturated-fat alternatives.';
            } else if (n.sat > T.satMod) {
                status = 'Review nutritional values';
                className = 'status-moderation';
                text += 'People managing heart-related dietary restrictions may want to consider lower-saturated-fat alternatives.';
            } else {
                status = 'Review nutritional values';
                className = 'status-moderation';
                text += 'Saturated fat is within the moderate range of the project grading thresholds; people managing heart-related dietary restrictions may still want to consider portion size and overall diet.';
            }
        } else if (n.salt !== null) {
            text = 'This product contains ' + grams(n.salt) + ' salt per 100 g (saturated fat was not detected on this label). ';
            if (n.salt > T.saltHigh) {
                status = 'Compare alternatives';
                className = 'status-caution';
                text += 'People managing heart-related dietary restrictions may want to limit foods high in salt and consider lower-salt alternatives.';
            } else {
                status = 'Review nutritional values';
                className = 'status-moderation';
                text += 'People managing heart-related dietary restrictions may want to consider portion size and overall diet.';
            }
        } else {
            status = 'Review nutritional values';
            className = 'status-moderation';
            text = 'This product contains ' + grams(n.fat) + ' total fat per 100 g (saturated fat and salt were not detected on this label). '
                + saltEstimateNote + ' ';
            text += 'People managing heart-related dietary restrictions may want to consider lower-saturated-fat alternatives.';
        }

        return {
            status,
            className,
            text: text.trim() + ' Based on the available label information.'
        };
    }

    // ------------------------------------------------------------------
    // Accordions (Section E): keyboard- and screen-reader friendly.
    // State lives in the panel's visibility; aria-expanded mirrors it.
    // ------------------------------------------------------------------
    const ACCORDIONS = [
        ['diabetes-toggle', 'diabetes-panel'],
        ['heart-toggle', 'heart-panel'],
        ['ingredients-toggle', 'ingredients-panel'],
        ['methodology-toggle', 'methodology-panel'],
    ];

    function wireAccordions() {
        ACCORDIONS.forEach(([btnId, panelId]) => {
            const btn = document.getElementById(btnId);
            const panel = document.getElementById(panelId);
            if (!btn || !panel || typeof btn.addEventListener !== 'function') return;
            btn.addEventListener('click', () => {
                const open = panel.classList.contains('hidden');
                if (open) panel.classList.remove('hidden');
                else panel.classList.add('hidden');
                if (typeof btn.setAttribute === 'function') {
                    btn.setAttribute('aria-expanded', open ? 'true' : 'false');
                }
            });
        });
    }

    /** Reset the results dashboard to its pre-analysis state. */
    function resetDashboard() {
        if (gradeCircle) {
            gradeCircle.textContent = '\u2014';
            if (typeof gradeCircle.setAttribute === 'function') {
                gradeCircle.setAttribute('data-grade', '');
            }
        }
        if (healthScore) healthScore.textContent = 'Health score';
        if (gradeStatus) gradeStatus.textContent = 'Not enough information';
        if (gradeSummary) gradeSummary.textContent = '';
        if (gradeScale) gradeScale.innerHTML = '';
        if (gradeScaleText) gradeScaleText.textContent = '';
        if (nutrientRows) nutrientRows.innerHTML = '';
        if (insightGoodText) insightGoodText.textContent = '\u2014';
        if (insightWatchText) insightWatchText.textContent = '\u2014';
        if (recommendationText) recommendationText.textContent = '\u2014';
        if (incompleteState) incompleteState.classList.add('hidden');
        setText('salt-estimate-note', '');
        setText('diabetes-text', '\u2014');
        setText('heart-text', '\u2014');
        if (diabetesStatusPill) diabetesStatusPill.textContent = '\u2014';
        if (heartStatusPill) heartStatusPill.textContent = '\u2014';
        ACCORDIONS.forEach(([, panelId]) => {
            const panel = document.getElementById(panelId);
            if (panel) panel.classList.add('hidden');
        });
        ACCORDIONS.forEach(([btnId]) => {
            const btn = document.getElementById(btnId);
            if (btn && typeof btn.setAttribute === 'function') {
                btn.setAttribute('aria-expanded', 'false');
            }
        });
    }

    // Results-page accordions: click toggles the panel + aria-expanded.
    // (Called after ACCORDIONS is declared — const TDZ would break an
    // earlier call.)
    wireAccordions();

    /**
     * Technical details captured into a hidden debug panel + browser console
     * for developers and auditing — NEVER displayed in consumer UI.
     */
    function showTechnicalDetails(data, grading) {
        if (!techDetails) return;
        techDetails.innerHTML = '';
        const ocr = data.ocr || {};
        const pred = data.prediction || {};
        const cmp = data.comparison || {};
        const nut = data.nutrition || {};
        const lines = [
            'Rule score: ' + display(grading.score) + ' · status: ' + display(grading.status),
            'ML grade: ' + display(pred.grade) + ' · confidence: ' +
                display(typeof pred.confidence_percentage === 'number'
                    ? parseFloat(pred.confidence_percentage.toFixed(2)) : null, '%') +
                ' (' + display(pred.confidence_level) + ')',
            'ML probabilities: ' + JSON.stringify(pred.probabilities || {}),
            'Training label type: ' + display(pred.label_type) + ' · feature coverage: ' +
                display(pred.feature_coverage),
            'Rule vs ML: ' + display(cmp.message),
            'OCR confidence: ' + display(typeof ocr.confidence === 'number'
                ? parseFloat((ocr.confidence * 100).toFixed(1)) : null, '%') +
                ' · regions: ' + display(ocr.total_regions) +
                ' · preprocessing: ' + display(ocr.preprocessing_method) +
                ' · status: ' + display(ocr.status),
            'Nutrition extraction: ' + display(nut.extraction_status) +
                ' · coverage: ' + display(nut.extraction_coverage) +
                ' · confidence: ' + display(nut.extraction_confidence),
            'Raw OCR text: ' + (ocr.text || 'none'),
            'Cleaned OCR text: ' + (ocr.cleaned_text || 'none'),
        ];
        lines.forEach((line) => {
            const p = document.createElement('p');
            p.className = 'text-small';
            p.textContent = line;
            techDetails.appendChild(p);
        });
        if (console && console.debug) console.debug('FoodSense technical details', data);
    }

    // ------------------------------------------------------------------
    // Main Populate Function
    // ------------------------------------------------------------------
    function populateResults(data) {
        const grading = data.grading || {};
        const nut = data.nutrition || {};
        const ing = data.ingredients || {};
        const pred = data.prediction || {};
        const prod = data.product || {};

        if (resultFilename) {
            resultFilename.textContent = prod.image || (currentFile ? currentFile.name : 'Label Processed');
        }

        const num = (v) => (typeof v === 'number' && !Number.isNaN(v)) ? v : null;
        const n = {
            kcal: num(nut.energy_kcal),
            fat: num(nut.fat_g),
            sat: num(nut.saturated_fat_g),
            sugars: num(nut.sugars_g),
            carbs: num(nut.carbohydrates_g),
            protein: num(nut.protein_g),
            fiber: num(nut.fiber_g),
            salt: num(nut.salt_g),
            saltEstimated: nut.salt_is_estimated === true,
        };
        const presentCount = Object.values(n).filter((v) => typeof v === 'number').length;
        const grade = grading.grade || null;
        const insufficient = !grade || grading.status === 'insufficient_data';

        // --------------------------------------------------------------
        // A. Overall health score: circular badge, score, status headline,
        //    explanation from real values, and the A–F scale
        // --------------------------------------------------------------
        if (gradeCircle) {
            gradeCircle.textContent = grade || '\u2014';
            if (typeof gradeCircle.setAttribute === 'function') {
                gradeCircle.setAttribute('data-grade', grade || '');
            }
        }
        if (healthScore) {
            healthScore.textContent = (grade && typeof grading.score === 'number')
                ? 'Health score ' + grading.score + ' / 100'
                : 'Health score unavailable';
        }
        setText('grade-status',
            grade ? (GRADE_STATUS[grade] || 'Not enough information')
                  : 'Not enough information');
        setText('grade-summary',
            grade ? buildHeadlineSummary(n, grade) : INSUFFICIENT);
        buildGradeScale(grade);

        // Incomplete-analysis state: no nutrition values -> no health score
        if (incompleteState) {
            if (insufficient || presentCount === 0) incompleteState.classList.remove('hidden');
            else incompleteState.classList.add('hidden');
        }

        const aiNote = document.getElementById('ai-assisted-note');
        if (aiNote) {
            if (pred.status === 'completed' && pred.grade) {
                aiNote.classList.remove('hidden');
            } else {
                aiNote.classList.add('hidden');
            }
        }

        // --------------------------------------------------------------
        // B. What's in 100 g: nutrient rows with bars and status pills
        //    (missing values -> "Not detected", never zeros)
        // --------------------------------------------------------------
        buildNutrientRows(
            n,
            nut.salt_is_estimated
                ? { estimated: true, value: num(nut.salt_g_estimated) }
                : null
        );

        setText('salt-estimate-note',
            nut.salt_is_estimated
                ? 'Salt was not printed on the label; the salt figure shown is estimated from sodium (x2.5) and marked "Check value".'
                : '');

        // --------------------------------------------------------------
        // C. Good / Watch out insight cards (neutral text when unsupported)
        // --------------------------------------------------------------
        const insights = buildInsights(n);
        if (insightGoodText) insightGoodText.textContent = insights.good;
        if (insightWatchText) insightWatchText.textContent = insights.watch;

        // --------------------------------------------------------------
        // D. What should I do? — one concise, practical recommendation
        // --------------------------------------------------------------
        if (recommendationText) {
            recommendationText.textContent = buildRecommendation(n, grade);
        }

        // --------------------------------------------------------------
        // E. Accordions: diabetes / heart / ingredients & allergens /
        //    scoring methodology
        // --------------------------------------------------------------
        const diabEval = evaluateDiabetes(n);
        setText('diabetes-text', diabEval.text);
        if (diabetesStatusPill) {
            diabetesStatusPill.textContent = diabEval.status;
            diabetesStatusPill.className = `rs-accordion-status ${diabEval.className}`;
        }

        const heartEval = evaluateHeartHealth(n);
        setText('heart-text', heartEval.text);
        if (heartStatusPill) {
            heartStatusPill.textContent = heartEval.status;
            heartStatusPill.className = `rs-accordion-status ${heartEval.className}`;
        }

        const detected = Array.isArray(ing.detected) ? ing.detected : [];
        const eNumbers = Array.isArray(ing.e_numbers) ? ing.e_numbers : [];
        const additiveCats = Array.isArray(ing.additives) ? ing.additives : [];
        const allergens = Array.isArray(ing.allergens) ? ing.allergens : [];

        // Defence-in-depth: never render nutrition-panel rows as ingredients.
        // Genuine ingredient names do not embed numbers with units ("0.39mg")
        // or percentage values ("23%"); extracted panel fragments do.
        const looksLikeNutritionRow = (item) =>
            /\d\s*(kcal|kj|mg|µg|mcg|ug)\b/i.test(item) ||
            /\d+[.,]\d+\s*g\b/.test(item) ||
            /\b\d{1,3}\s*%/.test(item);
        const safeIngredients = detected.filter((d) => !looksLikeNutritionRow(d));

        if (safeIngredients.length) {
            setText('det-ingredients', safeIngredients.join(', '));
            if (eNumbers.length || additiveCats.length) {
                const parts = [eNumbers.join(', '), additiveCats.join(', ')].filter(Boolean);
                setText('det-additives-line', 'Additives detected: ' + parts.join(' — ') + '.');
            } else {
                setText('det-additives-line', 'No additives detected from the available label.');
            }
        } else {
            setText('det-ingredients',
                'Ingredient information could not be reliably extracted from this image.');
            setText('det-additives-line', '');
        }

        if (allergens.length) {
            setText('det-allergens', allergens.join(', '));
            setText('allergen-note', 'Always check the product packaging for allergen information.');
        } else if (['no_section', 'empty', 'section_empty'].includes(ing.status)) {
            // Nothing readable was extracted — this is NOT evidence of "no allergens".
            setText('det-allergens',
                'Insufficient information — no ingredient or allergen text could be read from this label.');
            setText('allergen-note',
                'This does not mean the product is allergen-free. Always check the physical packaging.');
        } else {
            // Ingredient text was read and simply contained no recognised allergen terms.
            setText('det-allergens', 'No allergen terms detected on this label.');
            setText('allergen-note',
                'This does not mean the product is allergen-free. Always check the physical packaging, including cross-contamination warnings.');
        }

        // This product's score drivers (rule grader explanation) — shown
        // inside the "How is this score calculated?" panel
        clearList(whyList);
        buildReasons(grading).forEach((r) => addListItem('why-list', r.text, r.marker));

        // Show filtered user-facing warnings
        showResultsWarnings(userFacingNotes(data));
        if (insufficient) {
            showWarning(
                "We couldn't read enough nutrition information from this image. " +
                'Please upload a clear photo of the nutrition facts panel.'
            );
        }

        // --------------------------------------------------------------
        // 10. Hidden Technical Details (Console & Debug Panel)
        // --------------------------------------------------------------
        showTechnicalDetails(data, grading);

        if (resultsSection) {
            resultsSection.classList.remove('hidden');
            resultsSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
    }

    // Auto-populate when ?demo=1 or ?sample=1 is provided in URL (for testing & demonstration)
    if (typeof window !== 'undefined' && window.location && window.location.search) {
        try {
            const urlParams = new URLSearchParams(window.location.search);
            if (urlParams.get('demo') === '1' || urlParams.get('sample') === '1') {
                populateResults({
                    success: true,
                    status: 'success',
                    message: 'Analysis completed.',
                    product: {
                        barcode: '3175680011480',
                        image: 'whole_grain_cereal_nutrition.jpg'
                    },
                    nutrition: {
                        energy_kcal: 215.0,
                        fat_g: 4.2,
                        saturated_fat_g: 0.8,
                        sugars_g: 6.5,
                        carbohydrates_g: 42.0,
                        protein_g: 8.5,
                        fiber_g: 6.2,
                        salt_g: 0.28,
                        salt_is_estimated: false
                    },
                    grading: {
                        grade: 'A',
                        score: 85,
                        status: 'completed',
                        explanation: 'Low saturated fat (0.8g); Excellent fiber source (6.2g); Good protein source (8.5g).'
                    },
                    prediction: {
                        grade: 'A',
                        status: 'completed'
                    },
                    ingredients: {
                        detected: ['Whole grain wheat flour', 'Oat flakes', 'Dietary prebiotic fiber', 'Sunflower oil', 'Sea salt', 'Barley malt extract'],
                        e_numbers: ['E300'],
                        additives: ['Antioxidant (ascorbic acid)'],
                        allergens: ['Wheat (Gluten)', 'Oats'],
                        additive_count: 1,
                        status: 'section_found'
                    },
                    comparison: {
                        rule_based_grade: 'A',
                        ml_grade: 'A',
                        agree: true
                    },
                    warnings: []
                });
                // Sample data must never be mistaken for a real analysis:
                // visibly label the demo render and the file-name pill.
                if (demoBanner) demoBanner.classList.remove('hidden');
                setText('result-filename', 'Demo data — not a real analysis');
            }
        } catch (e) {
            // Silently ignore URL param errors in non-browser or test environments
        }
    }

    // Expose for visual testing and inspection in browser environments
    if (typeof window !== 'undefined') {
        window.FoodSense = {
            populateResults,
            resetUI,
            handleFile
        };
    }
});
