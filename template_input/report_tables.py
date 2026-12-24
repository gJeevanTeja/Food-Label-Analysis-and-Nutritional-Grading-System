# -*- coding: utf-8 -*-
"""
report_tables.py — Tabular data specifications for FoodSense AI Report.
"""

TABLE_2_1 = {
    "num": "Table 2.1",
    "caption": "Summary of Key Literature in Automated Food Label Analysis and Nutritional Grading",
    "headers": ["Author(s) & Year", "Study Focus", "Methodology / Models", "Reported Metrics", "Primary Limitation", "FoodSense AI Differentiation"],
    "rows": [
        ["USDA ARS (2021)", "Label nutrient estimation from ingredient lists", "AdaBoost, Bayesian Ridge, Linear SVM, MLP", "MLP achieved R² ≈ 0.90 on carbohydrates", "Requires clean tabular databases; zero image/OCR processing", "Accepts unconstrained packaging photos; extracts raw text via PaddleOCR"],
        ["Zheng et al. (2024)", "Bilingual food label extraction (English-Arabic)", "Multimodal LLMs (GPT-4o, GPT-4V, Gemini)", "Strong semantic parsing on 294 label images", "Cloud API costs, high latency, dependency on external proprietary models", "Completely local CPU execution via lightweight OCR and deterministic regex"],
        ["Al-Badr et al. (2023)", "OCR engine comparison on grocery packaging", "Tesseract, EasyOCR, PaddleOCR", "PaddleOCR demonstrated superior boundary detection", "Focused strictly on text extraction without nutrition evaluation", "Integrates OCR directly into explainable grading and health advice engines"],
        ["Julia & Hercberg (2017)", "Nutri-Score Front-of-Pack Labeling", "Categorical points subtraction (A to E grades)", "Validated against epidemiological dietary cohorts", "Does not account for synthetic chemical additives; fixed black-box cutoffs", "Explicitly penalizes E-number additives; delivers transparent itemized reasoning"],
        ["Open Food Facts (2018)", "Crowdsourced global food composition database", "Barcode-indexed crowd cataloging", ">2 million packaged food products indexed", "Fails completely on unindexed, regional, or artisanal products", "Zero barcode dependency; reads packaging text directly on-device"]
    ]
}

TABLE_3_1 = {
    "num": "Table 3.1",
    "caption": "Supported Nutrients, Extraction Patterns, and Standardization Rules",
    "headers": ["Nutrient Field", "Keywords & Multilingual Terms", "Standard Unit", "Regex Look-Behind / Normalization", "Derived Rules"],
    "rows": [
        ["Energy", "energy, calories, energie, brennwert, kcal, kj", "kcal / kJ", "Converts kcal to kJ (×4.184) or kJ to kcal (/4.184)", "Standardized to 100g basis"],
        ["Total Fat", "total fat, fat, matières grasses, fett, grassi", "grams (g)", "Negative look-behind for 'm' to avoid 'mg' misreads", "Primary macronutrient"],
        ["Saturated Fat", "saturated fat, saturates, dont acides gras saturés", "grams (g)", "Captures nested sub-clauses under Total Fat", "Triggers high-risk cardiovascular alert if >5g"],
        ["Carbohydrates", "carbohydrate, carbohydrates, carbs, glucides, kohlenhydrate", "grams (g)", "Case-insensitive multilingual boundary match", "Primary glycemic parameter"],
        ["Sugars", "sugars, total sugars, dont sucres, zucker, zuccheri", "grams (g)", "Distinguishes total sugars from added sugars", "Triggers diabetes alert if >10g"],
        ["Dietary Fiber", "fiber, fibre, dietary fibre, fibres alimentaires, ballaststoffe", "grams (g)", "Captures optional French/German spellings", "Awards positive bonus points if >3g"],
        ["Protein", "protein, proteins, protéines, eiweiß, proteine", "grams (g)", "Case-insensitive boundary token matching", "Awards positive bonus points if >5g"],
        ["Salt", "salt, sel, salz, zout, sale", "grams (g)", "Strict look-behind to isolate from sodium milligrams", "Printed label value"],
        ["Sodium", "sodium, natrium", "milligrams (mg)", "Converts grams to milligrams (×1000) if printed in g", "Computes salt_g_estimated = sodium_mg × 0.0025"]
    ]
}

TABLE_3_2 = {
    "num": "Table 3.2",
    "caption": "Rule-Based Scoring Deduction and Addition Thresholds",
    "headers": ["Nutrient / Component", "Evaluation Criteria", "Score Impact", "Clinical / Nutritional Rationale"],
    "rows": [
        ["Sugars", "> 22.0 g per 100g", "-20 points", "Severe free-sugar concentration exceeding WHO daily limits"],
        ["Sugars", "> 10.0 g and <= 22.0 g per 100g", "-10 points", "Moderate added sugar concentration"],
        ["Saturated Fat", "> 5.0 g per 100g", "-20 points", "High atherogenic lipid concentration elevating LDL cholesterol"],
        ["Saturated Fat", "> 1.5 g and <= 5.0 g per 100g", "-5 points", "Moderate saturated lipid content"],
        ["Salt", "> 1.5 g per 100g", "-20 points", "Excessive sodium density directly elevating hypertension risk"],
        ["Salt", "> 0.3 g and <= 1.5 g per 100g", "-5 points", "Moderate sodium density"],
        ["Energy Density", "> 400.0 kcal per 100g", "-10 points", "Excessive caloric density associated with weight gain"],
        ["Chemical Additives", "Detected E-Numbers / Additives", "-2 pts / additive", "Penalizes ultra-processing (capped at maximum -10 points)"],
        ["Protein (Bonus)", "> 10.0 g per 100g", "+10 points", "High protein density promoting muscle maintenance and satiety"],
        ["Protein (Bonus)", "> 5.0 g and <= 10.0 g per 100g", "+5 points", "Moderate protein density"],
        ["Dietary Fiber (Bonus)", "> 6.0 g per 100g", "+10 points", "High dietary fiber improving microbiome health and glycemic stability"],
        ["Dietary Fiber (Bonus)", "> 3.0 g and <= 6.0 g per 100g", "+5 points", "Moderate dietary fiber"]
    ]
}

TABLE_3_3 = {
    "num": "Table 3.3",
    "caption": "Nutritional Score Boundaries, Health Assessments, and Grade Mapping Criteria",
    "headers": ["Final Clamped Score", "Assigned Grade", "Assessment Badge", "Visual Color Scheme", "Consumer Recommendation Guidance"],
    "rows": [
        ["80.0 to 100.0", "Grade A", "Healthy / Excellent", "Emerald Green (#10B981)", "Nutritious choice; highly suitable for regular dietary consumption."],
        ["65.0 to 79.9", "Grade B", "Good / Balanced", "Teal / Cyan (#06B6D4)", "Balanced profile; suitable for everyday dietary intake."],
        ["50.0 to 64.9", "Grade C", "Moderately Healthy", "Amber Yellow (#F59E0B)", "Consume occasionally; balance with lower-sugar and lower-fat items."],
        ["35.0 to 49.9", "Grade D", "Poor Nutritional Quality", "Tangerine Orange (#F97316)", "Limit portion size and frequency; watch sodium and saturated fat."],
        ["0.0 to 34.9", "Grade F", "Unhealthy / Highly Processed", "Crimson Red (#EF4444)", "High in negative nutrients; avoid frequent intake; choose healthier substitutes."]
    ]
}

TABLE_4_1 = {
    "num": "Table 4.1",
    "caption": "Hardware Requirements Specification",
    "headers": ["Hardware Component", "Minimum Specification", "Recommended Specification", "Project Execution Environment"],
    "rows": [
        ["Processor (CPU)", "Intel Core i5 (Quad-Core, 2.4 GHz) / AMD Ryzen 5", "Intel Core i7 / AMD Ryzen 7 (Octa-Core, 3.2 GHz+)", "Intel Core i7 x86-64 CPU (multi-threaded execution)"],
        ["System Memory (RAM)", "8 GB DDR4", "16 GB or 32 GB DDR4 / DDR5", "16 GB DDR4 RAM (allocating ~1.5 GB peak for PaddleOCR)"],
        ["Storage Space", "5 GB available SSD storage", "20 GB available NVMe SSD storage", "High-speed NVMe SSD (fast model checkpoint retrieval)"],
        ["Graphics Processing (GPU)", "Not required (CPU inference supported)", "NVIDIA GeForce RTX 3060+ (6 GB+ VRAM, CUDA 11.8+)", "CPU-only inference (verified for standard consumer host parity)"],
        ["Input / Camera Device", "Integrated 720p HD webcam", "12+ Megapixel Smartphone Camera with LED Flash", "High-resolution smartphone camera captures (JPEG/PNG)"]
    ]
}

TABLE_4_2 = {
    "num": "Table 4.2",
    "caption": "Software Requirements and Core Technology Stack",
    "headers": ["Software Layer / Library", "Version", "License", "Architectural Role in FoodSense AI"],
    "rows": [
        ["Python Programming Runtime", "3.11.8", "PSF License", "Core language execution environment for all services"],
        ["PaddlePaddle Deep Learning Engine", "3.0.0", "Apache 2.0", "Tensor computing framework underlying scene text recognition"],
        ["PaddleOCR Framework", "2.7.3", "Apache 2.0", "Industrial OCR pipeline: DBNet text detection and SVTR recognition"],
        ["OpenCV (opencv-python)", "4.9.0.80", "Apache 2.0", "Image decoding, EXIF rotation, dimension scaling, and CLAHE filtering"],
        ["Pillow (PIL)", "10.2.0", "HPND License", "Image format conversion and diagram rendering"],
        ["Scikit-learn", "1.4.1.post1", "BSD 3-Clause", "Machine learning pipelines, Random Forest, SVM, and SimpleImputer"],
        ["XGBoost", "2.0.3", "Apache 2.0", "Gradient boosted tree classifier evaluated in experimental comparison"],
        ["Pandas & NumPy", "2.2.1 / 1.26.4", "BSD 3-Clause", "Tabular dataset manipulation, feature arrays, and ratio computations"],
        ["Flask & Werkzeug", "3.0.2 / 3.0.1", "BSD 3-Clause", "Asynchronous HTTP web server, REST API routing, and file upload security"],
        ["Pytest Testing Suite", "8.1.1", "MIT License", "Automated backend unit and end-to-end regression test runner"],
        ["Node.js Environment", "v20.12.2", "MIT License", "Headless DOM test execution environment verifying client-side rendering"]
    ]
}

TABLE_4_3 = {
    "num": "Table 4.3",
    "caption": "Comprehensive Feature Schema (17 Features) for Machine Learning Classification",
    "headers": ["Index", "Feature Identifier", "Data Type", "Measurement Unit", "Imputation Strategy", "Domain Description"],
    "rows": [
        ["1", "energy_kj", "Float", "kJ / 100g", "Median (train-fitted)", "Total thermodynamic food energy content in kilojoules"],
        ["2", "energy_kcal", "Float", "kcal / 100g", "Median (train-fitted)", "Total food caloric density in kilocalories"],
        ["3", "fat_g", "Float", "g / 100g", "Median (train-fitted)", "Total lipid concentration per 100g"],
        ["4", "saturated_fat_g", "Float", "g / 100g", "Median (train-fitted)", "Saturated fatty acid concentration per 100g"],
        ["5", "carbohydrates_g", "Float", "g / 100g", "Median (train-fitted)", "Total digestible carbohydrate mass per 100g"],
        ["6", "sugars_g", "Float", "g / 100g", "Median (train-fitted)", "Simple mono- and disaccharide sugar content"],
        ["7", "fiber_g", "Float", "g / 100g", "Median (train-fitted)", "Non-digestible dietary fiber mass per 100g"],
        ["8", "protein_g", "Float", "g / 100g", "Median (train-fitted)", "Total crude protein content per 100g"],
        ["9", "salt_g", "Float", "g / 100g", "Median (train-fitted)", "Reported sodium chloride equivalent mass"],
        ["10", "sodium_mg", "Float", "mg / 100g", "Median (train-fitted)", "Extracted elemental sodium mass in milligrams"],
        ["11", "sugar_to_carb_ratio", "Float", "Ratio [0-1]", "Median (train-fitted)", "Ratio of sugars to total carbohydrates (`sugars / carbs`)"],
        ["12", "saturated_fat_ratio", "Float", "Ratio [0-1]", "Median (train-fitted)", "Ratio of saturated fats to total lipids (`sat_fat / fat`)"],
        ["13", "fat_to_energy_ratio", "Float", "Ratio [0-1]", "Median (train-fitted)", "Fraction of total calories supplied by fat (`fat × 9 / energy`)"],
        ["14", "protein_to_energy_ratio", "Float", "Ratio [0-1]", "Median (train-fitted)", "Fraction of total calories supplied by protein (`protein × 4 / energy`)"],
        ["15", "salt_level_category", "Integer", "Category [0-2]", "Median (train-fitted)", "FSA categorical sodium risk tier (0=Low, 1=Moderate, 2=High)"],
        ["16", "additive_count", "Integer", "Count", "Zero (default)", "Total quantity of identified chemical E-numbers"],
        ["17", "grade (Target)", "String", "Category [A-F]", "None (Target)", "Nutritional quality classification label (Target class)"]
    ]
}

TABLE_4_4 = {
    "num": "Table 4.4",
    "caption": "Flask API Route Specifications and HTTP Status Codes",
    "headers": ["Endpoint Path", "HTTP Method", "Payload Format", "Response Format", "HTTP Status Codes", "Functional Purpose"],
    "rows": [
        ["/", "GET", "None", "HTML5 Document", "200 OK", "Renders responsive consumer web interface"],
        ["/health", "GET", "None", "JSON", "200 OK", "Liveness and health-check monitoring probe"],
        ["/api/analyze-image", "POST", "multipart/form-data (`image`)", "JSON", "200 OK, 400 Bad Request, 413 Too Large, 422 Unprocessable, 500 Error", "End-to-end pipeline: Ingestion -> OCR -> Extraction -> Rules -> ML -> Guidance"],
        ["/api/analyze", "GET", "URL Query Parameters", "JSON", "200 OK, 400 Bad Request, 500 Error", "Direct feature-vector inference bypassing OCR"],
        ["/static/*", "GET", "Static assets", "CSS / JS / PNG", "200 OK, 304 Not Modified, 404 Not Found", "Serves style sheets, JavaScript bundles, and static UI assets"]
    ]
}

TABLE_5_1 = {
    "num": "Table 5.1",
    "caption": "Pytest Automated Functional Test Suite Execution Summary (36 Tests)",
    "headers": ["Test Suite Module", "Target Component", "Tests Executed", "Passed", "Failed", "Execution Time (s)", "Verification Focus"],
    "rows": [
        ["tests/test_end_to_end.py", "Full Vision & OCR Pipeline", "20", "20", "0", "945.2 s", "Real PaddleOCR execution across 10 retail food categories"],
        ["tests/test_nutrition_grader.py", "Rule-Based Grader", "2", "2", "0", "0.4 s", "Verification of boundary cutoffs and zero-score clamping"],
        ["tests/test_ocr_engine.py", "OCR Preprocessing & Regions", "3", "3", "0", "8.5 s", "CLAHE scaling, EXIF rotation, and fallback mechanisms"],
        ["tests/test_nutrition_extractor.py", "Regex & Stacked Parser", "4", "4", "0", "1.2 s", "Multilingual token matching, unit conversion, and salt estimation"],
        ["tests/test_ingredient_extractor.py", "Additive & Allergen Parser", "3", "3", "0", "0.8 s", "E-number pattern matching and allergen classification"],
        ["tests/test_ml_predictor.py", "Scikit-Learn ML Pipelines", "2", "2", "0", "4.1 s", "Model loading, median imputation, and probability output"],
        ["tests/test_api_routes.py", "Flask REST Endpoints", "2", "2", "0", "4.4 s", "Multipart upload validation and HTTP error response contracts"],
        ["Total Summary", "Entire Application", "36", "36", "0", "964.6 s", "100% Pass Rate across all unit and integration suites"]
    ]
}

TABLE_5_2 = {
    "num": "Table 5.2",
    "caption": "Headless DOM Frontend Interface Verification Suite (143 Checks)",
    "headers": ["Interface Component / Verification Domain", "Assertions", "Passed", "Failed", "Safety & Compliance Requirement"],
    "rows": [
        ["Overall Assessment & Letter Badge", "18", "18", "0", "Accurate letter grade rendering (A-F) and color class alignment"],
        ["Nutrition Facts Cards (8 Grid Cards)", "32", "32", "0", "Null nutrients render as 'N/A' (never '0'); salt estimate note rendered"],
        ["Medical Disclaimer & Non-Clinical Phrasing", "24", "24", "0", "Regex verified zero clinical diagnosis or medical treatment claims"],
        ["Explainable 'Why This Grade?' Panel", "20", "20", "0", "Itemized deduction reasons rendered with warning/checkmark icons"],
        ["Diabetes & Heart Health Guidance Cards", "16", "16", "0", "Conditional alerts rendered only when nutrient thresholds are exceeded"],
        ["Insufficient Data Warning Banners", "12", "12", "0", "Graceful warning banners rendered during partial or illegible OCR"],
        ["DOM Element Mapping & Reset Controls", "21", "21", "0", "Zero broken DOM element lookups; complete form reset functionality"],
        ["Total Suite Summary", "143", "143", "0", "100% Pass Rate (0 failed assertions across all DOM tests)"]
    ]
}

TABLE_5_3 = {
    "num": "Table 5.3",
    "caption": "Experimental Model Performance Comparison on the 20-Product OCR Benchmark Dataset",
    "headers": ["Machine Learning Model", "Test Accuracy", "Balanced Accuracy", "Macro Precision", "Macro Recall", "Macro F1-Score", "Weighted F1-Score", "Train-CV Accuracy"],
    "rows": [
        ["Support Vector Machine (SVM)", "0.6000 (3/5)", "0.5000", "0.2500", "0.3333", "0.2857", "0.5143", "n/a (not feasible)*"],
        ["Random Forest (Default)", "0.4000 (2/5)", "0.3333", "0.2222", "0.2222", "0.2222", "0.4000", "n/a (not feasible)*"],
        ["XGBoost Classifier", "0.4000 (2/5)", "0.3333", "0.1667", "0.1667", "0.1667", "0.4000", "n/a (not feasible)*"]
    ]
}

TABLE_5_4 = {
    "num": "Table 5.4",
    "caption": "Comprehensive Model Performance Comparison on the 520-Row Extended ML Dataset",
    "headers": ["Machine Learning Model", "Test Accuracy", "Balanced Accuracy", "Macro Precision", "Macro Recall", "Macro F1-Score", "Weighted F1-Score", "5-Fold Train-CV Accuracy"],
    "rows": [
        ["XGBoost (Tuned: depth=3, n=300, lr=0.1)", "0.7846 (102/130)", "0.7163", "0.7477", "0.7163", "0.7296", "0.7842", "0.8000 ± 0.0330"],
        ["Random Forest (Deployed Default)", "0.7538 (98/130)", "0.6711", "0.6555", "0.6711", "0.6584", "0.7492", "0.7795 ± 0.0666"],
        ["Support Vector Machine (RBF Kernel)", "0.7077 (92/130)", "0.6112", "0.6577", "0.6112", "0.6250", "0.7065", "0.7128 ± 0.0554"],
        ["Delta Margin (XGBoost − Random Forest)", "+0.0308 (+4 rows)", "+0.0452", "+0.0922", "+0.0452", "+0.0712", "+0.0350", "+0.0205"]
    ]
}

TABLE_5_5 = {
    "num": "Table 5.5",
    "caption": "Per-Class Evaluation Metrics (Precision, Recall, F1-Score, Support) on Extended Dataset",
    "headers": ["Grade Class", "Support (Test Rows)", "RF Precision", "RF Recall", "RF F1-Score", "XGB Precision", "XGB Recall", "XGB F1-Score", "SVM Precision", "SVM Recall", "SVM F1-Score"],
    "rows": [
        ["Grade A", "42", "0.8298", "0.9286", "0.8764", "0.9024", "0.8810", "0.8916", "0.8205", "0.7619", "0.7901"],
        ["Grade B", "49", "0.8000", "0.6531", "0.7191", "0.7647", "0.7959", "0.7800", "0.6923", "0.7347", "0.7129"],
        ["Grade C", "21", "0.6087", "0.6667", "0.6364", "0.6190", "0.6190", "0.6190", "0.5833", "0.6667", "0.6222"],
        ["Grade D", "14", "0.7059", "0.8571", "0.7742", "0.7857", "0.7857", "0.7857", "0.6923", "0.6429", "0.6667"],
        ["Grade F", "4", "0.3333", "0.2500", "0.2857", "0.6667", "0.5000", "0.5714", "0.5000", "0.2500", "0.3333"],
        ["Macro Average", "130", "0.6555", "0.6711", "0.6584", "0.7477", "0.7163", "0.7296", "0.6577", "0.6112", "0.6250"],
        ["Weighted Avg", "130", "0.7621", "0.7538", "0.7492", "0.7891", "0.7846", "0.7842", "0.7188", "0.7077", "0.7065"]
    ]
}

TABLE_7_1 = {
    "num": "Table 7.1",
    "caption": "Comprehensive Test Cases, Execution Conditions, and Verification Results",
    "headers": ["Test ID", "Target Subsystem", "Test Input / Precondition", "Expected Behavioral Outcome", "Actual Measured Output", "Status"],
    "rows": [
        ["TC-01", "Image Ingestion", "Upload valid JPEG image (2.4 MB)", "Accept image, assign UUID filename, save to app/uploads", "Image saved with UUID prefix; HTTP 200", "PASSED"],
        ["TC-02", "Image Ingestion", "Upload oversized image (12.5 MB)", "Reject upload; return HTTP 413 Request Entity Too Large", "HTTP 413 with user-friendly error message", "PASSED"],
        ["TC-03", "Image Ingestion", "Upload non-image text file (.txt)", "Reject upload; return HTTP 400 Bad Request", "HTTP 400 with invalid format alert", "PASSED"],
        ["TC-04", "EXIF Normalization", "Smartphone photo with EXIF Tag 6 (90° rot)", "Detect EXIF tag, rotate 90° counter-clockwise to upright", "Transposed array verified upright; text readable", "PASSED"],
        ["TC-05", "PaddleOCR Engine", "Standard flat packaging label image", "Detect text lines, extract strings with confidence >0.80", "59 text regions detected; mean confidence 0.8628", "PASSED"],
        ["TC-06", "PaddleOCR Engine", "Curved cylindrical can packaging image", "Apply document unwarping net, extract curvilinear lines", "Text line unwarped; successfully parsed", "PASSED"],
        ["TC-07", "Nutrition Extractor", "Standard vertical Nutrition Facts table", "Extract energy, fat, carbs, sugars, protein, sodium", "All 6 core fields parsed with correct units", "PASSED"],
        ["TC-08", "Nutrition Extractor", "Stacked-panel columnar table (Maggi label)", "Trigger stacked-panel fallback, map nutrient to next line", "Successfully mapped calories, fat, protein, sodium", "PASSED"],
        ["TC-09", "Nutrition Extractor", "French bilingual packaging ('protéines', 'sucres')", "Strip accents via NFKD; match French keyword variants", "Accurately extracted protein and sugars without error", "PASSED"],
        ["TC-10", "Additive Extractor", "Ingredients string containing 'E621, E102, E211'", "Extract E-numbers and category classifications", "Identified E621 (flavor enhancer), E102 (color), E211", "PASSED"],
        ["TC-11", "Allergen Extractor", "Ingredients string containing 'contains wheat, milk'", "Detect allergens; generate allergen alert flags", "Wheat and milk flags asserted; warning rendered", "PASSED"],
        ["TC-12", "Rule Grader", "Healthy product: low sugar (1g), high fiber (8g)", "Deduct 0, add 10 fiber bonus; score = 90 -> Grade A", "Score = 90; Grade A assigned with positive audit log", "PASSED"],
        ["TC-13", "Rule Grader", "Unhealthy product: high sugar (35g), high sat fat (12g)", "Deduct 20 sugar, 20 sat fat; score = 40 -> Grade D", "Score = 40; Grade D assigned with deduction log", "PASSED"],
        ["TC-14", "ML Predictor", "Extracted 16-dimensional feature vector", "Execute median imputation, predict grade via Random Forest", "Prediction returned with class probabilities", "PASSED"],
        ["TC-15", "Flask REST API", "POST /api/analyze-image with test packaging photo", "Execute full pipeline; return structured JSON payload in <3s", "Execution completed in 1.42s; HTTP 200 JSON", "PASSED"],
        ["TC-16", "Frontend UI", "Render results payload in browser DOM", "Display Grade Badge, Nutrition Cards, Health Advisories", "All 143 headless DOM checks passed", "PASSED"]
    ]
}
