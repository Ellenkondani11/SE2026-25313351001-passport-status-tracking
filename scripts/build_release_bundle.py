#!/usr/bin/env python3
import hashlib
import html
import json
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "release-v1.0.0")
PDF_DIR = os.path.join(OUT, "pdfs")
os.makedirs(PDF_DIR, exist_ok=True)

# Refresh SBOM
sbom_path = os.path.join(ROOT, "docs", "07-management", "sbom.json")
packages = []
try:
    with open(os.path.join(ROOT, "requirements.txt")) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                packages.append(line)
except FileNotFoundError:
    pass
freeze = subprocess.check_output(["pip", "freeze"], text=True).splitlines()
freeze_map = {}
for line in freeze:
    if "==" in line:
        name, version = line.split("==", 1)
        freeze_map[name.lower().replace("_", "-")] = version
sbom = {"packages": []}
for req in packages:
    name = re.split(r"[<>=!]", req)[0].strip()
    key = name.lower().replace("_", "-")
    sbom["packages"].append({"name": name, "version": freeze_map.get(key, "unresolved"), "source": "requirements.txt"})
with open(sbom_path, "w") as f:
    json.dump(sbom, f, indent=2)
    f.write("\n")


def parse_table_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [cell.strip() for cell in s.split("|")]


def md_inline(s):
    s = html.escape(s)
    s = re.sub(r"`([^`]+)`", lambda m: '<code class="inline-code">' + m.group(1) + "</code>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*(.+?)\*", r"<em>\1</em>", s)
    return s


def md_to_html(md_text):
    lines = md_text.splitlines()
    out = []
    i = 0
    n = len(lines)
    para_lines = []
    current_list = None
    seen_h1 = False

    def flush_para():
        nonlocal para_lines
        if para_lines:
            text = " ".join(ln.strip() for ln in para_lines)
            if text:
                out.append("<p>" + md_inline(text) + "</p>")
            para_lines = []

    def close_list():
        nonlocal current_list
        if current_list:
            out.append("</" + current_list + ">")
            current_list = None

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith("```"):
            flush_para()
            close_list()
            i += 1
            code_lines = []
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1
            code_text = "\n".join(code_lines)
            out.append("<pre><code>" + html.escape(code_text) + "</code></pre>")
            continue

        if stripped == "":
            flush_para()
            close_list()
            i += 1
            continue

        if stripped in ("---", "***", "___") or re.match(r"^-{3,}$", stripped):
            flush_para()
            close_list()
            out.append("<hr>")
            i += 1
            continue

        m = re.match(r"^(#{1,3})\s+(.*)$", stripped)
        if m:
            level = len(m.group(1))
            if level == 1 and not seen_h1:
                seen_h1 = True
                i += 1
                continue
            if level == 1:
                seen_h1 = True
            flush_para()
            close_list()
            text = m.group(2).strip()
            tag = "h" + str(level)
            out.append("<" + tag + ">" + md_inline(text) + "</" + tag + ">")
            i += 1
            continue

        if "|" in line and i + 1 < n and re.match(r"^\s*\|?[\s\-:|]+\|?\s*$", lines[i + 1].strip()):
            flush_para()
            close_list()
            header_cells = parse_table_row(line)
            i += 2
            rows = []
            while i < n and "|" in lines[i] and lines[i].strip() != "":
                rows.append(parse_table_row(lines[i]))
                i += 1
            table_html = ["<table>", "<thead><tr>"]
            for c in header_cells:
                table_html.append("<th>" + md_inline(c) + "</th>")
            table_html.append("</tr></thead>")
            table_html.append("<tbody>")
            for r in rows:
                while len(r) < len(header_cells):
                    r.append("")
                table_html.append("<tr>")
                for c in r:
                    table_html.append("<td>" + md_inline(c) + "</td>")
                table_html.append("</tr>")
            table_html.append("</tbody></table>")
            out.append("".join(table_html))
            continue

        bullet_match = re.match(r"^(\s*)([-*])\s+(.*)$", line)
        num_match = re.match(r"^(\s*)\d+\.\s+(.*)$", line)
        if bullet_match or num_match:
            flush_para()
            if bullet_match:
                item_text = bullet_match.group(3)
                list_type = "ul"
            else:
                item_text = num_match.group(2)
                list_type = "ol"
            if current_list != list_type:
                close_list()
                out.append("<" + list_type + ">")
                current_list = list_type
            out.append("<li>" + md_inline(item_text) + "</li>")
            i += 1
            continue

        para_lines.append(line)
        i += 1

    flush_para()
    close_list()
    return "\n".join(out)


def derive_title(md_text, fallback):
    for line in md_text.splitlines():
        m = re.match(r"^#\s+(.*)$", line.strip())
        if m:
            return m.group(1).strip()
    return fallback


# Collect dossier markdown files
md_files = []
for base in [
    "00-baseline", "01-requirements", "02-design", "03-quality-and-testing",
    "04-engineering-analysis", "05-maintenance", "06-user-docs", "07-management",
]:
    d = os.path.join(ROOT, "docs", base)
    if os.path.isdir(d):
        for fn in sorted(os.listdir(d)):
            if fn.endswith(".md"):
                md_files.append(os.path.join(d, fn))
for extra in ["docs/reflection.md", "docs/ai-disclosure.md"]:
    p = os.path.join(ROOT, extra)
    if os.path.exists(p):
        md_files.append(p)

CSS = """
@page { size: A4; margin: 18mm 15mm 22mm 15mm;
  @bottom-left { content: "PassTrack (PASTNS) — EK01-HAZY-VM26 · 25313351001"; font-size: 8.5pt; color: #505a5f; }
  @bottom-right { content: "Page " counter(page) " of " counter(pages); font-size: 8.5pt; color: #505a5f; }
}
* { box-sizing: border-box; }
body { font-family: "DejaVu Serif", Georgia, serif; color: #1f2933; line-height: 1.5; font-size: 10.5pt; margin: 0; }
h1, h2, h3 { color: #1B5E3A; margin-top: 1.2em; margin-bottom: 0.4em; }
h1 { font-size: 15pt; border-bottom: 2px solid #1B5E3A; padding-bottom: 4px; }
h2 { font-size: 12.5pt; border-bottom: 1px solid #1B5E3A; padding-bottom: 3px; }
h3 { font-size: 11pt; }
p { margin: 0.6em 0; }
code.inline-code { font-family: "DejaVu Sans Mono", monospace; background: #f1f5f9; border: 1px solid #e2e8f0; padding: 1px 4px; border-radius: 3px; font-size: 0.9em; }  # noqa: E501
pre { background: #f6f8fa; border: 1px solid #d0d7de; border-radius: 6px; padding: 10px; white-space: pre-wrap; word-break: break-word; font-family: "DejaVu Sans Mono", monospace; font-size: 9pt; margin: 0.8em 0; }  # noqa: E501
table { border-collapse: collapse; width: 100%; table-layout: fixed; margin: 0.8em 0; page-break-inside: avoid; }
th, td { border: 1px solid #cfd8dc; padding: 5px 7px; vertical-align: top; word-wrap: break-word; overflow-wrap: break-word; }  # noqa: E501
thead tr { background: #1B5E3A; color: #ffffff; }
tbody tr:nth-child(even) { background: #f2f7f4; }
tr { page-break-inside: avoid; }
hr { border: none; border-top: 1px solid #1B5E3A; margin: 12px 0; }
ul, ol { margin: 0.6em 0; padding-left: 1.6em; }
li { margin: 0.2em 0; }
.doc-header { border-bottom: 2px solid #1B5E3A; margin-bottom: 16px; padding-bottom: 8px; }
.doc-title { margin: 0; font-size: 16pt; color: #1B5E3A; }
.doc-meta { font-size: 9pt; color: #505a5f; margin-top: 2px; }
"""

for md_path in md_files:
    rel = os.path.relpath(md_path, ROOT)
    safe = rel.replace(os.sep, "_").replace(".md", ".pdf")
    pdf_path = os.path.join(PDF_DIR, safe)
    with open(md_path, encoding="utf-8") as f:
        text = f.read()
    title = derive_title(text, os.path.basename(md_path))
    body = md_to_html(text)
    html_doc = """<!doctype html>
<html><head><meta charset="utf-8">
<title>""" + html.escape(title) + """</title>
<style>""" + CSS + """</style>
</head><body>
<div class="doc-header">
  <div class="doc-title">""" + html.escape(title) + """</div>
  <div class="doc-meta">Student: Ellen Kondani (25313351001) &nbsp;·&nbsp; Token: EK01-HAZY-VM26</div>
</div>
""" + body + """
</body></html>"""
    html_path = os.path.join(PDF_DIR, safe.replace(".pdf", ".html"))
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html_doc)
    subprocess.run([
        "google-chrome", "--headless", "--disable-gpu",
        "--no-pdf-header-footer",
        "--print-to-pdf=" + pdf_path, html_path,
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.remove(html_path)
    print("generated", pdf_path)

# remove leftover html
for fn in os.listdir(PDF_DIR):
    if fn.endswith(".html"):
        os.remove(os.path.join(PDF_DIR, fn))

# SHA256SUMS
sums = []
for root_dir, _, files in os.walk(PDF_DIR):
    for fn in sorted(files):
        if fn.endswith(".pdf"):
            p = os.path.join(root_dir, fn)
            rel = os.path.relpath(p, OUT)
            h = hashlib.sha256(open(p, "rb").read()).hexdigest()
            sums.append(f"{h}  {rel}")
pptx_path = os.path.join(ROOT, "docs", "presentation", "passtrack-ek01.pptx")
if os.path.exists(pptx_path):
    rel = os.path.relpath(pptx_path, OUT)
    h = hashlib.sha256(open(pptx_path, "rb").read()).hexdigest()
    sums.append(f"{h}  {rel}")
sbom_rel = os.path.relpath(sbom_path, OUT)
h = hashlib.sha256(open(sbom_path, "rb").read()).hexdigest()
sums.append(f"{h}  {sbom_rel}")

with open(os.path.join(OUT, "SHA256SUMS.txt"), "w") as f:
    f.write("\n".join(sums) + "\n")
print("generated SHA256SUMS.txt")
