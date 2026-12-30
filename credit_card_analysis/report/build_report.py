"""
สร้างรายงาน PDF ทบทวนทุกอย่าง (คำสั่ง, แนวคิด, โค้ดทีละบรรทัด, ผลลัพธ์จริง, การแปลผล)

ขั้นตอน
    1. python report/run_capture.py     -> รันทุก Part เก็บผลลัพธ์จริงใน report/build/outputs.json
    2. python report/build_report.py    -> ประกอบ HTML แล้วพิมพ์เป็น PDF ด้วย Chromium (Playwright)
"""

import html
import json
import os
import re
import shutil
import sys

import pandas as pd
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import PythonLexer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.path.join(HERE, "build")
CHROMIUM = "/opt/pw-browsers/chromium"                         # Chromium ที่ติดตั้งไว้ในเครื่อง
sys.path.insert(0, HERE)
import report_content as C  # noqa: E402

DATA = json.load(open(os.path.join(BUILD, "outputs.json"), encoding="utf-8"))
OUT, TABLES = DATA["outputs"], DATA["tables"]

# ---------------------------------------------------------------------------
# ผลลัพธ์ของแต่ละ Part: ข้อความ -> <pre>, ตาราง -> <table>, กราฟ -> <img>
# ---------------------------------------------------------------------------
TOKEN = re.compile(r"\x00(T\d+|F[^\x00]+)\x00")


def render_output(key):
    parts, pos, s = [], 0, OUT[key]
    for m in TOKEN.finditer(s):
        parts.append(("text", s[pos:m.start()]))
        tok = m.group(1)
        parts.append(("table", TABLES[int(tok[1:])]) if tok[0] == "T" else ("fig", tok[1:]))
        pos = m.end()
    parts.append(("text", s[pos:]))
    html_out = []
    for kind, val in parts:
        if kind == "text":
            lines = [ln for ln in val.split("\n") if not re.fullmatch(r"=+", ln.strip())]
            txt = "\n".join(lines).strip("\n")
            if txt.strip():
                txt = re.sub(r"/home/user/finance/credit_card_analysis/data", "…/Drive/โฟลเดอร์ข้อมูล", txt)
                html_out.append(f'<pre class="out">{html.escape(txt)}</pre>')
        elif kind == "table":
            html_out.append(f'<div class="tbl-wrap">{val}</div>')
        else:
            html_out.append(f'<figure><img src="fig/{val}"/></figure>')
    return "\n".join(html_out)


# ---------------------------------------------------------------------------
# โค้ด: แบ่งเป็นส่วนตามหัวข้อ (# ---- / # N)) + ตารางอธิบายบรรทัด
# ---------------------------------------------------------------------------
FMT = HtmlFormatter(nowrap=True)


def split_segments(lines):
    starts = [0]
    for i, ln in enumerate(lines):
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if (re.fullmatch(r"# -{5,}", ln) and re.match(r"# \d", nxt)) or re.fullmatch(r"# -{5,} .+ -{5,}", ln):
            if i - starts[-1] >= 3:
                starts.append(i)
    starts.append(len(lines))
    return [(starts[k], starts[k + 1]) for k in range(len(starts) - 1)]


def locate(lines, notes, fname):
    """anchor (ข้อความในบรรทัด) -> เลขบรรทัด โดยไล่หาเรียงจากบนลงล่าง"""
    found, pos = [], 0
    for anchor, text in notes:
        idx = next((i for i in range(pos, len(lines)) if anchor in lines[i]), None)
        if idx is None:
            idx = next((i for i in range(len(lines)) if anchor in lines[i]), None)
        if idx is None:
            raise SystemExit(f"[{fname}] หา anchor ไม่เจอ: {anchor!r}")
        found.append((idx, text))
        pos = idx + 1
    return found


def code_line_html(ln):
    return highlight(ln, PythonLexer(), FMT).rstrip("\n") if ln.strip() else ""


def render_code(fname, notes):
    lines = open(os.path.join(ROOT, fname), encoding="utf-8").read().rstrip("\n").split("\n")
    located = locate(lines, notes, fname)
    hl = highlight("\n".join(lines), PythonLexer(), FMT).split("\n")   # highlight ทั้งไฟล์ (สตริงหลายบรรทัดไม่เพี้ยน)
    out = []
    for a, b in split_segments(lines):
        rows = "\n".join(
            f'<div class="cl"><span class="ln">{i + 1}</span><span class="cc">{hl[i] if i < len(hl) else ""}</span></div>'
            for i in range(a, b))
        out.append(f'<div class="code">{rows}</div>')
        seg_notes = [(i, t) for i, t in located if a <= i < b]
        if seg_notes:
            trs = "".join(f"<tr><td class='lnum'>{i + 1}</td><td>{t}</td></tr>" for i, t in seg_notes)
            out.append(f'<table class="explain"><thead><tr><th>บรรทัด</th><th>ทำอะไร / ทำไม</th></tr></thead>'
                       f"<tbody>{trs}</tbody></table>")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# ประกอบเอกสาร
# ---------------------------------------------------------------------------
def chapter(cid, title, body, num=None):
    label = f"{num}. {title}" if num is not None else title
    return f'<section class="chapter" id="{cid}"><h1>{label}</h1>{body}</section>'


def part_chapter(num, p):
    body = []
    body.append(f'<div class="task"><div class="task-h">โจทย์ / สิ่งที่คุณสั่ง</div>{p["task"]}</div>')
    body.append(f'<p class="meta">ไฟล์: <code>{p["file"]}</code> · cell ที่ {p["cell"]} ใน '
                f'<code>Credit_default_complete.ipynb</code> · {p["depends"]}</p>')
    body.append(f"<h2>แนวคิด</h2>{p['concept']}")
    if p.get("decisions"):
        body.append(f"<h2>การตัดสินใจและเหตุผล</h2>{p['decisions']}")
    body.append("<h2>โค้ดทีละส่วน พร้อมคำอธิบายรายบรรทัด</h2>")
    body.append(render_code(p["file"], p["notes"]))
    body.append("<h2>ผลลัพธ์จริงเมื่อรัน</h2>")
    body.append(render_output(p["key"]))
    body.append(f"<h2>แปลผล</h2>{p['interpret']}")
    if p.get("report"):
        body.append(f'<div class="report"><div class="report-h">ข้อความสำหรับใส่ในรายงาน</div>{p["report"]}</div>')
    return chapter(p["key"], p["title"], "\n".join(body), num)


def build_html():
    chapters, toc = [], []

    def add(cid, title, body, num=None):
        chapters.append(chapter(cid, title, body, num))
        toc.append((cid, f"{num}. {title}" if num is not None else title))

    n = 1
    for cid, title, body in C.FRONT:
        add(cid, title, body, n)
        n += 1
    for p in C.PARTS:
        chapters.append(part_chapter(n, p))
        toc.append((p["key"], f"{n}. {p['title']}"))
        n += 1
    for cid, title, body in C.BACK(DATA, ROOT):
        add(cid, title, body, n)
        n += 1

    toc_html = "<ol class='toc'>" + "".join(f'<li><a href="#{cid}">{t}</a></li>' for cid, t in toc) + "</ol>"
    css = open(os.path.join(HERE, "report.css"), encoding="utf-8").read() + FMT.get_style_defs(".code")
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>ทบทวนโปรเจกต์ Credit Default ทุกขั้นตอน</title><style>{css}</style></head><body>
{C.COVER}
<section class="chapter toc-page"><h1>สารบัญ</h1>{toc_html}</section>
{''.join(chapters)}
</body></html>"""


def main():
    os.makedirs(os.path.join(BUILD, "fonts"), exist_ok=True)
    for f in os.listdir(C.FONT_DIR):
        shutil.copy(os.path.join(C.FONT_DIR, f), os.path.join(BUILD, "fonts", f))
    out_html = os.path.join(BUILD, "report.html")
    open(out_html, "w", encoding="utf-8").write(build_html())

    from playwright.sync_api import sync_playwright
    pdf = os.path.join(HERE, "ทบทวนทุกขั้นตอน_Credit_Default.pdf")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=CHROMIUM if os.path.exists(CHROMIUM) else None)
        page = browser.new_page(locale="en-US")                 # เลขหน้าเป็นเลขอารบิก
        page.goto("file://" + out_html, wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.pdf(path=pdf, format="A4", print_background=True, outline=True, tagged=True,
                 margin={"top": "16mm", "bottom": "16mm", "left": "14mm", "right": "14mm"},
                 display_header_footer=True,
                 header_template="<div></div>",
                 footer_template='<div lang="en" style="width:100%;font-size:8px;color:#888;text-align:center;">'
                                 '<span class="pageNumber"></span> / <span class="totalPages"></span></div>')
        browser.close()
    print("PDF:", pdf)


if __name__ == "__main__":
    main()
