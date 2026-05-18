from __future__ import annotations

from pathlib import Path

from docx import Document
from fpdf import FPDF

from src.config import OUTPUT_DIR, ROOT_DIR
from src.db import BookRepository
from src.gating import GatingDecision, evaluate_note_status
from src.notifications import Notifier

_UNICODE_REPLACEMENTS = {
    "\u2014": "-",  # em dash
    "\u2013": "-",  # en dash
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2026": "...",
    "\u00a0": " ",
}


def _pdf_safe_text(text: str) -> str:
    """Fallback when only core PDF fonts are available (Helvetica = Latin-1)."""
    if not text:
        return ""
    for old, new in _UNICODE_REPLACEMENTS.items():
        text = text.replace(old, new)
    return text.encode("latin-1", errors="replace").decode("latin-1")


def _register_pdf_fonts(pdf: FPDF) -> tuple[str, bool]:
    """Register a Unicode TTF if available. Returns (family, unicode_ok)."""
    candidates: list[tuple[str, str, str | None]] = [
        ("Book", str(Path(r"C:\Windows\Fonts\arial.ttf")), str(Path(r"C:\Windows\Fonts\arialbd.ttf"))),
        ("Book", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        (
            "Book",
            str(ROOT_DIR / "assets" / "fonts" / "DejaVuSans.ttf"),
            str(ROOT_DIR / "assets" / "fonts" / "DejaVuSans-Bold.ttf"),
        ),
    ]
    for family, regular, bold in candidates:
        reg_path = Path(regular)
        if not reg_path.exists():
            continue
        pdf.add_font(family, "", str(reg_path))
        bold_path = Path(bold) if bold else None
        if bold_path and bold_path.exists():
            pdf.add_font(family, "B", str(bold_path))
        else:
            pdf.add_font(family, "B", str(reg_path))
        return family, True
    return "Helvetica", False


class CompileStage:
    def __init__(self, db: BookRepository, notifier: Notifier | None = None) -> None:
        self.db = db
        self.notifier = notifier or Notifier()

    def _can_compile(self, book: dict) -> bool:
        status = book.get("final_review_notes_status")
        if status == "no_notes_needed":
            return True
        if book.get("final_review_notes"):
            return True
        return evaluate_note_status(status) == GatingDecision.PROCEED

    def export_txt(self, book: dict, chapters: list[dict], path: Path) -> Path:
        lines = [book["title"], "=" * len(book["title"]), ""]
        for ch in chapters:
            lines.append(f"Chapter {ch['chapter_number']}: {ch.get('title', '')}")
            lines.append("-" * 40)
            lines.append(ch.get("content", ""))
            lines.append("")
        path.write_text("\n".join(lines), encoding="utf-8")
        return path

    def export_docx(self, book: dict, chapters: list[dict], path: Path) -> Path:
        doc = Document()
        doc.add_heading(book["title"], 0)
        for ch in chapters:
            doc.add_heading(f"Chapter {ch['chapter_number']}: {ch.get('title', '')}", level=1)
            for paragraph in (ch.get("content") or "").split("\n\n"):
                if paragraph.strip():
                    doc.add_paragraph(paragraph.strip())
        doc.save(str(path))
        return path

    def export_pdf(self, book: dict, chapters: list[dict], path: Path) -> Path:
        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=15)
        family, unicode_font = _register_pdf_fonts(pdf)
        prepare = (lambda t: t) if unicode_font else _pdf_safe_text

        pdf.add_page()
        pdf.set_font(family, "B", 16)
        pdf.multi_cell(0, 10, prepare(book["title"]))
        pdf.ln(4)
        for ch in chapters:
            pdf.set_font(family, "B", 12)
            heading = f"Chapter {ch['chapter_number']}: {ch.get('title', '')}"
            pdf.multi_cell(0, 8, prepare(heading))
            pdf.ln(2)
            pdf.set_font(family, size=11)
            for paragraph in (ch.get("content") or "").split("\n\n"):
                text = paragraph.strip()
                if text:
                    pdf.multi_cell(0, 6, prepare(text))
                    pdf.ln(2)
            pdf.ln(4)
        pdf.output(str(path))
        return path

    def run(self, book_id: str, formats: list[str] | None = None) -> dict:
        book = self.db.get_book(book_id)
        if not book:
            raise ValueError(f"Book {book_id} not found")

        if not self._can_compile(book):
            decision = evaluate_note_status(book.get("final_review_notes_status"))
            if decision == GatingDecision.WAIT:
                self.notifier.send(
                    "Final review needed",
                    f"Book '{book['title']}' awaits final review notes.",
                )
                return {"action": GatingDecision.WAIT}
            self.db.update_book(book_id, stage="paused", book_output_status="paused")
            return {"action": GatingDecision.PAUSE}

        chapters = self.db.get_chapters(book_id)
        if not chapters:
            return {"action": "error", "reason": "no chapters to compile"}

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        safe_title = "".join(c if c.isalnum() or c in " -_" else "_" for c in book["title"])[:80]
        formats = formats or ["docx", "txt", "pdf"]
        paths: dict[str, str] = {}

        if "txt" in formats:
            p = self.export_txt(book, chapters, OUTPUT_DIR / f"{safe_title}.txt")
            paths["txt"] = str(p)
        if "docx" in formats:
            p = self.export_docx(book, chapters, OUTPUT_DIR / f"{safe_title}.docx")
            paths["docx"] = str(p)
        if "pdf" in formats:
            p = self.export_pdf(book, chapters, OUTPUT_DIR / f"{safe_title}.pdf")
            paths["pdf"] = str(p)

        self.db.update_book(book_id, stage="compiled", book_output_status="ready")
        self.db.log_event(book_id, "compiled", "Final draft compiled", {"paths": paths})
        self.notifier.send(
            "Final draft compiled",
            f"Book '{book['title']}' is ready.\nFiles: {paths}",
        )
        return {"action": GatingDecision.PROCEED, "paths": paths}
