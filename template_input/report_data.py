# -*- coding: utf-8 -*-
"""
report_data.py — Content repository for FoodSense AI Major Project Report.
Contains authentic technical data, verified metrics, literature reviews,
module designs, test cases, and academic references.
"""

STUDENT_DETAILS = [
    {"name": "G. Jeevan Teja", "roll": "2311CS030142"},
    {"name": "E. Dinesh Reddy", "roll": "2311CS030126"},
    {"name": "G. Akhil", "roll": "2311CS030139"}
]

PROJECT_INFO = {
    "title": "AI-BASED FOOD LABEL ANALYSIS AND NUTRITIONAL GRADING SYSTEM",
    "short_title": "FoodSense AI",
    "degree": "BACHELOR OF TECHNOLOGY IN COMPUTER SCIENCE AND ENGINEERING (DATA SCIENCE)",
    "guide": "Dr. Mohd Arshad",
    "guide_designation": "Associate Professor, Department of CSE – Data Science",
    "dean": "Dr. K. Shravani",
    "dean_designation": "Dean, CSE (Data Science), School of Engineering",
    "department": "Department of Computer Science and Engineering (Data Science)",
    "school": "School of Engineering",
    "university": "MALLA REDDY UNIVERSITY",
    "university_act": "(Telangana State Private Universities Act No. 13 of 2020 & G.O.Ms.No. 14, Higher Education (UE) Department)",
    "address": "Maisammaguda, Kompally, Medchal-Malkajgiri District, Hyderabad, Telangana – 500100",
    "batch": "02",
    "year_sem": "IV / I",
    "branch_sec": "DS / Beta",
    "academic_year": "2026–2027",
    "place": "Hyderabad",
    "date": "October 2026"
}

ABBREVIATIONS = [
    ("AI", "Artificial Intelligence"),
    ("API", "Application Programming Interface"),
    ("CLAHE", "Contrast Limited Adaptive Histogram Equalization"),
    ("CNN", "Convolutional Neural Network"),
    ("CSV", "Comma-Separated Values"),
    ("CV", "Cross-Validation / Computer Vision"),
    ("DBNet", "Real-time Scene Text Detection with Differentiable Binarization"),
    ("DFD", "Data Flow Diagram"),
    ("DOM", "Document Object Model"),
    ("EXIF", "Exchangeable Image File Format"),
    ("FOPL / FOPNL", "Front-of-Pack Nutrition Labeling"),
    ("FSA", "Food Standards Agency (United Kingdom)"),
    ("GDA", "Guideline Daily Amount"),
    ("HTML", "HyperText Markup Language"),
    ("HSR", "Health Star Rating System"),
    ("IEEE", "Institute of Electrical and Electronics Engineers"),
    ("JSON", "JavaScript Object Notation"),
    ("LLM", "Large Language Model"),
    ("ML", "Machine Learning"),
    ("NLP", "Natural Language Processing"),
    ("OCR", "Optical Character Recognition"),
    ("PaddleOCR", "PaddlePaddle Open-Source Practical Ultra Lightweight OCR System"),
    ("RDA", "Recommended Daily Allowance"),
    ("REST", "Representational State Transfer"),
    ("RBF", "Radial Basis Function"),
    ("RF", "Random Forest Classifier"),
    ("SRS", "Software Requirements Specification"),
    ("SVM / SVC", "Support Vector Machine / Support Vector Classifier"),
    ("SVTR", "Single Visual Model for Scene Text Recognition"),
    ("UI / UX", "User Interface / User Experience"),
    ("UML", "Unified Modeling Language"),
    ("USDA", "United States Department of Agriculture"),
    ("WHO", "World Health Organization"),
    ("XGBoost", "eXtreme Gradient Boosting")
]

ABSTRACT_TEXT = (
    "In modern consumer societies, the rapid proliferation of commercially packaged and ultra-processed food "
    "products has made nutritional literacy an indispensable public health necessity. However, interpreting nutrition "
    "information from packaged food labels remains a formidable challenge for ordinary consumers. Food packaging panels "
    "are frequently cluttered with dense typography, multilingual translations, non-standardized units, complex scientific "
    "chemical nomenclature, and misleading front-of-package marketing slogans such as 'zero cholesterol' or 'natural goodness' "
    "that conceal alarming concentrations of added sugars, sodium, and saturated fats. Although front-of-pack labeling schemes "
    "exist internationally, their proprietary formulations, reliance on barcode scanning for pre-indexed databases, and lack of "
    "instant on-device explanation severely limit their daily utility for consumers encountering unindexed regional foods.\n\n"
    "To address these critical consumer health challenges, this project presents FoodSense AI, an automated, end-to-end "
    "vision-language system for packaged food label analysis and explainable nutritional quality evaluation. The system "
    "accepts raw consumer photographs captured under non-ideal real-world conditions, validates image integrity, and corrects "
    "EXIF camera orientation. An adaptive optical character recognition pipeline powered by PaddleOCR performs deep learning-based "
    "scene text detection and recognition across complex, curvilinear, and reflective packaging surfaces. Extracted text tokens are "
    "processed through a multilingual text cleaning engine that handles accent stripping, unit standardization, and columnar "
    "stacked-table reconstruction. A specialized regular expression parser extracts essential macro-nutrients (energy, total fat, "
    "saturated fat, carbohydrates, sugars, dietary fiber, protein, salt, and sodium) alongside European food additives (E-numbers, "
    "preservatives, artificial sweeteners) and major regulatory allergens.\n\n"
    "FoodSense AI implements a dual grading methodology. The primary consumer-facing evaluation is governed by an explainable, "
    "deterministic rule-based nutritional scoring engine (starting from a neutral baseline of 80 points, applying calibrated deductions "
    "for excessive sugars, saturated fats, salt, calories, and additives, while awarding bonuses for dietary fiber and protein) to assign "
    "an intuitive letter grade from A to F with an itemized line-by-line audit trail. Operating in parallel, a machine learning classification "
    "subsystem maps 17 engineered nutritional features to predict grade agreement, evaluating Random Forest (deployed default), Support Vector "
    "Machines, and eXtreme Gradient Boosting (XGBoost). The complete analytical pipeline is served via an asynchronous Flask REST API and "
    "presented through an accessible web interface featuring macro-nutrient breakdown cards, tailored considerations for diabetes and "
    "cardiovascular health, and actionable dietary recommendations.\n\n"
    "Comprehensive empirical testing validated system robustness across 36 automated pytest suites and 143 headless DOM interface checks. "
    "Evaluations on an extended 520-record dataset demonstrated 78.46% test accuracy for XGBoost, 75.38% for Random Forest, and 70.77% for SVM. "
    "Crucially, the report documents that machine learning labels on the extended dataset represent rule-based pseudo-labels measuring rule-agreement "
    "rather than external clinical truth. FoodSense AI is designed strictly as an educational food literacy and informational tool, and does not "
    "constitute medical or clinical diagnostic advice. The system provides consumers with immediate, transparent, and actionable insight into "
    "the nutritional realities of everyday packaged foods."
)
