"""Indholds-fixtures for bounded dokumentkonvertering (PDF/PPTX/XLSX/DOCX/korruption)."""
import io
import zipfile

import pytest

from core.services import document_conversion as dc


def _pdf(pages):
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for t in pages:
        c.drawString(72, 700, t)
        c.showPage()
    c.save()
    return buf.getvalue()


def _pptx():
    from pptx import Presentation
    p = Presentation()
    for title, body in [("Omsætning Q3", "Tal: 4217 mio"), ("Risici", "Alpha-737")]:
        s = p.slides.add_slide(p.slide_layouts[1])
        s.shapes.title.text = title
        s.placeholders[1].text = body
    b = io.BytesIO(); p.save(b); return b.getvalue()


def _xlsx():
    import openpyxl
    wb = openpyxl.Workbook()
    a = wb.active; a.title = "Salg"
    a.append(["Region", "Beløb"]); a.append(["Nord", 1234]); a.append(["Syd", None])
    a["C2"] = "=B2*2"
    b = wb.create_sheet("Noter"); b.append(["Æblegrød", "ok"])
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()


def test_pdf_danish_multipage():
    r = dc.convert_document(_pdf(["Rødgrød med fløde", "Side to: 42"]))
    assert r["extraction_status"] == "complete" and r["total_pages"] == 2
    assert "Rødgrød" in r["markdown"] and "Side to: 42" in r["markdown"]
    assert r["markdown"].index("Side 1") < r["markdown"].index("Side 2")


def test_pdf_without_text_is_not_empty_success():
    r = dc.convert_document(_pdf([""]))
    assert r["extraction_status"] == "unsupported" and r["markdown"] == ""


def test_pptx_order_and_numbers():
    r = dc.convert_document(_pptx())
    assert r["extraction_status"] == "complete" and r["converter"].startswith("markitdown")
    md = r["markdown"]
    assert md.index("Omsætning Q3") < md.index("Risici") and "4217" in md and "Alpha-737" in md


def test_xlsx_sheets_cells_no_recalc():
    r = dc.convert_document(_xlsx())
    md = r["markdown"]
    assert "Salg" in md and "Noter" in md and "Nord" in md and "1234" in md and "Æblegrød" in md
    assert r["warnings"]


def test_docx_reported_unsupported_when_dependency_missing():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("word/document.xml", "<w/>")
    r = dc.convert_document(b.getvalue())
    assert r["extraction_status"] in ("unsupported", "failed") and r["markdown"] == ""


def test_corrupt_and_mime_spoof_not_success():
    r = dc.convert_document(b"PK\x03\x04garbage" * 10, "x.xlsx", "application/vnd.ms-excel")
    assert r["extraction_status"] == "failed"
    assert dc.convert_document(b"hello", "x.pdf", "application/pdf")["extraction_status"] == "unsupported"


def test_zip_ratio_and_input_cap(monkeypatch):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/workbook.xml", "<a/>")
        z.writestr("big.bin", b"\0" * 5_000_000)
    assert dc.convert_document(b.getvalue())["reason"] == "container-ratio-exceeded"
    monkeypatch.setattr(dc, "MAX_INPUT_BYTES", 10)
    assert dc.convert_document(b"%PDF-" + b"x" * 20)["reason"] == "too-large"


def test_read_bounded_caps(tmp_path):
    f = tmp_path / "f"; f.write_bytes(b"x" * 100)
    assert dc.read_bounded(str(f), 99) == (None, "too-large")
    assert dc.read_bounded(str(f), 100)[0] is not None


def test_worker_denies_network(monkeypatch):
    import subprocess, sys
    code = dc._WORKER.split("import markitdown")[0]
    probe = code + "\nimport socket\ntry:\n socket.create_connection(('127.0.0.1',9))\nexcept PermissionError: print('denied')\n"
    out = subprocess.run([sys.executable, "-I", "-c", probe, "1500000000", "30", "x", "x", "1"],
                         capture_output=True, text=True, timeout=30)
    assert "denied" in out.stdout


def test_attachment_entry_reads_pdf_text(tmp_path, monkeypatch):
    import core.services.attachment_service as svc
    f = tmp_path / "a.pdf"; f.write_bytes(_pdf(["Hemmelig sætning 99"]))
    monkeypatch.setattr(svc, "_db_get", lambda aid: {"mime_type": "application/pdf", "local_path": str(f), "filename": "a.pdf"})
    r = svc.read_attachment_content("x")
    assert r["status"] == "ok" and "Hemmelig sætning 99" in r["content"] and r["extraction_status"] == "complete"
