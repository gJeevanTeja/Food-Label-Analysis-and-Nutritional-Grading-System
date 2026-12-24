import os
from PIL import Image, ImageDraw, ImageFont

font_title = ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 24)
font_sec = ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 17)
font_bold = ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 14)
font_regular = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 13)
font_small = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 12)

def draw_rounded_rect(draw, box, radius, fill, outline, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)

def draw_arrow(draw, start, end, label=''):
    draw.line([start, end], fill=(50, 90, 140), width=2)
    ex, ey = end
    sx, sy = start
    if ex > sx:
        draw.polygon([(ex, ey), (ex-8, ey-5), (ex-8, ey+5)], fill=(50, 90, 140))
    elif ex < sx:
        draw.polygon([(ex, ey), (ex+8, ey-5), (ex+8, ey+5)], fill=(50, 90, 140))
    elif ey > sy:
        draw.polygon([(ex, ey), (ex-5, ey-8), (ex+5, ey-8)], fill=(50, 90, 140))
    elif ey < sy:
        draw.polygon([(ex, ey), (ex-5, ey+8), (ex+5, ey+8)], fill=(50, 90, 140))
    if label:
        mx, my = (sx+ex)/2, (sy+ey)/2 - 12
        draw.text((mx, my), label, font=font_small, fill=(40, 70, 100), anchor='mm')

# ==========================================
# 1. Use Case Diagram
# ==========================================
w, h = 1300, 920
img = Image.new('RGB', (w, h), color=(255, 255, 255))
d = ImageDraw.Draw(img)

d.text((w/2, 40), 'Figure 4.4: FoodSense AI — UML Use Case Diagram', font=font_title, fill=(24, 43, 73), anchor='mm')
d.line([(100, 68), (1200, 68)], fill=(180, 200, 220), width=2)

draw_rounded_rect(d, [280, 90, 1020, 870], 16, (249, 251, 254), (70, 100, 140), 2)
d.text((650, 115), 'System Boundary: FoodSense AI Platform', font=font_sec, fill=(35, 60, 95), anchor='mm')

def draw_actor(draw, cx, cy, label):
    draw.ellipse([cx-26, cy-80, cx+26, cy-28], outline=(30, 50, 80), width=3, fill=(230, 242, 255))
    draw.line([(cx, cy-28), (cx, cy+32)], fill=(30, 50, 80), width=3)
    draw.line([(cx-42, cy-8), (cx+42, cy-8)], fill=(30, 50, 80), width=3)
    draw.line([(cx, cy+32), (cx-36, cy+95)], fill=(30, 50, 80), width=3)
    draw.line([(cx, cy+32), (cx+36, cy+95)], fill=(30, 50, 80), width=3)
    lines = label.split('\n')
    for idx, l in enumerate(lines):
        draw.text((cx, cy+115 + idx*18), l, font=font_bold, fill=(20, 35, 60), anchor='mm')

draw_actor(d, 140, 430, 'Consumer / User\n(Web Browser)')
draw_actor(d, 1160, 430, 'System Administrator\n/ API Consumer')

use_cases = [
    (650, 165, 'Upload Food Label Image (JPEG, PNG, WebP)'),
    (650, 240, 'Validate Image Integrity & Fix EXIF Orientation'),
    (650, 315, 'Execute PaddleOCR Detection & Recognition'),
    (650, 390, 'Parse Nutrition Facts (Multilingual & Stacked Table)'),
    (650, 465, 'Detect Food Additives (E-Numbers) & Common Allergens'),
    (650, 540, 'Compute Deterministic Rule-Based Grade (A–F)'),
    (650, 615, 'Predict ML Grade (Random Forest / XGBoost / SVM)'),
    (650, 690, 'Generate Health Considerations & Recommendations'),
    (650, 765, 'Query Flask REST API Endpoints (/api/analyze-image)'),
    (650, 835, 'View Comprehensive Consumer Dashboard')
]

for idx, (ucx, ucy, text) in enumerate(use_cases):
    draw_rounded_rect(d, [ucx-330, ucy-24, ucx+330, ucy+24], 24, (255, 255, 255), (31, 110, 165), 2)
    d.text((ucx, ucy), text, font=font_bold, fill=(20, 45, 85), anchor='mm')
    if idx in [0, 7, 9]:
        d.line([(200, 430), (ucx-330, ucy)], fill=(50, 100, 160), width=2)
    elif idx in [1, 2, 3, 4, 5, 6]:
        d.line([(200, 430), (ucx-330, ucy)], fill=(160, 180, 205), width=1)
    if idx in [0, 2, 5, 6, 8]:
        d.line([(1100, 430), (ucx+330, ucy)], fill=(50, 100, 160), width=2)

img.save('template_input/use_case_diagram.png')
print('Saved use_case_diagram.png')

# ==========================================
# 2. DFD Level 1 Diagram
# ==========================================
w, h = 1350, 880
img2 = Image.new('RGB', (w, h), color=(255, 255, 255))
d2 = ImageDraw.Draw(img2)

d2.text((w/2, 40), 'Figure 4.2: FoodSense AI — Data Flow Diagram (DFD Level 1)', font=font_title, fill=(24, 43, 73), anchor='mm')
d2.line([(100, 68), (1250, 68)], fill=(180, 200, 220), width=2)

draw_rounded_rect(d2, [60, 360, 220, 480], 8, (230, 242, 255), (40, 80, 130), 2)
d2.text((140, 400), 'Consumer /', font=font_bold, fill=(20, 40, 70), anchor='mm')
d2.text((140, 422), 'Client Browser', font=font_bold, fill=(20, 40, 70), anchor='mm')
d2.text((140, 444), '[External Entity]', font=font_small, fill=(60, 80, 110), anchor='mm')

processes = [
    (390, 180, '1.0', 'Image Ingestion &\nValidation', 'Checks format, size (<10MB),\nnormalizes EXIF rotation'),
    (740, 180, '2.0', 'PaddleOCR Text\nExtraction', 'Detects text boxes, angles,\nextracts raw text tokens'),
    (1090, 180, '3.0', 'Text Cleaning &\nNormalization', 'Regex cleanup, unit parsing,\naccent stripping (é->e)'),
    (1090, 560, '4.0', 'Nutrient & Additive\nInformation Extraction', 'Maps macros, sugars, sodium,\nE-numbers, allergen alerts'),
    (740, 560, '5.0', 'Feature Engineering &\nNutri-Grading Engine', 'Builds 17 features, runs rules\n(0-100 score) & ML models'),
    (390, 560, '6.0', 'Health Synthesis &\nRecommendation', 'Generates diabetes & heart alerts,\nformats final JSON payload')
]

for px, py, pnum, ptitle, pdesc in processes:
    draw_rounded_rect(d2, [px-140, py-75, px+140, py+75], 16, (255, 255, 255), (35, 115, 175), 2)
    draw_rounded_rect(d2, [px-140, py-75, px-80, py-25], 10, (235, 245, 255), (35, 115, 175), 1)
    d2.text((px-110, py-50), pnum, font=font_bold, fill=(20, 50, 90), anchor='mm')
    lines_title = ptitle.split('\n')
    for idx, lt in enumerate(lines_title):
        d2.text((px+20, py-55 + idx*18), lt, font=font_bold, fill=(15, 35, 65), anchor='mm')
    d2.line([(px-130, py-15), (px+130, py-15)], fill=(220, 230, 240), width=1)
    lines_desc = pdesc.split('\n')
    for idx, ld in enumerate(lines_desc):
        d2.text((px, py+8 + idx*16), ld, font=font_small, fill=(70, 85, 105), anchor='mm')

draw_rounded_rect(d2, [520, 345, 690, 405], 6, (254, 250, 240), (180, 130, 40), 2)
d2.line([(550, 345), (550, 405)], fill=(180, 130, 40), width=2)
d2.text((535, 375), 'D1', font=font_bold, fill=(140, 90, 20), anchor='mm')
d2.text((620, 375), 'Uploaded Images Store\n(app/uploads)', font=font_small, fill=(100, 70, 15), anchor='mm')

draw_rounded_rect(d2, [800, 345, 980, 405], 6, (254, 250, 240), (180, 130, 40), 2)
d2.line([(830, 345), (830, 405)], fill=(180, 130, 40), width=2)
d2.text((815, 375), 'D2', font=font_bold, fill=(140, 90, 20), anchor='mm')
d2.text((905, 375), 'Trained Models & Rules\n(Random Forest / XGB / CSV)', font=font_small, fill=(100, 70, 15), anchor='mm')

draw_arrow(d2, (220, 400), (390, 255), 'Image Upload')
draw_arrow(d2, (530, 180), (600, 180), 'Cleaned Array')
draw_arrow(d2, (880, 180), (950, 180), 'Raw Tokens')
draw_arrow(d2, (1090, 255), (1090, 485), 'Normalized Text')
draw_arrow(d2, (950, 560), (880, 560), 'Nutrient Profile')
draw_arrow(d2, (600, 560), (530, 560), 'Grade (A-F) & Scores')
draw_arrow(d2, (390, 485), (220, 440), 'Results JSON / Dashboard')

d2.line([(450, 255), (550, 345)], fill=(180, 130, 40), width=1)
d2.line([(800, 405), (770, 485)], fill=(180, 130, 40), width=1)

img2.save('template_input/dfd_level1_diagram.png')
print('Saved dfd_level1_diagram.png')

# ==========================================
# 3. Rule vs ML Workflow Diagram
# ==========================================
w, h = 1380, 980
img3 = Image.new('RGB', (w, h), color=(255, 255, 255))
d3 = ImageDraw.Draw(img3)

d3.text((w/2, 40), 'Figure 4.3: Dual Nutritional Grading Architecture: Deterministic Rules vs ML Prediction', font=font_title, fill=(24, 43, 73), anchor='mm')
d3.line([(100, 68), (1280, 68)], fill=(180, 200, 220), width=2)

draw_rounded_rect(d3, [480, 90, 900, 160], 12, (235, 245, 255), (35, 105, 165), 2)
d3.text((690, 112), 'Extracted Nutritional Profile & Features', font=font_sec, fill=(15, 35, 65), anchor='mm')
d3.text((690, 138), 'Energy, Saturated Fat, Sugars, Salt/Sodium, Protein, Fiber, Additives (E-numbers)', font=font_small, fill=(50, 70, 95), anchor='mm')

draw_rounded_rect(d3, [60, 195, 660, 785], 14, (248, 252, 248), (46, 125, 50), 2)
draw_rounded_rect(d3, [60, 195, 660, 245], 14, (232, 245, 233), (46, 125, 50), 2)
d3.text((360, 220), 'PRIMARY: Deterministic Rule-Based Grader', font=font_sec, fill=(27, 94, 32), anchor='mm')

rule_steps = [
    ('1. Baseline Score Assignment', ['Initial score set to 80 points (neutral reference base)']),
    ('2. Negative Nutrient Deductions', ['Sugars >22g (-20), >10g (-10) | Sat Fat >5g (-20), >1.5g (-5)', 'Salt >1.5g (-20), >0.3g (-5) | Calories >400 kcal (-10)', 'Additives: -2 per detected additive (max deduction -10 pts)']),
    ('3. Positive Nutrient Additions', ['Protein >10g (+10), >5g (+5)', 'Fiber >6g (+10), >3g (+5)']),
    ('4. Score Clamping & Grade Mapping', ['Score clamped strictly to [0, 100]', 'A: >=80 | B: 65-79 | C: 50-64 | D: 35-49 | F: <35']),
    ('5. Explainable Reasoning Generation', ['Generates transparent line-by-line audit trail: points deducted/added', 'Empowers consumer trust through clear, deterministic explanations'])
]
cur_y = 260
for idx, (rt, rlines) in enumerate(rule_steps):
    card_h = 42 + len(rlines)*18
    draw_rounded_rect(d3, [80, cur_y, 640, cur_y + card_h], 8, (255, 255, 255), (76, 175, 80), 1)
    d3.text((95, cur_y + 14), rt, font=font_bold, fill=(20, 50, 25))
    for lidx, line in enumerate(rlines):
        d3.text((95, cur_y + 34 + lidx*18), line, font=font_small, fill=(50, 80, 55))
    cur_y += card_h + 12

draw_rounded_rect(d3, [720, 195, 1320, 785], 14, (248, 250, 254), (25, 118, 210), 2)
draw_rounded_rect(d3, [720, 195, 1320, 245], 14, (227, 242, 253), (25, 118, 210), 2)
d3.text((1020, 220), 'SUPPLEMENTARY: Machine Learning Predictor', font=font_sec, fill=(13, 71, 161), anchor='mm')

ml_steps = [
    ('1. Input Feature Schema Alignment', ['16-17 standardized features (nutrient densities, ratios, categories)']),
    ('2. Pipeline Preprocessing', ['SimpleImputer(strategy=median) fitted strictly on training split', 'Prevents data leakage; seamlessly handles missing nutrient values']),
    ('3. Multi-Model Inference Architecture', ['Deployed Default: Random Forest Classifier (75.38% accuracy)', 'Optional Experimental: XGBoost Classifier (Tuned, 78.46% accuracy)', 'Alternative Model: Support Vector Classifier (RBF kernel, 70.77%)']),
    ('4. Probability & Confidence Estimation', ['Computes softmax / tree-vote class probabilities across [A, B, C, D, F]', 'Extracts winning grade and AI confidence percentage']),
    ('5. Supplementary Validation', ['Validates rule consistency; flags anomalous nutrient combinations', 'Displays clear non-medical AI confidence notice in user interface'])
]
cur_y = 260
for idx, (mt, mlines) in enumerate(ml_steps):
    card_h = 42 + len(mlines)*18
    draw_rounded_rect(d3, [740, cur_y, 1300, cur_y + card_h], 8, (255, 255, 255), (66, 165, 245), 1)
    d3.text((755, cur_y + 14), mt, font=font_bold, fill=(20, 35, 75))
    for lidx, line in enumerate(mlines):
        d3.text((755, cur_y + 34 + lidx*18), line, font=font_small, fill=(60, 75, 105))
    cur_y += card_h + 12

d3.line([(580, 160), (360, 195)], fill=(46, 125, 50), width=2)
d3.line([(800, 160), (1020, 195)], fill=(25, 118, 210), width=2)

draw_rounded_rect(d3, [260, 815, 1120, 945], 12, (255, 253, 240), (218, 165, 32), 2)
d3.text((690, 840), 'FoodSense AI Output Synthesis & Consumer Guidance Engine', font=font_sec, fill=(120, 80, 10), anchor='mm')
d3.text((690, 870), '• Primary Grade: Displayed as prominent Letter Grade (A to F) with complete explainability breakdown', font=font_regular, fill=(60, 45, 10), anchor='mm')
d3.text((690, 895), '• Supplementary ML: Displays AI verification badge & confidence when >= 3 nutrients are extracted', font=font_regular, fill=(60, 45, 10), anchor='mm')
d3.text((690, 920), '• Health Guidance: Generates tailored diabetes, heart health, and allergen warnings based on thresholds', font=font_regular, fill=(60, 45, 10), anchor='mm')

d3.line([(360, 785), (460, 815)], fill=(46, 125, 50), width=2)
d3.line([(1020, 785), (920, 815)], fill=(25, 118, 210), width=2)

img3.save('template_input/rule_vs_ml_workflow.png')
print('Saved rule_vs_ml_workflow.png')

# ==========================================
# 4. Dataset Processing Pipeline Diagram
# ==========================================
w, h = 1360, 900
img4 = Image.new('RGB', (w, h), color=(255, 255, 255))
d4 = ImageDraw.Draw(img4)

d4.text((w/2, 40), 'Figure 4.6: FoodSense AI — Data Preparation, Feature Engineering, and Evaluation Pipeline', font=font_title, fill=(24, 43, 73), anchor='mm')
d4.line([(100, 68), (1260, 68)], fill=(180, 200, 220), width=2)

ds_boxes = [
    (240, 165, '1. Raw Nutritional Dataset', '500 rows across 10 food categories\nBeverages, biscuits, cereals, canned,\nchocolates, dairy, noodles, sauces, etc.\nSource: Curated Open Food Facts data'),
    (680, 165, '2. OCR Food Label Image Set', '39 authentic product label images\nPackaged food boxes, bottles, wraps\nProcessed with PaddleOCR detector/rec\nYields 20 unique product feature rows'),
    (1120, 165, '3. Merged Feature Base', 'Derived product feature set\nAggregated nutrition + additive counts\nForms real-world OCR benchmark set\nEvaluated on held-out holdout set'),
    (240, 440, '4. Rule-Based Pseudo-Labeling', 'Project deterministic grading logic\nApplied to 500 catalog items\nEstablishes target class grade (A–F)\nMeasures rule-agreement capability'),
    (680, 440, '5. Extended ML Dataset (520 Rows)', '520 total rows: 20 OCR + 500 pseudo-labeled\n17 engineered features: ratios, sodium,\nsugar-to-carb, fat-to-energy, categories\nComplete absence of synthetic entries'),
    (1120, 440, '6. Train/Test Stratified Split', '75% Training (390 rows) / 25% Test (130 rows)\nPreserves class proportions [A, B, C, D, F]\nDeterministic random seed = 42\nMedian imputation inside sklearn pipeline'),
    (420, 725, '7. 5-Fold Stratified Train-CV & Tuning', 'Tuning performed strictly on train split (390 rows)\nXGBoost: GridSearchCV over max_depth, lr, n_est\nBalanced accuracy objective; class weights applied\nCross-validation accuracy: XGB 80.0%, RF 77.9%, SVM 71.3%'),
    (960, 725, '8. Independent Holdout Evaluation', 'Evaluated on untouched 130 test rows\nXGBoost: 78.46% acc | 0.7296 macro-F1\nRandom Forest: 75.38% acc | 0.6584 macro-F1\nSVM: 70.77% acc | 0.6250 macro-F1\nConfusion matrix & error diagnostics saved')
]

for bx, by, bt, bd in ds_boxes:
    bw = 390 if bx in [420, 960] else 360
    bh = 135 if bx in [420, 960] else 125
    draw_rounded_rect(d4, [bx-bw/2, by-bh/2, bx+bw/2, by+bh/2], 10, (250, 252, 255), (35, 95, 155), 2)
    d4.text((bx, by-bh/2 + 20), bt, font=font_bold, fill=(20, 45, 85), anchor='mm')
    d4.line([(bx-bw/2 + 15, by-bh/2 + 35), (bx+bw/2 - 15, by-bh/2 + 35)], fill=(210, 225, 240), width=1)
    lines = bd.split('\n')
    for idx, l in enumerate(lines):
        d4.text((bx, by-bh/2 + 52 + idx*17), l, font=font_small, fill=(55, 75, 100), anchor='mm')

draw_arrow(d4, (420, 165), (500, 165))
draw_arrow(d4, (860, 165), (940, 165))
draw_arrow(d4, (1120, 228), (1120, 377))
draw_arrow(d4, (240, 228), (240, 377))
draw_arrow(d4, (420, 440), (500, 440))
draw_arrow(d4, (860, 440), (940, 440))
draw_arrow(d4, (680, 503), (420, 657))
draw_arrow(d4, (420, 792), (765, 792))

img4.save('template_input/dataset_processing_pipeline.png')
print('Saved dataset_processing_pipeline.png')
