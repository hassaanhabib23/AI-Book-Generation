from __future__ import annotations

from src.db import BookRepository
from src.gating import GatingDecision, evaluate_note_status
from src.llm import LLMService
from src.notifications import Notifier


class ChapterStage:
    def __init__(
        self,
        db: BookRepository,
        llm: LLMService,
        notifier: Notifier | None = None,
    ) -> None:
        self.db = db
        self.llm = llm
        self.notifier = notifier or Notifier()

    def _build_context(self, book_id: str, up_to: int) -> str:
        chapters = self.db.get_chapters(book_id)
        parts = []
        for ch in chapters:
            if ch["chapter_number"] < up_to and ch.get("summary"):
                parts.append(f"Chapter {ch['chapter_number']} ({ch.get('title', '')}): {ch['summary']}")
        return "\n\n".join(parts)

    def run(self, book_id: str) -> dict:
        book = self.db.get_book(book_id)
        if not book or not book.get("outline"):
            raise ValueError("Book must have an approved outline before chapter generation")

        decision = evaluate_note_status(book.get("chapter_notes_status"))
        if decision == GatingDecision.WAIT:
            self.notifier.send(
                "Waiting for chapter notes",
                f"Book '{book['title']}' is waiting for editor chapter notes.",
            )
            return {"action": GatingDecision.WAIT}
        if decision == GatingDecision.PAUSE:
            self.db.update_book(book_id, stage="paused")
            return {"action": GatingDecision.PAUSE}

        chapter_defs = self.llm.parse_outline_chapters(book["outline"])
        existing = {c["chapter_number"]: c for c in self.db.get_chapters(book_id)}
        generated = []

        for ch_def in chapter_defs:
            num = int(ch_def["number"])
            ch_title = str(ch_def["title"])
            existing_ch = existing.get(num)

            if existing_ch and existing_ch.get("content") and not existing_ch.get("chapter_notes"):
                continue

            context = self._build_context(book_id, num)
            notes = (existing_ch or {}).get("chapter_notes")

            content = self.llm.generate_chapter(
                book["title"],
                book["outline"],
                num,
                ch_title,
                context,
                notes,
            )
            summary = self.llm.summarize_chapter(book["title"], num, ch_title, content)

            row = self.db.upsert_chapter(
                book_id,
                num,
                title=ch_title,
                content=content,
                summary=summary,
                status="draft",
                chapter_notes=notes,
            )
            generated.append(row)

        self.db.update_book(book_id, stage="final_review")
        self.db.log_event(book_id, "chapters_complete", f"Generated {len(generated)} chapter(s)")
        return {"action": GatingDecision.PROCEED, "chapters_generated": len(generated), "total": len(chapter_defs)}
