# -*- coding: utf-8 -*-
"""
report_chapters_1_2.py — Chapters 1 and 2 for FoodSense AI Report.
"""

CHAPTER_1 = {
    "title": "CHAPTER 1\nINTRODUCTION",
    "sections": [
        {
            "id": "1.1",
            "title": "Background and Introduction",
            "paragraphs": [
                "Over the past three decades, the global food supply has undergone an unprecedented transformation characterized "
                "by the industrial mass production and widespread market penetration of ultra-processed packaged food products. "
                "In both developed and rapidly emerging economies, dietary patterns have transitioned from traditional, minimally "
                "processed meals toward convenient, shelf-stable, commercially pre-packaged convenience foods. While packaged goods "
                "provide indisputable benefits regarding extended shelf life, microbial safety, convenient transport, and rapid preparation, "
                "their excessive consumption is intimately associated with the global epidemic of non-communicable lifestyle diseases (NCDs), "
                "including type 2 diabetes mellitus, cardiovascular ailments, hypertension, arterial sclerosis, and metabolic obesity.",
                
                "Epidemiological studies published by the World Health Organization (WHO) and leading international nutritional bodies "
                "consistently underscore that excessive dietary intake of free sugars, saturated fatty acids, and sodium, paired with inadequate "
                "consumption of dietary fiber and essential proteins, constitutes the primary dietary driver of preventable chronic mortality. "
                "To empower consumers to make informed dietary choices, regulatory bodies worldwide—such as the Food and Drug Administration (FDA) "
                "in the United States, the European Food Safety Authority (EFSA), and the Food Safety and Standards Authority of India (FSSAI)—have "
                "mandated standardized nutritional declaration panels on commercial packaged goods.",
                
                "However, empirical consumer research repeatedly reveals an alarming paradox: although statutory Nutrition Facts tables and "
                "ingredient declarations are present on almost all packaged items, the vast majority of shoppers are unable to interpret them "
                "effectively during routine purchasing situations. Front-of-pack surfaces are dominated by visually alluring graphic designs "
                "and promotional health marketing slogans such as 'Zero Trans Fat', 'Rich in Multigrains', or 'Immunity Booster'. In contrast, "
                "the mandatory nutritional declaration is routinely relegated to the back or side panels, printed in minute typographical fonts "
                "ranging from 6 to 8 points, compressed into dense matrices, and formulated using obscure metrics (such as varying per-portion "
                "sizes rather than standardized 100-gram bases). Consequently, everyday consumers experience severe cognitive overload and are "
                "frequently misled into purchasing nutritionally detrimental products under the illusion of healthiness.",
                
                "To bridge this critical nutritional literacy gap, computer vision, optical character recognition (OCR), and machine learning (ML) "
                "offer transformative opportunities. By automating the visual ingestion of complex packaging labels, normalizing heterogeneous "
                "textual data, calculating objective nutritional quality indices, and delivering immediate, transparent, consumer-friendly dietary "
                "guidance, intelligent software systems can democratize nutritional awareness at the point of purchase. This project, entitled "
                "FoodSense AI, is engineered to realize this objective by presenting a robust, fully automated, explainable vision-language "
                "pipeline tailored for real-world packaged food evaluation."
            ]
        },
        {
            "id": "1.2",
            "title": "Problem Definition",
            "paragraphs": [
                "Interpreting packaged food labels through automated computing systems poses an array of intricate vision, natural language, "
                "and domain-specific computational challenges. When everyday consumers photograph food packaging using mobile smartphones, "
                "the resulting images suffer from severe physical and optical distortions. Packaging substrates are rarely flat; they comprise "
                "cylindrical cans, flexible curved plastic pouches, reflective metallic foils, crinkled cellophane wraps, and hexagonal boxes. "
                "Ambient supermarket lighting introduces extreme specular glare, harsh reflections, uneven illumination, motion blur, and perspective skew.",
                
                "Beyond optical acquisition hurdles, the typographical structure of food labels exhibits extreme variability. Unlike standardized "
                "office documents or academic publications, nutritional panels lack a universal typographic layout. Some manufacturers employ vertical "
                "grid tables with clear bounding lines; others employ borderless columnar layouts, multi-column bilingual panels (such as French-English "
                "or Arabic-English), or stacked textual phrases where nutrient names appear on one line and numerical values appear several lines below. "
                "Moreover, numerical measurements intermix diverse metric units (grams, milligrams, micrograms, kilocalories, kilojoules) and abbreviations, "
                "accompanied by complex chemical identifiers, proprietary additive names, and numerical European food additive codes (E-numbers).",
                
                "Existing commercial mobile applications fail to address these challenges comprehensively. Most existing solutions (such as barcode-driven "
                "scanners) rely entirely on pre-indexed commercial databases. When a consumer scans an unindexed regional product, an artisanal brand, or an "
                "imported package lacking a local barcode registration, barcode applications fail completely. Conversely, generic large language model (LLM) "
                "cloud APIs require expensive per-query subscriptions, high network bandwidth, and exhibit unpredictable latency and occasional hallucinations. "
                "Furthermore, proprietary scoring systems often operate as black boxes, concealing their arithmetic deductions and leaving consumers unable to "
                "comprehend why a specific product received an unfavorable score.",
                
                "Therefore, the formal problem addressed in this project is defined as: To design, implement, and evaluate an automated, end-to-end, "
                "locally deployable vision-language system that ingests unconstrained, consumer-captured food packaging images, performs robust deep learning "
                "OCR to extract tabular and unstructured nutritional text, cleans and normalizes multi-lingual tokens, reliably parses macro-nutrients and "
                "food additives, applies a transparent, deterministic rule-based nutritional grading algorithm (A through F) with complete explainability, "
                "validates classification consistency via surrogate machine learning models, and presents consumer-friendly dietary recommendations through "
                "an accessible web application interface."
            ]
        },
        {
            "id": "1.3",
            "title": "Motivation",
            "paragraphs": [
                "The motivation driving the development of FoodSense AI originates from a convergence of public health imperatives, consumer advocacy "
                "needs, and technological opportunities in applied computer vision and data science.",
                
                "From a public health standpoint, the alarming escalation of diet-related chronic conditions across India and globally demands proactive "
                "preventative interventions. Managing pre-diabetes, clinical diabetes, hypertension, dyslipidemia, and renal disorders requires constant, "
                "vigilant monitoring of sugar, saturated fat, and sodium intake. However, expecting ordinary citizens to memorize intricate recommended "
                "daily allowance (RDA) percentages, perform real-time mental arithmetic to convert milligrams of sodium into grams of salt, or decode "
                "whether 'maltodextrin', 'high-fructose corn syrup', or 'invert sugar syrup' constitutes added sugar is wholly unrealistic. An automated "
                "tool that instantly parses these attributes and highlights specific considerations for diabetic and hypertensive individuals has the "
                "potential to prevent significant cumulative dietary harm.",
                
                "From an engineering perspective, modern open-source deep learning frameworks have matured to a level where practical, highly accurate "
                "OCR and machine learning inference can be executed locally without exorbitant cloud computing costs. PaddleOCR provides lightweight, "
                "industrial-grade text detection and recognition models capable of operating efficiently on standard CPU architectures. By synthesizing "
                "robust computer vision pipelines with explainable heuristic grading rules and trained statistical classifiers, we can deliver an "
                "independent, non-commercial, fully transparent utility that champions consumer rights and promotes nutritional transparency."
            ]
        },
        {
            "id": "1.4",
            "title": "Objectives of the Project",
            "paragraphs": [
                "The primary engineering and scientific objectives established for the FoodSense AI project encompass:",
                
                "1. Automated Image Ingestion and Preprocessing: To construct a robust image processing pipeline utilizing OpenCV to validate upload "
                "integrity, normalize EXIF orientation tags from mobile smartphone cameras, dynamically rescale images (downscaling excessive multi-megapixel "
                "photos while upscaling low-resolution crops), apply contrast-limited adaptive histogram equalization (CLAHE), and suppress ambient noise.\n\n"
                "2. Deep Learning Scene Text Recognition: To implement an adaptive OCR pipeline utilizing PaddleOCR with document unwarping, text-line "
                "orientation detection, and confidence scoring, capable of extracting textual regions from distorted, reflective, and curvilinear packaging.\n\n"
                "3. Multilingual and Stacked-Table Text Parsing: To develop a fault-tolerant text normalization and regular expression extraction engine "
                "that standardizes metric units, strips diacritical marks (e.g., converting French/Spanish accented vowels to plain ASCII for cross-lingual "
                "matching), and resolves stacked-panel columnar tables where nutrient names and values occupy disjoint lines.\n\n"
                "4. Additive Screening and Allergen Detection: To build automated pattern matching modules for detecting European food additive codes "
                "(E-numbers), regulatory additive functional categories (emulsifiers, artificial sweeteners, preservatives, colorings), and common food "
                "allergens (gluten, milk, soy, nuts, shellfish, mustard).\n\n"
                "5. Transparent Deterministic Rule-Based Grading: To formulate and implement a fully explainable nutritional grading methodology that "
                "initiates from a neutral baseline of 80 points, executes calibrated deductions for negative nutrients (sugars, saturated fats, salt, "
                "calories, and chemical additives), applies bonuses for positive nutrients (protein and dietary fiber), clamps scores between 0 and 100, "
                "and maps results to intuitive letter grades (A, B, C, D, F) supported by an itemized, line-by-line audit trail.\n\n"
                "6. Machine Learning Grade Classification and Comparison: To engineer 17 standardized nutritional features and train supervised machine "
                "learning classifiers (Random Forest as default, Support Vector Machines, and eXtreme Gradient Boosting) using median-imputation leakage-free "
                "pipelines, evaluating cross-validation performance and agreement metrics against held-out test data.\n\n"
                "7. Responsive Web Application and REST API: To design and deploy an asynchronous Flask backend serving RESTful API endpoints alongside an "
                "intuitive, responsive web interface that presents consumer-friendly nutrition cards, diabetes and cardiovascular health considerations, "
                "dietary advice, and detailed technical inspection panels."
            ]
        },
        {
            "id": "1.5",
            "title": "Scope of the Project",
            "paragraphs": [
                "The functional scope of FoodSense AI encompasses consumer packaged food products belonging to ten diverse grocery categories: "
                "beverages, biscuits and baked snacks, breakfast cereals, canned foods, chocolates and confectionery, dairy items, instant noodles, "
                "packaged sauces and condiments, savory chips/snacks, and sweet spreads. The system is designed to handle common retail packaging "
                "formats including cardboard boxes, plastic wrappers, tin cans, pouches, and glass jars.",
                
                "The analytical scope targets mandatory macro-nutritional parameters: Energy (in both kcal and kJ), Total Fat, Saturated Fatty Acids, "
                "Total Carbohydrates, Sugars, Dietary Fiber, Protein, Salt, and Sodium. The additive extraction scope covers regulatory European "
                "E-number ranges (E100–E1520) and major functional additive classifications. The output scope provides a dual evaluation comprising "
                "the primary deterministic rule-based letter grade (A through F) with an explainable deduction list, supplementary machine learning "
                "probability outputs, specialized diabetes-related warnings, heart-health considerations, and actionable moderation recommendations."
            ]
        },
        {
            "id": "1.6",
            "title": "Limitations",
            "paragraphs": [
                "To maintain academic integrity and transparent scientific communication, the operational limitations of FoodSense AI are explicitly documented:",
                
                "1. Non-Medical and Non-Clinical Nature: FoodSense AI is exclusively an educational and informational food literacy tool. It does NOT "
                "provide clinical nutritional therapy, medical diagnosis, or personalized prescription diets. Individuals with medical conditions must consult "
                "qualified healthcare practitioners.\n\n"
                "2. Physical Image Capture Degradation: The system relies strictly on optical label legibility. Severe motion blur, heavy physical creasing, "
                "torn labels, extreme specular reflections obscuring typography, or photographic resolutions below 600 pixels across the text line will impair OCR accuracy.\n\n"
                "3. Single-Image Viewport Restriction: The current implementation processes single 2D image uploads. On cylindrical packages where ingredients "
                "and nutritional tables wrap entirely around opposite sides of the container, capturing both sections in a single photograph is physically impossible, "
                "necessitating separate captures or prioritizing the primary nutrition facts panel.\n\n"
                "4. Nature of Extended ML Dataset Labels: As detailed in Chapter 5, the extended machine learning dataset utilizes 500 catalog records "
                "whose target grade labels were generated using the project's own rule-based grading algorithm (pseudo-labels). Consequently, ML accuracy "
                "metrics quantify statistical agreement with the project's heuristic logic rather than independent laboratory nutritional truth.\n\n"
                "5. Small OCR Empirical Dataset: The empirical benchmark dataset derived from end-to-end OCR processing consists of 20 verified unique products "
                "(tested across 39 images). While sufficient for functional pipeline validation, it is too constrained to establish generalized statistical learning claims."
            ]
        },
        {
            "id": "1.7",
            "title": "Organization of the Report",
            "paragraphs": [
                "The remainder of this major project report is systematically organized as follows:",
                
                "• Chapter 2 — Literature Survey: Synthesizes existing scholarly research on optical character recognition for packaging, machine learning "
                "applications in nutrient estimation, front-of-pack nutritional labeling systems (Nutri-Score, FSA traffic lights), comparative commercial "
                "systems, and the specific research gaps addressed by FoodSense AI.\n\n"
                "• Chapter 3 — Methodology: Details the complete mathematical and conceptual workflow of FoodSense AI, including image validation, "
                "preprocessing, PaddleOCR text extraction, regex parsing, feature engineering, deterministic scoring mechanics, machine learning training "
                "protocols, and health recommendation synthesis.\n\n"
                "• Chapter 4 — System Design and Implementation: Outlines system requirements, architectural patterns, Data Flow Diagrams (DFD Level 0 and 1), "
                "UML use cases, module implementations, dataset compilation, Flask REST API endpoints, web frontend interfaces, and file-based data management.\n\n"
                "• Chapter 5 — Results, Testing, and Discussion: Presents empirical experimental findings, functional automated testing outcomes (36 pytest "
                "suites, 143 DOM checks), detailed OCR extraction benchmarks, comparative model performance (Random Forest vs. SVM vs. XGBoost), confusion "
                "matrices, interface walkthroughs, and honest discussions of scientific limitations.\n\n"
                "• Chapter 6 — Conclusion and Future Scope: Concludes the research report by summarizing achieved milestones, core engineering contributions, "
                "and concrete future directions including mobile on-device deployment and multilingual label expansion.\n\n"
                "• Chapter 7 — Appendices: Furnishes supplemental technical artifacts, including dataset schemas, complete software and hardware specifications, "
                "API contract definitions, sample raw inputs/outputs, algorithmic pseudocode listings, and comprehensive functional test logs.\n\n"
                "• References: Compiles comprehensive academic citations, research papers, and technical documentation conforming to professional academic standards."
            ]
        }
    ]
}

CHAPTER_2 = {
    "title": "CHAPTER 2\nLITERATURE SURVEY",
    "sections": [
        {
            "id": "2.1",
            "title": "Introduction",
            "paragraphs": [
                "Automated dietary assessment and intelligent food label analysis represent an active intersection of computer vision, "
                "natural language processing, and public health informatics. Over the past decade, academic researchers and commercial developers "
                "have explored diverse technological paradigms to address the challenge of decoding nutritional packaging information. "
                "This literature survey critically reviews relevant state-of-the-art research spanning optical character recognition on retail "
                "packaging, machine learning models for nutrient prediction, regulatory front-of-pack nutrition labeling systems, and commercial "
                "food analysis platforms, concluding with an explicit formulation of the research gap that FoodSense AI bridges."
            ]
        },
        {
            "id": "2.2",
            "title": "Existing Research on Food-Label Analysis",
            "paragraphs": [
                "Early research in automated food analysis focused predominantly on food recognition from meal photographs (dietary intake logging) "
                "rather than packaged grocery items. Systems such as Im2Calories (Meyers et al., 2015) utilized deep convolutional neural networks "
                "to recognize cooked food dishes and estimate caloric volume from depth maps. However, such approaches are ineffective for packaged "
                "convenience foods, where visual appearance conveys little information regarding concealed sugars, saturated fats, chemical additives, "
                "or sodium concentrations.",
                
                "Subsequent research transitioned toward barcode-centric packaged food retrieval. Open Food Facts (Gigandet et al., 2018) established "
                "a crowdsourced international database containing over two million food products indexed primarily by European Article Numbers (EAN) "
                "and Universal Product Codes (UPC). While crowdsourced repositories provide valuable reference data, their operational efficacy drops "
                "drastically when consumers encounter regional brands, seasonal goods, or items purchased in emerging retail markets where products "
                "frequently lack registration in centralized international repositories. When a scanned barcode fails to match an existing record, "
                "the consumer is left with zero automated assistance, underscoring the vital necessity for vision-based on-packaging text extraction."
            ]
        },
        {
            "id": "2.3",
            "title": "Optical Character Recognition for Nutritional Labels",
            "paragraphs": [
                "Optical Character Recognition applied to packaged retail containers presents difficulties far exceeding standard document OCR. "
                "Traditional open-source OCR engines such as Tesseract (Smith, 2007), which rely on connected-component analysis and line-finding "
                "heuristics developed for flat scanned printed pages, exhibit severe degradation when applied to food packages. Package surfaces are "
                "frequently cylindrical, crinkled, or flexible, creating non-linear text baselines. Furthermore, glossy laminate finishes cause severe "
                "specular highlights and reflections under retail illumination.",
                
                "The emergence of deep learning scene text detection and recognition models has revolutionized text reading in unconstrained natural images. "
                "Modern frameworks decompose text reading into two distinct neural pipeline stages: Scene Text Detection and Scene Text Recognition. "
                "In text detection, architectures such as Real-time Scene Text Detection with Differentiable Binarization (DBNet; Liao et al., 2020) "
                "formulate boundary segmentation as an adaptive binarization process, demonstrating remarkable robustness on curved text and complex backgrounds. "
                "In text recognition, Single Visual Model for Scene Text Recognition (SVTR; Du et al., 2022) replaces recurrent networks with visual "
                "transformers to capture character characterization without sequential alignment drift.",
                
                "PaddleOCR (Du et al., 2020) integrates these advanced paradigms into an industrial-grade, highly optimized framework. By incorporating "
                "document orientation classification, geometric unwarping algorithms, and directional text-line angle detection, PaddleOCR delivers "
                "superior text extraction accuracy across challenging consumer packaging. Recent studies by Al-Badr et al. (2023) comparing Tesseract, "
                "EasyOCR, and PaddleOCR on complex retail grocery packaging demonstrated that PaddleOCR achieved higher character recognition precision "
                "and superior boundary delineation on cylindrical containers, making it the most suitable engine for FoodSense AI."
            ]
        },
        {
            "id": "2.4",
            "title": "Machine Learning for Nutritional Analysis and Classification",
            "paragraphs": [
                "Scholarly investigations have increasingly leveraged machine learning models to analyze food composition datasets and classify "
                "nutritional attributes. A landmark benchmark investigation entitled 'Application of Machine Learning for Estimating Label Nutrients "
                "Using USDA Global Branded Food Products Database' (USDA Food Study, 2021) examined the feasibility of estimating missing nutrient "
                "concentrations directly from ingredient token lists. The researchers evaluated multiple machine learning architectures, including "
                "AdaBoost, Bayesian Ridge Regression, Linear Support Vector Machines (Linear SVM), and Multilayer Perceptrons (MLP). Their experimental "
                "results revealed that deep MLP models achieved strong predictive correlations on structured data, reaching an R² correlation of "
                "approximately 0.90 for carbohydrate estimation from ingredient representations. However, that study operated exclusively on clean, "
                "curated tabular database records; it completely omitted image ingestion, OCR extraction, or consumer-facing grade generation.",
                
                "More recently, a notable 2024 investigation entitled 'Extract Nutritional Information from Bilingual Food Labels Using Large Language Models' "
                "evaluated zero-shot and few-shot multimodal large language models (including GPT-4o, GPT-4V, and Google Gemini) across a newly curated "
                "bilingual dataset of 294 food label images containing English and Arabic nutritional panels. The authors documented that while multimodal "
                "LLMs demonstrate remarkable semantic flexibility and can interpret irregular layouts, traditional OCR-and-rule systems continue to "
                "face severe hurdles when encountering OCR character substitution errors, multi-column translations, and novel typographical layouts. "
                "Crucially, the authors observed that deploying heavy commercial LLMs in everyday consumer mobile apps introduces severe disadvantages: "
                "exorbitant cloud API costs, reliance on constant high-speed internet connectivity, unpredictable latency, and potential hallucinations. "
                "Consequently, lightweight local pipelines that combine robust local OCR with specialized rule-based parsers remain the superior choice "
                "for accessible, cost-free consumer empowerment."
            ]
        },
        {
            "id": "2.5",
            "title": "Rule-Based Nutritional Grading Systems",
            "paragraphs": [
                "To summarize complex nutritional information into consumer-friendly indicators, public health agencies worldwide have developed "
                "Front-of-Pack Nutrition Labeling (FOPNL) frameworks. The two most prominent international methodologies are the UK Food Standards Agency "
                "(FSA) Traffic Light System and the French Nutri-Score algorithm.",
                
                "The UK FSA Traffic Light system (Rayner et al., 2004) evaluates food products based on concentration thresholds per 100 grams for four "
                "critical nutrients: Total Fat, Saturated Fat, Total Sugars, and Salt. Each nutrient is assigned an independent green (low risk), amber "
                "(medium risk), or red (high risk) badge. While highly transparent, the traffic light system does not compute a unified holistic product score.",
                
                "In contrast, the French Nutri-Score system (Julia & Hercberg, 2017) computes an aggregated nutritional quality index ranging from "
                "-15 (most favorable) to +40 (least favorable), translating scores into five color-coded letter grades from A (dark green) to E (dark orange). "
                "The algorithm subtracts positive points (awarded for protein, dietary fiber, and fruit/vegetable percentage) from negative points "
                "(assigned for energy density, saturated fatty acids, sugars, and sodium). While Nutri-Score has achieved widespread adoption in Western "
                "Europe, its computational algorithm has faced criticism for complexity, vulnerability to industrial reformulation gaming, and failure "
                "to account for synthetic chemical additives, artificial sweeteners, and ultra-processing markers. This highlights the vital need for "
                "an explainable grading methodology that explicitly penalizes artificial additives and presents transparent, reproducible reasoning to consumers."
            ]
        },
        {
            "id": "2.6",
            "title": "Existing Systems and Their Limitations",
            "paragraphs": [
                "Several commercial smartphone applications have achieved widespread consumer popularity by offering automated food ratings, most notably "
                "Yuka, Fooducate, and MyFitnessPal. A rigorous examination of these existing platforms reveals fundamental architectural limitations:",
                
                "1. Barcode Dependency: Commercial apps function almost exclusively through barcode lookups. When an item's barcode is missing from their "
                "database, the application fails completely, rendering it useless for regional, artisanal, unindexed, or international packaged goods.\n\n"
                "2. Opaque Scoring Algorithms: Proprietary applications calculate proprietary composite scores (e.g., ratings out of 100) using undisclosed, "
                "non-reproducible arithmetic formulas. Consumers cannot inspect exactly which nutrient triggered a score reduction or how points were allocated.\n\n"
                "3. Cloud and Monetization Paywalls: Advanced features such as additive screening, diabetes warnings, or personalized recommendations are "
                "routinely locked behind premium monthly subscription paywalls, restricting access for socio-economically disadvantaged populations.\n\n"
                "4. Commercial Data Bias: Many commercial platforms receive financial compensation or affiliate commissions from consumer packaged goods "
                "manufacturers for featuring 'healthier sponsored alternatives', introducing potential conflicts of interest into their recommendation logic."
            ]
        },
        {
            "id": "2.7",
            "title": "Research Gap",
            "paragraphs": [
                "The thorough synthesis of existing literature and commercial solutions reveals an acute research and engineering gap:",
                
                "There is an absence of an open-source, fully transparent, end-to-end software system that integrates: (a) local deep learning scene text "
                "OCR capable of handling non-planar consumer food packaging images; (b) fault-tolerant regex and stacked-table parsing capable of extracting "
                "macronutrients, E-number additives, and allergens without reliance on commercial cloud LLM APIs; (c) a deterministic, fully explainable "
                "nutritional grading engine providing an itemized line-by-line audit trail; and (d) surrogate machine learning classification validation, "
                "served through a freely accessible, non-monetized web application that provides actionable dietary health guidance.",
                
                "FoodSense AI is systematically architected and engineered to fill this exact research and technological gap."
            ]
        },
        {
            "id": "2.8",
            "title": "Summary",
            "paragraphs": [
                "This chapter provided a comprehensive review of foundational literature in automated food label analysis. Prior studies established the "
                "viability of deep learning OCR engines like PaddleOCR on curved retail packaging and demonstrated the capability of ML algorithms to model "
                "nutritional relationships. However, prior efforts remained fragmented—either focusing strictly on OCR without grading, utilizing structured "
                "database records without vision ingestion, relying on costly cloud LLMs, or hiding evaluation logic inside closed commercial apps. "
                "FoodSense AI addresses these deficiencies through a cohesive, explainable vision-language engineering architecture."
            ]
        }
    ]
}
