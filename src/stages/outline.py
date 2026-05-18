from __future__ import annotations

from src.db import BookRepository
from src.gating import GatingDecision, can_generate_outline, evaluate_note_status
from src.llm import LLMService
from src.notifications import Notifier


class OutlineStage:
    def __init__(
        self,
        db: BookRepository,
        llm: LLMService,
        notifier: Notifier | None = None,
    ) -> None:
        self.db = db
        self.llm = llm
        self.notifier = notifier or Notifier()

    def _approve_and_proceed(self, book_id: str, outline: str) -> dict:
        self.db.update_book(book_id, stage="chapters")
        return {"action": GatingDecision.PROCEED, "outline": outline}

    def run(self, book_id: str) -> dict:
        book = self.db.get_book(book_id)
        if not book:
            raise ValueError(f"Book {book_id} not found")

        if not can_generate_outline(book.get("notes_on_outline_before")):
            self.db.update_book(book_id, stage="paused", book_output_status="paused_missing_input")
            self.db.log_event(book_id, "pause", "Missing notes_on_outline_before — cannot generate outline")
            self.notifier.send(
                "Book generation paused",
                f"Book '{book['title']}' is paused: notes_on_outline_before is required.",
            )
            return {"action": GatingDecision.PAUSE, "reason": "missing_notes_on_outline_before"}

        if book.get("outline"):
            decision = evaluate_note_status(book.get("status_outline_notes"))
            notes_after = (book.get("notes_on_outline_after") or "").strip()

            if decision == GatingDecision.PAUSE:
                self.db.update_book(book_id, stage="paused")
                return {"action": GatingDecision.PAUSE, "reason": "status_outline_notes is no or empty"}

            if notes_after:
                outline = self.llm.generate_outline(
                    book["title"],
                    book["notes_on_outline_before"],
                    notes_after,
                )
                self.db.update_book(book_id, outline=outline, stage="outline_review")
                self.db.log_note(book_id, "outline", "regenerated", notes_after)
                if book.get("status_outline_notes") == "no_notes_needed":
                    return self._approve_and_proceed(book_id, outline)
                self.notifier.send(
                    "Outline regenerated",
                    f"Book '{book['title']}' outline was regenerated with editor notes.",
                )
                return {"action": GatingDecision.WAIT, "outline": outline}

            if decision == GatingDecision.WAIT:
                self.db.update_book(book_id, stage="outline_review")
                return {"action": GatingDecision.WAIT, "outline": book["outline"]}

            return self._approve_and_proceed(book_id, book["outline"])

        outline = self.llm.generate_outline(book["title"], book["notes_on_outline_before"])
        self.db.update_book(book_id, outline=outline, stage="outline_review")
        self.db.log_event(book_id, "outline_ready", "Outline generated and awaiting editor review")
        self.notifier.send(
            "Outline ready for review",
            f"Book '{book['title']}' outline has been generated. Please review in Supabase/Excel.",
        )
        if book.get("status_outline_notes") == "no_notes_needed":
            return self._approve_and_proceed(book_id, outline)
        return {"action": GatingDecision.WAIT, "outline": outline}
