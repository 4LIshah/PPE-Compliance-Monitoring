"""Builds docs/report/PPE_Project_Report.docx (complete project report, both deliverables).

Times New Roman 12 pt, 1.5 line spacing, page border, numbered headings, TOC / list of figures / list of tables
(fields; updated by tools/finish_word_report.ps1, which also exports the PDF). All numbers come from the result files
in docs/results/ and from Final_Report.html. Run from the project root:
    .venv\\Scripts\\python.exe tools\\report_word_figures.py
    .venv\\Scripts\\python.exe tools\\build_word_report.py
    powershell -ExecutionPolicy Bypass -File tools\\finish_word_report.ps1
"""
import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "docs" / "report" / "figures"
FW = ROOT / "docs" / "report" / "figures_word"
OUT = ROOT / "docs" / "report" / "PPE_Project_Report.docx"
FONT = "Times New Roman"
TEXT_W = 6.27  # inches between margins

doc = Document()

# ---------------------------------------------------------------- styles
def set_font(style_or_run, size=None, bold=None, italic=None, color=None):
    f = style_or_run.font
    f.name = FONT
    rpr = style_or_run.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts"); rpr.append(rfonts)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(a), FONT)
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rfonts.get(qn(a)) is not None: del rfonts.attrib[qn(a)]
    if size: f.size = Pt(size)
    if bold is not None: f.bold = bold
    if italic is not None: f.italic = italic
    if color is not None: f.color.rgb = color

st = doc.styles
normal = st["Normal"]
set_font(normal, 12)
pf = normal.paragraph_format
pf.line_spacing = 1.5
pf.space_after = Pt(6)
pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

for name, size, before, after in [("Heading 1", 16, 0, 12), ("Heading 2", 14, 12, 6), ("Heading 3", 12, 10, 4)]:
    s = st[name]
    set_font(s, size, bold=True, italic=False, color=RGBColor(0, 0, 0))
    s.paragraph_format.space_before = Pt(before)
    s.paragraph_format.space_after = Pt(after)
    s.paragraph_format.line_spacing = 1.5
    s.paragraph_format.keep_with_next = True
    s.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
st["Heading 1"].paragraph_format.page_break_before = True

cap = st["Caption"]
set_font(cap, 11, bold=False, italic=False, color=RGBColor(0, 0, 0))
cap.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
cap.paragraph_format.line_spacing = 1.15
cap.paragraph_format.space_before = Pt(4)
cap.paragraph_format.space_after = Pt(10)

for lvl in ("toc 1", "toc 2", "toc 3", "table of figures"):
    try:
        s = st[lvl]
    except KeyError:
        s = st.add_style(lvl, 1)
    set_font(s, 12)
    s.paragraph_format.line_spacing = 1.15
    s.paragraph_format.space_after = Pt(2)

lb = st["List Bullet"]
set_font(lb, 12)
lb.paragraph_format.line_spacing = 1.5
lb.paragraph_format.space_after = Pt(3)
ln = st["List Number"]
set_font(ln, 12)
ln.paragraph_format.line_spacing = 1.5
ln.paragraph_format.space_after = Pt(3)


# ---------------------------------------------------------------- page setup
def page_setup(section):
    section.page_width, section.page_height = Inches(8.27), Inches(11.69)
    section.left_margin = Inches(1.0)
    section.right_margin = Inches(1.0)
    section.top_margin = Inches(1.0)
    section.bottom_margin = Inches(1.0)
    section.footer_distance = Inches(0.5)
    sp = section._sectPr
    old = sp.find(qn("w:pgBorders"))
    if old is not None: sp.remove(old)
    b = OxmlElement("w:pgBorders"); b.set(qn("w:offsetFrom"), "page")
    for side in ("top", "left", "bottom", "right"):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "12"); e.set(qn("w:space"), "24"); e.set(qn("w:color"), "000000")
        b.append(e)
    # pgBorders must come after pgMar / before cols in the schema order; insert after pgMar
    pgmar = sp.find(qn("w:pgMar"))
    pgmar.addnext(b)


def page_numbers(section, fmt, start=None, show=True):
    sp = section._sectPr
    pn = sp.find(qn("w:pgNumType"))
    if pn is None:
        pn = OxmlElement("w:pgNumType"); sp.append(pn)
    pn.set(qn("w:fmt"), fmt)
    if start is not None: pn.set(qn("w:start"), str(start))
    footer = section.footer
    footer.is_linked_to_previous = False
    p = footer.paragraphs[0]
    for r in list(p.runs): r._element.getparent().remove(r._element)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if show:
        add_field(p, "PAGE", "1", size=11)


def add_field(paragraph, instr, placeholder="", size=None, bold=None):
    def run_with(el):
        r = paragraph.add_run(); set_font(r, size, bold=bold); r._element.append(el); return r
    b = OxmlElement("w:fldChar"); b.set(qn("w:fldCharType"), "begin"); run_with(b)
    it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = f" {instr} "; run_with(it)
    s = OxmlElement("w:fldChar"); s.set(qn("w:fldCharType"), "separate"); run_with(s)
    t = paragraph.add_run(placeholder); set_font(t, size, bold=bold)
    e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), "end"); run_with(e)


# ---------------------------------------------------------------- content helpers
def runs(p, text, size=None):
    """Adds text with **bold** and _italic_ markup."""
    for part in re.split(r"(\*\*[^*]+\*\*|(?<![A-Za-z0-9])_[^_]+?_(?![A-Za-z0-9]))", text):
        if not part: continue
        if part.startswith("**"):
            r = p.add_run(part[2:-2]); set_font(r, size, bold=True)
        elif part.startswith("_") and part.endswith("_") and len(part) > 2:
            r = p.add_run(part[1:-1]); set_font(r, size, italic=True)
        else:
            r = p.add_run(part); set_font(r, size)
    return p


def para(text, align=None, indent=False, space_after=None):
    p = doc.add_paragraph()
    runs(p, text)
    if align is not None: p.alignment = align
    if space_after is not None: p.paragraph_format.space_after = Pt(space_after)
    return p


def bullets(items, style="List Bullet"):
    for it in items:
        p = doc.add_paragraph(style=style)
        runs(p, it)


def h1(t): return doc.add_heading(t, level=1)
def h2(t): return doc.add_heading(t, level=2)
def h3(t): return doc.add_heading(t, level=3)


def caption(kind, text):
    p = doc.add_paragraph(style="Caption")
    r = p.add_run(f"{kind} "); set_font(r, 11, bold=True)
    add_field(p, f"SEQ {kind} \\* ARABIC", "1", size=11, bold=True)
    r = p.add_run(": "); set_font(r, 11, bold=True)
    runs(p, text, size=11)
    return p


def figure(path, text, width=TEXT_W):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(0)
    p.add_run().add_picture(str(path), width=Inches(width))
    caption("Figure", text)


def shade(cell, hex_fill):
    tcpr = cell._tc.get_or_add_tcPr()
    s = OxmlElement("w:shd"); s.set(qn("w:val"), "clear"); s.set(qn("w:color"), "auto"); s.set(qn("w:fill"), hex_fill)
    tcpr.append(s)


def table(text, header, rows, widths=None, size=10.5, first_left=True, all_left=False):
    c = caption("Table", text)
    c.paragraph_format.keep_with_next = True
    c.paragraph_format.space_after = Pt(4)
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, row in enumerate([header] + rows):
        for j, val in enumerate(row):
            cell = t.cell(i, j)
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.space_before = Pt(1)
            if i < len(rows): p.paragraph_format.keep_with_next = True
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if (all_left or (j == 0 and first_left)) else WD_ALIGN_PARAGRAPH.CENTER
            if i == 0:
                r = p.add_run(str(val)); set_font(r, size, bold=True); shade(cell, "D9D9D9")
            else:
                runs(p, str(val), size=size)
            if widths: cell.width = Inches(widths[j])
    # repeat header row on new pages
    trpr = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader"); th.set(qn("w:val"), "true"); trpr.append(th)
    for r in t.rows:
        cant = OxmlElement("w:cantSplit"); r._tr.get_or_add_trPr().append(cant)
    sp = doc.add_paragraph(); sp.paragraph_format.space_after = Pt(4); sp.paragraph_format.line_spacing = 1.0
    return t


def toc(instr):
    p = doc.add_paragraph()
    add_field(p, instr, "Right-click and choose Update Field.")


# ================================================================ COVER (section 1)
sec = doc.sections[0]
page_setup(sec)
page_numbers(sec, "decimal", show=False)

def cline(text, size, bold=False, space_after=6, italic=False):
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(space_after); p.paragraph_format.line_spacing = 1.15
    r = p.add_run(text); set_font(r, size, bold=bold, italic=italic)
    return p

cline("BAHRIA UNIVERSITY ISLAMABAD", 18, True, 2)
cline("Department of Computer Science", 14, False, 40)
cline("PROJECT REPORT", 14, True, 24)
cline("Real-Time Vision-Based PPE Compliance Monitoring", 22, True, 6)
cline("Detecting missing helmets and safety vests on construction sites with", 13, False, 0, True)
cline("YOLO11, RT-DETR, ByteTrack and local deployment", 13, False, 48, True)
cline("Submitted by", 13, True, 6)
gt = doc.add_table(rows=3, cols=2); gt.alignment = WD_TABLE_ALIGNMENT.CENTER
for i, (a, b) in enumerate([("Name", "Enrollment No."), ("Ali Shah", "01-136232-006"), ("Hassam Ur Rehman", "01-136232-018")]):
    for j, v in enumerate((a, b)):
        c = gt.cell(i, j); c.width = Inches(2.4); c.text = ""
        p = c.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.line_spacing = 1.3
        r = p.add_run(v); set_font(r, 13, bold=(i == 0))
cline("", 12, False, 30)
cline("Program: BS Artificial Intelligence", 13, False, 30)
cline("Submitted to", 13, True, 4)
cline("Ma'am Nabia Khalid", 14, False, 60)
cline("December 2026", 13, True, 0)

# ================================================================ FRONT MATTER (section 2, roman numbers)
sec2 = doc.add_section(WD_SECTION.NEW_PAGE)
page_setup(sec2)
page_numbers(sec2, "lowerRoman", start=1)

def front_heading(t):
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(12)
    r = p.add_run(t); set_font(r, 16, bold=True)
    return p

front_heading("Abstract")
para("Construction sites require workers inside danger zones to wear a safety helmet and a high-visibility vest, but "
     "a safety officer cannot watch every camera all day. We built a system that runs on one local computer, reads "
     "site video, finds each worker and their protective equipment, follows each worker over time, and raises one "
     "alert when a worker stays in a danger zone without a helmet or vest for more than three seconds. Each alert is "
     "saved with a face-blurred snapshot.")
para("We fine-tuned two pre-trained detectors, YOLO11s and RT-DETR-L, on the public Construction Site Safety dataset "
     "with five classes. We found that the training images are 2x2 mosaics that leaked into a random test split, so we "
     "rebuilt the split and tested on 196 clean photos. RT-DETR-L reached mAP@0.5 of 0.891 against 0.830 for YOLO11s "
     "and found 74.6% of missing helmets against 61.8%, but it ran at only 1.3 FPS on our laptop CPU, so YOLO11s was "
     "deployed. Running the detector at 544 px gave a 1.30 times speed-up for a 1.8-point loss in no_helmet recall, "
     "and the full pipeline processed a 1080p stream at 9.2 FPS. Noise and motion blur hurt the model most. A "
     "Streamlit front end shows the annotated video, alerts and snapshots. The recall targets of the project guide "
     "were not reached, and tracking metrics and false alarms per hour could not be measured without labelled site "
     "footage.")
para("**Keywords:** PPE detection, YOLO11, RT-DETR, ByteTrack, OpenVINO, construction safety")

doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
front_heading("Table of Contents")
toc('TOC \\o "1-2" \\h \\z \\u')
doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
front_heading("List of Figures")
toc('TOC \\h \\z \\c "Figure"')
front_heading("List of Tables")
toc('TOC \\h \\z \\c "Table"')

# ================================================================ BODY
sec3 = doc.add_section(WD_SECTION.NEW_PAGE)
page_setup(sec3)
page_numbers(sec3, "decimal", start=1)

# ---------------------------------------------------------------- 1
h = h1("1. Introduction"); h.paragraph_format.page_break_before = False
h2("1.1 Problem Statement")
para("Helmets and high-visibility vests are compulsory in most construction work areas, yet checking every worker on "
     "every camera by hand is not realistic. A per-frame detector alone is not enough either, because its boxes "
     "flicker and it would raise an alert on every frame. Our aim was a system that watches fixed site cameras, "
     "decides which helmet and vest belong to which worker, follows each worker over time, and raises one alert only "
     "when a violation inside a marked danger zone lasts longer than three seconds. It had to run locally so that "
     "video stays on the premises.")
h2("1.2 Objectives and Scope")
para("Deliverable 1 covered the dataset, a comparison of two pre-trained detectors (a YOLO model and the "
     "transformer-based RT-DETR) and the full pipeline: association, tracking, zones, timer and alerts. Deliverable 2 "
     "covered local deployment and optimisation, robustness tests, a front end with an alert log, and privacy. The "
     "guide's targets were person recall of at least 0.90 and no_helmet recall of at least 0.85, at least 10 FPS for "
     "one 1080p stream on a laptop CPU, a drop of at most 5 points in no_helmet recall after optimisation, and fewer "
     "than 2 false alarms per hour. Training used a free Colab T4 GPU and deployment used our laptop. We had no access "
     "to a real site, so our test videos are free stock clips from Pexels.")
h2("1.3 Related Work")
para("Fang et al. (2018) detected workers without hard hats in far-field surveillance video, Wu et al. (2019) released "
     "a hard-hat benchmark dataset, and Nath et al. (2020) used YOLO-based models for real-time helmet and vest "
     "checks. These works mostly stop at per-image detection. On the detector side, YOLO (Redmon et al., 2016) and "
     "its successors such as YOLO11 (Ultralytics, 2024) are one-stage CNN detectors, while RT-DETR (Zhao et al., "
     "2024) brought the transformer approach of DETR (Carion et al., 2020) to real-time speed without NMS. For "
     "tracking we used ByteTrack (Zhang et al., 2022), which builds on SORT (Bewley et al., 2016) and keeps "
     "low-confidence boxes in a second matching step. Our work adds tracking, zones and timed alerts on top of the "
     "detector and measures the whole system on a CPU.")

# ---------------------------------------------------------------- 2
h1("2. Dataset")
para("We used the _Construction Site Safety_ dataset (Roboflow Universe Projects, n.d., CC BY 4.0) from its Kaggle "
     "mirror. Unlike SHWD or Hard Hat Workers, it labels the missing items themselves (NO-Hardhat and NO-Safety Vest), "
     "so it maps directly to our classes: Person to person, Hardhat to helmet, NO-Hardhat to no_helmet, Safety Vest "
     "to vest and NO-Safety Vest to no_vest. Masks, cones, machinery and vehicles were dropped. Of 2,801 images, 24 "
     "had no label file and were skipped, 122 with none of our classes were kept as background, and three bad boxes "
     "were removed.")
h2("2.1 The Mosaic Problem and the Leak-Free Split")
para("The training images turned out to be Roboflow's augmented 2x2 mosaics (Figure 1), built from only about 700 "
     "original photos. One photo can appear in several mosaics under different names, so our first random split put "
     "385 mosaics in the test set and gave scores that were too high. In the final split the test set is Roboflow's "
     "196 _valid_ and _test_ images, which are clean photos taken out before augmentation. 40 training mosaics that "
     "were near-copies of test photos (by difference hash) were removed, and the rest were split by group into "
     "training and validation, keeping every class within 0.3 points of a 15% share (Table 1).")
figure(FIG / "fig_mosaics.jpg", "Two Roboflow training images: each is a 2x2 mosaic of other photos with black "
       "cut-outs.", TEXT_W)
table("Final split: images and boxes per class",
      ["Split", "Images", "person", "helmet", "no_helmet", "vest", "no_vest"],
      [["Train", "2,180", "7,984", "2,626", "1,944", "2,531", "3,315"],
       ["Validation", "385", "1,412", "459", "336", "455", "589"],
       ["Test", "196", "340", "189", "110", "102", "196"]])
para("By image the classes are fairly balanced (each PPE class appears in 50 to 72% of training images). "
     "Repeat-factor sampling (Gupta et al., 2019) with threshold 0.3 left every factor at 1.0, so no resampling was "
     "needed. For the guide's 100 local frames we took 102 frames from 14 Pexels construction videos and pre-labelled "
     "them with RT-DETR-L. These labels have not been checked by a person yet, so the frames were used only to "
     "calibrate the INT8 models, never for scoring.")

# ---------------------------------------------------------------- 3
h1("3. Methodology")
h2("3.1 Detectors and Training")
para("Both detectors start from COCO weights downloaded by Ultralytics (yolo11s.pt and rtdetr-l.pt). COCO has a "
     "person class but no helmets or vests, so the output layer was replaced with our five classes and the models "
     "were fine-tuned on Colab (Table 2). Other settings were the Ultralytics defaults.")
table("Training settings (Colab Tesla T4, input 640 px)",
      ["Setting", "YOLO11s", "RT-DETR-L"],
      [["Type / parameters", "One-stage CNN / 9.4 M", "Transformer / 32.8 M"],
       ["Epochs / batch / patience", "60 / 16 / 20", "30 / 8 / 15"], ["Training time", "0.69 h", "1.29 h"]],
      widths=[2.3, 2.0, 2.0])
para("Because the two models produce very different numbers of low-confidence boxes, we compare per-class recall at "
     "a fixed precision: for each class we take the best recall that keeps precision at 0.85 or higher (IoU 0.5). "
     "We call this recall at P >= 0.85.")
h2("3.2 Monitoring Pipeline")
para("Figure 2 shows the pipeline. Person boxes are tracked with ByteTrack (kept for 50 frames when lost). Each helmet "
     "or vest is matched to a person when at least half of its box lies inside the person box and its centre falls "
     "in the right band (top 40% for a helmet, 10 to 85% of the height for a vest), best match first. A majority vote "
     "over the last 15 frames smooths each worker's state, and a worker with no helmet or vest box at all is marked "
     "unknown rather than in violation. Danger zones are polygons, and a worker is inside when the bottom centre of "
     "the box is in the polygon. The timer starts with a smoothed violation inside a zone, gaps under one second do "
     "not reset it, and one alert is raised at three seconds. The alert stores the track ID, zone, missing item, "
     "times and a snapshot with the head area of every person blurred. Nine unit tests cover this logic and pass.")
figure(FW / "w_pipeline.png", "Processing chain of the monitoring system.", TEXT_W)

# ---------------------------------------------------------------- 4
h1("4. Results")
h2("4.1 Detector Comparison")
table("Detector comparison on the 196 clean test photos",
      ["Measure", "YOLO11s", "RT-DETR-L"],
      [["mAP@0.5 / mAP@0.5:0.95", "0.830 / 0.506", "**0.891 / 0.570**"],
       ["Recall at P >= 0.85: person / helmet", "0.803 / 0.878", "**0.876 / 0.947**"],
       ["Recall at P >= 0.85: no_helmet", "0.618", "**0.746**"],
       ["Recall at P >= 0.85: vest / no_vest", "0.892 / 0.796", "**0.931 / 0.842**"],
       ["Speed on T4, FP32 / FP16 (FPS)", "**77.1 / 69.8**", "22.0 / 32.0"],
       ["Laptop CPU, detector (ms per frame)", "**110**", "761"]],
      widths=[3.0, 1.6, 1.6])
para("RT-DETR-L is better on every class and finds 12.8 points more missing helmets at the same precision (Table 3, "
     "Figure 3). Neither model reaches the guide's recall targets, and no_helmet is the hardest class for both, "
     "because a bare head is small and can look like a dark helmet. The precision-recall curves in Figure 4 show the "
     "same pattern: no_helmet has the lowest AP@0.5 (0.661 and 0.778). The confusion matrices showed that the models "
     "rarely confuse one PPE class with another; most errors are missed boxes, with 22% of no_helmet boxes missed by "
     "YOLO11s and 14% by RT-DETR-L. On the first, leaky split no_helmet recall looked 9 to 10 points higher, which "
     "shows why the clean split mattered.")
figure(FW / "w_recall_bars.png", "Per-class recall at precision >= 0.85 with the guide's targets.", TEXT_W)
figure(FW / "w_pr_both.jpg", "Precision-recall curves: YOLO11s (left) and RT-DETR-L (right).", TEXT_W)
para("In all runs the best validation epoch was the last or second to last (Figure 5). YOLO11s had nearly levelled "
     "off (+0.010 mAP@0.5:0.95 over its last five epochs), while RT-DETR-L was still improving (+0.051 over its last "
     "ten), so about 60 epochs would suit it better. Since RT-DETR-L runs at only about 1.3 FPS on our laptop CPU, we "
     "chose YOLO11s for CPU deployment and keep RT-DETR-L for machines with a GPU.")
figure(FW / "w_train_curves.png", "Validation mAP@0.5 and recall per epoch.", TEXT_W)
h2("4.2 Results on Real Video")
para("We ran the complete system through the front end on three Pexels clips with the deployed settings (YOLO11s, "
     "544 px, three-second alert), as listed in Table 4 and shown in Figure 6.")
table("Live runs through the front end",
      ["Clip (Pexels)", "Size", "Length", "FPS", "Events / alerts", "Alerts"],
      [["12098511 (scaffold)", "1280x720", "14.7 s", "7.63", "8 / 4", "workers 1, 3, 4 no vest at 3.1 s; worker 3 "
        "again at 10.3 s"],
       ["5434220 (corridor)", "1920x1080", "17.5 s", "3.53", "0 / 0", "none"],
       ["7448386 (high view)", "1920x1080", "5.8 s", "5.76", "1 / 0", "none"]],
      widths=[1.4, 0.85, 0.65, 0.5, 0.8, 2.05], size=10)
figure(FIG / "fig_f_live_frames.jpg", "Annotated frames from the three live runs (track ID and state per worker, "
       "red = violation with timer, orange = danger zones, faces blurred).", TEXT_W)
para("We checked every alert by eye. All four alerts on the scaffold clip were on workers who do wear orange vests "
     "(Figure 7), so they are false alarms; the training vests are mostly lime or yellow. The corridor clip had no "
     "events, and the high-view clip had one short event that ended before three seconds, so the timer correctly "
     "raised no alert. 38 seconds of video is too little to estimate false alarms per hour.")
figure(FIG / "fig_f_live_alerts.jpg", "Evidence snapshots saved by the scaffold run (faces blurred).", TEXT_W)

# ---------------------------------------------------------------- 5
h1("5. Front End and Deployment")
h2("5.1 Front End")
para("The front end is a Streamlit page (Streamlit, n.d.) that runs locally and listens only on localhost. In video "
     "mode the user uploads a clip or picks a sample, chooses the detector, confidence, input size, zone file and "
     "alert time, and presses Run. The page then shows the run statistics, the annotated video, the alert table and "
     "the face-blurred snapshots, with a CSV download (Figures 8 and 9). An image mode shows the boxes and class "
     "counts for a single photo.")
figure(FIG / "fig_f_app_video.png", "Front end after a run: inputs on the left, statistics and annotated video.",
       TEXT_W)
figure(FIG / "fig_f_app_alerts.png", "Alert table and evidence snapshots in the front end.", TEXT_W)
h2("5.2 Optimisation")
para("All deployment tests ran on an AMD Ryzen 5 7430U laptop (6 cores, 11.4 GB RAM) on the CPU, since the integrated "
     "GPU was about twice as slow through OpenVINO. Speed is the mean detector time over 150 frames of a 1080p clip, "
     "averaged over two runs; accuracy is on the 196 test photos. INT8 models were calibrated on the 102 local frames.")
table("Optimisation of YOLO11s on the laptop CPU",
      ["Variant", "Size (MB)", "ms / frame", "Speed-up", "mAP@0.5", "no_helmet R (change)"],
      [["PyTorch FP32, 640 px (baseline)", "19.2", "130.1", "1.00x", "0.830", "0.618"],
       ["**PyTorch FP32, 544 px (chosen)**", "19.2", "**100.2**", "**1.30x**", "0.828", "**0.600 (-1.8)**"],
       ["PyTorch FP32, 480 px", "19.2", "83.7", "1.55x", "0.814", "0.545 (-7.3)"],
       ["ONNX Runtime INT8, 640 px", "12.5", "217.4", "0.60x", "0.586", "0.436 (-18.2)"],
       ["OpenVINO INT8 (NNCF), 640 px", "9.6", "115.2", "1.13x", "0.821", "0.582 (-3.6)"]],
      widths=[2.3, 0.7, 0.8, 0.75, 0.7, 1.05], size=10)
para("A smaller input was the most useful option (Table 5, Figure 10). At 544 px a frame takes 100 ms instead of "
     "130 ms and no_helmet recall falls by only 1.8 points, inside the 5-point limit, while 480 px breaks the limit. "
     "OpenVINO INT8 (Intel, n.d.) kept its accuracy, shrank the model to 9.6 MB and used about half the CPU, but was "
     "only slightly faster than PyTorch. ONNX Runtime INT8 (Microsoft, n.d.) lost too much accuracy to be used.")
figure(FIG / "fig_f_optim.png", "Detector time against no_helmet recall; the dashed line is the 5-point limit.",
       5.2)
para("In the full pipeline the detector takes over 95% of the time; decoding takes about 2.6 ms per frame and "
     "tracking, association and the alert logic under 2 ms together. At 544 px the pipeline runs at **9.2 FPS** on a "
     "1080p stream with 533 MB peak memory and 65% CPU, just under the 10 FPS target. Writing the annotated video "
     "costs about 54 ms more per frame. With two streams at once the CPU is already full (5.2 FPS each), and with four "
     "each stream gets 3.2 FPS.")
h2("5.3 Robustness")
para("We made three stressed copies of the test photos (Figure 11): low light, horizontal motion blur, and Gaussian "
     "noise (sigma 25), and tried one simple fix for each: gamma plus CLAHE (Zuiderveld, 1994), an unsharp mask, and a "
     "bilateral filter (Tomasi & Manduchi, 1998).")
figure(FIG / "fig_f_stress.png", "One test photo: clean, low light, motion blur, noise, and the noise fix.", TEXT_W)
table("Robustness of the deployed model (mAP@0.5 and recall at P >= 0.85)",
      ["Condition", "mAP@0.5", "person", "no_helmet", "no_vest"],
      [["Clean", "0.828", "0.794", "0.600", "0.775"], ["Low light", "0.827", "0.803", "0.573", "0.775"],
       ["Motion blur", "0.418", "0.118", "0.418", "0.347"], ["Motion blur + unsharp mask", "0.408", "0.118", "0.227", "0.270"],
       ["Noise", "0.452", "0.400", "**0.064**", "0.204"], ["Noise + bilateral filter", "**0.757**", "0.738", "**0.373**", "0.658"]],
      widths=[2.4, 0.95, 0.95, 0.95, 0.95])
para("Low light barely changed the results. Motion blur hurt most overall and sharpening did not help, so it needs "
     "blur augmentation in training. Noise was the worst case for missing helmets (recall 0.60 to 0.06), and the "
     "bilateral filter brought mAP@0.5 back from 0.452 to 0.757, though no_helmet recall stayed at 0.37.")

# ---------------------------------------------------------------- 6
h1("6. Error Analysis and Privacy")
h2("6.1 Failure Cases")
table("Main failure cases and proposed fixes",
      ["Failure", "Likely cause", "Proposed fix"],
      [["Small, distant workers missed (14 person boxes at 640 px vs 36 at 1280 px on the high-view clip)",
        "Too few pixels per person", "Larger input or tiling for high cameras"],
       ["Dense crowds seen from above (11 boxes missed in one photo)", "Overlap; NMS removes neighbours",
        "RT-DETR-L (no NMS); more top-down images"],
       ["People or heads cut off by the image edge", "Truncated boxes",
        "Unknown state instead of alert; aim cameras at full bodies"],
       ["Orange mesh vests read as no_vest (4 false alerts)", "Training vests mostly lime or yellow",
        "Correct and add local frames; per-site fine-tuning"],
       ["Noise and motion blur", "Clean training photos", "Bilateral filter; blur and noise augmentation"]],
      widths=[2.6, 1.7, 2.0], size=10, all_left=True)
figure(FIG / "fig_failures.jpg", "YOLO11s failures on test photos (green = ground truth, red = prediction).", 5.0)
h2("6.2 Privacy and Responsible Use")
para("Every stored snapshot has the head area blurred, and the front end blurs the annotated video by default; raw "
     "video is not stored. Alert records are deleted after 30 days by a scheduled script, only the safety officer and "
     "maintainer should access them, and nothing leaves the machine. Workers should be told through signs and the "
     "safety induction what is recorded and why. We could not test for differences across skin tones because the "
     "dataset has no such labels. Alerts are meant to prompt a safety check by a person, not to be used for "
     "punishment, and track IDs restart every run so they cannot identify anyone across days.")

# ---------------------------------------------------------------- 7
h1("7. Conclusion")
table("Project guide targets and results",
      ["Target", "Result", "Met?"],
      [["Person recall >= 0.90", "0.79 deployed (RT-DETR-L 0.876)", "No"],
       ["no_helmet recall >= 0.85", "0.60 deployed (RT-DETR-L 0.746)", "No"],
       [">= 10 FPS, one 1080p stream, laptop CPU", "9.2 FPS at 544 px", "Nearly"],
       ["no_helmet drop <= 5 points after optimisation", "-1.8 (544 px), -3.6 (OpenVINO INT8)", "Yes"],
       ["< 2 false alarms per hour", "Not measured (no labelled footage)", "Not measured"],
       ["Alert with snapshot, time, zone and track ID", "All fields, faces blurred", "Yes"]],
      widths=[2.5, 2.8, 1.0], size=10, all_left=True)
para("We built a working PPE monitor that runs on a single laptop: it detects workers and their equipment, tracks "
     "them, raises one face-blurred alert per violation in a danger zone, and shows the results in a simple front "
     "end. Checking the data carefully mattered, since the mosaic leak would have overstated no_helmet recall by "
     "about 9 points, and on a CPU a smaller input size was a better optimisation than INT8. The main weaknesses are "
     "missing-helmet recall, orange vests read as missing, and noisy or blurred frames. Tracking metrics (MOTA, IDF1) "
     "and false alarms per hour were not measured because no labelled site footage was available, and the system was "
     "tested only on one laptop.")
para("Next we would correct the 102 local labels and fine-tune on site footage with orange vests, label about an hour "
     "of video to measure false alarms and tracking, retrain with blur and noise augmentation, and train RT-DETR-L "
     "for longer for use on a GPU machine.")

# ---------------------------------------------------------------- References (APA 7)
h1("References")
refs = [
    "Bewley, A., Ge, Z., Ott, L., Ramos, F., & Upcroft, B. (2016). Simple online and realtime tracking. In _2016 IEEE "
    "International Conference on Image Processing (ICIP)_ (pp. 3464-3468). IEEE. "
    "https://doi.org/10.1109/ICIP.2016.7533003",
    "Carion, N., Massa, F., Synnaeve, G., Usunier, N., Kirillov, A., & Zagoruyko, S. (2020). End-to-end object "
    "detection with transformers. In _Computer Vision - ECCV 2020_ (pp. 213-229). Springer. "
    "https://doi.org/10.1007/978-3-030-58452-8_13",
    "Fang, Q., Li, H., Luo, X., Ding, L., Luo, H., Rose, T. M., & An, W. (2018). Detecting non-hardhat-use by a deep "
    "learning method from far-field surveillance videos. _Automation in Construction, 85_, 1-9. "
    "https://doi.org/10.1016/j.autcon.2017.09.018",
    "Gupta, A., Dollar, P., & Girshick, R. (2019). LVIS: A dataset for large vocabulary instance segmentation. In "
    "_2019 IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR)_ (pp. 5351-5359). IEEE. "
    "https://doi.org/10.1109/CVPR.2019.00550",
    "Intel. (n.d.). _OpenVINO toolkit_ [Computer software]. https://github.com/openvinotoolkit/openvino",
    "Microsoft. (n.d.). _ONNX Runtime_ [Computer software]. https://onnxruntime.ai",
    "Nath, N. D., Behzadan, A. H., & Paal, S. G. (2020). Deep learning for site safety: Real-time detection of "
    "personal protective equipment. _Automation in Construction, 112_, 103085. "
    "https://doi.org/10.1016/j.autcon.2020.103085",
    "Redmon, J., Divvala, S., Girshick, R., & Farhadi, A. (2016). You only look once: Unified, real-time object "
    "detection. In _2016 IEEE Conference on Computer Vision and Pattern Recognition (CVPR)_ (pp. 779-788). IEEE. "
    "https://doi.org/10.1109/CVPR.2016.91",
    "Roboflow Universe Projects. (n.d.). _Construction Site Safety dataset_ [Data set]. Roboflow Universe. "
    "https://universe.roboflow.com/roboflow-universe-projects/construction-site-safety",
    "Streamlit. (n.d.). _Streamlit_ [Computer software]. https://streamlit.io",
    "Tomasi, C., & Manduchi, R. (1998). Bilateral filtering for gray and color images. In _Sixth International "
    "Conference on Computer Vision_ (pp. 839-846). IEEE. https://doi.org/10.1109/ICCV.1998.710815",
    "Ultralytics. (2024). _Ultralytics YOLO11 and RT-DETR_ [Computer software]. "
    "https://github.com/ultralytics/ultralytics",
    "Wu, J., Cai, N., Chen, W., Wang, H., & Wang, G. (2019). Automatic detection of hardhats worn by construction "
    "personnel: A deep learning approach and benchmark dataset. _Automation in Construction, 106_, 102894. "
    "https://doi.org/10.1016/j.autcon.2019.102894",
    "Zhang, Y., Sun, P., Jiang, Y., Yu, D., Weng, F., Yuan, Z., Luo, P., Liu, W., & Wang, X. (2022). ByteTrack: "
    "Multi-object tracking by associating every detection box. In _Computer Vision - ECCV 2022_ (pp. 1-21). Springer. "
    "https://doi.org/10.1007/978-3-031-20047-2_1",
    "Zhao, Y., Lv, W., Xu, S., Wei, J., Wang, G., Dang, Q., Liu, Y., & Chen, J. (2024). DETRs beat YOLOs on real-time "
    "object detection. In _2024 IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR)_ "
    "(pp. 16965-16974). IEEE. https://doi.org/10.1109/CVPR52733.2024.01605",
    "Zuiderveld, K. (1994). Contrast limited adaptive histogram equalization. In P. S. Heckbert (Ed.), _Graphics gems "
    "IV_ (pp. 474-485). Academic Press. https://doi.org/10.1016/B978-0-12-336156-1.50061-6",
]
for r in refs:
    p = doc.add_paragraph(); runs(p, r)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.left_indent = Inches(0.5)
    p.paragraph_format.first_line_indent = Inches(-0.5)
    p.paragraph_format.space_after = Pt(6)

# ---------------------------------------------------------------- Appendix
h1("Appendix: How to Run")
def code(text):
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.left_indent = Inches(0.3)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = p.add_run(text); r.font.name = "Consolas"; r.font.size = Pt(9.5)
    r._element.get_or_add_rPr().find(qn("w:rFonts")).set(qn("w:hAnsi"), "Consolas")
para("Run these in PowerShell from the project folder. Dependencies are pinned in requirements.txt.")
code("python -m venv .venv\n.\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt")
para("Start the front end (opens at http://localhost:8501):")
code(".\\.venv\\Scripts\\python.exe -m streamlit run app.py")
para("Run the pipeline on one video from the command line:")
code(".\\.venv\\Scripts\\python.exe run_video.py --video samples\\pexels_7448386_site_from_above.mp4 "
     "--weights models\\yolo11s_best.pt --zones configs\\zones_pexels_7448386.json --out outputs\\site_from_above")
para("Training is in notebooks/d1_train_detectors.ipynb (Google Colab, T4 GPU, Run all). The pipeline code is in "
     "ppe_monitor/, the measurement scripts in tools/, and all result files in docs/results/.")

doc.save(OUT)
print("saved", OUT)
