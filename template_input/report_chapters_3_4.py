# -*- coding: utf-8 -*-
"""
report_chapters_3_4.py — Chapters 3 and 4 for FoodSense AI Report.
"""

CHAPTER_3 = {
    "title": "CHAPTER 3\nMETHODOLOGY",
    "sections": [
        {
            "id": "3.1",
            "title": "Proposed System",
            "paragraphs": [
                "FoodSense AI is architected as an automated, multi-stage vision-language pipeline that transforms unconstrained photographs of "
                "packaged food labels into structured nutritional intelligence, objective nutritional quality ratings, and tailored consumer health guidance. "
                "Unlike traditional barcode lookup systems that fail when encountering unregistered regional or artisanal products, FoodSense AI reads and "
                "comprehends packaging typography directly using local deep learning scene text recognition and linguistic parsing rules.",
                
                "The core engineering philosophy governing FoodSense AI emphasizes three cardinal tenets: (1) Total Explainability—ensuring that all "
                "nutritional grades are derived deterministically with an itemized, line-by-line audit trail showing exact mathematical deductions and bonuses; "
                "(2) Local Execution and Cost Independence—operating completely on local CPU/GPU compute without reliance on commercial cloud LLM APIs; "
                "and (3) Multi-Model Scientific Verification—supplementing heuristic grading logic with trained machine learning classifiers to assess "
                "statistical consistency across diverse grocery categories."
            ]
        },
        {
            "id": "3.2",
            "title": "System Workflow",
            "paragraphs": [
                "The operational workflow of FoodSense AI executes across ten sequential stages, as illustrated in the system architecture pipeline "
                "(Figure 3.1) and high-level workflow flowchart (Figure 3.2):",
                
                "Stage 1: Image Ingestion — The user uploads a packaged food label photograph via the web browser interface or submits an image payload "
                "to the REST API.\n\n"
                "Stage 2: Validation and EXIF Orientation Normalization — The image undergoes MIME verification, byte-size checking, and automatic orientation "
                "rotation based on embedded camera EXIF metadata.\n\n"
                "Stage 3: Adaptive Preprocessing — Dynamic dimensional scaling, grayscale conversion, and Contrast Limited Adaptive Histogram Equalization "
                "(CLAHE) are applied to optimize contrast between typography and packaging backgrounds.\n\n"
                "Stage 4: Deep Learning Scene Text Recognition — PaddleOCR processes the enhanced image with document unwarping and text-line orientation "
                "detection, producing oriented bounding boxes, text strings, and confidence scores.\n\n"
                "Stage 5: Text Cleaning and Normalization — Extracted tokens are normalized, extraneous non-alphabetic noise is filtered, and accented "
                "characters are stripped toplain ASCII to ensure robust multilingual matching.\n\n"
                "Stage 6: Information Extraction — Specialized regular expression engines parse macronutrients, micronutrients, metric units, European "
                "food additives (E-numbers), and common allergens, utilizing stacked-panel fallback heuristics for complex columnar tables.\n\n"
                "Stage 7: Feature Engineering — Extracted nutrients are standardized to a 100g/100ml basis and transformed into 17 numerical and categorical "
                "features, including nutrient densities and macronutrient ratios.\n\n"
                "Stage 8: Deterministic Rule-Based Grading — The primary grading engine evaluates nutrient concentrations against established public health "
                "thresholds, calculating deductions and additions from a baseline score of 80 to establish a 0–100 score and letter grade (A through F).\n\n"
                "Stage 9: Machine Learning Prediction — Operating in parallel, a trained machine learning pipeline predicts grade agreement and computes "
                "class probability distributions.\n\n"
                "Stage 10: Guidance Synthesis and Dashboard Presentation — The system synthesizes actionable health considerations (diabetes risk, "
                "hypertension warnings, allergen alerts) and serves structured JSON responses to the frontend dashboard for rich interactive rendering."
            ]
        },
        {
            "id": "3.3",
            "title": "Major Modules",
            "paragraphs": [
                "FoodSense AI is decomposed into eight cohesive, modular software packages located within the `src/` codebase hierarchy:",
                
                "1. `src.ocr.image_preprocessing`: Houses OpenCV image validation, dimension clamping, EXIF rotation correction, and CLAHE enhancement.\n\n"
                "2. `src.ocr.ocr_engine`: Encapsulates PaddleOCR initialization, bounding box inference, multi-pass preprocessing fallback strategies, "
                "and per-region confidence aggregation.\n\n"
                "3. `src.text_processing.clean_ocr_text`: Implements text normalization, punctuation spacing regularizations, and accent stripping.\n\n"
                "4. `src.analysis.nutrition_extractor`: Implements pattern-based macronutrient extraction, unit conversion, stacked-panel tabular parsing, "
                "and sodium-to-salt estimation.\n\n"
                "5. `src.analysis.ingredient_additive_extractor`: Implements E-number pattern scanning, European additive category matching, and allergen keyword detection.\n\n"
                "6. `src.ml.feature_schema`: Constructs standardized 17-dimensional feature vectors conforming to the machine learning training schema.\n\n"
                "7. `src.analysis.nutrition_grader`: Implements the deterministic rule-based nutritional scoring algorithm and explanation generator.\n\n"
                "8. `src.ml.predict_grade`: Orchestrates serialized machine learning model loading and inference (Random Forest, SVM, XGBoost) with median imputation."
            ]
        },
        {
            "id": "3.4",
            "title": "Image Upload and Preprocessing",
            "paragraphs": [
                "Real-world smartphone photography introduces extreme dimensional and geometric variability. Contemporary smartphone sensors produce "
                "images ranging from 12 to 50 megapixels (e.g., 3024×4032 pixels). Ingesting such massive images directly into deep learning OCR models "
                "causes severe latency and memory exhaustion on CPU environments without improving text legibility, because internal detection networks "
                "downscale images during feature extraction. Conversely, heavily cropped images (under 600 pixels) cause text character recognition failures.",
                
                "To resolve these discrepancies, the `image_preprocessing` module executes an adaptive scaling strategy: (1) if the longest image dimension "
                "exceeds 1600 pixels, it is downscaled using OpenCV's `INTER_AREA` interpolation, which preserves thin typography without aliasing artifacts; "
                "(2) if the shortest dimension falls below 600 pixels, the image is upscaled using bicubic interpolation capped at a 3.0× scale factor; "
                "(3) images within the 600–1600 pixel envelope remain at native resolution.",
                
                "Following spatial rescaling, the module checks for EXIF orientation metadata tags (commonly written by iOS and Android camera software). "
                "If orientation tags (such as Tag 6 for 90° clockwise rotation or Tag 8 for 90° counter-clockwise rotation) are present, the image array is "
                "transposed and flipped to restore true gravitational upright orientation before text detection. Finally, Contrast Limited Adaptive Histogram "
                "Equalization (CLAHE) with a tile grid size of 8×8 and contrast clip limit of 2.0 is applied to enhance faint typography printed on reflective surfaces."
            ]
        },
        {
            "id": "3.5",
            "title": "Optical Character Recognition",
            "paragraphs": [
                "Optical Character Recognition is executed via PaddleOCR, a high-efficiency deep learning OCR framework developed by Baidu. "
                "The engine operates as a multi-stage convolutional and recurrent neural pipeline:",
                
                "1. Text Detection (DBNet): Uses an enhanced ResNet/MobileNet backbone to generate probability and threshold maps, utilizing differentiable "
                "binarization to accurately extract polygon boundaries around curved, rotated, or closely packed text lines on food packaging.\n\n"
                "2. Directional Text-Line Orientation: Identifies inverted or 90-degree rotated text blocks and performs in-memory rectification.\n\n"
                "3. Document Unwarping: Employs geometric transformation nets to digitally flatten text wrapping around cylindrical cans and jars.\n\n"
                "4. Text Recognition (SVTR): Employs a vision transformer architecture to convert image slices into text strings with associated probability confidence scores.",
                
                "To ensure maximum extraction recall, the OCR engine incorporates an adaptive multi-pass fallback mechanism. If the initial pass over the "
                "CLAHE-enhanced image detects fewer than three text regions, the engine automatically retries recognition on the raw unenhanced image and a "
                "sharpened variant, selecting the result yielding the highest text region count and average confidence."
            ]
        },
        {
            "id": "3.6",
            "title": "OCR Text Cleaning",
            "paragraphs": [
                "Raw text output from OCR engines inevitably contains optical noise, stray punctuation, and formatting irregularities. "
                "The `clean_ocr_text` module normalizes text through a rigorous four-phase pipeline: (1) lowercase standardization; (2) whitespace collapse, "
                "converting arbitrary sequences of tabs, carriage returns, and spaces into single uniform spaces; (3) typographical punctuation spacing, "
                "inserting missing spaces after commas, colons, and semicolons (e.g., transforming 'fat:10g' to 'fat: 10g'); and (4) unicode diacritical mark "
                "normalization using NFKD decomposition (`unicodedata.normalize('NFKD', text)`), stripping combining accents so that French ('protéines', 'sucres') "
                "and German ('kohlenhydrate') labels are seamlessly mapped to plain ASCII representations without corrupting numerical data."
            ]
        },
        {
            "id": "3.7",
            "title": "Nutrition Information Extraction",
            "paragraphs": [
                "Extracting specific nutritional facts from cleaned OCR text requires resolving extreme syntactic diversity. The `nutrition_extractor` module "
                "implements a multi-strategy regular expression parser supporting eight core nutritional parameters: Energy, Total Fat, Saturated Fat, "
                "Total Carbohydrates, Sugars, Dietary Fiber, Protein, Salt, and Sodium.",
                
                "To prevent false positive unit associations, regular expressions incorporate strict negative look-behind assertions. For instance, gram patterns "
                "require that 'g' is not preceded by 'm', ensuring that '10 mg' of sodium is never erroneously extracted as 10 grams of fat. "
                "Unit conversions are strictly applied: energy in kilocalories is converted to kilojoules where necessary (1 kcal = 4.184 kJ), milligrams of "
                "sodium are tracked alongside printed salt, and estimated salt is derived via the standard physiological formula: salt_estimated = sodium_mg × 2.5 / 1000. "
                "Importantly, estimated salt is stored in a separate field (`salt_g_estimated`) and is never conflated with printed label values.",
                
                "For complex columnar tables where packaging designers place nutrient titles on one line and numbers in a separate parallel column "
                "(common in %GDA tables), the module implements a stacked-panel fallback parser (`_stacked_find`). The stacked parser locates the keyword "
                "and unit on line N and scans subsequent token lines (N+1 to N+3) for matching numerical sequences, ensuring high extraction recall on "
                "tabular packaging layouts such as noodle packets and biscuit cartons."
            ]
        },
        {
            "id": "3.8",
            "title": "Ingredient, Additive, and Allergen Extraction",
            "paragraphs": [
                "Beyond macro-nutrients, FoodSense AI screens packaging text for artificial additives and common allergens. The `ingredient_additive_extractor` "
                "module scans tokens using a compiled regular expression for European food additive codes: `r'\\be\\s*-?\\s*(\\d{3,4}[a-z]?)\\b'`. This pattern "
                "detects standard E-numbers such as E102 (Tartrazine), E211 (Sodium Benzoate), E621 (Monosodium Glutamate), and E951 (Aspartame), handling "
                "variations in spacing and hyphenation (e.g., 'E-621', 'E 621', 'e621').",
                
                "In parallel, the module maintains an inventory of functional additive category keywords (preservative, emulsifier, artificial sweetener, "
                "color, flavor enhancer, thickener, stabilizer) and cross-references an allergen taxonomy comprising 16 major regulatory allergens "
                "(milk, soy, wheat/gluten, peanuts, tree nuts, eggs, fish, shellfish, celery, mustard, sesame, lupin, and molluscs). If matched, allergen alerts "
                "are surfaced prominently in the user dashboard."
            ]
        },
        {
            "id": "3.9",
            "title": "Feature Engineering",
            "paragraphs": [
                "To prepare extracted nutritional data for machine learning classification, the `feature_schema` module constructs a standardized 17-dimensional "
                "numerical feature vector. In addition to raw nutrient quantities per 100g (energy_kj, energy_kcal, fat_g, saturated_fat_g, carbohydrates_g, "
                "sugars_g, fiber_g, protein_g, salt_g, sodium_mg), the system computes specialized non-linear domain ratios:",
                
                "1. Sugar-to-Carbohydrate Ratio: `sugars_g / carbohydrates_g` — quantifies the proportion of refined simple sugars within the carbohydrate matrix.\n\n"
                "2. Saturated-Fat-to-Total-Fat Ratio: `saturated_fat_g / fat_g` — measures lipid atherogenicity.\n\n"
                "3. Fat-to-Energy Ratio: `(fat_g * 9) / energy_kcal` — computes the percentage of caloric energy derived from fats.\n\n"
                "4. Protein-to-Energy Ratio: `(protein_g * 4) / energy_kcal` — measures protein density relative to overall caloric volume.\n\n"
                "5. Salt Level Category: Categorical risk encoding (Low: <=0.3g, Moderate: 0.3g-1.5g, High: >1.5g per 100g) conforming to FSA benchmarks.\n\n"
                "6. Additive Count: Total number of detected E-number codes and chemical additives."
            ]
        },
        {
            "id": "3.10",
            "title": "Rule-Based Nutritional Grading",
            "paragraphs": [
                "The primary evaluation metric in FoodSense AI is governed by a deterministic, fully explainable rule-based scoring algorithm. "
                "Unlike proprietary black-box algorithms, every point deduction and addition is mathematically bounded and transparently reported to the user.",
                
                "Scoring Mechanics: Every product begins with a neutral reference baseline score of 80 points. Deductions are subtracted for negative "
                "nutrients, and bonus additions are awarded for positive nutritional components:\n\n"
                "• Sugars: If sugars > 22.0g/100g, deduct 20 points (high sugar); elif sugars > 10.0g/100g, deduct 10 points (moderate sugar).\n\n"
                "• Saturated Fat: If saturated fat > 5.0g/100g, deduct 20 points (high sat fat); elif saturated fat > 1.5g/100g, deduct 5 points.\n\n"
                "• Salt: If salt > 1.5g/100g, deduct 20 points (high salt); elif salt > 0.3g/100g, deduct 5 points.\n\n"
                "• Energy Density: If energy > 400.0 kcal/100g, deduct 10 points (excessive caloric concentration).\n\n"
                "• Additives: Deduct 2 points per detected additive, up to a maximum deduction cap of 10 points.\n\n"
                "• Protein (Bonus): If protein > 10.0g/100g, add 10 points (excellent protein source); elif protein > 5.0g/100g, add 5 points.\n\n"
                "• Dietary Fiber (Bonus): If fiber > 6.0g/100g, add 10 points (excellent fiber source); elif fiber > 3.0g/100g, add 5 points.\n\n"
                "• Missing Nutrient Policy: Unreported nutrients receive 0 points (treated as neutral); the system never hallucinates values or penalizes missing data arbitrarily.\n\n"
                "The computed score is clamped strictly between 0 and 100 and mapped to letter grades: Grade A (Score >= 80, Excellent / Healthy); "
                "Grade B (65 <= Score < 80, Good / Moderate); Grade C (50 <= Score < 65, Fair / Consume Occasionally); Grade D (35 <= Score < 50, Poor / Limit Intake); "
                "and Grade F (Score < 35, Very Poor / Unhealthy)."
            ]
        },
        {
            "id": "3.11",
            "title": "Machine Learning-Based Grade Prediction",
            "paragraphs": [
                "To evaluate whether non-linear statistical classifiers can learn to approximate nutritional grading patterns across complex multi-nutrient "
                "feature spaces, FoodSense AI incorporates a supplementary machine learning classification subsystem. Three distinct algorithms were evaluated: "
                "Random Forest (RF), Support Vector Classification (SVC with RBF kernel), and eXtreme Gradient Boosting (XGBoost).",
                
                "Data Leakage Prevention: All feature preprocessing is encapsulated strictly within scikit-learn `Pipeline` objects. Missing values are "
                "imputed using `SimpleImputer(strategy='median')` fitted solely on training splits. Hyperparameter tuning (5-fold stratified cross-validation "
                "optimizing balanced accuracy) is executed exclusively on training folds. Class imbalance is mitigated using multiclass-safe inverse-frequency "
                "sample weighting during model fitting. In production, Random Forest is deployed as the robust default classifier (`models/food_grade_model.joblib`), "
                "with XGBoost supported as an optional experimental engine."
            ]
        },
        {
            "id": "3.12",
            "title": "Health Assessment and Recommendation Generation",
            "paragraphs": [
                "Raw nutritional grades are translated into actionable, plain-language consumer guidance through context-aware rule templates:\n\n"
                "• Diabetes Considerations: If extracted sugars > 10g or carbohydrates > 30g, the system displays a clear advisory highlighting the exact "
                "quantities and advising portion moderation for glycemic control. If data is absent, a cautious fallback is rendered stating that glycemic impact "
                "cannot be fully determined from the label.\n\n"
                "• Heart Health Considerations: If saturated fat > 1.5g or salt > 0.3g, warnings are surfaced regarding arterial and blood pressure management.\n\n"
                "• Dietary Recommendations: Actionable summaries (e.g., 'Suitable for regular consumption', 'Consume in moderation', 'Limit intake and seek "
                "lower-sodium alternatives') are paired with prominent disclaimers emphasizing the informational nature of the software."
            ]
        },
        {
            "id": "3.13",
            "title": "Flask API and Frontend Integration",
            "paragraphs": [
                "The application is integrated through a lightweight, asynchronous Flask REST API. The backend exposes two primary analytical endpoints: "
                "`POST /api/analyze-image` (multipart image upload triggering the complete end-to-end OCR and grading pipeline) and `GET /api/analyze` "
                "(direct feature-vector inference), alongside an administrative `GET /health` monitoring route. The frontend is implemented in responsive "
                "HTML5, CSS3, and JavaScript, employing asynchronous `fetch()` API calls to provide real-time upload progress, animated analysis loaders, "
                "and instantaneous result card rendering without full page reloads."
            ]
        },
        {
            "id": "3.14",
            "title": "Data Flow and Communication",
            "paragraphs": [
                "Data communication within FoodSense AI follows a clear, un-siloed architecture documented in Data Flow Diagrams (Figure 4.2). "
                "Uploaded binary image data is validated and stored in `app/uploads/` with secure UUID prefixes to prevent filename collisions. "
                "In-memory image arrays flow to PaddleOCR, returning structured dictionaries of bounding polygons, text, and confidences. "
                "Normalized text strings are parsed by regular expression modules into Python dictionaries, which are mapped into NumPy feature arrays "
                "for grading and machine learning inference. The final response is serialized into a standard JSON schema containing the rule-based grade, "
                "line-by-line reasons, nutrition summary cards, health advisories, and technical diagnostic telemetry."
            ]
        },
        {
            "id": "3.15",
            "title": "Summary",
            "paragraphs": [
                "This chapter articulated the comprehensive methodology of FoodSense AI. By harmonizing computer vision preprocessing, deep learning OCR, "
                "fault-tolerant linguistic parsing, deterministic explainable scoring rules, and statistical machine learning verification, FoodSense AI "
                "establishes a powerful, robust, and academically sound pipeline for automated food label analysis."
            ]
        }
    ]
}

CHAPTER_4 = {
    "title": "CHAPTER 4\nSYSTEM DESIGN AND IMPLEMENTATION",
    "sections": [
        {
            "id": "4.1",
            "title": "System Requirements",
            "paragraphs": [
                "Developing and deploying FoodSense AI requires a balanced specification of computing hardware and open-source software libraries. "
                "The engineering objective was to ensure the application executes efficiently on standard commercial off-the-shelf personal computers "
                "and standard cloud virtual machines without requiring specialized multi-GPU server infrastructure.",
                
                "Hardware Requirements: The minimum and recommended hardware specifications are summarized in Table 4.1. The system executes comfortably "
                "on modern multi-core x86-64 processors (Intel Core i5/i7 or AMD Ryzen 5/7) with 8 GB to 16 GB of system RAM. While PaddleOCR and Scikit-learn "
                "operate efficiently in CPU-only mode, optional CUDA-compatible NVIDIA GPUs accelerate deep learning OCR inference by approximately 3× to 4×.",
                
                "Software Requirements: The software stack is built entirely on Python 3.11, leveraging industrial-grade open-source libraries as detailed "
                "in Table 4.2. Key dependencies include PaddlePaddle and PaddleOCR for computer vision, OpenCV (`opencv-python`) and Pillow for image "
                "manipulation, Pandas and NumPy for numerical data processing, Scikit-learn and XGBoost for machine learning pipelines, and Flask with Werkzeug "
                "for backend REST API services."
            ]
        },
        {
            "id": "4.2",
            "title": "System Architecture",
            "paragraphs": [
                "FoodSense AI adopts a multi-tiered, modular software architecture designed according to principles of separation of concerns, "
                "loose coupling, and high cohesion. The system is conceptually organized into five distinct architectural layers:",
                
                "1. Presentation Layer: Client-side web interface built with vanilla HTML5, CSS3, and JavaScript (`app/templates/index.html`, `app/static/js/app.js`), "
                "providing drag-and-drop file upload, live visual previews, dynamic progress spinners, and responsive card-based results dashboards.\n\n"
                "2. Application & Routing Layer: Flask web server (`app/__init__.py`, `app/routes/analysis_routes.py`, `app/routes/health_routes.py`) "
                "managing HTTP request routing, CORS headers, upload payload limits (capped at 10 MB), and global JSON error formatting.\n\n"
                "3. Vision & Processing Layer: Computer vision modules (`src/ocr/image_preprocessing.py`, `src/ocr/ocr_engine.py`) orchestrating image "
                "orientation correction, CLAHE enhancement, and PaddleOCR text detection/recognition.\n\n"
                "4. Analytical & Grading Layer: NLP and heuristic engines (`src/analysis/nutrition_extractor.py`, `src/analysis/ingredient_additive_extractor.py`, "
                "`src/analysis/nutrition_grader.py`) performing regular expression extraction, stacked-panel parsing, additive matching, and deterministic scoring.\n\n"
                "5. Machine Learning Inference Layer: Serialized predictive pipelines (`src/ml/predict_grade.py`, `models/food_grade_model.joblib`, "
                "`models/xgboost_food_grade_model.joblib`) executing median imputation, feature scaling, and multi-class probability estimation."
            ]
        },
        {
            "id": "4.3",
            "title": "Architectural Components",
            "paragraphs": [
                "The interaction between architectural layers is managed through clean, well-defined function interfaces. When an image payload is received "
                "at the `/api/analyze-image` route, the routing handler delegates execution to the vision pipeline without exposing low-level OpenCV pointers "
                "or model tensors. Results are formatted into Python dictionary structures conforming to a strict JSON response schema, ensuring that any "
                "internal refactoring of OCR models or feature columns does not break client-side rendering contracts."
            ]
        },
        {
            "id": "4.4",
            "title": "Data Flow Diagram",
            "paragraphs": [
                "The system's operational data flow is formalized through Level 0 and Level 1 Data Flow Diagrams (Figure 4.2).",
                
                "At Level 0 (Context Level), the external Consumer/Client transmits a packaging image to FoodSense AI and receives back a comprehensive "
                "nutritional report containing letter grades, extracted macros, allergen warnings, and dietary advice.",
                
                "At Level 1 (Detailed Subsystem Flow), data progresses through six discrete processes: Process 1.0 (Image Ingestion & Validation) verifies "
                "the file payload and stores the sanitized image in Data Store D1 (`app/uploads/`); Process 2.0 (PaddleOCR Extraction) converts pixel matrices "
                "into oriented text regions; Process 3.0 (Text Cleaning & Normalization) strips diacritics and noise; Process 4.0 (Nutrient & Additive Parsing) "
                "extracts structured nutrient quantities; Process 5.0 (Feature Engineering & Grading Engine) reads rules and trained models from Data Store D2 "
                "(`models/`) to compute scores and predictions; and Process 6.0 (Health Synthesis & Presentation) serializes final JSON outputs for the client."
            ]
        },
        {
            "id": "4.5",
            "title": "Use-Case Diagram",
            "paragraphs": [
                "System functionality from an actor perspective is depicted in the UML Use Case Diagram (Figure 4.4). Two primary actors interact with the system: "
                "the Consumer / End User (accessing the web browser interface) and the System Administrator / API Client (interacting via programmatic REST calls). "
                "Core use cases encompass Upload Food Label Image, Validate Image & Normalize EXIF, Extract Text via PaddleOCR, Parse Nutrition Facts, "
                "Detect Additives & Allergens, Compute Rule-Based Grade, Predict ML Grade, View Health Advice, and Query REST Endpoints."
            ]
        },
        {
            "id": "4.6",
            "title": "Module Design",
            "paragraphs": [
                "The internal design of core processing modules adheres strictly to functional and defensive programming practices. The OCR engine "
                "initializes the heavy PaddleOCR neural network once at the Python module level during application bootstrap, eliminating the severe "
                "overhead of re-instantiating neural weights on each incoming HTTP request. Thread-safe execution locks ensure that concurrent uploads "
                "do not trigger memory corruption during underlying native C++ inference."
            ]
        },
        {
            "id": "4.7",
            "title": "Dataset and Data Preparation",
            "paragraphs": [
                "The empirical foundation of FoodSense AI comprises three distinct, carefully documented datasets:",
                
                "1. Raw Catalog Dataset (`data/raw/food_dataset.csv`): Comprises 500 validated food products distributed uniformly across 10 grocery "
                "categories (50 products per category): Beverages, Biscuits, Breakfast Cereals, Canned Foods, Chocolates, Dairy, Instant Noodles, "
                "Sauces & Condiments, Savory Snacks, and Sweet Spreads. Sourced from curated open nutritional databases, each record contains standardized "
                "concentrations per 100g for all core macro-nutrients.",
                
                "2. OCR Packaging Benchmark Dataset: Comprises 39 authentic photographic images of packaged food products captured under varied angles, "
                "distances, and retail lighting conditions. Processing these 39 images through the complete end-to-end PaddleOCR and extraction pipeline "
                "yielded a benchmark dataset of 20 unique products (`data/processed/ml_dataset.csv`) with full feature vectors.",
                
                "3. Extended Machine Learning Dataset (`data/processed/extended_ml_dataset.csv`): To train and evaluate supervised machine learning "
                "classifiers, an extended 520-row dataset was constructed by combining the 20 OCR-derived products with the 500 catalog items. "
                "Crucially, the ground truth target labels (`grade`) for the 500 catalog records were generated by applying the project's own deterministic "
                "rule-based grading algorithm. As emphasized throughout this thesis, these target labels represent rule-based pseudo-labels measuring "
                "classifier agreement with the project's heuristic logic, rather than independent laboratory truth."
            ]
        },
        {
            "id": "4.8",
            "title": "OCR Implementation",
            "paragraphs": [
                "The OCR pipeline is implemented in `src/ocr/ocr_engine.py`. PaddleOCR is configured with `use_doc_orientation_classify=True`, "
                "`use_doc_unwarping=True`, and `use_textline_orientation=True`. To balance execution speed and extraction precision on high-resolution "
                "smartphone captures, input dimensions are capped at 1200 pixels on the long side during the detection phase, reducing CPU inference time "
                "by approximately 30% without sacrificing text recognition quality on small 6-point label fonts."
            ]
        },
        {
            "id": "4.9",
            "title": "Nutrition Extraction Implementation",
            "paragraphs": [
                "Nutrition parsing is implemented in `src/analysis/nutrition_extractor.py` through compiled regular expression dictionaries. "
                "Each nutrient pattern employs robust case-insensitive boundary matching with support for English, French, German, Italian, and Spanish "
                "terminology. For example, carbohydrate extraction checks for 'carbohydrate', 'carbohydrates', 'carbs', 'glucides', and 'kohlenhydrate'. "
                "A dual-pass execution architecture evaluates patterns against original text first, retrying on an accent-stripped NFKD normalized copy "
                "if fields remain undetected. If columnar table structures are detected, the stacked-panel parser scans subsequent lines for matching numerical floats."
            ]
        },
        {
            "id": "4.10",
            "title": "Rule-Based Grading Algorithm",
            "paragraphs": [
                "The grading algorithm is implemented in `src/analysis/nutrition_grader.py`. It accepts the parsed nutrient dictionary, verifies field presence, "
                "and executes calibrated deductions and additions from the 80-point baseline. The algorithm maintains an internal array of explanation strings, "
                "recording the exact deduction magnitude and nutrient threshold that triggered each penalty (e.g., 'High saturated fat (6.3g > 5.0g): -20 pts'). "
                "The score is clamped via `max(0, min(100, score))` and converted to letter grades A through F. The explanation list is returned alongside "
                "the grade, providing complete mathematical auditability."
            ]
        },
        {
            "id": "4.11",
            "title": "Machine Learning Models",
            "paragraphs": [
                "Machine learning workflows are implemented using Scikit-learn and XGBoost in `src/ml/train_model.py` and `src/ml/evaluate_xgboost.py`. "
                "To prevent data leakage, `SimpleImputer(strategy='median')` is encapsulated inside each model's `Pipeline`. Three algorithms were trained:",
                
                "• Random Forest Classifier (Deployed Default): Configured with `n_estimators=100`, `random_state=42`, and `class_weight='balanced'`. "
                "Random Forest provides robust, ensemble-averaged decision boundaries that resist overfitting on modest tabular sample sizes.\n\n"
                "• Support Vector Classifier (SVM): Configured with an RBF kernel, `C=10.0`, `gamma=0.01`, and Platt-calibrated probability estimation.\n\n"
                "• eXtreme Gradient Boosting (XGBoost): Tuned via 5-fold stratified GridSearchCV on the training split, establishing optimal hyperparameters: "
                "`max_depth=3`, `n_estimators=300`, and `learning_rate=0.1`, utilizing inverse-frequency sample weights to handle severe class imbalance."
            ]
        },
        {
            "id": "4.12",
            "title": "Flask API Design",
            "paragraphs": [
                "The Flask API architecture adheres strictly to RESTful conventions. Route specifications, HTTP methods, and status codes are summarized "
                "in Table 4.4. The primary endpoint, `POST /api/analyze-image`, accepts multipart/form-data payloads. The API enforces strict error boundaries: "
                "unhandled Python exceptions are trapped and logged server-side via `app.logger.exception()`, returning clean, structured JSON error objects "
                "with appropriate HTTP status codes (400 for bad payloads, 413 for oversized files, 422 for unprocessable image content, and 500 for internal errors), "
                "guaranteeing that raw Python stack traces are never leaked to external clients."
            ]
        },
        {
            "id": "4.13",
            "title": "Frontend Design",
            "paragraphs": [
                "The frontend interface is engineered using semantic HTML5, modern vanilla CSS3, and modular JavaScript (`app/static/js/app.js`). "
                "Designed with a clean, medical-grade aesthetic, the UI features an intuitive drag-and-drop file upload zone, live thumbnail previews, "
                "and asynchronous upload handling. Analysis results are presented via modular card widgets: (1) a prominent Grade Badge displaying the letter grade "
                "and color-coded health assessment; (2) an 8-card Nutrition Summary grid displaying detected quantities (rendering 'N/A' rather than deceptive '0' "
                "when nutrients are missing); (3) an Explainable 'Why This Grade?' accordion detailing specific deductions; (4) Diabetes and Heart Health "
                "advisory cards; and (5) a collapsible Technical Telemetry drawer for developers inspecting OCR confidence, bounding boxes, and ML probabilities."
            ]
        },
        {
            "id": "4.14",
            "title": "Database or File-Based Data Storage, as Actually Implemented",
            "paragraphs": [
                "In strict adherence to technical honesty, the data storage architecture in the current production implementation of FoodSense AI is "
                "file-based rather than relational database-backed. While an empty SQLite database scaffold exists in `src/database/database.py` for future "
                "user account persistence, the active system relies on structured filesystem storage: (1) reference catalog items and OCR feature sets are "
                "stored as version-controlled CSV files in `data/raw/` and `data/processed/`; (2) incoming uploaded packaging images are temporarily persisted "
                "in `app/uploads/` using UUID4-prefixed sanitized filenames; and (3) trained machine learning models are serialized as binary `.joblib` artifacts "
                "in `models/`. This file-based design minimizes external database daemon dependencies and simplifies deployment across diverse environments."
            ]
        },
        {
            "id": "4.15",
            "title": "Error Handling and Missing-Data Management",
            "paragraphs": [
                "FoodSense AI incorporates robust defensive mechanisms to handle real-world data corruption and partial packaging visibility. "
                "If an uploaded image contains no legible text or yields zero nutritional matches, the extraction engine returns `extraction_status: 'insufficient_data'`. "
                "Rather than crashing or guessing values, the system gracefully renders an 'N/A' grade, suppresses ML predictions, and alerts the user that "
                "packaging typography was insufficient for a valid assessment. In the machine learning pipeline, missing nutrient features are imputed using "
                "training-set medians, and ML inference is only attempted if at least three core macronutrients are successfully extracted from the label."
            ]
        },
        {
            "id": "4.16",
            "title": "Security and Privacy Considerations",
            "paragraphs": [
                "System security and user privacy were paramount considerations during architectural design: (1) Uploaded filenames are sanitized via Werkzeug's "
                "`secure_filename()` to prevent directory traversal attacks; (2) Upload payload sizes are strictly capped at 10 MB via `MAX_CONTENT_LENGTH` "
                "to prevent denial-of-service memory exhaustion; (3) File extension whitelisting restricts uploads to valid image formats (JPEG, PNG, WebP); "
                "(4) Client uploads are processed locally without transmission to third-party advertising or analytics networks; and (5) Uploaded images "
                "contain no personally identifiable information (PII) and can be purged automatically via scheduled maintenance scripts."
            ]
        },
        {
            "id": "4.17",
            "title": "Summary",
            "paragraphs": [
                "This chapter presented the detailed system design, architectural patterns, and concrete implementation mechanics of FoodSense AI. "
                "The modular separation between computer vision preprocessing, deep learning OCR, linguistic regex parsing, deterministic rule-based grading, "
                "and machine learning classification provides a scalable, fault-tolerant, and secure platform for automated food label analysis."
            ]
        }
    ]
}
