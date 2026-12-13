"""Builds the study-guide PDF from p1..p8 text parts. Run from anywhere:
   python build_pdf.py   (needs reportlab, matplotlib; reads the project at PROJECT for code excerpts)"""
import io, json, os, re, sys, textwrap
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, Image, PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether, NextPageTemplate)
from reportlab.platypus.tableofcontents import TableOfContents

PROJECT = Path(__file__).resolve().parent
SRC = PROJECT.parent / "MedForce Files"
ASSETS = SRC / "assets" if (SRC / "assets").is_dir() else SRC
OUT = SRC / "MedForce_Take-Home_Technical_Study_Guide.pdf"
TITLE = "MedForce AI Engineer Take-Home Project: Complete Technical Study & Interview Guide"
fdir = Path(matplotlib.__file__).parent / "mpl-data/fonts/ttf"
for name, f in (("DV", "DejaVuSans.ttf"), ("DV-B", "DejaVuSans-Bold.ttf"), ("DV-I", "DejaVuSans-Oblique.ttf"), ("DV-BI", "DejaVuSans-BoldOblique.ttf"), ("DVM", "DejaVuSansMono.ttf"), ("DVM-B", "DejaVuSansMono-Bold.ttf")):
    pdfmetrics.registerFont(TTFont(name, str(fdir / f)))
pdfmetrics.registerFontFamily("DV", normal="DV", bold="DV-B", italic="DV-I", boldItalic="DV-BI")
pdfmetrics.registerFontFamily("DVM", normal="DVM", bold="DVM-B", italic="DVM", boldItalic="DVM-B")
plt.rcParams["mathtext.fontset"] = "dejavusans"

PAGE_W, PAGE_H = A4; LM = RM = 19 * mm; TM = 20 * mm; BM = 19 * mm
FW = PAGE_W - LM - RM
INK, ACC = colors.HexColor("#1b2a41"), colors.HexColor("#2a6f97")
S = {}
def style(name, **kw):
    base = dict(fontName="DV", fontSize=9.3, leading=13.4, textColor=colors.HexColor("#1a1a1a"), spaceAfter=5)
    base.update(kw); S[name] = ParagraphStyle(name, **base); return S[name]
style("Body", alignment=0); style("Small", fontSize=8.2, leading=11.4, spaceAfter=3.5)
style("H1", fontName="DV-B", fontSize=21, leading=26, textColor=INK, spaceBefore=0, spaceAfter=12)
style("H2", fontName="DV-B", fontSize=14, leading=18, textColor=INK, spaceBefore=12, spaceAfter=6)
style("H3", fontName="DV-B", fontSize=10.8, leading=14.5, textColor=ACC, spaceBefore=9, spaceAfter=4)
style("Bullet", leftIndent=14, bulletIndent=3, spaceAfter=3); style("BulletS", fontSize=8.2, leading=11.4, leftIndent=14, bulletIndent=3, spaceAfter=2.5)
style("Cell", fontSize=7.6, leading=9.8, spaceAfter=0); style("CellB", fontName="DV-B", fontSize=7.6, leading=9.8, spaceAfter=0, textColor=colors.white)
style("Cap", fontName="DV-I", fontSize=8, leading=10.5, textColor=colors.HexColor("#444"), spaceAfter=8, alignment=1)
style("Code", fontName="DVM", fontSize=7, leading=8.8, spaceAfter=0)
style("Call", fontSize=8.8, leading=12.6, spaceAfter=0)
style("TOC1", fontName="DV-B", fontSize=10, leading=15, spaceBefore=6, textColor=INK); style("TOC2", fontSize=8.8, leading=12, leftIndent=14)
EQ_FAIL = []
_eq_cache = {}
def eq_flow(tex):
    tex = re.sub(r"\\(?:Bigg|bigg|Big|big)[lr]?", "", tex)
    tex = re.sub(r"\\ge(?![A-Za-z])", r"\\geq", tex)
    tex = re.sub(r"\\mathcal\s+([A-Za-z])", r"\\mathcal{\1}", tex)
    tex = tex.replace(r"\tfrac", r"\frac")
    if tex in _eq_cache: png, w, h = _eq_cache[tex]
    else:
        fig = plt.figure(figsize=(0.1, 0.1)); fig.text(0, 0, f"${tex}$", fontsize=13, color="#111111")
        buf = io.BytesIO()
        try:
            fig.savefig(buf, dpi=300, bbox_inches="tight", pad_inches=0.05, transparent=True, format="png")
        except Exception as exc:
            plt.close(fig); EQ_FAIL.append((tex[:60], str(exc)[:80]))
            return Paragraph(f'<font face="DVM" size="8">{esc(tex)}</font>', S["Body"])
        plt.close(fig); png = buf.getvalue(); r = ImageReader(io.BytesIO(png)); pw, ph = r.getSize(); w, h = pw / 300 * 72, ph / 300 * 72
        _eq_cache[tex] = (png, w, h)
    scale = min(1.0, (FW - 12) / w); img = Image(io.BytesIO(png), width=w * scale, height=h * scale)
    t = Table([[img]], colWidths=[FW]); t.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)])); return t

def esc(s): return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
def inline(s):
    s = s.replace("F\u0302", "F-hat")
    codes = []
    def keep(m): codes.append(m.group(1)); return f"\x00{len(codes)-1}\x00"
    s = re.sub(r"`([^`]+)`", keep, s)
    s = esc(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<![\*\w])\*(?!\s)(.+?)(?<!\s)\*(?![\*\w])", r"<i>\1</i>", s)
    s = re.sub(r"_\{([^}]*)\}", r"<sub>\1</sub>", s); s = re.sub(r"\^\{([^}]*)\}", r"<super>\1</super>", s)
    s = re.sub(r"\x00(\d+)\x00", lambda m: f'<font face="DVM" size="7.9" backColor="#eef1f5">{esc(codes[int(m.group(1))])}</font>', s)
    return s

def code_block(lines, caption=None):
    out = []
    wrapped = []
    for ln in lines:
        ln = ln.expandtabs(4).rstrip()
        if len(ln) <= 104: wrapped.append(ln)
        else:
            ind = len(ln) - len(ln.lstrip()); parts = textwrap.wrap(ln, 100, subsequent_indent=" " * (ind + 4)); wrapped += parts or [ln]
    for i in range(0, len(wrapped), 24):
        chunk = "\n".join(esc(x) for x in wrapped[i:i + 24])
        from reportlab.platypus import Preformatted
        p = Preformatted("\n".join(wrapped[i:i + 24]), S["Code"])
        t = Table([[p]], colWidths=[FW]); t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f4f6f8")), ("LINEBEFORE", (0, 0), (0, -1), 2, ACC), ("LEFTPADDING", (0, 0), (-1, -1), 7), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        out.append(t)
    if caption: out.append(Paragraph(inline(caption), S["Cap"]))
    else: out.append(Spacer(1, 5))
    return out

def make_table(rows, small=False):
    hdr, body = rows[0], rows[1:]
    ncol = len(hdr)
    data = [[Paragraph(inline(c), S["CellB"]) for c in hdr]] + [[Paragraph(inline(c), S["Cell"]) for c in (r + [""] * (ncol - len(r)))[:ncol]] for r in body]
    wts = []
    for j in range(ncol):
        L = max(len(re.sub(r"[`*]", "", (r[j] if j < len(r) else ""))) for r in rows)
        avg = sum(len(re.sub(r"[`*]", "", (r[j] if j < len(r) else ""))) for r in rows) / len(rows)
        wts.append(max(7, min(0.6 * L + 0.4 * avg, 70)))
    tot = sum(wts); widths = [FW * w / tot for w in wts]
    t = Table(data, colWidths=widths, repeatRows=1)
    st = [("BACKGROUND", (0, 0), (-1, 0), INK), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#c5ccd6")),
          ("LEFTPADDING", (0, 0), (-1, -1), 3.5), ("RIGHTPADDING", (0, 0), (-1, -1), 3.5), ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]
    for i in range(1, len(data)):
        if i % 2 == 0: st.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#f3f6fa")))
    t.setStyle(TableStyle(st)); return [t, Spacer(1, 7)]

def callout(kind, text):
    colr = {"NOTE": ("#e8f1fb", "#2a6f97"), "LIMIT": ("#fdeceb", "#b03a2e"), "TIP": ("#e9f6ec", "#2e7d32")}[kind]
    label = {"NOTE": "Note", "LIMIT": "Limitation / honesty check", "TIP": "Tip"}[kind]
    p = Paragraph(f'<font name="DV-B" color="{colr[1]}">{label}.</font> ' + inline(text), S["Call"])
    t = Table([[p]], colWidths=[FW]); t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(colr[0])), ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor(colr[1])), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    return [t, Spacer(1, 7)]

def walk_table():
    with (ASSETS / "walk_rows.json").open(encoding="utf-8-sig") as file:
        rows = json.load(file)
    hdr = ["Visit", "Date", "True A", "True F", "Image lag m", "CRP", "Albumin", "Wall mm", "Est. A [95%]", "Verdict"]
    body = []
    for r in rows:
        v = r["verdict"].replace("_", " ") + (f" ({r['suspect']})" if r["suspect"] else "")
        body.append([r["visit"], r["date"], f"{r['A']:.2f}", f"{r['F']:.2f}", f"{r['m_img']:.2f}", r["crp"] or "-", r["alb"] or "-", "-" if r["wall"] is None else f"{r['wall']}", r["A_est"], v])
    return make_table([hdr] + body)

def figure(spec):
    fn, scale, cap = (spec.split("|", 2) + ["", ""])[:3]
    path = ASSETS / fn; r = ImageReader(str(path)); iw, ih = r.getSize(); w = FW * float(scale); h = w * ih / iw
    return [Image(str(path), width=w, height=h, hAlign="CENTER"), Paragraph(inline(cap), S["Cap"])]

def parse(text):
    lines = text.split("\n"); i = 0; flow = []; small = False; para = []
    def flush():
        nonlocal para
        if para: flow.append(Paragraph(inline(" ".join(x.strip() for x in para)), S["Small" if small else "Body"])); para = []
    while i < len(lines):
        ln = lines[i]; st = ln.strip()
        if not st: flush(); i += 1; continue
        if st.startswith("```"):
            flush(); i += 1; buf = []
            while i < len(lines) and not lines[i].strip().startswith("```"): buf.append(lines[i]); i += 1
            flow += code_block(buf); i += 1; continue
        m = re.match(r"\[\[code (.+)\]\]$", st)
        if m:
            flush(); path, rx, n, cap = (m.group(1).split("|") + ["", "", "", ""])[:4]
            src = (PROJECT / path).read_text(encoding="utf-8-sig").split("\n"); k = next((j for j, l in enumerate(src) if re.search(rx, l)), None)
            if k is None: print("MISSING CODE REGEX", path, rx); i += 1; continue
            flow += code_block(src[k:k + int(n)], cap); i += 1; continue
        if st == "[[walktable]]": flush(); flow += walk_table(); i += 1; continue
        m = re.match(r"!\[(.+)\]$", st)
        if m: flush(); flow += figure(m.group(1)); i += 1; continue
        m = re.match(r"\$\$(.+)\$\$$", st)
        if m: flush(); flow.append(eq_flow(m.group(1).strip())); i += 1; continue
        if st.startswith("|"):
            flush(); rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells): rows.append(cells)
                i += 1
            flow += make_table(rows); continue
        if st.startswith(">"):
            flush(); buf = []
            while i < len(lines) and lines[i].strip().startswith(">"): buf.append(lines[i].strip()[1:].strip()); i += 1
            t = " ".join(buf); mm_ = re.match(r"(NOTE|LIMIT|TIP):\s*(.*)", t)
            flow += callout(mm_.group(1) if mm_ else "NOTE", mm_.group(2) if mm_ else t); continue
        if st.startswith("# "):
            flush(); flow.append(("H1", st[2:])); i += 1; continue
        if st.startswith("## "):
            flush(); flow.append(("H2", st[3:])); small = st[3:].startswith("25."); i += 1; continue
        if st.startswith("### "): flush(); flow.append(Paragraph(inline(st[4:]), S["H3"])); i += 1; continue
        m = re.match(r"(\d+)\.\s+(.*)", st)
        if m and not para:
            flush(); buf = [m.group(2)]; i += 1
            while i < len(lines) and lines[i].strip() and not re.match(r"(\d+\.\s|- |#|\||>|\$\$|!\[|\[\[)", lines[i].strip()): buf.append(lines[i].strip()); i += 1
            flow.append(Paragraph(inline(" ".join(buf)), S["BulletS" if small else "Bullet"], bulletText=m.group(1) + ".")); continue
        if st.startswith("- "):
            flush(); buf = [st[2:]]; i += 1
            while i < len(lines) and lines[i].strip() and not re.match(r"(\d+\.\s|- |#|\||>|\$\$|!\[|\[\[)", lines[i].strip()): buf.append(lines[i].strip()); i += 1
            flow.append(Paragraph(inline(" ".join(buf)), S["BulletS" if small else "Bullet"], bulletText="\u2022")); continue
        para.append(ln); i += 1
    flush(); return flow

class Doc(BaseDocTemplate):
    def __init__(self, fn, **kw):
        super().__init__(fn, pagesize=A4, leftMargin=LM, rightMargin=RM, topMargin=TM, bottomMargin=BM, title=TITLE, author="Prepared for Biraj", subject="Study guide", **kw)
        fr = Frame(LM, BM, FW, PAGE_H - TM - BM, id="f", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        self.addPageTemplates([PageTemplate(id="cover", frames=[fr], onPage=lambda c, d: None), PageTemplate(id="main", frames=[fr], onPage=self.deco)])
        self._k = 0
    def beforeDocument(self):
        self._k = 0
    def deco(self, c, d):
        c.saveState(); c.setFont("DV", 7.5); c.setFillColor(colors.HexColor("#666")); c.setStrokeColor(colors.HexColor("#c5ccd6")); c.setLineWidth(0.4)
        c.line(LM, BM - 6, PAGE_W - RM, BM - 6); c.drawString(LM, BM - 16, "MedForce take-home: technical study guide"); c.drawRightString(PAGE_W - RM, BM - 16, f"Page {d.page}"); c.restoreState()
    def afterFlowable(self, fl):
        if isinstance(fl, Paragraph) and fl.style.name in ("H1", "H2"):
            lvl = 0 if fl.style.name == "H1" else 1; txt = fl.getPlainText(); self._k += 1; key = f"h{self._k}"
            self.canv.bookmarkPage(key); self.canv.addOutlineEntry(txt, key, level=lvl, closed=(lvl == 0)); self.notify("TOCEntry", (lvl, txt, self.page, key))

def cover():
    f = []
    f.append(Spacer(1, 55 * mm))
    f.append(Paragraph("MedForce AI Engineer Take-Home Project", ParagraphStyle("t1", fontName="DV-B", fontSize=27, leading=33, textColor=INK)))
    f.append(Spacer(1, 6))
    f.append(Paragraph("Complete Technical Study &amp; Interview Guide", ParagraphStyle("t2", fontName="DV", fontSize=19, leading=25, textColor=ACC)))
    f.append(Spacer(1, 14 * mm))
    f.append(Paragraph("Three Views of One Patient: a synthetic Crohn's disease world, a consistency checker that never sees the truth, fault injection, and honest evaluation.", ParagraphStyle("t3", fontName="DV-I", fontSize=11.5, leading=17, textColor=colors.HexColor("#333"))))
    f.append(Spacer(1, 40 * mm))
    f.append(Paragraph("Prepared for Biraj &nbsp;|&nbsp; December 2026", ParagraphStyle("t4", fontName="DV", fontSize=10, textColor=colors.HexColor("#444"))))
    f.append(Spacer(1, 4)); f.append(Paragraph("Every number in this guide comes from the final code, tests and result files (156 tests passing; held-out results regenerated and matched byte for byte). Anything illustrative is labelled illustrative. Anything not done is labelled not done.", ParagraphStyle("t5", fontName="DV", fontSize=8.6, leading=12.4, textColor=colors.HexColor("#555"))))
    f.append(NextPageTemplate("main")); f.append(PageBreak()); return f

HOWTO = """# How to use this guide

This is a teaching document, not a summary. It is written so that a software engineer who is not a doctor can understand the whole project and defend it.

**Reading order.** Part A and B give the problem, the architecture and the medicine. Part C explains the simulator and every equation with a numerical example. Part D is the checker, which is the most important engineering part. Part E covers evaluation, the independent-view experiment, the actual results and one real patient end to end. Part F is the code and the design trade-offs. Part G is interview preparation with questions, answers and live-change drills. Part H is the glossary, study plan and a one-page cheat sheet.

**Boxes.** A blue *Note* highlights an idea worth remembering. A red *Limitation / honesty check* marks something that is not done, not verified, simplified, or optimistic: say these aloud in the interview before anyone finds them.

**Real versus illustrative.** Numbers in tables labelled with a patient ID (P24f75c82), in the results tables and in the equation examples that name that patient come from real runs. Small toy examples (such as the three-state Bayes table) are labelled *illustrative*.

**Code excerpts** are copied straight from the source files at build time, so they are exact. File names are relative to the project root (`src/m3v/...`).

**Three things that need you, not the code.** The independent Part 4 renderer (an isolated author), a real model-written-letters run (needs a machine), and the Docker build were not done and are described in Sections 1, 14 and 17.
"""

def build():
    missing = [str(SRC / f"p{i}.txt") for i in range(1, 9) if not (SRC / f"p{i}.txt").is_file()]
    if missing:
        raise FileNotFoundError("Missing study-guide source files:\n" + "\n".join(missing))
    parts = [(SRC / f"p{i}.txt").read_text(encoding="utf-8-sig") for i in range(1, 9)]
    story = cover()
    story.append(Paragraph("Contents", S["H1"])); toc = TableOfContents(); toc.levelStyles = [S["TOC1"], S["TOC2"]]; story.append(toc); story.append(PageBreak())
    items = parse(HOWTO) + parse("\n\n".join(parts))
    first = True
    for it in items:
        if isinstance(it, tuple):
            kind, txt = it
            if kind == "H1":
                if not first: story.append(PageBreak())
                story.append(Paragraph(inline(txt), S["H1"]))
            else:
                if txt.startswith("25.") or txt.startswith("6. ") is False and False: story.append(PageBreak())
                story.append(Paragraph(inline(txt), S["H2"]))
            first = False
        else: story.append(it)
    doc = Doc(str(OUT)); doc.multiBuild(story)
    print("PDF written:", OUT, os.path.getsize(OUT) // 1024, "KB"); print("equation failures:", EQ_FAIL)

if __name__ == "__main__": build()