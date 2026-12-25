"""Build notatki.tex: the speaker notes from skrypt.md as a separate document (slides stay in slides.pdf).

Usage (from presentation/):  python3 make_notes.py, then compile notatki.tex with Tectonic.
Section "## N. ..." of skrypt.md is the text for slide N.
"""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
md = (HERE / "skrypt.md").read_text(encoding="utf-8")

SPECIAL = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
           "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}


def esc(s):
    return "".join(SPECIAL.get(c, c) for c in s)


def inline(s):
    """Markdown inline (`code`, **bold**, *italic*) to LaTeX."""
    out, pos = [], 0
    for m in re.finditer(r"`([^`]+)`|\*\*(.+?)\*\*|\*(.+?)\*", s):
        out.append(esc(s[pos:m.start()]))
        if m.group(1) is not None:
            out.append(r"\texttt{" + esc(m.group(1)) + "}")
        elif m.group(2) is not None:
            out.append(r"\textbf{" + inline(m.group(2)) + "}")
        else:
            out.append(r"\emph{" + inline(m.group(3)) + "}")
        pos = m.end()
    out.append(esc(s[pos:]))
    return "".join(out)


def block(text):
    """Paragraphs and '-'/'1.' lists to LaTeX."""
    res, items, kind = [], [], None

    def flush():
        nonlocal items, kind
        if items:
            env = "itemize" if kind == "ul" else "enumerate"
            res.append(f"\\begin{{{env}}}\n" + "\n".join(r"\item " + inline(i) for i in items) + f"\n\\end{{{env}}}")
        items, kind = [], None

    for para in re.split(r"\n\s*\n", text.strip()):
        lines = para.split("\n")
        if re.match(r"^\s*(-|\d+\.)\s", lines[0]):
            for ln in lines:
                m = re.match(r"^\s*(-|\d+\.)\s+(.*)", ln)
                if m:
                    k = "ul" if m.group(1) == "-" else "ol"
                    if kind and k != kind:
                        flush()
                    kind = k
                    items.append(m.group(2))
                elif items:
                    items[-1] += " " + ln.strip()
            continue
        flush()
        res.append(inline(" ".join(ln.strip() for ln in lines)))
    flush()
    return "\n\n".join(res)


head, _, rest = md.partition("\n## ")
rest = "## " + rest
intro = re.sub(r"^# .*\n", "", head).replace("---", "").strip()
parts = re.split(r"^## ", rest, flags=re.MULTILINE)[1:]
slides, questions = [], ""
for p in parts:
    title, _, body = p.partition("\n")
    body = body.replace("\n---\n", "\n").strip()
    m = re.match(r"(\d+)\.\s+(.*?)\s*\((\d+) s\)$", title.strip())
    if m:
        slides.append((int(m.group(1)), m.group(2), m.group(3), body))
    else:
        questions = body

pages = []
for n, title, secs, body in slides:
    pages.append(rf"""\needspace{{6\baselineskip}}\medskip
\noindent{{\large\bfseries Slajd {n}. {inline(title)}}}\hfill{{\small\color{{gray}}ok. {secs} s}}\par\smallskip
{block(body)}""")

tex = rf"""% Wygenerowane przez make_notes.py z slides.pdf i skrypt.md, nie edytować ręcznie.
\documentclass[11pt,a4paper]{{article}}
\usepackage[margin=18mm,top=15mm,bottom=18mm]{{geometry}}
\usepackage{{fontspec}}
\setmainfont{{DejaVu Sans}}[Scale=0.92]
\setmonofont{{DejaVu Sans Mono}}[Scale=0.85]
\usepackage{{polyglossia}}
\setdefaultlanguage{{polish}}
\usepackage{{xcolor,enumitem,needspace}}
\setlist{{itemsep=1pt,topsep=3pt}}
\setlength{{\parindent}}{{0pt}}\setlength{{\parskip}}{{5pt}}
\pagestyle{{plain}}
\begin{{document}}
{{\LARGE\bfseries Ile warta jest wiedza o powiązaniach spółek?}}\par
{{\large Tekst wystąpienia (slajdy: slides.pdf)}}\par\bigskip
{block(intro)}
{chr(10).join(pages)}
\par\bigskip
{{\Large\bfseries Możliwe pytania}}\par\medskip
{block(questions)}
\end{{document}}
"""
(HERE / "notatki.tex").write_text(tex, encoding="utf-8")
print(f"notatki do {len(slides)} slajdów -> notatki.tex")
