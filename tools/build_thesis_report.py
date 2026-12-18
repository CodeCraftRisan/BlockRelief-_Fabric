from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "outputs" / "thesis-report"
ASSET_DIR = OUT_DIR / "assets"
OUT_DIR.mkdir(parents=True, exist_ok=True)
ASSET_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT = OUT_DIR / "BlockRelief_Detailed_Project_Report.docx"

NAVY = "163A5F"
BLUE = "2E6F9E"
LIGHT_BLUE = "EAF3F8"
PALE_BLUE = "F5F9FC"
GRAY = "D9D9D9"
MID_GRAY = "666666"
WHITE = "FFFFFF"
BLACK = "000000"


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=100, start=120, bottom=100, end=120) -> None:
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{margin}"))
        if node is None:
            node = OxmlElement(f"w:{margin}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_table_borders(table, color=GRAY, size="6") -> None:
    tbl_pr = table._tbl.tblPr
    borders = tbl_pr.first_child_found_in("w:tblBorders")
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = borders.find(qn(f"w:{edge}"))
        if tag is None:
            tag = OxmlElement(f"w:{edge}")
            borders.append(tag)
        tag.set(qn("w:val"), "single")
        tag.set(qn("w:sz"), size)
        tag.set(qn("w:color"), color)


def set_repeat_table_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def set_col_widths(table, widths) -> None:
    for row in table.rows:
        for idx, width in enumerate(widths):
            if idx < len(row.cells):
                row.cells[idx].width = Inches(width)


def add_page_number(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run()
    fld_char1 = OxmlElement("w:fldChar")
    fld_char1.set(qn("w:fldCharType"), "begin")
    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = "PAGE"
    fld_char2 = OxmlElement("w:fldChar")
    fld_char2.set(qn("w:fldCharType"), "end")
    run._r.extend([fld_char1, instr_text, fld_char2])


def add_caption(doc, text: str) -> None:
    p = doc.add_paragraph(style="Caption")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(text)


def add_body(doc, text: str, bold_lead: str | None = None) -> None:
    p = doc.add_paragraph(style="Body Text")
    if bold_lead:
        p.add_run(bold_lead).bold = True
    p.add_run(text)


def add_bullets(doc, items) -> None:
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        p.add_run(item)


def add_numbered(doc, items) -> None:
    for index, item in enumerate(items, start=1):
        p = doc.add_paragraph(style="Body Text")
        p.paragraph_format.left_indent = Inches(.28)
        p.paragraph_format.first_line_indent = Inches(-.22)
        p.add_run(f"{index}.  ").bold = True
        p.add_run(item)


def add_table(doc, headers, rows, widths=None, font_size=9.0, alignments=None):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    set_table_borders(table)
    header = table.rows[0]
    set_repeat_table_header(header)
    for idx, label in enumerate(headers):
        cell = header.cells[idx]
        set_cell_shading(cell, NAVY)
        set_cell_margins(cell)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(str(label))
        r.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)
        r.font.size = Pt(font_size)
    for ridx, row in enumerate(rows):
        cells = table.add_row().cells
        for idx, value in enumerate(row):
            cell = cells[idx]
            if ridx % 2:
                set_cell_shading(cell, PALE_BLUE)
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = cell.paragraphs[0]
            p.alignment = (alignments[idx] if alignments else WD_ALIGN_PARAGRAPH.LEFT)
            r = p.add_run(str(value))
            r.font.size = Pt(font_size)
    if widths:
        set_col_widths(table, widths)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return table


def add_code_block(doc, code: str) -> None:
    p = doc.add_paragraph(style="Code")
    p.paragraph_format.keep_together = True
    p.add_run(code)


def _font(size: int, bold: bool = False):
    candidates = [
        Path("C:/Windows/Fonts") / ("arialbd.ttf" if bold else "arial.ttf"),
        Path("C:/Windows/Fonts") / ("calibrib.ttf" if bold else "calibri.ttf"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size)
    return ImageFont.load_default()


def _multiline_center(draw, xy, text, font, fill="#102A43", spacing=8):
    draw.multiline_text(xy, text, font=font, fill=fill, anchor="mm", align="center", spacing=spacing)


def _arrow(draw, start, end, fill="#2E6F9E", width=5):
    draw.line([start, end], fill=fill, width=width)
    angle = math.atan2(end[1] - start[1], end[0] - start[0])
    length = 15
    for offset in (2.55, -2.55):
        point = (end[0] + length * math.cos(angle + offset), end[1] + length * math.sin(angle + offset))
        draw.line([end, point], fill=fill, width=width)


def save_diagram(path: Path, boxes, arrows, title, figsize=(10, 5.4)) -> None:
    width = 1800
    height = int(width * figsize[1] / figsize[0])
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    draw.text((width/2, 48), title, font=_font(38, True), fill="#000000", anchor="ma")
    top_pad = 90
    usable_h = height - top_pad - 20
    for x, y, w, h, label, color in boxes:
        left = int(x * width); right = int((x+w) * width)
        # Matplotlib coordinates are bottom-up; PIL coordinates are top-down.
        bottom = int(top_pad + (1-y) * usable_h)
        top = int(top_pad + (1-y-h) * usable_h)
        draw.rounded_rectangle((left, top, right, bottom), radius=20, fill=color, outline="#163A5F", width=4)
        _multiline_center(draw, ((left+right)/2, (top+bottom)/2), label, _font(25), spacing=7)
    for x1, y1, x2, y2 in arrows:
        p1 = (int(x1*width), int(top_pad + (1-y1)*usable_h))
        p2 = (int(x2*width), int(top_pad + (1-y2)*usable_h))
        _arrow(draw, p1, p2)
    image.save(path, dpi=(220, 220))


def build_assets():
    registration = pd.read_csv(ROOT / "data" / "blockchain_registration_input.csv")
    metrics = json.loads((ROOT / "ml" / "evaluation" / "metrics.json").read_text(encoding="utf-8"))

    save_diagram(
        ASSET_DIR / "architecture.png",
        [
            (0.03, .62, .18, .17, "Volunteer CSV\nDonor and admin input", "#EAF3F8"),
            (0.28, .62, .18, .17, "Flask service\nValidation OTP ML", "#DDEEF6"),
            (0.54, .62, .18, .17, "Fabric chaincode\nLedger and policies", "#CDE6F3"),
            (0.79, .62, .18, .17, "Org1 Org2 Org3\nGovernment NGO Bank", "#EAF3F8"),
            (0.16, .22, .21, .17, "Fuzzy AHP engine\nScore and allocation", "#F2F7FA"),
            (0.44, .22, .21, .17, "Off chain settlement\nReceipt bank SMS", "#F2F7FA"),
            (0.72, .22, .21, .17, "Web portals and map\nAudit campaigns status", "#F2F7FA"),
        ],
        [(.21, .705, .28, .705), (.46, .705, .54, .705), (.72, .705, .79, .705),
         (.37, .305, .44, .305), (.65, .305, .72, .305), (.37, .39, .55, .62),
         (.65, .62, .82, .39)],
        "BlockRelief system architecture",
    )

    save_diagram(
        ASSET_DIR / "dynamic_pipeline.png",
        [
            (.02, .42, .15, .2, "CSV row\nPENDING", "#EAF3F8"),
            (.22, .42, .15, .2, "Validate fields\nand location", "#DDEEF6"),
            (.42, .42, .15, .2, "Fuzzy AHP\nscore", "#CDE6F3"),
            (.62, .42, .15, .2, "Register region\nand victim", "#DDEEF6"),
            (.82, .42, .15, .2, "Recalculate and\nrefresh map", "#EAF3F8"),
        ],
        [(.17, .52, .22, .52), (.37, .52, .42, .52), (.57, .52, .62, .52), (.77, .52, .82, .52)],
        "Dynamic volunteer input pipeline",
        figsize=(10, 3.2),
    )

    save_diagram(
        ASSET_DIR / "payment_flow.png",
        [
            (.02, .42, .16, .2, "Proposal\nPENDING", "#EAF3F8"),
            (.23, .42, .16, .2, "Org approvals\nMSPID map", "#DDEEF6"),
            (.44, .42, .16, .2, "Two of three\nAPPROVED", "#CDE6F3"),
            (.65, .42, .16, .2, "Receipt hash\nand execution", "#DDEEF6"),
            (.84, .42, .14, .2, "Payment\nEXECUTED", "#EAF3F8"),
            (.23, .10, .16, .16, "Reject with\nreason", "#F7EDEE"),
        ],
        [(.18, .52, .23, .52), (.39, .52, .44, .52), (.60, .52, .65, .52), (.81, .52, .84, .52),
         (.31, .42, .31, .26)],
        "Application layer multi organization payment workflow",
        figsize=(10, 3.5),
    )

    weights = {
        "Flood exposure": .4146804,
        "House damage": .2572929,
        "Vulnerable members": .1528947,
        "Income poverty": .0875660,
        "Household size": .0875660,
    }
    image = Image.new("RGB", (1800, 900), "white")
    draw = ImageDraw.Draw(image)
    draw.text((900, 45), "Fuzzy AHP criterion weights", font=_font(38, True), fill="black", anchor="ma")
    labels, values = list(weights.keys()), list(weights.values())
    colors = ["#2E6F9E", "#3F82AD", "#5595BA", "#79AEC9", "#9FC6D9"]
    for idx, (label, val) in enumerate(zip(labels, values)):
        y = 150 + idx * 132
        draw.text((360, y+35), label, font=_font(27), fill="#102A43", anchor="rm")
        draw.rounded_rectangle((390, y, 390+int(val/0.46*1100), y+70), radius=12, fill=colors[idx])
        draw.text((420+int(val/0.46*1100), y+35), f"{val:.4f}", font=_font(26), fill="#102A43", anchor="lm")
    draw.text((940, 850), "Normalized AHP weight", font=_font(25), fill="#333333", anchor="mm")
    image.save(ASSET_DIR / "ahp_weights.png", dpi=(220, 220))

    region = registration.groupby("RegionID").agg(
        beneficiaries=("Victim_ID", "nunique"),
        mean_score=("Vulnerability_Score", "mean"),
    ).sort_values("mean_score", ascending=False)
    image = Image.new("RGB", (1800, 950), "white")
    draw = ImageDraw.Draw(image)
    draw.text((900, 45), "Current beneficiary dataset by region", font=_font(38, True), fill="black", anchor="ma")
    left, top, bottom = 160, 140, 780
    plot_w, plot_h = 1480, bottom-top
    max_b = max(region.beneficiaries) * 1.15
    x_positions = []
    for i, (name, row) in enumerate(region.iterrows()):
        cx = left + int((i+.5)*plot_w/len(region)); x_positions.append(cx)
        bar_w = 150
        y = bottom - int(row.beneficiaries/max_b*plot_h)
        draw.rectangle((cx-bar_w//2, y, cx+bar_w//2, bottom), fill="#B7D6E6", outline="#2E6F9E", width=3)
        draw.text((cx, y-12), str(int(row.beneficiaries)), font=_font(24), fill="#163A5F", anchor="ms")
        draw.text((cx, bottom+35), name, font=_font(23), fill="#222222", anchor="ma")
    points=[]
    for cx, score in zip(x_positions, region.mean_score*100):
        y = bottom - int(score/100*plot_h)
        points.append((cx,y))
    draw.line(points, fill="#B33A3A", width=7)
    for (cx,y), score in zip(points, region.mean_score*100):
        draw.ellipse((cx-10,y-10,cx+10,y+10), fill="#B33A3A")
        draw.text((cx, y-18), f"{score:.1f}", font=_font(21), fill="#B33A3A", anchor="ms")
    draw.line((left,bottom,left+plot_w,bottom), fill="#444444", width=3)
    draw.text((95, 450), "Beneficiaries", font=_font(25), fill="#333333", anchor="mm")
    draw.text((1625, 450), "Mean score", font=_font(25), fill="#B33A3A", anchor="mm")
    image.save(ASSET_DIR / "region_dataset.png", dpi=(220,220))

    models = ["Isolation Forest", "Z score baseline", "LOF baseline"]
    f1 = [metrics["isof"]["f1"]["mean"], metrics["zscore"]["f1"]["mean"], metrics["lof"]["f1"]["mean"]]
    auc = [metrics["isof"]["roc_auc"]["mean"], metrics["zscore"]["roc_auc"]["mean"], metrics["lof"]["roc_auc"]["mean"]]
    image = Image.new("RGB", (1800, 900), "white")
    draw = ImageDraw.Draw(image)
    draw.text((900, 42), "Synthetic fraud benchmark using five fold cross validation", font=_font(36, True), fill="black", anchor="ma")
    left, top, bottom, plot_w = 170, 140, 730, 1450
    group_w = plot_w/3
    for i, (name, fv, av) in enumerate(zip(models, f1, auc)):
        cx = left + int((i+.5)*group_w)
        for dx, value, color in ((-65,fv,"#2E6F9E"),(65,av,"#8CBBD2")):
            y = bottom-int(value*550)
            draw.rectangle((cx+dx-45,y,cx+dx+45,bottom),fill=color)
            draw.text((cx+dx,y-10),f"{value:.3f}",font=_font(22),fill="#222222",anchor="ms")
        draw.text((cx,bottom+35),name,font=_font(24),fill="#222222",anchor="ma")
    draw.line((left,bottom,left+plot_w,bottom),fill="#444444",width=3)
    draw.rectangle((620,820,655,850),fill="#2E6F9E"); draw.text((670,835),"F1",font=_font(22),fill="#222222",anchor="lm")
    draw.rectangle((880,820,915,850),fill="#8CBBD2"); draw.text((930,835),"ROC AUC",font=_font(22),fill="#222222",anchor="lm")
    image.save(ASSET_DIR / "ml_metrics.png", dpi=(220,220))

    image = Image.new("RGB", (1900, 360), "white")
    draw = ImageDraw.Draw(image)
    math_font = _font(52)
    draw.text((950, 105), "V_i = SUM(j=1..5) [w_j x mu_j(x_ij)]", font=math_font, fill="#000000", anchor="mm")
    draw.text((950, 255), "A_i = 0.90 x T_r x V_i / SUM(k in r) V_k", font=math_font, fill="#000000", anchor="mm")
    image.save(ASSET_DIR / "equations.png", dpi=(260,260))


def configure_document(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(.78)
    section.bottom_margin = Inches(.72)
    section.left_margin = Inches(.82)
    section.right_margin = Inches(.82)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Arial"
    normal._element.rPr.rFonts.set(qn("w:ascii"), "Arial")
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), "Arial")
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = RGBColor(0, 0, 0)
    normal.paragraph_format.space_after = Pt(5)
    normal.paragraph_format.line_spacing = 1.13

    title = styles["Title"]
    title.font.name = "Arial"
    title._element.rPr.rFonts.set(qn("w:ascii"), "Arial")
    title._element.rPr.rFonts.set(qn("w:hAnsi"), "Arial")
    title.font.size = Pt(25)
    title.font.bold = True
    title.font.color.rgb = RGBColor(0, 0, 0)
    title.paragraph_format.space_after = Pt(16)
    title_ppr = title._element.get_or_add_pPr()
    title_border = title_ppr.find(qn("w:pBdr"))
    if title_border is not None:
        title_ppr.remove(title_border)

    for name, size in (("Heading 1", 16), ("Heading 2", 13), ("Heading 3", 11.5)):
        st = styles[name]
        st.font.name = "Arial"
        st._element.rPr.rFonts.set(qn("w:ascii"), "Arial")
        st._element.rPr.rFonts.set(qn("w:hAnsi"), "Arial")
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = RGBColor(0, 0, 0)
        st.paragraph_format.keep_with_next = True
        st.paragraph_format.space_before = Pt(11 if name == "Heading 1" else 8)
        st.paragraph_format.space_after = Pt(5)

    body = styles["Body Text"]
    body.font.name = "Arial"
    body._element.rPr.rFonts.set(qn("w:ascii"), "Arial")
    body._element.rPr.rFonts.set(qn("w:hAnsi"), "Arial")
    body.font.size = Pt(10.5)
    body.paragraph_format.first_line_indent = Inches(.22)
    body.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    body.paragraph_format.line_spacing = 1.16
    body.paragraph_format.space_after = Pt(6)

    caption = styles["Caption"]
    caption.font.name = "Arial"
    caption.font.size = Pt(9)
    caption.font.italic = True
    caption.font.color.rgb = RGBColor(0, 0, 0)
    caption.paragraph_format.space_after = Pt(7)
    caption.paragraph_format.keep_with_next = False

    if "Code" not in styles:
        code = styles.add_style("Code", WD_STYLE_TYPE.PARAGRAPH)
    else:
        code = styles["Code"]
    code.font.name = "Consolas"
    code._element.rPr.rFonts.set(qn("w:ascii"), "Consolas")
    code._element.rPr.rFonts.set(qn("w:hAnsi"), "Consolas")
    code.font.size = Pt(8.5)
    code.font.color.rgb = RGBColor(30, 30, 30)
    code.paragraph_format.left_indent = Inches(.25)
    code.paragraph_format.right_indent = Inches(.15)
    code.paragraph_format.space_before = Pt(4)
    code.paragraph_format.space_after = Pt(6)

    for name in ("List Bullet", "List Number"):
        styles[name].font.name = "Arial"
        styles[name].font.size = Pt(10.5)
        styles[name].paragraph_format.space_after = Pt(3)

    footer = section.footer.paragraphs[0]
    footer.clear()
    footer.add_run("BlockRelief Detailed Project Report     ")
    footer.runs[0].font.name = "Arial"
    footer.runs[0].font.size = Pt(8)
    footer.runs[0].font.color.rgb = RGBColor(80, 80, 80)
    add_page_number(footer)


def add_chapter(doc, number: int, title: str) -> None:
    if number > 1:
        doc.add_page_break()
    # A zero-height reset paragraph prevents Word from occasionally carrying a
    # preceding hanging indent into a page-leading heading after a long list.
    if number == 12:
        reset = doc.add_paragraph()
        reset.paragraph_format.space_before = Pt(0)
        reset.paragraph_format.space_after = Pt(0)
        reset.paragraph_format.line_spacing = Pt(1)
    doc.add_heading(f"Chapter {number}  {title}", level=1)


def build_document():
    build_assets()
    registration = pd.read_csv(ROOT / "data" / "blockchain_registration_input.csv")
    donors = pd.read_csv(ROOT / "data" / "donor_accounts.csv")
    donations = pd.read_csv(ROOT / "data" / "donations_fabric.csv")
    metrics = json.loads((ROOT / "ml" / "evaluation" / "metrics.json").read_text(encoding="utf-8"))
    regions = registration.groupby("RegionID").agg(
        beneficiaries=("Victim_ID", "nunique"),
        mean_score=("Vulnerability_Score", "mean"),
        allocation=("Allocated_Fund_BDT", "sum"),
    ).reset_index()

    doc = Document()
    configure_document(doc)
    doc.core_properties.title = "BlockRelief Flood Relief Management System Detailed Project Report"
    doc.core_properties.subject = "Thesis foundation report for a Hyperledger Fabric flood relief platform"
    doc.core_properties.author = "BlockRelief Project Team"
    doc.core_properties.keywords = "Hyperledger Fabric, Fuzzy AHP, disaster relief, blockchain, Bangladesh"

    p = doc.add_paragraph(style="Title")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run("BlockRelief Flood Relief Management System")
    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p2.add_run("Detailed Project Report for Thesis Development")
    r.bold = True; r.font.size = Pt(15); r.font.color.rgb = RGBColor(0, 0, 0)
    doc.add_paragraph()
    meta = doc.add_table(rows=6, cols=2)
    meta.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(meta, color="FFFFFF", size="0")
    values = [
        ("Prepared by", "________________________________________"),
        ("Student ID", "________________________________________"),
        ("Department", "________________________________________"),
        ("University", "________________________________________"),
        ("Supervisor", "________________________________________"),
        ("Submission date", "________________________________________"),
    ]
    for i, (a, b) in enumerate(values):
        meta.cell(i, 0).paragraphs[0].add_run(a).bold = True
        meta.cell(i, 1).paragraphs[0].add_run(b)
        set_cell_margins(meta.cell(i, 0), 100, 100, 100, 100)
        set_cell_margins(meta.cell(i, 1), 100, 100, 100, 100)
    set_col_widths(meta, [1.5, 4.6])
    doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("Project state documented on 26 September 2026")
    r.font.size = Pt(10.5); r.font.color.rgb = RGBColor(80, 80, 80)
    doc.add_page_break()

    doc.add_heading("Abstract", level=1)
    add_body(doc, "BlockRelief is a research prototype for transparent and needs based flood relief management in Bangladesh. The system combines a permissioned Hyperledger Fabric ledger, reproducible Fuzzy Analytic Hierarchy Process scoring, region specific fundraising campaigns, application layer multi organization payment approval, donor wallet simulation, OTP verification, fraud screening, receipt hashing, public dashboards, and an optional Ethereum proof anchoring bridge. The current reproducible dataset contains 2,120 synthetic beneficiaries across Sylhet, Kurigram, Sunamganj, Netrokona, and Feni. Regional allocations total BDT 900,000, which represents 90 percent of the BDT 1,000,000 target; the remaining 10 percent is reserved for contingency use. A validated execution record reports 2,045 on chain payments, 75 beneficiaries held for fraud review, and 19 verification checks passed without failure. A custom multi signature harness completed four of four workflows with 13.049 seconds mean end to end latency and 13.951 seconds p95 latency. The machine learning experiment used five fold stratified cross validation on a synthetic dataset with injected fraud patterns. Isolation Forest produced mean F1 of 0.894 and mean ROC AUC of 0.9978. These values describe the synthetic benchmark and do not establish effectiveness on real fraud cases. Caliper workloads are configured, but official throughput measurements have not yet been completed. This report documents the design, implementation, evidence, limitations, and thesis development plan so that claims remain traceable to project artifacts.")
    p = doc.add_paragraph()
    p.add_run("Keywords  ").bold = True
    p.add_run("Hyperledger Fabric, flood relief, Fuzzy AHP, multi signature approval, anomaly detection, blockchain audit, Bangladesh")

    doc.add_heading("Declaration of project scope", level=1)
    add_body(doc, "This report describes a research prototype and its reproducible synthetic case study. It does not claim that the platform has handled real public donations or delivered real government relief. The donor balances, beneficiary records, payment accounts, and transaction histories in the repository are simulation data. Fabric, SMTP, weather, and Ethereum integrations require deployment credentials and operational infrastructure before production use.")

    doc.add_heading("Contents", level=1)
    contents = [
        "Chapter 1 Introduction", "Chapter 2 Background and Related Technologies",
        "Chapter 3 Research Methodology and Requirements", "Chapter 4 System Architecture",
        "Chapter 5 Fuzzy AHP Vulnerability Model", "Chapter 6 Blockchain and Smart Contract Design",
        "Chapter 7 Data Pipeline Backend and User Interfaces", "Chapter 8 Security Privacy and Reliability",
        "Chapter 9 Implementation and Deployment", "Chapter 10 Evaluation and Results",
        "Chapter 11 Limitations and Threats to Validity", "Chapter 12 Conclusion and Future Work",
        "Appendix A API Reference", "Appendix B Chaincode Reference", "Appendix C Data Dictionary",
        "Appendix D Testing and Thesis Completion Checklist", "References",
    ]
    add_numbered(doc, contents)

    add_chapter(doc, 1, "Introduction")
    doc.add_heading("Project context", level=2)
    add_body(doc, "Flood relief operations bring together public agencies, nongovernmental organizations, banks, volunteers, donors, and affected households. Each group needs a different view of the same process. Donors need evidence that funds were recorded and assigned. Administrators need controlled workflows for registration and distribution. Beneficiaries need a simple way to check status. Auditors need an immutable history that can be reconciled with receipts and settlement records. Conventional databases can support these functions, but a single administrator can alter records unless institutional and technical controls are added.")
    add_body(doc, "BlockRelief uses Hyperledger Fabric because its permissioned membership model, endorsement policies, general purpose chaincode, and private data mechanisms suit a consortium process [1] [2]. The system separates public audit data from sensitive beneficiary details, records donations as append only ledger entries, and requires organizational approval before payment execution. Fuzzy AHP converts heterogeneous household indicators into a normalized vulnerability score. The score determines each beneficiary's share of a regional victim pool.")

    doc.add_heading("Problem statement", level=2)
    add_body(doc, "A flood relief platform must answer four linked questions. First, how can eligibility and need be assessed consistently when household evidence uses different scales? Second, how can donations and allocations be recorded so that one organization cannot silently rewrite the history? Third, how can payments require agreement across institutions without making ordinary donations depend on every institution? Fourth, how can new field data update the operational map without manual source code changes? BlockRelief addresses these questions in one end to end prototype.")

    doc.add_heading("Aim and objectives", level=2)
    add_body(doc, "The aim is to design and evaluate a permissioned blockchain system that supports transparent, needs based, multi regional flood relief management in Bangladesh.")
    add_bullets(doc, [
        "Create a reproducible Fuzzy AHP model for vulnerability scoring and proportional fund allocation.",
        "Represent relief regions, beneficiaries, donations, distributions, payment proposals, and receipts on Hyperledger Fabric.",
        "Enforce a two layer governance model consisting of Fabric endorsement and a two of three payment vote.",
        "Support dynamic volunteer CSV input that can create a region, validate its Bangladesh location, register a beneficiary, recalculate allocations, and refresh the map.",
        "Provide donor, administrator, beneficiary, explorer, campaign, and map interfaces from a common backend.",
        "Evaluate correctness, security behavior, machine learning results, and measured multi signature latency while separating measured evidence from targets.",
    ])

    doc.add_heading("Research questions", level=2)
    add_table(doc, ["ID", "Research question", "Evidence in this project"], [
        ("RQ1", "Can Fuzzy AHP produce a consistent and explainable vulnerability ranking from mixed household indicators?", "Weights, membership functions, CR, regional score distributions"),
        ("RQ2", "Can a permissioned ledger preserve traceable region specific donations and allocations?", "Append only donations, ledger queries, regional finalization, receipt hashes"),
        ("RQ3", "Can multi organization approval prevent unilateral beneficiary payments?", "Proposal state machine, MSP keyed approvals, negative attack tests"),
        ("RQ4", "Can new volunteer records appear automatically in the scoring and mapping pipeline?", "CSV watcher, validation, registration, recalculation, map refresh"),
        ("RQ5", "What performance and operational limits appear in the prototype?", "Harness latency, verification runs, unmeasured Caliper workloads, deployment constraints"),
    ], widths=[.55, 3.2, 2.6], font_size=8.7)

    doc.add_heading("Main contributions", level=2)
    add_numbered(doc, [
        "A multi regional relief ledger with targeted donations, separate targets, and region specific finalization.",
        "A two layer approval design that combines an Org1 and Org2 Fabric endorsement policy with an application level two of three vote by government, NGO, and bank identities.",
        "An MVCC aware append only donation model that avoids updating a shared donation counter.",
        "A reproducible Fuzzy AHP allocation model with explicit weights, membership functions, thresholds, and a consistency ratio of 0.0081.",
        "A dynamic CSV to map workflow that validates new locations, adds regions to Fabric, and records auditable synchronization outcomes.",
        "A hybrid audit option that can anchor a Fabric transaction commitment on Ethereum without describing that commitment as a full cross chain proof.",
    ])

    doc.add_heading("Scope", level=2)
    add_body(doc, "The implemented scope includes five active case study regions, 2,120 synthetic beneficiary records, a BDT 1,000,000 allocation model, simulated donor accounts, OTP protected donations, region campaigns, a Bangladesh constrained Leaflet map, flood and rainfall feeds, fraud screening, multi signature payment proposals, private data collections, receipt verification, and optional Ethereum anchoring. Zero knowledge proofs, homomorphic encryption, production mobile banking integration, production SMS infrastructure, nationwide disaster coverage, and a multi orderer production network remain outside the evaluated scope.")

    add_chapter(doc, 2, "Background and Related Technologies")
    doc.add_heading("Permissioned blockchain for relief governance", level=2)
    add_body(doc, "Hyperledger Fabric separates transaction execution, ordering, and validation. Organizations participate through Membership Service Provider identities rather than anonymous cryptocurrency addresses. A chaincode endorsement policy determines which organizations must endorse a write before peers accept it [1] [2]. BlockRelief deploys its primary write path with an AND policy for Org1MSP and Org2MSP. This policy reduces unilateral ledger mutation, but it also means those organizations must remain available for writes.")
    add_body(doc, "Fabric private data collections allow authorized organizations to hold plaintext private values while other channel members retain only hashes that support verification [3]. BlockRelief defines victimPrivateData for Org1 and Org2, with member only read and write controls. This mechanism is access control, not encryption against authorized peers, and the thesis should state that distinction.")

    doc.add_heading("Analytic hierarchy process and fuzzy membership", level=2)
    add_body(doc, "The Analytic Hierarchy Process derives criterion priorities from pairwise judgments using a positive reciprocal matrix. A consistency ratio checks whether those judgments are acceptably coherent [4]. Fuzzy membership functions then map inputs such as water depth, damage percentage, household income, and household size to a common interval between zero and one. BlockRelief uses the principal eigenvector for weights and applies piecewise linear membership functions before calculating the weighted sum.")

    doc.add_heading("Anomaly detection", level=2)
    add_body(doc, "Isolation Forest identifies unusual observations by isolating them with random partitions; anomalies tend to require shorter paths through the ensemble [5]. The project uses this method as an advisory registration signal and stores VALID, SUSPICIOUS, or FLAGGED status. An administrator must review a flagged beneficiary before payment. The model does not replace identity verification or field investigation.")

    doc.add_heading("Maps and environmental observations", level=2)
    add_body(doc, "The map uses Leaflet with OpenStreetMap tiles and a local Bangladesh boundary. OpenStreetMap requires contributor attribution and tile use must follow the service policy [8]. Environmental status is separated from beneficiary vulnerability. Open Meteo supplies precipitation variables, while the Copernicus Global Flood Awareness System supports global flood preparedness and response [9] [10]. Successful observations are cached for 24 hours so a browser reload does not falsely imply a fresh measurement.")

    doc.add_heading("Technology comparison", level=2)
    add_table(doc, ["Technology", "Role in BlockRelief", "Reason for selection", "Principal limitation"], [
        ("Hyperledger Fabric", "Consortium ledger and chaincode", "Identity, endorsement, private collections, no native token requirement", "Operational complexity and consortium governance"),
        ("Fuzzy AHP", "Explainable vulnerability scoring", "Combines expert priorities with normalized household evidence", "Weights and thresholds require domain validation"),
        ("Isolation Forest", "Advisory anomaly screening", "Works without a large labeled fraud dataset", "Synthetic evaluation does not prove real fraud performance"),
        ("Flask", "API and integration service", "Simple Python integration with data and command line Fabric client", "Development server is not production deployment"),
        ("React and Leaflet", "Portal and Bangladesh map", "Interactive static frontend with data driven markers", "CDN availability and tile service constraints"),
        ("Ethereum Sepolia", "Optional public proof anchor", "Independent public timestamp and commitment", "Gas, key management, and bridge trust"),
    ], widths=[1.15, 1.65, 2.3, 1.55], font_size=8.3)

    add_chapter(doc, 3, "Research Methodology and Requirements")
    doc.add_heading("Design science method", level=2)
    add_body(doc, "The project follows an artifact centered design science process. The problem is defined as transparent multi stakeholder relief allocation. Requirements are translated into a system architecture, chaincode, scoring model, APIs, datasets, and interfaces. The artifact is then evaluated using deterministic data checks, unit tests, chaincode verification scripts, negative security scenarios, a machine learning benchmark, and a multi signature latency harness. The evaluation reports observed evidence and labels unexecuted benchmarks as future work.")

    doc.add_heading("Functional requirements", level=2)
    add_table(doc, ["ID", "Requirement", "Implemented mechanism"], [
        ("FR1", "Create and query multiple relief regions", "Region assets and region APIs"),
        ("FR2", "Register unique beneficiaries and prevent duplicate identity", "Victim keys plus identity hash keys"),
        ("FR3", "Calculate explainable vulnerability and allocation", "Fuzzy AHP and regional recalculation"),
        ("FR4", "Record region targeted donations", "Append only Donation assets"),
        ("FR5", "Finalize 90 percent victim pool and 10 percent reserve", "Distribution records and validation"),
        ("FR6", "Require multiple organizations for payment", "Proposal approvals keyed by MSPID"),
        ("FR7", "Protect donor payment with OTP", "Server side OTP hash, expiry, attempts, Gmail delivery"),
        ("FR8", "Show campaigns and donation history", "Campaign aggregation and audit fallback"),
        ("FR9", "Accept new field records without frontend edits", "Volunteer CSV synchronizer and map polling"),
        ("FR10", "Verify settlement receipts", "SHA 256 receipt hash recorded on chain"),
    ], widths=[.55, 2.65, 3.0], font_size=8.5)

    doc.add_heading("Nonfunctional requirements", level=2)
    add_bullets(doc, [
        "Integrity through endorsement, immutable transaction history, duplicate checks, and receipt hashes.",
        "Confidentiality through hashed identity values, masked public names, authenticated raw access, and private collections.",
        "Availability through cached map observations and registration dataset fallback when Fabric is unavailable.",
        "Usability through bilingual labels, responsive layout, a Bangladesh only map view, donor specific accounts, and clear campaign status.",
        "Reproducibility through seeded data generation, explicit Fuzzy AHP parameters, CSV audit files, versioned scripts, and recorded run outputs.",
    ])

    doc.add_heading("Case study assumptions", level=2)
    add_body(doc, "The case study models flood affected households in five Bangladesh regions. Data are synthetic and should be described as such in the thesis. Region targets are Sylhet BDT 300,000, Kurigram BDT 250,000, Sunamganj BDT 200,000, Netrokona BDT 150,000, and Feni BDT 100,000. The allocation engine assigns 90 percent of each target according to vulnerability score and holds 10 percent in reserve.")

    add_chapter(doc, 4, "System Architecture")
    doc.add_picture(str(ASSET_DIR / "architecture.png"), width=Inches(6.7))
    add_caption(doc, "Figure 1  BlockRelief system architecture")
    doc.add_heading("Architectural layers", level=2)
    add_table(doc, ["Layer", "Main components", "Responsibility"], [
        ("Data acquisition", "Volunteer CSV, donor form, admin form, weather services", "Collect household, donation, location, and environmental inputs"),
        ("Decision support", "Fuzzy AHP and Isolation Forest", "Calculate vulnerability, allocation, and anomaly status"),
        ("Application service", "Flask API and synchronizer", "Validate requests, authenticate users, invoke Fabric, aggregate views"),
        ("Ledger", "Go chaincode on Hyperledger Fabric", "Persist regions, victims, donations, proposals, distributions, and events"),
        ("Settlement", "Receipt, bank, SMS and Gmail modules", "Execute post ledger simulation and produce evidence"),
        ("Presentation", "Home, donor, admin, recipient, explorer, map", "Expose role specific workflows and public audit data"),
        ("Optional public anchor", "Solidity contract and Web3 bridge", "Commit selected Fabric transaction evidence to Sepolia"),
    ], widths=[1.05, 2.25, 3.05], font_size=8.5)

    doc.add_heading("Organization model", level=2)
    add_body(doc, "Org1 represents government administration and owns the privileged administrative identity. Org2 represents an NGO or relief partner and supplies the second endorsement required for ledger writes. Org3 represents a bank in the optional three organization workflow. The application level payment vote accepts any two distinct MSP approvals from the three organizations. The default Fabric deployment remains a two peer test network; Org3 scripts exist but must be deployed and exercised with a genuine Org3 identity before claiming a production three organization network.")

    doc.add_heading("Two layer governance", level=2)
    add_numbered(doc, [
        "Fabric endorsement requires Org1 and Org2 peer signatures for ledger writes. Peers validate the endorsements before accepting the transaction.",
        "Payment chaincode maintains a proposal state and a map of approvals keyed by MSP identity. Two distinct organizations move a proposal from PENDING to APPROVED. Execution requires APPROVED status and a receipt hash.",
    ])
    add_body(doc, "The two layers solve different problems. Endorsement protects all ledger mutations at Fabric validation time. The application vote records business approval for each beneficiary payment. Treating them as separate layers avoids forcing the bank to endorse routine donations while preserving a bank role in payment governance.")

    doc.add_heading("Ledger and off chain boundary", level=2)
    add_body(doc, "Fabric is the authoritative record for allocation, donation, approval, finalization, and payment state. CSV files support simulation, audit, model input, and interface fallback. The settlement pipeline records the on chain payment before changing the simulated bank balance. If Fabric rejects a donation, the donor wallet reservation is reversed. This ordering reduces the risk of an off chain balance change without a corresponding ledger transaction.")

    add_chapter(doc, 5, "Fuzzy AHP Vulnerability Model")
    doc.add_heading("Input criteria", level=2)
    add_table(doc, ["Criterion", "Input", "Membership direction", "Range used by implementation", "Weight"], [
        ("Flood exposure", "Water depth in metres", "Increasing", "0.20 to 2.50", "0.4147"),
        ("House damage", "Structural damage percent", "Increasing", "5 to 85 percent", "0.2573"),
        ("Vulnerable members", "Children elderly or disabled count", "Increasing", "0 to 3", "0.1529"),
        ("Income poverty", "Monthly income BDT", "Decreasing", "5,000 to 30,000", "0.0876"),
        ("Household size", "Number of household members", "Increasing", "2 to 9", "0.0876"),
    ], widths=[1.15, 1.6, 1.15, 1.55, .7], font_size=8.3)
    doc.add_picture(str(ASSET_DIR / "ahp_weights.png"), width=Inches(6.45))
    add_caption(doc, "Figure 2  Fuzzy AHP criterion weights derived from the pairwise matrix")

    doc.add_heading("Pairwise comparison and consistency", level=2)
    add_body(doc, "The five by five pairwise matrix ranks flood exposure above structural damage, vulnerable household members, income poverty, and household size. The principal eigenvector produces the normalized weights shown in Figure 2. The implementation calculates a consistency ratio of 0.0081 using a random index of 1.12 for five criteria. This is below the conventional 0.10 acceptance threshold, so the pairwise judgments are internally consistent. Domain experts should still validate the judgments before field deployment.")

    doc.add_heading("Score and allocation equations", level=2)
    doc.add_picture(str(ASSET_DIR / "equations.png"), width=Inches(5.8))
    add_caption(doc, "Equation 1  Vulnerability score and regional allocation")
    add_body(doc, "In the first equation, V is the vulnerability score for beneficiary i, w is the AHP criterion weight, and mu is the fuzzy membership of criterion j. Scores are clipped to the interval 0.02 to 0.98 because Fabric rejects a zero score. In the second equation, A is the beneficiary allocation, T is the target for region r, and the denominator is the sum of all beneficiary scores in that region. The factor 0.90 reserves 10 percent of the target.")

    doc.add_heading("Classification", level=2)
    add_table(doc, ["Class", "Score interval", "Map meaning"], [
        ("LOW", "Below 0.35", "Lower relative beneficiary vulnerability"),
        ("MODERATE", "0.35 to 0.54", "Moderate relative vulnerability"),
        ("HIGH", "0.55 to 0.74", "High relative vulnerability"),
        ("CRITICAL", "0.75 and above", "Highest relative vulnerability"),
    ], widths=[1.2, 1.5, 3.5], font_size=9)
    add_body(doc, "Marker colour represents beneficiary vulnerability, not current flood severity. The interface labels environmental rainfall and river observations separately to prevent a user from interpreting a low beneficiary score as a low current hazard.")

    doc.add_heading("Current regional dataset", level=2)
    doc.add_picture(str(ASSET_DIR / "region_dataset.png"), width=Inches(6.65))
    add_caption(doc, "Figure 3  Beneficiary counts and mean vulnerability score in the current dataset")
    region_rows = []
    targets = {"SYLHET":300000, "KURIGRAM":250000, "SUNAMGANJ":200000, "NETROKONA":150000, "FENI":100000}
    for _, row in regions.sort_values("RegionID").iterrows():
        region_rows.append((row.RegionID.title(), int(row.beneficiaries), f"{row.mean_score*100:.1f}", f"{targets[row.RegionID]:,.0f}", f"{row.allocation:,.0f}"))
    add_table(doc, ["Region", "Beneficiaries", "Mean score out of 100", "Target BDT", "Victim pool BDT"], region_rows,
              widths=[1.25, 1.05, 1.45, 1.2, 1.3], font_size=8.7,
              alignments=[WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.RIGHT, WD_ALIGN_PARAGRAPH.RIGHT])

    add_chapter(doc, 6, "Blockchain and Smart Contract Design")
    doc.add_heading("Ledger assets", level=2)
    add_table(doc, ["Asset", "Primary fields", "Purpose"], [
        ("Region", "ID name target count distributed reserve", "Defines an affected area and its financial state"),
        ("Victim", "ID region identity hash score allocation fraud payment", "Represents beneficiary eligibility and payment status"),
        ("VictimPrivateData", "NID hash phone bank account address", "Restricts sensitive details to the private collection"),
        ("Donation", "Donation ID region donor amount method time", "Append only contribution record"),
        ("PaymentProposal", "Victim amount approvals status proposer timestamps", "Records the multi organization payment decision"),
        ("DistributionRecord", "Region distributed victim pool reserve final", "Records finalization and 90 to 10 split"),
        ("SystemConfig", "Global target and distributed flag", "Maintains global configuration"),
    ], widths=[1.35, 2.55, 2.85], font_size=8.4)

    doc.add_heading("State key design", level=2)
    add_code_block(doc, "victim:<victimID>\nidentity:<sha256 identity>\ndonation:<donationID>\nregion:<regionID>\nproposal:<proposalID>\ndistribution:<regionID>\nsystem:config")
    add_body(doc, "Separate prefixes support range queries without a central mutable counter. A donation creates a new donation key. Totals are derived by scanning donation records. This design avoids repeated read modify write updates to one counter, which can produce MVCC conflicts under concurrency.")

    doc.add_heading("Registration and allocation", level=2)
    add_body(doc, "InitializeRegion creates a region and adds its target to global configuration. RegisterVictim rejects an existing victim ID and uses an identity hash key to reject a duplicate identity under another ID. RecalculateRegionAllocations reads a region's beneficiary scores and rewrites proportional allocations so the regional sum matches 90 percent of the target within rounding tolerance.")

    doc.add_heading("Donation and campaign lifecycle", level=2)
    add_numbered(doc, [
        "The donor selects one of the payment accounts owned by the selected donor profile.",
        "The backend validates balance, amount, region, and Gmail address, then stores a hash of the OTP with a five minute expiry and attempt limit.",
        "After OTP verification, the backend reserves the simulated wallet amount and invokes DonateWithReference or a region donation operation.",
        "Successful Fabric execution confirms the wallet debit and appends audit CSV records. Failure reverses the reserved balance.",
        "Campaign totals are calculated from region targets and confirmed donation events. ACTIVE, FUNDED, and COMPLETED status follow ledger state.",
    ])

    doc.add_heading("Payment proposal state machine", level=2)
    doc.add_picture(str(ASSET_DIR / "payment_flow.png"), width=Inches(6.65))
    add_caption(doc, "Figure 4  Payment proposal and approval state machine")
    add_body(doc, "ProposeVictimPayment verifies that the beneficiary is eligible, the distribution is finalized, the proposal amount matches the allocation, and any flagged record has been reviewed. ApprovePayment records one vote per MSP identity. Two votes move the proposal to APPROVED. RejectPayment records a reason and ends the proposal. ExecutePayment requires APPROVED status, records the receipt hash, and prevents duplicate payment.")

    doc.add_heading("Private data", level=2)
    add_body(doc, "The victimPrivateData collection permits Org1 and Org2 peers to store and read sensitive fields. requiredPeerCount is one, maxPeerCount is two, and blockToLive is zero, so collection data are retained indefinitely unless removed by another mechanism. Org3 is not a collection member. Public APIs mask beneficiary names and exclude direct identifiers unless an authenticated administrator requests raw data.")

    doc.add_heading("Optional Ethereum proof anchor", level=2)
    add_body(doc, "FabricProofAnchor stores a bytes32 commitment derived from the Fabric transaction identifier, an amount represented in hundredths of BDT, a region ID, timestamp, and anchoring address. The contract rejects duplicate commitments. This is a lightweight proof of record. It does not verify Fabric endorsements, reconstruct a Fabric block, or provide a Merkle inclusion proof. The bridge code is present, but the repository does not contain evidence of a completed Sepolia deployment.")

    add_chapter(doc, 7, "Data Pipeline Backend and User Interfaces")
    doc.add_heading("Dynamic volunteer pipeline", level=2)
    doc.add_picture(str(ASSET_DIR / "dynamic_pipeline.png"), width=Inches(6.65))
    add_caption(doc, "Figure 5  Volunteer CSV to Fabric and map pipeline")
    add_body(doc, "The API checks data/volunteer_entries.csv every 15 seconds. Rows with blank, PENDING, RETRY, or ALLOCATION_PENDING status are eligible for processing. The synchronizer validates victim ID, name, measurement ranges, region identifier, and identity. An original NID is converted to a SHA 256 hash before persistence. Existing regions reuse location metadata. A new region requires name, district, division, latitude, longitude, and a positive target. Coordinates must lie within the configured Bangladesh bounding box.")
    add_body(doc, "After registration, the synchronizer invokes RecalculateRegionAllocations, reads the region victims, writes the calculated score and allocation to the master dataset, and marks the input SYNCED. A failure records a concise reason. The map polls every 60 seconds, so the marker and detail panel update without frontend source changes. The inbox is currently empty, which means this dynamic path is implemented but no pending volunteer row exists in the present workspace.")

    doc.add_heading("Backend modules", level=2)
    add_table(doc, ["Module", "Responsibility", "Approximate lines"], [
        ("fabric_api_v2.py", "Flask API, authentication, campaigns, OTP, map, fraud, Ethereum", "2,203"),
        ("fabric_stats.py", "Fabric peer CLI query and invoke adapter", "365"),
        ("fuzzy_vulnerability.py", "AHP weights, memberships, classification", "115"),
        ("volunteer_sync.py", "CSV validation, region creation, registration, reconciliation", "262"),
        ("fraud_detector.py", "Isolation Forest training and inference", "298"),
        ("fabric_distribute.py", "Receipt, payment, bank, SMS settlement flow", "410"),
        ("fabric_to_eth.py", "Optional Sepolia proof anchoring", "279"),
    ], widths=[1.55, 3.65, 1.15], font_size=8.5)

    doc.add_heading("Public and role based interfaces", level=2)
    add_table(doc, ["Interface", "Primary users", "Functions"], [
        ("Home and map", "Public", "Bangladesh view, vulnerability markers, flood observations, summary"),
        ("Donor portal", "Donor", "Profile accounts, OTP, donation, remaining balance, campaign history"),
        ("Admin ledger", "Government admin", "Region and target management, distribution, ledger status"),
        ("Multi signature admin", "Organization approver", "Propose, approve, reject, execute payments"),
        ("Recipient view", "Beneficiary", "Lookup registration, allocation, payment and receipt state"),
        ("Public explorer", "Auditor and donor", "Append only donation and ledger event views"),
        ("Region dashboard", "Operator", "Regional counts, funds, victims and status"),
    ], widths=[1.45, 1.35, 3.65], font_size=8.5)

    doc.add_heading("Donor wallet and OTP model", level=2)
    add_body(doc, f"The donor dataset contains {donors.Donor_ID.nunique()} donor profiles and {len(donors)} platform accounts. A profile can own any subset of bKash, Nagad, Rocket, and bank or card simulation accounts. Opening balances total BDT {donors.Opening_Balance_BDT.sum():,.0f}; current balances total BDT {donors.Current_Balance_BDT.sum():,.0f}. Email addresses are not stored in the dataset. The donor enters a Gmail address for each donation. Real delivery requires a sender Gmail account and Google App Password. Production mode never returns the OTP to the browser; demo mode can echo it only when BLOCKRELIEF_DEMO_MODE is explicitly enabled.")

    doc.add_heading("Campaign reconciliation and offline behavior", level=2)
    add_body(doc, "Campaigns are derived from Fabric region data and confirmed donation events. If Fabric is unavailable, the API creates campaign definitions from the reproducible registration dataset and reconciles confirmed donations from the audit CSV. This fallback keeps the donor interface useful without misclassifying an unconfirmed wallet transaction. The map uses the same principle: it announces the fallback source rather than presenting local data as live ledger state.")

    add_chapter(doc, 8, "Security Privacy and Reliability")
    doc.add_heading("Threat model", level=2)
    add_table(doc, ["Actor", "Trust level", "Relevant risk", "Primary control"], [
        ("Donor", "External", "Invalid account or OTP replay", "Account ownership filter, hashed OTP, expiry, attempts"),
        ("Government admin", "Privileged", "Unilateral registration or payment", "Org2 endorsement and payment vote"),
        ("NGO approver", "Consortium", "Collusion or unavailable endorsement", "Audit trail and two layer governance"),
        ("Bank approver", "Optional consortium", "False approval or key compromise", "MSP identity record and two of three rule"),
        ("Volunteer", "Field input", "Malformed, duplicate, or fabricated beneficiary", "Range validation, identity hash, fraud review"),
        ("Outsider", "Untrusted", "Brute force, PII harvesting, API misuse", "Rate limits, token auth, masking, input validation"),
    ], widths=[1.25, 1.1, 2.0, 2.15], font_size=8.3)

    doc.add_heading("Security controls", level=2)
    add_bullets(doc, [
        "Org1 and Org2 endorsement for chaincode writes in the default channel.",
        "Org1 administrator certificate checks for privileged chaincode operations.",
        "Duplicate victim ID and duplicate identity hash prevention.",
        "Multi signature proposal state machine with one vote per MSP identity.",
        "FLAGGED payment gate with mandatory administrator review note.",
        "Receipt SHA 256 hashes bound to on chain payment state.",
        "Hashed OTP values, five minute expiry, limited attempts, and request rate limiting.",
        "Masked names and removed NID, phone, and bank fields in public victim responses.",
        "Private collection for sensitive beneficiary data shared only with Org1 and Org2.",
        "On chain first ordering and wallet reversal on Fabric failure.",
    ])

    doc.add_heading("Attack scenario results", level=2)
    add_table(doc, ["Scenario", "Expected defense", "Recorded or code level evidence"], [
        ("One organization executes a payment", "Proposal remains PENDING until a second MSP approves", "Multi signature harness includes pending hold flow"),
        ("Duplicate beneficiary identity", "identity hash key causes rejection", "RegisterVictim duplicate defense"),
        ("Unreviewed FLAGGED beneficiary", "Proposal and direct payment blocked", "Run 04 blocked V200 then allowed after review"),
        ("Inflated payment amount", "Amount must equal allocated amount", "Run 04 rejected 1,912.40 versus 340.60"),
        ("Tampered receipt", "On chain and CSV hashes differ", "Verification samples compare SHA 256 values"),
        ("Repeated login or OTP requests", "HTTP 429 after limit", "Rate limit behavior recorded in run 04"),
        ("Public PII query", "Masked names and removed identifiers", "Public victims endpoint behavior recorded in run 04"),
    ], widths=[1.75, 2.25, 2.4], font_size=8.2)

    doc.add_heading("Residual risks", level=2)
    add_body(doc, "The prototype retains a default administrator password if the environment variable is missing, keeps tokens and rate limit counters in memory, and relies on a development Flask server. SMTP credentials and Ethereum keys are process environment secrets rather than hardware protected credentials. Authorized private collection peers can see plaintext private data. The system does not perform independent civil registry verification, and volunteers can still submit plausible fabricated data. Production deployment therefore requires identity governance, key management, a reverse proxy, centralized rate limiting, database controls, peer redundancy, monitoring, and an incident response process.")

    add_chapter(doc, 9, "Implementation and Deployment")
    doc.add_heading("Technology stack", level=2)
    add_table(doc, ["Area", "Technology"], [
        ("Blockchain", "Hyperledger Fabric 2.5 test network and Go chaincode"),
        ("Backend", "Python, Flask, pandas, NumPy, scikit learn, joblib and Web3"),
        ("Frontend", "Static HTML, React 18 through CDN, Babel, JavaScript, Leaflet"),
        ("Data", "CSV audit files, JSON location and cache files, Fabric world state"),
        ("Maps", "OpenStreetMap tiles, local Bangladesh GeoJSON, geoBoundaries outline"),
        ("Weather", "Open Meteo rainfall and Copernicus GloFAS discharge"),
        ("Email", "Gmail SMTP with Google App Password"),
        ("Ethereum", "Solidity 0.8 contract, Hardhat configuration and Web3 bridge"),
        ("Benchmarking", "Hyperledger Caliper configuration and custom peer CLI harness"),
        ("Host", "Windows, WSL2 Ubuntu, Docker Desktop"),
    ], widths=[1.45, 4.85], font_size=8.8)

    doc.add_heading("Recommended startup sequence", level=2)
    add_numbered(doc, [
        "Start Docker Desktop and verify that WSL integration is enabled.",
        "Deploy the Fabric test network, channel, chaincode, endorsement policy, and private collection.",
        "Initialize the five region targets and register the beneficiary dataset.",
        "Start the Flask API from the repository root and open http://127.0.0.1:5001.",
        "For real Gmail OTP delivery, run configure_email_and_start.ps1 and enter the sender Gmail and App Password locally.",
        "Run unit tests and ledger verification before demonstrating distribution or payment execution.",
    ])
    add_code_block(doc, "wsl -d Ubuntu-22.04 -- bash rebuild_deploy.sh\nwsl -d Ubuntu-22.04 -- bash init_regions.sh\npython backend/register_all.py\npython backend/fabric_api_v2.py\npython -m unittest tests.test_donor_wallets -v")

    doc.add_heading("Configuration variables", level=2)
    add_table(doc, ["Variable", "Purpose", "Production guidance"], [
        ("BLOCKRELIEF_ADMIN_USERNAME", "Admin login name", "Set explicitly"),
        ("BLOCKRELIEF_ADMIN_PASSWORD", "Admin password", "Use a strong secret and remove default"),
        ("BLOCKRELIEF_DEMO_MODE", "Allows OTP echo when set to 1", "Keep 0"),
        ("SMS_SENDER_EMAIL", "Gmail SMTP sender", "Dedicated account"),
        ("SMS_SENDER_PASSWORD", "Google App Password", "Inject at process start and do not commit"),
        ("BLOCKRELIEF_WSL_DISTRO", "WSL distribution name", "Match deployment host"),
        ("BLOCKRELIEF_CHANNEL", "Default Fabric channel", "Match committed chaincode"),
        ("INFURA_API_KEY", "Sepolia RPC access", "Secret manager"),
        ("ETH_PRIVATE_KEY", "Anchor wallet signing key", "HSM or managed signer"),
        ("PROOF_ANCHOR_CONTRACT", "Ethereum contract address", "Verify deployed bytecode"),
    ], widths=[1.75, 2.2, 2.4], font_size=8.2)

    doc.add_heading("Operational data files", level=2)
    add_table(doc, ["File", "Current rows", "Role"], [
        ("blockchain_registration_input.csv", "2,120", "Master beneficiary and allocation dataset"),
        ("volunteer_entries.csv", "0", "Field input inbox and synchronization audit"),
        ("donor_accounts.csv", str(len(donors)), "Simulated account ownership and balances"),
        ("donor_transactions.csv", "2", "Wallet debit and reversal audit"),
        ("donations_fabric.csv", str(len(donations)), "Confirmed donation audit mirror"),
        ("bank_accounts_fabric.csv", "2,045", "Simulated beneficiary settlement state"),
        ("receipts_fabric.csv", "2,044", "Receipt identifiers and hashes"),
        ("sms_log_fabric.csv", "2,473", "Simulated notification audit"),
        ("region_locations.json", "7 entries", "Map metadata including experimental entries"),
        ("severity_feed_cache.json", "Snapshot", "24 hour environmental observation cache"),
    ], widths=[2.2, 1.0, 3.15], font_size=8.4)

    add_chapter(doc, 10, "Evaluation and Results")
    doc.add_heading("Evaluation design", level=2)
    add_body(doc, "Evaluation combines four evidence types. Unit tests isolate donor account, rollback, OTP, and offline campaign behavior. End to end scripts verify ledger invariants and negative security cases. The machine learning experiment compares Isolation Forest with baselines using five fold stratified cross validation. A custom harness measures complete multi signature workflows. Caliper workloads exist for broader throughput testing, but no official Caliper result is present in the repository.")

    doc.add_heading("Verified ledger run", level=2)
    add_table(doc, ["Measure", "Recorded result", "Interpretation"], [
        ("Beneficiaries", "2,120", "Current five region dataset"),
        ("Paid on chain", "2,045", "Payment state recorded for non held records"),
        ("Fraud review hold", "75", "Held rather than silently removed from allocation"),
        ("Total target", "BDT 1,000,000", "Sum of regional targets"),
        ("Victim pool", "BDT 900,000", "90 percent allocation pool"),
        ("Reserve", "BDT 100,000", "10 percent contingency reserve"),
        ("Paid sum", "BDT 862,088.31", "Paid beneficiaries excluding held records"),
        ("Verification", "19 pass 0 fail 0 skip", "Recorded run 04 checks"),
    ], widths=[1.55, 1.55, 3.55], font_size=8.7)

    doc.add_heading("Multi signature latency", level=2)
    add_table(doc, ["Metric", "Measured value"], [
        ("Completed flows", "4 of 4"),
        ("Wall time", "29.57 seconds"),
        ("Mean end to end latency", "13,049 milliseconds"),
        ("P95 end to end latency", "13,951 milliseconds"),
        ("Throughput", "0.14 complete flows per second"),
    ], widths=[3.0, 2.1], font_size=9)
    add_body(doc, "These numbers come from the project peer CLI harness on the local test environment. They should not be generalized to a production Fabric consortium. The harness measures a complete proposal, approval, and execution workflow, not isolated chaincode throughput.")

    doc.add_heading("Machine learning experiment", level=2)
    doc.add_picture(str(ASSET_DIR / "ml_metrics.png"), width=Inches(6.45))
    add_caption(doc, "Figure 6  Synthetic anomaly detection benchmark")
    add_table(doc, ["Method", "Accuracy", "Precision", "Recall", "F1", "ROC AUC"], [
        ("Isolation Forest", "0.9830", "0.8949", "0.9000", "0.8940", "0.9978"),
        ("Z score baseline", "0.9970", "1.0000", "0.9625", "0.9806", "1.0000"),
        ("Local Outlier Factor", "0.8790", "0.2768", "0.3250", "0.2964", "0.5503"),
        ("Random Forest upper bound", "1.0000", "1.0000", "1.0000", "1.0000", "1.0000"),
    ], widths=[1.65, .85, .85, .85, .75, .85], font_size=8.2,
              alignments=[WD_ALIGN_PARAGRAPH.LEFT]+[WD_ALIGN_PARAGRAPH.CENTER]*5)
    add_body(doc, "The benchmark uses synthetic labels with approximately eight percent injected fraud patterns and seed 42. The Z score baseline and supervised upper bound outperform Isolation Forest on these artificial patterns. This result warns against claiming that Isolation Forest is the best detector. Isolation Forest remains useful as an unsupervised advisory model, but field deployment requires real labeled data, temporal validation, calibration, and fairness analysis.")

    doc.add_heading("Feature ablation", level=2)
    ab = metrics["feature_ablation_f1"]
    add_table(doc, ["Feature set", "F1"], [
        ("All features", f"{ab['all']:.4f}"),
        ("Without vulnerability score", f"{ab['drop_score']:.4f}"),
        ("Without registration hour", f"{ab['drop_registration_hour']:.4f}"),
        ("Without name length", f"{ab['drop_name_length']:.4f}"),
        ("Without regional victim count", f"{ab['drop_region_victim_count']:.4f}"),
    ], widths=[3.8, 1.0], font_size=9)
    add_body(doc, "Removing regional victim count reduces F1 most strongly, while removing vulnerability score or name length improves the synthetic result. The model may therefore be learning injected data generation patterns rather than general fraud behavior. The thesis should present this as a limitation and motivation for real data evaluation.")

    doc.add_heading("Current automated tests", level=2)
    add_table(doc, ["Test", "Result", "What it verifies"], [
        ("Donor account subsets and debit", "Pass", "Profiles expose only owned accounts and balance decreases after success"),
        ("Fabric failure rollback", "Pass", "Reserved donor balance is restored and transaction becomes REVERSED"),
        ("Real mode email failure", "Pass", "No OTP is returned or stored when Gmail delivery is unavailable"),
        ("Campaign offline reconciliation", "Pass", "Confirmed Netrokona donation appears while Fabric is offline"),
    ], widths=[2.15, .75, 3.5], font_size=8.5)

    doc.add_heading("Unmeasured performance work", level=2)
    add_body(doc, "The repository contains Caliper configurations for 500 registration transactions, 1,000 donations, and 200 payment proposals with target submission rates. Those rates are workload settings, not measured throughput. A thesis result table must remain blank until Caliper produces raw reports under a documented network topology. Required metrics include success rate, committed throughput, minimum and maximum latency, mean latency, p95 latency, CPU, memory, network I O, ledger growth, and MVCC invalid transaction rate [6].")

    add_chapter(doc, 11, "Limitations and Threats to Validity")
    doc.add_heading("Internal validity", level=2)
    add_body(doc, "Run outputs, CSV files, and source code have evolved across multiple project iterations. Current files therefore do not always describe the exact state used in an earlier recorded run. For example, receipt and bank row counts can differ by one, and audit donation totals include historical global donations that are not assigned to a campaign. The thesis should archive a clean final run with hashes of input data, code revision, network configuration, and raw results.")

    doc.add_heading("Construct validity", level=2)
    add_body(doc, "Vulnerability is represented by five chosen criteria and piecewise linear membership functions. These variables are plausible but do not capture every dimension of need, such as disability type, housing tenure, isolation, access to health care, or prior assistance. Fraud labels are injected patterns rather than confirmed fraud. The environmental severity calculation uses available rainfall and discharge observations but is not a government flood warning decision.")

    doc.add_heading("External validity", level=2)
    add_body(doc, "The Fabric test network, simulated wallets, synthetic beneficiaries, and local peer CLI harness do not reproduce a nationwide deployment. Network latency, endorsement availability, ordering cluster behavior, institutional processes, financial regulation, and disaster connectivity may change the results. The five selected regions demonstrate the architecture but do not justify claims about all Bangladesh districts.")

    doc.add_heading("Implementation limitations", level=2)
    add_bullets(doc, [
        "The default runtime uses a development Flask server and in memory authentication state.",
        "Real Gmail OTP delivery requires external credentials and SMTP availability.",
        "The public Ethereum contract and bridge are coded but lack a verified deployment record in the repository.",
        "Org3 and multi channel scripts are optional and are not part of the default validated runtime.",
        "Caliper workload configuration exists without completed benchmark reports.",
        "Location metadata contains experimental entries that should be cleaned before a final case study archive.",
        "The map depends on external tile and weather services, although data caching and dataset fallback reduce failure impact.",
        "Private collection controls do not encrypt data from authorized peers and do not replace consent or retention policy.",
    ])

    doc.add_heading("Ethical considerations", level=2)
    add_body(doc, "Real deployment would process highly sensitive information about disaster affected households. Data minimization, informed consent, purpose limitation, retention periods, correction procedures, grievance mechanisms, and independent oversight are required. An allocation score should support trained decision makers, not automatically deny assistance. The system should publish the criteria, permit appeal, record overrides, and monitor whether model errors disproportionately affect vulnerable groups.")

    add_chapter(doc, 12, "Conclusion and Future Work")
    doc.add_heading("Conclusion", level=2)
    add_body(doc, "BlockRelief demonstrates an integrated relief management pipeline in which household evidence produces an explainable Fuzzy AHP score, regional allocations are recorded on a permissioned ledger, donations remain append only, payments require institutional approval, and public interfaces expose campaign and beneficiary status. The current evidence supports implementation claims about the five region model, 2,120 synthetic beneficiaries, the 90 to 10 fund split, negative security checks, donor rollback, offline campaign reconciliation, and the measured multi signature harness. It does not yet support claims about production scale throughput, real fraud accuracy, deployed Ethereum anchoring, or real financial settlement.")

    doc.add_heading("Priority future work", level=2)
    add_numbered(doc, [
        "Freeze a clean thesis release and reproduce the complete run from network creation through verification.",
        "Run Caliper experiments with repeated trials and publish raw configurations, reports, resource metrics, and confidence intervals.",
        "Deploy Org3 with separate credentials and demonstrate approvals from three real MSP identities.",
        "Collect ethically approved field data and validate Fuzzy AHP weights with disaster management experts and sensitivity analysis.",
        "Replace synthetic fraud labels with audited outcomes and compare unsupervised, statistical, and supervised models on temporal splits.",
        "Deploy the Ethereum anchor to a testnet, publish the contract address, and verify commitments against Fabric transaction evidence.",
        "Replace CSV operational storage with a transactional database while retaining exportable audit records.",
        "Harden authentication, secrets, deployment, monitoring, backup, and disaster recovery for a multi host consortium.",
        "Conduct usability studies with donors, volunteers, administrators, auditors, and beneficiary representatives.",
        "Evaluate fairness, appeal, data retention, legal compliance, and model governance before any live beneficiary decision.",
    ])

    doc.add_heading("Proposed thesis chapter mapping", level=2)
    add_table(doc, ["Thesis chapter", "Material available from this report", "Additional work required"], [
        ("Introduction", "Problem, aim, objectives, RQs, contributions", "Bangladesh context statistics with authoritative sources"),
        ("Literature review", "Technology background and starting references", "Systematic comparison of 20 to 40 peer reviewed studies"),
        ("Methodology", "Design science method, requirements and evaluation design", "University mandated research method detail"),
        ("System design", "Architecture, ledger assets, governance and data flow", "Final architecture figure annotations"),
        ("Implementation", "Modules, interfaces, deployment and data", "Screenshots and final code revision"),
        ("Evaluation", "Run 04, ML, tests and harness results", "Caliper results, repeated trials and statistical analysis"),
        ("Discussion", "Security, limitations, ethics and validity", "Compare results against literature"),
        ("Conclusion", "Evidence based summary and roadmap", "Final answers to each RQ"),
    ], widths=[1.2, 2.65, 2.55], font_size=8.2)

    doc.add_page_break()
    doc.add_heading("Appendix A  API Reference", level=1)
    api_rows = [
        ("GET", "/api/location-catalog", "Location metadata for forms"),
        ("GET", "/api/volunteer-sync/status", "CSV watcher state without PII"),
        ("POST", "/api/volunteer-sync", "Authenticated immediate synchronization"),
        ("GET", "/api/regions", "Fabric relief regions"),
        ("GET", "/api/campaigns", "Active and previous campaigns"),
        ("GET", "/api/region/<id>", "One region"),
        ("GET", "/api/region/<id>/victims", "Region beneficiaries"),
        ("GET", "/api/region/<id>/donations", "Region donation events"),
        ("GET", "/api/region/<id>/stats", "Regional aggregate"),
        ("POST", "/api/region/<id>/initialize", "Authenticated region creation"),
        ("POST", "/api/region/<id>/donate", "Direct region donation invoke"),
        ("POST", "/api/region/<id>/distribute", "Authenticated finalization"),
        ("GET", "/api/proposals", "Pending proposals"),
        ("GET", "/api/proposals/all", "All proposal states"),
        ("POST", "/api/proposals", "Create payment proposal"),
        ("POST", "/api/proposals/<id>/approve", "Record organization approval"),
        ("POST", "/api/proposals/<id>/reject", "Reject with reason"),
        ("POST", "/api/proposals/<id>/execute", "Execute approved payment"),
        ("GET", "/api/victims/flagged", "Flagged beneficiary queue"),
        ("POST", "/api/victims/<id>/review", "Record fraud review decision"),
        ("POST", "/api/send_payment_otp", "Send Gmail OTP after wallet checks"),
        ("POST", "/api/simulated_donation", "OTP verified wallet and Fabric donation"),
        ("GET", "/api/summary", "Dashboard summary"),
        ("GET", "/api/fabric_stats", "Full contract statistics"),
        ("GET", "/api/victims", "Masked beneficiaries or authenticated raw data"),
        ("GET", "/api/victim", "One beneficiary"),
        ("POST", "/api/login", "Admin authentication"),
        ("POST", "/api/distribute", "Global distribution trigger"),
        ("GET", "/api/payment_methods", "Supported simulated methods"),
        ("GET", "/api/donor-profiles", "Donors and owned accounts"),
        ("GET", "/api/donor-profiles/<id>/transactions", "Donor wallet audit"),
        ("GET", "/api/donations", "Donation audit list"),
        ("GET", "/api/donation_summary", "Donation aggregates"),
        ("GET", "/api/sms_log", "Notification audit"),
        ("GET", "/api/fund_progress", "Donation target progress"),
        ("GET", "/api/registration_log", "Registration outcome log"),
        ("POST", "/api/update_target", "Authenticated target change"),
        ("GET", "/api/explorer", "Public explorer data"),
        ("GET", "/api/timeseries", "Donation series"),
        ("GET", "/api/severity", "Cached environmental severity"),
        ("GET", "/api/map/regions", "Combined map and vulnerability data"),
        ("POST", "/api/fraud/check", "Advisory fraud screening"),
        ("GET", "/api/eth/status", "Bridge configuration state"),
        ("POST", "/api/eth/proof", "Submit optional anchor"),
    ]
    add_table(doc, ["Method", "Endpoint", "Purpose"], api_rows, widths=[.7, 2.8, 2.9], font_size=7.8,
              alignments=[WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT])

    doc.add_page_break()
    doc.add_heading("Appendix B  Chaincode Reference", level=1)
    chain_rows = [
        ("InitializeRegion", "Create region and add target"), ("GetRegion", "Query one region"),
        ("GetAllRegions", "Query all regions"), ("RegisterVictim", "Create public beneficiary state"),
        ("RecalculateRegionAllocations", "Rebalance regional victim pool"),
        ("RegisterVictimPrivateData", "Write private fields"), ("GetVictimPrivateData", "Read authorized private fields"),
        ("Donate", "Global donation wrapper"), ("DonateToRegion", "Region donation"),
        ("DonateWithReference", "Donation with external reference"), ("GetAllDonations", "Query append only donations"),
        ("GetRegionDonations", "Query regional donations"), ("ProposeVictimPayment", "Create proposal"),
        ("ApprovePayment", "Add MSP approval"), ("RejectPayment", "Reject proposal"),
        ("ExecutePayment", "Execute approved proposal"), ("GetPaymentProposal", "Query one proposal"),
        ("GetPendingProposals", "Query pending proposals"), ("GetAllProposals", "Query all proposals"),
        ("FinalizeRegionDistribution", "Finalize one region"), ("FinalizeDistribution", "Finalize global state"),
        ("GetVictim", "Query one beneficiary"), ("GetAllVictims", "Query all beneficiaries"),
        ("GetRegionVictims", "Query regional beneficiaries"), ("GetContractStats", "Aggregate contract state"),
        ("GetFundProgress", "Target and donation progress"), ("GetDistributionProgress", "Payment progress"),
        ("RecordVictimPayment", "Hardened legacy direct payment"), ("ReviewFlaggedVictim", "Release or confirm fraud hold"),
        ("WithdrawReserve", "Record reserve use with reason"), ("UpdateTargetFund", "Change global target"),
    ]
    add_table(doc, ["Function", "Purpose"], chain_rows, widths=[2.65, 3.75], font_size=8.2)

    doc.add_page_break()
    doc.add_heading("Appendix C  Data Dictionary", level=1)
    add_table(doc, ["Field", "Type or format", "Meaning", "Validation"], [
        ("Victim_ID", "String", "Unique beneficiary key", "Starts with V for CSV pipeline"),
        ("NID", "SHA 256 hex", "Hashed national identity input", "Original is replaced before persistence"),
        ("Water_Depth_M", "Decimal", "Flood water depth", "0 to 10"),
        ("House_Damage_Pct", "Decimal", "Structural damage", "0 to 100"),
        ("Household_Size", "Integer", "Household members", "1 to 30"),
        ("Monthly_Income_BDT", "Decimal", "Monthly household income", "0 to 1,000,000"),
        ("Vulnerable_Members", "Integer", "Children elderly or disabled count", "0 to 30"),
        ("RegionID", "Uppercase ID", "Relief region key", "1 to 40 safe characters"),
        ("Latitude", "Decimal", "Marker latitude", "20.5 to 26.7 for new region"),
        ("Longitude", "Decimal", "Marker longitude", "88.0 to 92.8 for new region"),
        ("Target_Fund_BDT", "Positive decimal", "Regional campaign target", "Greater than zero"),
        ("Vulnerability_Score", "0.02 to 0.98", "Fuzzy AHP output", "Calculated by backend"),
        ("Allocated_Fund_BDT", "Decimal", "Regional proportional allocation", "Calculated after ledger registration"),
        ("Fraud_Status", "Enum", "VALID SUSPICIOUS or FLAGGED", "Calculated by model"),
        ("Sync_Status", "Enum", "PENDING RETRY SYNCED FAILED ALLOCATION_PENDING", "Managed by synchronizer"),
    ], widths=[1.6, 1.25, 2.4, 1.25], font_size=8.1)

    doc.add_page_break()
    doc.add_heading("Appendix D  Testing and Thesis Completion Checklist", level=1)
    checklist = [
        "Archive the final source revision and record its commit identifier.",
        "Regenerate the beneficiary dataset from a fixed seed and archive the generator parameters.",
        "Reset Fabric, deploy the exact chaincode version, initialize targets, and register all beneficiaries.",
        "Run go test for chaincode and Python unit tests for backend workflows.",
        "Execute positive and negative payment scenarios using distinct Org1, Org2, and Org3 identities.",
        "Verify every regional allocation sum and the global 90 to 10 split.",
        "Run Caliper with at least five trials per load point and preserve raw reports.",
        "Measure resource use and invalid transaction rates in addition to TPS and latency.",
        "Recompute all ML metrics from source data and preserve fold level outputs.",
        "Capture final screenshots of donor, campaign, map, admin, recipient, explorer, and multi signature views.",
        "Verify Gmail OTP in non demo mode without storing the sender App Password in the repository.",
        "If Ethereum is claimed, publish the contract address and Etherscan transaction evidence.",
        "Review every thesis claim against raw evidence and label simulation data clearly.",
        "Expand the literature review and format references under the university style guide.",
        "Complete ethics, privacy, consent, and risk review before using any real beneficiary data.",
    ]
    for item in checklist:
        p = doc.add_paragraph(style="Body Text")
        p.paragraph_format.first_line_indent = Inches(0)
        p.add_run("☐  ").font.size = Pt(12)
        p.add_run(item)

    doc.add_page_break()
    doc.add_heading("References", level=1)
    references = [
        "[1] E. Androulaki et al., Hyperledger Fabric A Distributed Operating System for Permissioned Blockchains, Proceedings of EuroSys, 2018, doi 10.1145/3190508.3190538.",
        "[2] Hyperledger Fabric Documentation, Endorsement Policies, https://hyperledger-fabric.readthedocs.io/en/latest/endorsement-policies.html, accessed 26 September 2026.",
        "[3] Hyperledger Fabric Documentation, Private Data, https://hyperledger-fabric.readthedocs.io/en/latest/private-data-arch.html, accessed 26 September 2026.",
        "[4] T. L. Saaty, The Analytic Hierarchy Process Planning Priority Setting Resource Allocation, McGraw Hill, 1980.",
        "[5] F. T. Liu, K. M. Ting, and Z. H. Zhou, Isolation Forest, Proceedings of the 8th IEEE International Conference on Data Mining, pp. 413 to 422, 2008, doi 10.1109/ICDM.2008.17.",
        "[6] Hyperledger Caliper, Blockchain Benchmark Framework, https://github.com/hyperledger-caliper/caliper, accessed 26 September 2026.",
        "[7] Hyperledger Caliper Documentation, Architecture, https://hyperledger-caliper.github.io/caliper/0.7.1/getting-started/architecture/, accessed 26 September 2026.",
        "[8] OpenStreetMap Foundation, Tile Usage Policy, https://operations.osmfoundation.org/policies/tiles/, accessed 26 September 2026.",
        "[9] Open Meteo, Weather API Documentation, https://open-meteo.com/en/docs, accessed 26 September 2026.",
        "[10] Copernicus Emergency Management Service, Global Flood Awareness System, https://global-flood.emergency.copernicus.eu/, accessed 26 September 2026.",
        "[11] S. Nakamoto, Bitcoin A Peer to Peer Electronic Cash System, 2008.",
        "[12] G. Wood, Ethereum A Secure Decentralised Generalised Transaction Ledger, Ethereum Yellow Paper, 2014.",
        "[13] BlockRelief project source, chaincode, backend, datasets, run outputs, and documentation in the accompanying repository, project state dated 26 September 2026.",
    ]
    for ref in references:
        p = doc.add_paragraph(style="Normal")
        p.paragraph_format.left_indent = Inches(.28)
        p.paragraph_format.first_line_indent = Inches(-.28)
        p.paragraph_format.space_after = Pt(5)
        p.add_run(ref)

    doc.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    build_document()
