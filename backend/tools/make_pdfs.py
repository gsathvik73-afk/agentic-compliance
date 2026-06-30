"""Generate clean, single-column circular PDFs from the corpus clause text, so
pdf.js can parse them live in the browser. Output -> frontend/public/corpus/.

Swap these for the official SEBI PDFs (sebi.gov.in) to make every quote
citation-exact; the in-browser parser and the engine are unchanged.
"""
import os
import sys

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.corpus import NEW_CIRCULAR, OLD_CIRCULAR  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "public", "corpus")


def wrap(text, width=92):
    words, line, lines = text.split(), "", []
    for w in words:
        if len(line) + len(w) + 1 > width:
            lines.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    if line:
        lines.append(line)
    return lines


def build(circular, filename):
    path = os.path.join(OUT, filename)
    c = canvas.Canvas(path, pagesize=A4)
    w, h = A4
    y = h - 2 * cm
    c.setFont("Helvetica-Bold", 15)
    c.drawString(2 * cm, y, "SECURITIES AND EXCHANGE BOARD OF INDIA")
    y -= 0.7 * cm
    c.setFont("Helvetica-Bold", 12)
    c.drawString(2 * cm, y, f"{circular['circular']} — {circular['date']}")
    y -= 1.2 * cm
    for clause in circular["clauses"]:
        # tag line the extractor keys on: [Page N · Heading · Ref]
        c.setFont("Courier-Bold", 9)
        c.drawString(2 * cm, y, f"[Page {clause['page']} · {clause['heading']} · {clause['clause_ref']}]")
        y -= 0.6 * cm
        c.setFont("Helvetica", 11)
        for line in wrap(clause["text"]):
            c.drawString(2 * cm, y, line)
            y -= 0.55 * cm
        y -= 0.6 * cm
        if y < 3 * cm:
            c.showPage()
            y = h - 2 * cm
    c.showPage()
    c.save()
    print("wrote", os.path.relpath(path))


os.makedirs(OUT, exist_ok=True)
build(OLD_CIRCULAR, "master_circular_2024-08-09.pdf")
build(NEW_CIRCULAR, "master_circular_2025-06-17.pdf")
