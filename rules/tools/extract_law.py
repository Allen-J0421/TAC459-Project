"""Extract one Law from the IFAB Laws of the Game double-page PDF into RefAI's Markdown format.

Usage (PDF page indexes are 0-based spreads; Law 11 = 54-56, Law 12 = 57-64, Law 14 = 67-69):
    pip install pymupdf
    python rules/tools/extract_law.py rules/source/laws-of-the-game-2026-27-double-pages.pdf 57 64 12 "Fouls and Misconduct" \
        > rules/laws/law-12-fouls-and-misconduct.md

Each spread is a left and a right book page; text blocks are read top-to-bottom per page. Section numbers
("1.", "2.") become `## L12.1 ...` headings, bold lines become `###` sub-headings, bottom-of-page footnotes
move to the end of their section. Tables are not handled (the Law 14 summary table was transcribed by hand).
Always proof-read the output against the PDF.
"""
import re, sys, pymupdf
pdf, first, last, law, title = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5]
doc = pymupdf.open(pdf); mid = doc[first].rect.width / 2
def clean(s): return s.replace("\x07", "").replace(" ", " ").replace("\t", " ")

items = []  # [kind, indent, text]; kind: sec | sub | bullet | text | note
def last_body():
    for it in reversed(items):
        if it[0] in ("bullet", "text"): return it
        if it[0] in ("sec", "sub"): return None
    return None

for i in range(first, last + 1):
    blocks = [b for b in doc[i].get_text("dict")["blocks"] if b["type"] == 0]
    for half in (0, 1):
        hb = sorted([b for b in blocks if (b["bbox"][0] >= mid - 20) == bool(half) and b["bbox"][1] <= 555],
                    key=lambda b: (round(b["bbox"][1]), b["bbox"][0]))
        parsed = []
        for b in hb:
            ls = []
            for l in b["lines"]:
                sp = [s for s in l["spans"] if clean(s["text"]).strip()]
                if not sp or max(s["size"] for s in sp) > 12 or all(s["size"] < 7 for s in sp): continue
                txt = re.sub(r"\s+", " ", clean("".join(s["text"] for s in l["spans"]))).strip()
                bold = all(("Bold" in s["font"] or "Black" in s["font"]) for s in sp)
                ls.append((l["bbox"][0], txt, bold, sp[0]["font"]))
            if ls: parsed.append(ls)
        base = 54 if half == 0 else 482  # IFAB layout: text margin of left / right book page
        first_block = True
        for bi, ls in enumerate(parsed):
            new_block = True
            for x, t, bold, font in ls:
                m = re.match(r"^(\d+)\.\s*(.*)$", t)
                if bold and m and "ExtraBold" in font:
                    items.append(["sec", 0, m.group(1), m.group(2)]); new_block = False; continue
                if bold:
                    if items and items[-1][0] == "sec" and not items[-1][3]: items[-1][3] = t
                    elif items and items[-1][0] == "sub" and not new_block: items[-1][2] += " " + t
                    elif re.fullmatch(r"\d+", t): pass  # page-tab number, not a heading
                    else: items.append(["sub", 0, t])
                    new_block = False; continue
                if t.startswith("•"):
                    items.append(["bullet", 1 if x > base + 6 else 0, t.lstrip("•").strip()]); new_block = False; continue
                prev = last_body()
                if new_block:
                    if t in ("or", "and") and prev: prev[2] += " " + t
                    elif first_block and t[:1].islower() and prev and not prev[2].endswith((".", ":")): prev[2] += " " + t
                    elif t.startswith("*") and bi == len(parsed) - 1: items.append(["note", 0, t])
                    else: items.append(["text", 1 if x > base + 6 else 0, t])
                else:
                    tgt = items[-1] if items[-1][0] in ("bullet", "text", "note") else prev
                    if tgt: tgt[2] += " " + t
                    else: items.append(["text", 0, t])
                new_block = False
            first_block = False

out = [f"---\nid: L{law}\ntitle: {title}\n---\n", f"# Law {law} – {title}\n",
       f"_Source: IFAB Laws of the Game 2026/27, Law {law} (rules/source/laws-of-the-game-2026-27-double-pages.pdf)._\n"]
notes, prevk = [], None
def flush():
    global prevk
    for n in notes: out.append("\n" + n.replace("*", "\\*", 1))
    notes.clear()
for it in items:
    k = it[0]
    if k == "sec": flush(); out.append(f"\n## L{law}.{it[2]} {it[3]}\n"); prevk = k; continue
    if k == "note": notes.append(it[2]); continue
    if k == "sub": out.append(f"\n### {it[2]}\n")
    elif k == "bullet":
        if prevk != "bullet": out.append("")
        out.append(("   " * it[1]) + "- " + it[2])
    else:
        t = it[2].replace("*", "\\*", 1) if it[2].startswith("*") else it[2]
        out.append("\n" + ("   " * it[1]) + t)
    prevk = k
flush()
txt = re.sub(r"\n{3,}", "\n\n", "\n".join(out))
txt = re.sub(r"(\w\)?)/ (\w)", r"\1/\2", txt)  # "hand(s)/ arm(s)" line-break artifact
print(txt.strip() + "\n")
