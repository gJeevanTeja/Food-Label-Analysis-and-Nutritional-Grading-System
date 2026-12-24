# -*- coding: utf-8 -*-
"""
generate_full_report.py — Comprehensive Word Document Generator for FoodSense AI.
Generates an authentic university-standard B.Tech Major Project Report with all chapters,
preliminary pages, tables, diagrams, pseudocode, and references.
"""

import os
import sys
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

from report_data import STUDENT_DETAILS, PROJECT_INFO, ABBREVIATIONS, ABSTRACT_TEXT
from report_chapters_1_2 import CHAPTER_1, CHAPTER_2
from report_chapters_3_4 import CHAPTER_3, CHAPTER_4
from report_chapters_5_6_7 import CHAPTER_5, CHAPTER_6, CHAPTER_7, REFERENCES
from report_tables import (
    TABLE_2_1, TABLE_3_1, TABLE_3_2, TABLE_3_3, TABLE_4_1, TABLE_4_2,
    TABLE_4_3, TABLE_4_4, TABLE_5_1, TABLE_5_2, TABLE_5_3, TABLE_5_4,
    TABLE_5_5, TABLE_7_1
)

COLOR_NAVY = RGBColor(26, 54, 93)      # #1A365D - Deep Academic Navy
COLOR_CHARCOAL = RGBColor(31, 41, 55)  # #1F2937 - Body Text
COLOR_MUTED = RGBColor(100, 116, 139)  # #64748B - Slate Muted
HEX_NAVY = "1A365D"
HEX_LIGHT_BG = "F8FAFC"
HEX_CODE_BG = "F1F5F9"

def set_cell_shading(cell, color_hex):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{color_hex}"/>')
    tcPr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'<w:left w:w="{left}" w:type="dxa"/>'
        f'<w:right w:w="{right}" w:type="dxa"/>'
        f'</w:tcMar>'
    )
    tcPr.append(tcMar)

def set_table_borders(table, color="CBD5E1", sz="4", val="single"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="none"/>'
        f'<w:right w:val="none"/>'
        f'<w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="none"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)

def add_styled_paragraph(doc, text, style='Normal', space_before=0, space_after=6, line_spacing=1.5, align=WD_ALIGN_PARAGRAPH.JUSTIFY, bold=False, italic=False, size_pt=12, color=COLOR_CHARCOAL):
    p = doc.add_paragraph()
    p.alignment = align
    pf = p.paragraph_format
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    pf.line_spacing = line_spacing
    
    run = p.add_run(text)
    run.font.name = 'Times New Roman'
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    return p

def add_heading_1(doc, text, space_before=14, space_after=6):
    return add_styled_paragraph(doc, text, space_before=space_before, space_after=space_after, line_spacing=1.15, align=WD_ALIGN_PARAGRAPH.LEFT, bold=True, size_pt=14, color=COLOR_NAVY)

def add_heading_2(doc, text, space_before=10, space_after=4):
    return add_styled_paragraph(doc, text, space_before=space_before, space_after=space_after, line_spacing=1.15, align=WD_ALIGN_PARAGRAPH.LEFT, bold=True, size_pt=12.5, color=COLOR_NAVY)

def add_heading_3(doc, text, space_before=6, space_after=2):
    return add_styled_paragraph(doc, text, space_before=space_before, space_after=space_after, line_spacing=1.15, align=WD_ALIGN_PARAGRAPH.LEFT, bold=True, italic=True, size_pt=12, color=COLOR_CHARCOAL)

def add_chapter_title(doc, title_text):
    return add_styled_paragraph(doc, title_text.upper(), space_before=18, space_after=18, line_spacing=1.2, align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size_pt=16, color=COLOR_NAVY)

def add_figure_image(doc, img_path, caption_text, width_inches=5.8):
    if os.path.exists(img_path):
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(10)
        p_img.paragraph_format.space_after = Pt(4)
        run = p_img.add_run()
        run.add_picture(img_path, width=Inches(width_inches))
        
        p_cap = doc.add_paragraph()
        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cap.paragraph_format.space_before = Pt(2)
        p_cap.paragraph_format.space_after = Pt(14)
        run_cap = p_cap.add_run(caption_text)
        run_cap.font.name = 'Times New Roman'
        run_cap.font.size = Pt(10.5)
        run_cap.font.bold = True
        run_cap.font.color.rgb = COLOR_NAVY
    else:
        print(f"Warning: image {img_path} not found!")

def add_data_table(doc, table_dict, col_widths=None):
    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_cap.paragraph_format.space_before = Pt(12)
    p_cap.paragraph_format.space_after = Pt(4)
    run_cap = p_cap.add_run(f"{table_dict['num']}: {table_dict['caption']}")
    run_cap.font.name = 'Times New Roman'
    run_cap.font.size = Pt(11)
    run_cap.font.bold = True
    run_cap.font.color.rgb = COLOR_NAVY
    
    headers = table_dict['headers']
    rows = table_dict['rows']
    
    table = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(table, color="CBD5E1", sz="4")
    
    hdr_cells = table.rows[0].cells
    for i, title in enumerate(headers):
        hdr_cells[i].text = title
        set_cell_shading(hdr_cells[i], HEX_NAVY)
        set_cell_margins(hdr_cells[i], top=120, bottom=120, left=140, right=140)
        p = hdr_cells[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for r in p.runs:
            r.font.name = 'Times New Roman'
            r.font.size = Pt(10)
            r.font.bold = True
            r.font.color.rgb = RGBColor(255, 255, 255)
            
    trPr = table.rows[0]._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
    
    for r_idx, row_data in enumerate(rows):
        row_cells = table.rows[r_idx + 1].cells
        bg_color = HEX_LIGHT_BG if r_idx % 2 == 1 else "FFFFFF"
        for c_idx, val in enumerate(row_data):
            row_cells[c_idx].text = str(val)
            set_cell_shading(row_cells[c_idx], bg_color)
            set_cell_margins(row_cells[c_idx], top=90, bottom=90, left=130, right=130)
            p = row_cells[c_idx].paragraphs[0]
            if len(str(val)) < 12 and any(char.isdigit() for char in str(val)):
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            elif len(str(val)) < 10:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            else:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            for r in p.runs:
                r.font.name = 'Times New Roman'
                r.font.size = Pt(9.5)
                r.font.color.rgb = COLOR_CHARCOAL
                
    if col_widths and len(col_widths) == len(headers):
        for row in table.rows:
            for idx, w in enumerate(col_widths):
                row.cells[idx].width = Inches(w)
                
    p_post = doc.add_paragraph()
    p_post.paragraph_format.space_before = Pt(0)
    p_post.paragraph_format.space_after = Pt(10)

def add_code_block(doc, code_text):
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = table.cell(0, 0)
    cell.width = Inches(6.0)
    set_cell_shading(cell, HEX_CODE_BG)
    set_cell_margins(cell, top=140, bottom=140, left=180, right=180)
    
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:color="94A3B8"/>'
        f'<w:left w:val="single" w:sz="18" w:color="1E3A8A"/>'
        f'<w:bottom w:val="single" w:sz="6" w:color="94A3B8"/>'
        f'<w:right w:val="single" w:sz="6" w:color="94A3B8"/>'
        f'</w:tcBorders>'
    )
    tcPr.append(tcBorders)
    
    lines = code_text.strip().split('\n')
    for idx, line in enumerate(lines):
        p = cell.paragraphs[0] if idx == 0 else cell.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.line_spacing = 1.15
        run = p.add_run(line)
        run.font.name = 'Consolas'
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor(15, 23, 42)

def set_page_number(run):
    fldSimple = parse_xml(f'<w:fldSimple {nsdecls("w")} w:instr="PAGE"/>')
    run._r.append(fldSimple)

def build_document():
    doc = docx.Document()
    
    # Page setup - A4, Binding Margins: Left 1.25 in, Others 1.0 in
    sec0 = doc.sections[0]
    sec0.page_width = Inches(8.27)
    sec0.page_height = Inches(11.69)
    sec0.top_margin = Inches(1.0)
    sec0.bottom_margin = Inches(1.0)
    sec0.left_margin = Inches(1.25)
    sec0.right_margin = Inches(1.0)
    sec0.different_first_page_header_footer = True
    
    # Preliminary footer - Lowercase Roman numerals
    f_p = sec0.footer.paragraphs[0]
    f_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_fp = f_p.add_run()
    r_fp.font.name = 'Times New Roman'
    r_fp.font.size = Pt(10)
    set_page_number(r_fp)
    
    sectPr0 = sec0._sectPr
    pgNumType0 = parse_xml(f'<w:pgNumType {nsdecls("w")} w:fmt="lowerRoman"/>')
    sectPr0.append(pgNumType0)
    
    # -------------------------------------------------------------
    # 1. TITLE PAGE
    # -------------------------------------------------------------
    add_styled_paragraph(doc, PROJECT_INFO["title"], space_before=12, space_after=6, line_spacing=1.2, align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size_pt=18, color=COLOR_NAVY)
    add_styled_paragraph(doc, f"({PROJECT_INFO['short_title']})", space_before=2, space_after=14, line_spacing=1.2, align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, italic=True, size_pt=14, color=COLOR_CHARCOAL)
    
    add_styled_paragraph(doc, "A Major Project Report Submitted in Partial Fulfillment of the Requirements\nfor the Award of the Degree of", space_before=6, space_after=6, line_spacing=1.3, align=WD_ALIGN_PARAGRAPH.CENTER, italic=True, size_pt=12)
    add_styled_paragraph(doc, PROJECT_INFO["degree"], space_before=4, space_after=14, line_spacing=1.2, align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size_pt=13, color=COLOR_NAVY)
    
    add_styled_paragraph(doc, "by", space_before=4, space_after=4, align=WD_ALIGN_PARAGRAPH.CENTER, italic=True, size_pt=12)
    
    # Students Table on Title Page
    tbl_stud = doc.add_table(rows=3, cols=2)
    tbl_stud.alignment = WD_TABLE_ALIGNMENT.CENTER
    for idx, s in enumerate(STUDENT_DETAILS):
        cell_name = tbl_stud.cell(idx, 0)
        cell_roll = tbl_stud.cell(idx, 1)
        cell_name.width = Inches(2.6)
        cell_roll.width = Inches(2.0)
        
        p1 = cell_name.paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r1 = p1.add_run(s["name"])
        r1.font.name = 'Times New Roman'
        r1.font.size = Pt(12)
        r1.font.bold = True
        
        p2 = cell_roll.paragraphs[0]
        p2.alignment = WD_ALIGN_PARAGRAPH.LEFT
        r2 = p2.add_run(f"({s['roll']})")
        r2.font.name = 'Times New Roman'
        r2.font.size = Pt(12)
        r2.font.bold = True
        
    p_under = doc.add_paragraph()
    p_under.paragraph_format.space_before = Pt(12)
    p_under.paragraph_format.space_after = Pt(2)
    p_under.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_under = p_under.add_run("Under the Esteemed Guidance of")
    r_under.font.name = 'Times New Roman'
    r_under.font.size = Pt(12)
    r_under.font.italic = True
    
    p_guide = doc.add_paragraph()
    p_guide.paragraph_format.space_before = Pt(2)
    p_guide.paragraph_format.space_after = Pt(14)
    p_guide.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_g1 = p_guide.add_run(f"{PROJECT_INFO['guide']}\n")
    r_g1.font.name = 'Times New Roman'
    r_g1.font.size = Pt(13)
    r_g1.font.bold = True
    r_g1.font.color.rgb = COLOR_NAVY
    r_g2 = p_guide.add_run(PROJECT_INFO['guide_designation'])
    r_g2.font.name = 'Times New Roman'
    r_g2.font.size = Pt(11)
    
    # Emblem
    logo_path = 'template_input/extracted_template_docx_images/image1.jpeg'
    if os.path.exists(logo_path):
        p_logo = doc.add_paragraph()
        p_logo.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_logo.paragraph_format.space_before = Pt(6)
        p_logo.paragraph_format.space_after = Pt(10)
        p_logo.add_run().add_picture(logo_path, width=Inches(1.8))
        
    # Institutional Footer
    add_styled_paragraph(doc, f"{PROJECT_INFO['department']}\n{PROJECT_INFO['school']}", space_before=2, space_after=2, line_spacing=1.2, align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size_pt=12)
    add_styled_paragraph(doc, PROJECT_INFO['university'], space_before=2, space_after=2, line_spacing=1.2, align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size_pt=14, color=COLOR_NAVY)
    add_styled_paragraph(doc, PROJECT_INFO['university_act'], space_before=1, space_after=2, line_spacing=1.15, align=WD_ALIGN_PARAGRAPH.CENTER, italic=True, size_pt=9.5)
    add_styled_paragraph(doc, f"{PROJECT_INFO['address']}\nBatch Number: {PROJECT_INFO['batch']} | Academic Year: {PROJECT_INFO['academic_year']} (Year IV / Sem I, Branch DS / Beta)", space_before=2, space_after=0, line_spacing=1.2, align=WD_ALIGN_PARAGRAPH.CENTER, size_pt=10.5)
    
    doc.add_page_break()
    
    # -------------------------------------------------------------
    # 2. CERTIFICATE PAGE
    # -------------------------------------------------------------
    banner_path = 'template_input/extracted_template_docx_images/image2.jpeg'
    if os.path.exists(banner_path):
        p_ban = doc.add_paragraph()
        p_ban.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_ban.paragraph_format.space_before = Pt(0)
        p_ban.paragraph_format.space_after = Pt(14)
        p_ban.add_run().add_picture(banner_path, width=Inches(5.8))
        
    add_styled_paragraph(doc, "CERTIFICATE", space_before=8, space_after=14, align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size_pt=16, color=COLOR_NAVY)
    
    cert_text = (
        f"This is to certify that the Major Project Report entitled \"{PROJECT_INFO['title']} ({PROJECT_INFO['short_title']})\" "
        f"submitted by {STUDENT_DETAILS[0]['name']} ({STUDENT_DETAILS[0]['roll']}), {STUDENT_DETAILS[1]['name']} ({STUDENT_DETAILS[1]['roll']}), "
        f"and {STUDENT_DETAILS[2]['name']} ({STUDENT_DETAILS[2]['roll']}) in partial fulfillment of the requirements for the award of the degree of "
        f"{PROJECT_INFO['degree']} from {PROJECT_INFO['department']}, {PROJECT_INFO['school']}, {PROJECT_INFO['university']}, Hyderabad, "
        f"is a bonafide record of the original research and engineering work carried out by them under my supervision and guidance during the academic year {PROJECT_INFO['academic_year']}.\n\n"
        f"The results embodied in this major project report have been verified for scientific integrity and technical correctness and have not been "
        f"submitted to any other University or Institute for the award of any degree, diploma, or fellowship."
    )
    add_styled_paragraph(doc, cert_text, space_before=6, space_after=32, line_spacing=1.5, size_pt=12)
    
    # Signatures Table (2x2 Grid)
    tbl_sig = doc.add_table(rows=2, cols=2)
    tbl_sig.alignment = WD_TABLE_ALIGNMENT.CENTER
    sig_data = [
        [f"_______________________\n{PROJECT_INFO['guide']}\nProject Guide\n{PROJECT_INFO['guide_designation']}", "_______________________\nProject Coordinator\nDepartment of CSE (Data Science)\nSchool of Engineering"],
        [f"_______________________\n{PROJECT_INFO['dean']}\n{PROJECT_INFO['dean_designation']}\n{PROJECT_INFO['university']}", "_______________________\nExternal Examiner\nDate of Examination: ____________"]
    ]
    for r_idx in range(2):
        for c_idx in range(2):
            cell = tbl_sig.cell(r_idx, c_idx)
            cell.width = Inches(2.9)
            set_cell_margins(cell, top=140, bottom=140, left=80, right=80)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.line_spacing = 1.2
            r = p.add_run(sig_data[r_idx][c_idx])
            r.font.name = 'Times New Roman'
            r.font.size = Pt(11)
            r.font.bold = True
            
    doc.add_page_break()
    
    # -------------------------------------------------------------
    # 3. DECLARATION PAGE
    # -------------------------------------------------------------
    add_styled_paragraph(doc, "DECLARATION", space_before=18, space_after=18, align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size_pt=16, color=COLOR_NAVY)
    
    decl_text = (
        f"We, the undersigned students of the {PROJECT_INFO['department']}, {PROJECT_INFO['school']}, {PROJECT_INFO['university']}, Hyderabad, "
        f"hereby declare that the Major Project Report entitled \"{PROJECT_INFO['title']} ({PROJECT_INFO['short_title']})\" is an authentic "
        f"record of our own research and software engineering work carried out under the esteemed guidance of {PROJECT_INFO['guide']}, "
        f"{PROJECT_INFO['guide_designation']}.\n\n"
        f"We confirm that the algorithms, software source code, empirical testing logs, and technical analyses presented in this report represent "
        f"our original contributions. All external data sources, benchmark research publications, and open-source software libraries have been "
        f"explicitly acknowledged and referenced in accordance with academic ethics.\n\n"
        f"We further declare that this report has not previously formed the basis for the award of any Degree, Diploma, Associateship, Fellowship, "
        f"or other similar title at this or any other higher educational institution."
    )
    add_styled_paragraph(doc, decl_text, space_before=6, space_after=24, line_spacing=1.5, size_pt=12)
    
    add_styled_paragraph(doc, f"Place: {PROJECT_INFO['place']}\nDate:  {PROJECT_INFO['date']}", space_before=4, space_after=28, line_spacing=1.3, align=WD_ALIGN_PARAGRAPH.LEFT, bold=True, size_pt=11.5)
    
    # Students Signature Table
    tbl_dec_sig = doc.add_table(rows=1, cols=3)
    tbl_dec_sig.alignment = WD_TABLE_ALIGNMENT.CENTER
    for idx, s in enumerate(STUDENT_DETAILS):
        cell = tbl_dec_sig.cell(0, idx)
        cell.width = Inches(1.95)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.line_spacing = 1.2
        r = p.add_run(f"___________________\n{s['name']}\n{s['roll']}")
        r.font.name = 'Times New Roman'
        r.font.size = Pt(11)
        r.font.bold = True
        
    doc.add_page_break()
    
    # -------------------------------------------------------------
    # 4. ACKNOWLEDGEMENT PAGE
    # -------------------------------------------------------------
    add_styled_paragraph(doc, "ACKNOWLEDGEMENT", space_before=18, space_after=18, align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size_pt=16, color=COLOR_NAVY)
    
    ack_p1 = (
        f"We express our profound gratitude to Mr. Chamakura Malla Reddy, Founder Chairman, and Dr. V. S. K. Reddy, Vice-Chancellor, "
        f"{PROJECT_INFO['university']}, for their visionary leadership, institutional patronage, and for fostering an environment of academic "
        f"and technological excellence."
    )
    ack_p2 = (
        f"We convey our deepest appreciation and sincere thanks to our esteemed Project Guide, {PROJECT_INFO['guide']}, {PROJECT_INFO['guide_designation']}, "
        f"for his invaluable mentorship, rigorous critique, and continuous technical encouragement throughout the entire duration of this project. "
        f"His deep insights into machine learning workflows, computer vision architectures, and rigorous academic methodology were instrumental in "
        f"bringing this project to successful completion."
    )
    ack_p3 = (
        f"We extend our sincere gratitude to {PROJECT_INFO['dean']}, {PROJECT_INFO['dean_designation']}, for providing exceptional departmental "
        f"facilities, laboratory infrastructure, and administrative encouragement."
    )
    ack_p4 = (
        f"We also thank the Project Coordinator, faculty members, and technical staff of the {PROJECT_INFO['department']} for their generous "
        f"support and constructive feedback during project milestone reviews."
    )
    ack_p5 = (
        f"Finally, we express our heartfelt debt of gratitude to our parents, family members, and peers whose unyielding patience, moral encouragement, "
        f"and sacrifices provided the enduring foundation for our academic pursuits."
    )
    add_styled_paragraph(doc, ack_p1, space_before=4, space_after=8, line_spacing=1.5, size_pt=12)
    add_styled_paragraph(doc, ack_p2, space_before=4, space_after=8, line_spacing=1.5, size_pt=12)
    add_styled_paragraph(doc, ack_p3, space_before=4, space_after=8, line_spacing=1.5, size_pt=12)
    add_styled_paragraph(doc, ack_p4, space_before=4, space_after=8, line_spacing=1.5, size_pt=12)
    add_styled_paragraph(doc, ack_p5, space_before=4, space_after=24, line_spacing=1.5, size_pt=12)
    
    # Names block
    p_ack_names = doc.add_paragraph()
    p_ack_names.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_ack_names.paragraph_format.line_spacing = 1.3
    r_an = p_ack_names.add_run(f"{STUDENT_DETAILS[0]['name']} ({STUDENT_DETAILS[0]['roll']})\n{STUDENT_DETAILS[1]['name']} ({STUDENT_DETAILS[1]['roll']})\n{STUDENT_DETAILS[2]['name']} ({STUDENT_DETAILS[2]['roll']})")
    r_an.font.name = 'Times New Roman'
    r_an.font.size = Pt(11.5)
    r_an.font.bold = True
    
    doc.add_page_break()
    
    # -------------------------------------------------------------
    # 5. ABSTRACT PAGE
    # -------------------------------------------------------------
    add_styled_paragraph(doc, "ABSTRACT", space_before=18, space_after=18, align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size_pt=16, color=COLOR_NAVY)
    
    abstract_paras = ABSTRACT_TEXT.split('\n\n')
    for ap in abstract_paras:
        add_styled_paragraph(doc, ap, space_before=4, space_after=8, line_spacing=1.5, size_pt=12)
        
    p_kw = doc.add_paragraph()
    p_kw.paragraph_format.space_before = Pt(14)
    p_kw.paragraph_format.space_after = Pt(6)
    r_kwt = p_kw.add_run("Keywords: ")
    r_kwt.font.name = 'Times New Roman'
    r_kwt.font.size = Pt(11)
    r_kwt.font.bold = True
    r_kw = p_kw.add_run("Optical Character Recognition, PaddleOCR, Food Label Analysis, Nutritional Grading, Machine Learning, Random Forest, XGBoost, Explainable AI, Consumer Health Guidance, Flask REST API.")
    r_kw.font.name = 'Times New Roman'
    r_kw.font.size = Pt(11)
    r_kw.font.italic = True
    
    doc.add_page_break()
    
    # -------------------------------------------------------------
    # 6. TABLE OF CONTENTS
    # -------------------------------------------------------------
    add_styled_paragraph(doc, "TABLE OF CONTENTS", space_before=18, space_after=18, align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size_pt=16, color=COLOR_NAVY)
    
    toc_items = [
        ("Certificate", "ii"),
        ("Declaration", "iii"),
        ("Acknowledgement", "iv"),
        ("Abstract", "v"),
        ("List of Figures", "viii"),
        ("List of Tables", "ix"),
        ("List of Abbreviations", "x"),
        ("CHAPTER 1: INTRODUCTION", "1"),
        ("  1.1 Background and Introduction", "1"),
        ("  1.2 Problem Definition", "2"),
        ("  1.3 Motivation", "3"),
        ("  1.4 Objectives of the Project", "4"),
        ("  1.5 Scope of the Project", "5"),
        ("  1.6 Limitations", "6"),
        ("  1.7 Organization of the Report", "7"),
        ("CHAPTER 2: LITERATURE SURVEY", "9"),
        ("  2.1 Introduction", "9"),
        ("  2.2 Existing Research on Food-Label Analysis", "9"),
        ("  2.3 Optical Character Recognition for Nutritional Labels", "10"),
        ("  2.4 Machine Learning for Nutritional Analysis and Classification", "10"),
        ("  2.5 Rule-Based Nutritional Grading Systems", "12"),
        ("  2.6 Existing Systems and Their Limitations", "13"),
        ("  2.7 Research Gap", "14"),
        ("  2.8 Summary", "14"),
        ("CHAPTER 3: METHODOLOGY", "15"),
        ("  3.1 Proposed System", "15"),
        ("  3.2 System Workflow", "15"),
        ("  3.3 Major Modules", "18"),
        ("  3.4 Image Upload and Preprocessing", "19"),
        ("  3.5 Optical Character Recognition", "19"),
        ("  3.6 OCR Text Cleaning", "20"),
        ("  3.7 Nutrition Information Extraction", "21"),
        ("  3.8 Ingredient, Additive, and Allergen Extraction", "22"),
        ("  3.9 Feature Engineering", "23"),
        ("  3.10 Rule-Based Nutritional Grading", "23"),
        ("  3.11 Machine Learning-Based Grade Prediction", "26"),
        ("  3.12 Health Assessment and Recommendation Generation", "26"),
        ("  3.13 Flask API and Frontend Integration", "27"),
        ("  3.14 Data Flow and Communication", "27"),
        ("  3.15 Summary", "28"),
        ("CHAPTER 4: SYSTEM DESIGN AND IMPLEMENTATION", "29"),
        ("  4.1 System Requirements", "29"),
        ("  4.2 System Architecture", "31"),
        ("  4.3 Architectural Components", "32"),
        ("  4.4 Data Flow Diagram", "32"),
        ("  4.5 Use-Case Diagram", "33"),
        ("  4.6 Module Design", "34"),
        ("  4.7 Dataset and Data Preparation", "34"),
        ("  4.8 OCR Implementation", "37"),
        ("  4.9 Nutrition Extraction Implementation", "37"),
        ("  4.10 Rule-Based Grading Algorithm", "38"),
        ("  4.11 Machine Learning Models", "38"),
        ("  4.12 Flask API Design", "39"),
        ("  4.13 Frontend Design", "40"),
        ("  4.14 Database or File-Based Data Storage, as Actually Implemented", "40"),
        ("  4.15 Error Handling and Missing-Data Management", "41"),
        ("  4.16 Security and Privacy Considerations", "41"),
        ("  4.17 Summary", "41"),
        ("CHAPTER 5: RESULTS, TESTING, AND DISCUSSION", "43"),
        ("  5.1 Introduction", "43"),
        ("  5.2 Experimental Setup", "43"),
        ("  5.3 Functional Testing", "43"),
        ("  5.4 OCR and Nutritional Extraction Results", "47"),
        ("  5.5 Rule-Based Grading Results", "48"),
        ("  5.6 Machine Learning Model Evaluation", "48"),
        ("  5.7 Comparative Model Analysis", "49"),
        ("  5.8 Frontend Results and Screenshots", "52"),
        ("  5.9 API Testing", "53"),
        ("  5.10 Error Handling and Limitations", "54"),
        ("  5.11 Discussion", "55"),
        ("  5.12 Summary", "55"),
        ("CHAPTER 6: CONCLUSION AND FUTURE SCOPE", "56"),
        ("  6.1 Project Conclusion", "56"),
        ("  6.2 Objectives Achieved", "56"),
        ("  6.3 Current Limitations", "57"),
        ("  6.4 Future Enhancements", "57"),
        ("CHAPTER 7: APPENDICES", "59"),
        ("  7.1 Dataset Description", "59"),
        ("  7.2 Software Requirements Specification", "59"),
        ("  7.3 Hardware Requirements", "60"),
        ("  7.4 API Endpoint Summary", "60"),
        ("  7.5 Sample Input and Output", "60"),
        ("  7.6 Selected Pseudocode", "62"),
        ("  7.7 Test Cases and Results", "63"),
        ("  7.8 Additional Screenshots", "65"),
        ("REFERENCES", "68")
    ]
    
    tbl_toc = doc.add_table(rows=len(toc_items), cols=2)
    tbl_toc.alignment = WD_TABLE_ALIGNMENT.CENTER
    for idx, (title, page) in enumerate(toc_items):
        c_title = tbl_toc.cell(idx, 0)
        c_page = tbl_toc.cell(idx, 1)
        c_title.width = Inches(5.0)
        c_page.width = Inches(0.8)
        
        p_t = c_title.paragraphs[0]
        p_t.paragraph_format.space_before = Pt(1)
        p_t.paragraph_format.space_after = Pt(1)
        p_t.paragraph_format.line_spacing = 1.15
        r_t = p_t.add_run(title)
        r_t.font.name = 'Times New Roman'
        r_t.font.size = Pt(10.5)
        if "CHAPTER" in title or title in ["Certificate", "Declaration", "Acknowledgement", "Abstract", "REFERENCES", "List of Figures", "List of Tables", "List of Abbreviations"]:
            r_t.font.bold = True
            if "CHAPTER" in title:
                r_t.font.color.rgb = COLOR_NAVY
                
        p_p = c_page.paragraphs[0]
        p_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p_p.paragraph_format.space_before = Pt(1)
        p_p.paragraph_format.space_after = Pt(1)
        p_p.paragraph_format.line_spacing = 1.15
        r_p = p_p.add_run(page)
        r_p.font.name = 'Times New Roman'
        r_p.font.size = Pt(10.5)
        if "CHAPTER" in title or title in ["Certificate", "Declaration", "Acknowledgement", "Abstract", "REFERENCES"]:
            r_p.font.bold = True
            
    doc.add_page_break()
    
    # -------------------------------------------------------------
    # 7. LIST OF FIGURES
    # -------------------------------------------------------------
    add_styled_paragraph(doc, "LIST OF FIGURES", space_before=18, space_after=18, align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size_pt=16, color=COLOR_NAVY)
    
    figures_list = [
        ("Figure 3.1", "FoodSense AI End-to-End System Processing Pipeline", "17"),
        ("Figure 3.2", "Ten-Stage High-Level System Workflow Flowchart", "18"),
        ("Figure 4.1", "FoodSense AI Layered Software Architecture and Component Interaction", "31"),
        ("Figure 4.2", "Data Flow Diagram (DFD Level 1) for Ingestion, OCR, and Nutritional Analysis", "33"),
        ("Figure 4.3", "Dual Nutritional Grading Architecture: Deterministic Rules vs ML Prediction", "38"),
        ("Figure 4.4", "UML Use Case Diagram for FoodSense AI Web Platform and REST API", "34"),
        ("Figure 4.5", "Flask Application Module Hierarchy and API Service Decomposition", "39"),
        ("Figure 4.6", "Data Preparation, Feature Engineering, and Model Evaluation Pipeline", "35"),
        ("Figure 5.1", "Desktop User Interface: File Upload Zone and Drag-and-Drop Area", "47"),
        ("Figure 5.2", "Terminal Execution Output: PaddleOCR Text Detection and Confidence Scores", "48"),
        ("Figure 5.3", "REST API JSON Payload: /api/analyze-image Structured Response", "54"),
        ("Figure 5.4", "Nutritional Analysis Results Dashboard: Grade C Assessment and Macro Cards", "53"),
        ("Figure 5.5", "Explainable Health Assessment and Line-by-Line 'Why This Grade?' Deduction Audit", "53"),
        ("Figure 5.6", "Actionable Guidance: Diabetes & Heart Health Considerations, Recommendations, and Allergens", "53"),
        ("Figure 5.7", "Confusion Matrices for Evaluated Models on Extended Dataset (RF, SVM, XGBoost)", "52"),
        ("Figure 7.1", "Sample Input Test Packaging Label: Maggi 2-Minute Noodles Nutrition Facts", "66")
    ]
    
    tbl_lof = doc.add_table(rows=len(figures_list), cols=3)
    tbl_lof.alignment = WD_TABLE_ALIGNMENT.CENTER
    for idx, (num, cap, page) in enumerate(figures_list):
        c_num = tbl_lof.cell(idx, 0)
        c_cap = tbl_lof.cell(idx, 1)
        c_page = tbl_lof.cell(idx, 2)
        c_num.width = Inches(1.2)
        c_cap.width = Inches(4.0)
        c_page.width = Inches(0.6)
        
        p1 = c_num.paragraphs[0]
        p1.paragraph_format.line_spacing = 1.15
        r1 = p1.add_run(num)
        r1.font.name = 'Times New Roman'
        r1.font.size = Pt(10)
        r1.font.bold = True
        r1.font.color.rgb = COLOR_NAVY
        
        p2 = c_cap.paragraphs[0]
        p2.paragraph_format.line_spacing = 1.15
        r2 = p2.add_run(cap)
        r2.font.name = 'Times New Roman'
        r2.font.size = Pt(10)
        
        p3 = c_page.paragraphs[0]
        p3.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p3.paragraph_format.line_spacing = 1.15
        r3 = p3.add_run(page)
        r3.font.name = 'Times New Roman'
        r3.font.size = Pt(10)
        
    doc.add_page_break()
    
    # -------------------------------------------------------------
    # 8. LIST OF TABLES
    # -------------------------------------------------------------
    add_styled_paragraph(doc, "LIST OF TABLES", space_before=18, space_after=18, align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size_pt=16, color=COLOR_NAVY)
    
    tables_list = [
        ("Table 2.1", "Summary of Key Literature in Automated Food Label Analysis and Nutritional Grading", "11"),
        ("Table 3.1", "Supported Nutrients, Extraction Patterns, and Standardization Rules", "21"),
        ("Table 3.2", "Rule-Based Scoring Deduction and Addition Thresholds", "24"),
        ("Table 3.3", "Nutritional Score Boundaries, Health Assessments, and Grade Mapping Criteria", "25"),
        ("Table 4.1", "Hardware Requirements Specification", "29"),
        ("Table 4.2", "Software Requirements and Core Technology Stack", "30"),
        ("Table 4.3", "Comprehensive Feature Schema (17 Features) for Machine Learning Classification", "35"),
        ("Table 4.4", "Flask API Route Specifications and HTTP Status Codes", "39"),
        ("Table 5.1", "Pytest Automated Functional Test Suite Execution Summary (36 Tests)", "44"),
        ("Table 5.2", "Headless DOM Frontend Interface Verification Suite (143 Checks)", "46"),
        ("Table 5.3", "Experimental Model Performance Comparison on the 20-Product OCR Benchmark Dataset", "50"),
        ("Table 5.4", "Comprehensive Model Performance Comparison on the 520-Row Extended ML Dataset", "50"),
        ("Table 5.5", "Per-Class Evaluation Metrics (Precision, Recall, F1-Score, Support) on Extended Dataset", "51"),
        ("Table 7.1", "Comprehensive Test Cases, Execution Conditions, and Verification Results", "63")
    ]
    
    tbl_lot = doc.add_table(rows=len(tables_list), cols=3)
    tbl_lot.alignment = WD_TABLE_ALIGNMENT.CENTER
    for idx, (num, cap, page) in enumerate(tables_list):
        c_num = tbl_lot.cell(idx, 0)
        c_cap = tbl_lot.cell(idx, 1)
        c_page = tbl_lot.cell(idx, 2)
        c_num.width = Inches(1.2)
        c_cap.width = Inches(4.0)
        c_page.width = Inches(0.6)
        
        p1 = c_num.paragraphs[0]
        p1.paragraph_format.line_spacing = 1.15
        r1 = p1.add_run(num)
        r1.font.name = 'Times New Roman'
        r1.font.size = Pt(10)
        r1.font.bold = True
        r1.font.color.rgb = COLOR_NAVY
        
        p2 = c_cap.paragraphs[0]
        p2.paragraph_format.line_spacing = 1.15
        r2 = p2.add_run(cap)
        r2.font.name = 'Times New Roman'
        r2.font.size = Pt(10)
        
        p3 = c_page.paragraphs[0]
        p3.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p3.paragraph_format.line_spacing = 1.15
        r3 = p3.add_run(page)
        r3.font.name = 'Times New Roman'
        r3.font.size = Pt(10)
        
    doc.add_page_break()
    
    # -------------------------------------------------------------
    # 9. LIST OF ABBREVIATIONS
    # -------------------------------------------------------------
    add_styled_paragraph(doc, "LIST OF ABBREVIATIONS", space_before=18, space_after=18, align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size_pt=16, color=COLOR_NAVY)
    
    tbl_abbr = doc.add_table(rows=len(ABBREVIATIONS), cols=2)
    tbl_abbr.alignment = WD_TABLE_ALIGNMENT.CENTER
    for idx, (abbr, exp) in enumerate(ABBREVIATIONS):
        c_abbr = tbl_abbr.cell(idx, 0)
        c_exp = tbl_abbr.cell(idx, 1)
        c_abbr.width = Inches(1.8)
        c_exp.width = Inches(4.0)
        
        p1 = c_abbr.paragraphs[0]
        p1.paragraph_format.line_spacing = 1.15
        r1 = p1.add_run(abbr)
        r1.font.name = 'Times New Roman'
        r1.font.size = Pt(10)
        r1.font.bold = True
        r1.font.color.rgb = COLOR_NAVY
        
        p2 = c_exp.paragraphs[0]
        p2.paragraph_format.line_spacing = 1.15
        r2 = p2.add_run(exp)
        r2.font.name = 'Times New Roman'
        r2.font.size = Pt(10)
        
    doc.add_page_break()
    
    # -------------------------------------------------------------
    # SECTION 2: MAIN BODY (Chapters 1 to 7 and References)
    # -------------------------------------------------------------
    sec1 = doc.add_section(docx.enum.section.WD_SECTION.NEW_PAGE)
    sec1.page_width = Inches(8.27)
    sec1.page_height = Inches(11.69)
    sec1.top_margin = Inches(1.0)
    sec1.bottom_margin = Inches(1.0)
    sec1.left_margin = Inches(1.25)
    sec1.right_margin = Inches(1.0)
    
    # Unlink header & footer
    sec1.header.is_linked_to_previous = False
    sec1.footer.is_linked_to_previous = False
    
    # Header
    hdr = sec1.header.paragraphs[0]
    hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r_hdr = hdr.add_run("Malla Reddy University — B.Tech Major Project Report  |  FoodSense AI")
    r_hdr.font.name = 'Times New Roman'
    r_hdr.font.size = Pt(8.5)
    r_hdr.font.italic = True
    r_hdr.font.color.rgb = COLOR_MUTED
    
    # Footer - Arabic numerals centered, restart at 1
    ftr = sec1.footer.paragraphs[0]
    ftr.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_ftr = ftr.add_run()
    r_ftr.font.name = 'Times New Roman'
    r_ftr.font.size = Pt(10)
    set_page_number(r_ftr)
    
    # Restart page number at 1
    sectPr = sec1._sectPr
    pgNumType = parse_xml(f'<w:pgNumType {nsdecls("w")} w:fmt="decimal" w:start="1"/>')
    sectPr.append(pgNumType)
    
    # -------------------------------------------------------------
    # CHAPTER 1
    # -------------------------------------------------------------
    add_chapter_title(doc, CHAPTER_1["title"])
    for sec in CHAPTER_1["sections"]:
        add_heading_1(doc, f"{sec['id']} {sec['title']}")
        for p_text in sec["paragraphs"]:
            add_styled_paragraph(doc, p_text)
            
    doc.add_page_break()
    
    # -------------------------------------------------------------
    # CHAPTER 2
    # -------------------------------------------------------------
    add_chapter_title(doc, CHAPTER_2["title"])
    for sec in CHAPTER_2["sections"]:
        add_heading_1(doc, f"{sec['id']} {sec['title']}")
        for p_text in sec["paragraphs"]:
            add_styled_paragraph(doc, p_text)
        if sec["id"] == "2.4":
            add_data_table(doc, TABLE_2_1, col_widths=[1.1, 1.1, 1.1, 0.9, 0.9, 0.9])
            
    doc.add_page_break()
    
    # -------------------------------------------------------------
    # CHAPTER 3
    # -------------------------------------------------------------
    add_chapter_title(doc, CHAPTER_3["title"])
    for sec in CHAPTER_3["sections"]:
        add_heading_1(doc, f"{sec['id']} {sec['title']}")
        for p_text in sec["paragraphs"]:
            add_styled_paragraph(doc, p_text)
        if sec["id"] == "3.2":
            add_figure_image(doc, 'template_input/food_label_system_architecture.png', "Figure 3.1: FoodSense AI End-to-End System Processing Pipeline", width_inches=5.8)
            add_figure_image(doc, 'template_input/food_label_analyzer_system_flow.png', "Figure 3.2: Ten-Stage High-Level System Workflow Flowchart", width_inches=5.8)
        elif sec["id"] == "3.7":
            add_data_table(doc, TABLE_3_1, col_widths=[1.0, 1.6, 0.8, 1.4, 1.2])
        elif sec["id"] == "3.10":
            add_data_table(doc, TABLE_3_2, col_widths=[1.2, 1.5, 1.1, 2.2])
            add_data_table(doc, TABLE_3_3, col_widths=[1.0, 1.0, 1.2, 1.2, 1.6])
            
    doc.add_page_break()
    
    # -------------------------------------------------------------
    # CHAPTER 4
    # -------------------------------------------------------------
    add_chapter_title(doc, CHAPTER_4["title"])
    for sec in CHAPTER_4["sections"]:
        add_heading_1(doc, f"{sec['id']} {sec['title']}")
        for p_text in sec["paragraphs"]:
            add_styled_paragraph(doc, p_text)
        if sec["id"] == "4.1":
            add_data_table(doc, TABLE_4_1, col_widths=[1.3, 1.5, 1.5, 1.7])
            add_data_table(doc, TABLE_4_2, col_widths=[1.6, 0.8, 1.0, 2.6])
        elif sec["id"] == "4.4":
            add_figure_image(doc, 'template_input/dfd_level1_diagram.png', "Figure 4.2: Data Flow Diagram (DFD Level 1) for Ingestion, OCR, and Nutritional Analysis", width_inches=5.8)
        elif sec["id"] == "4.5":
            add_figure_image(doc, 'template_input/use_case_diagram.png', "Figure 4.4: UML Use Case Diagram for FoodSense AI Web Platform and REST API", width_inches=5.8)
        elif sec["id"] == "4.7":
            add_figure_image(doc, 'template_input/dataset_processing_pipeline.png', "Figure 4.6: Data Preparation, Feature Engineering, and Model Evaluation Pipeline", width_inches=5.8)
            add_data_table(doc, TABLE_4_3, col_widths=[0.5, 1.5, 0.7, 0.8, 1.1, 1.4])
        elif sec["id"] == "4.10":
            add_figure_image(doc, 'template_input/rule_vs_ml_workflow.png', "Figure 4.3: Dual Nutritional Grading Architecture: Deterministic Rules vs ML Prediction", width_inches=5.8)
        elif sec["id"] == "4.12":
            add_data_table(doc, TABLE_4_4, col_widths=[1.4, 0.7, 1.2, 0.6, 1.0, 1.1])
            
    doc.add_page_break()
    
    # -------------------------------------------------------------
    # CHAPTER 5
    # -------------------------------------------------------------
    add_chapter_title(doc, CHAPTER_5["title"])
    for sec in CHAPTER_5["sections"]:
        add_heading_1(doc, f"{sec['id']} {sec['title']}")
        for p_text in sec["paragraphs"]:
            add_styled_paragraph(doc, p_text)
        if sec["id"] == "5.3":
            add_data_table(doc, TABLE_5_1, col_widths=[1.6, 1.3, 0.5, 0.5, 0.5, 0.6, 1.0])
            add_data_table(doc, TABLE_5_2, col_widths=[2.4, 0.6, 0.5, 0.5, 2.0])
            add_figure_image(doc, 'reports/screenshots/desktop_home.png', "Figure 5.1: Desktop User Interface: File Upload Zone and Drag-and-Drop Area", width_inches=5.8)
        elif sec["id"] == "5.4":
            add_figure_image(doc, 'template_input/FoodSense_OCR_Output.png', "Figure 5.2: Terminal Execution Output: PaddleOCR Text Detection and Confidence Scores", width_inches=5.6)
        elif sec["id"] == "5.7":
            add_data_table(doc, TABLE_5_3, col_widths=[1.4, 0.8, 0.7, 0.7, 0.7, 0.7, 0.7, 0.6])
            add_data_table(doc, TABLE_5_4, col_widths=[1.6, 0.8, 0.7, 0.7, 0.7, 0.7, 0.7, 0.6])
            add_data_table(doc, TABLE_5_5, col_widths=[0.7, 0.6, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5])
        elif sec["id"] == "5.8":
            add_figure_image(doc, 'template_input/extracted_pptx_images/image5.png', "Figure 5.4: Nutritional Analysis Results Dashboard: Grade C Assessment and Macro Cards", width_inches=5.8)
            add_figure_image(doc, 'template_input/extracted_pptx_images/image6.png', "Figure 5.5: Explainable Health Assessment and Line-by-Line 'Why This Grade?' Deduction Audit", width_inches=5.8)
            add_figure_image(doc, 'template_input/extracted_pptx_images/image7.png', "Figure 5.6: Actionable Guidance: Diabetes & Heart Health Considerations, Recommendations, and Allergens", width_inches=5.8)
        elif sec["id"] == "5.9":
            add_figure_image(doc, 'template_input/FoodSense_API_JSON_Response.png', "Figure 5.3: REST API JSON Payload: /api/analyze-image Structured Response", width_inches=5.6)
            
    doc.add_page_break()
    
    # -------------------------------------------------------------
    # CHAPTER 6
    # -------------------------------------------------------------
    add_chapter_title(doc, CHAPTER_6["title"])
    for sec in CHAPTER_6["sections"]:
        add_heading_1(doc, f"{sec['id']} {sec['title']}")
        for p_text in sec["paragraphs"]:
            add_styled_paragraph(doc, p_text)
            
    doc.add_page_break()
    
    # -------------------------------------------------------------
    # CHAPTER 7
    # -------------------------------------------------------------
    add_chapter_title(doc, CHAPTER_7["title"])
    for sec in CHAPTER_7["sections"]:
        add_heading_1(doc, f"{sec['id']} {sec['title']}")
        for p_text in sec["paragraphs"]:
            add_styled_paragraph(doc, p_text)
        if sec["id"] == "7.6":
            pass # code already embedded in text
        elif sec["id"] == "7.7":
            add_data_table(doc, TABLE_7_1, col_widths=[0.7, 1.2, 1.4, 1.4, 1.3, 0.6])
        elif sec["id"] == "7.8":
            add_figure_image(doc, 'template_input/review_cover.jpeg', "Figure 7.1: Sample Input Test Packaging Label: Maggi 2-Minute Noodles Nutrition Facts", width_inches=4.2)
            
    doc.add_page_break()
    
    # -------------------------------------------------------------
    # REFERENCES
    # -------------------------------------------------------------
    add_styled_paragraph(doc, "REFERENCES", space_before=18, space_after=18, align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size_pt=16, color=COLOR_NAVY)
    
    for idx, ref in enumerate(REFERENCES):
        p_ref = doc.add_paragraph()
        p_ref.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p_ref.paragraph_format.space_before = Pt(3)
        p_ref.paragraph_format.space_after = Pt(6)
        p_ref.paragraph_format.line_spacing = 1.25
        p_ref.paragraph_format.left_indent = Inches(0.4)
        p_ref.paragraph_format.first_line_indent = Inches(-0.4)
        
        r_num = p_ref.add_run(f"[{idx+1}] ")
        r_num.font.name = 'Times New Roman'
        r_num.font.size = Pt(10.5)
        r_num.font.bold = True
        r_num.font.color.rgb = COLOR_NAVY
        
        r_txt = p_ref.add_run(ref)
        r_txt.font.name = 'Times New Roman'
        r_txt.font.size = Pt(10.5)
        r_txt.font.color.rgb = COLOR_CHARCOAL
        
    out_dir = "FoodSense_AI_Documentation"
    os.makedirs(out_dir, exist_ok=True)
    out_docx = os.path.join(out_dir, "FoodSense_AI_Major_Project_Report.docx")
    doc.save(out_docx)
    print(f"Report generated successfully: {out_docx}")
    print(f"File size: {os.path.getsize(out_docx):,} bytes")

if __name__ == "__main__":
    build_document()
