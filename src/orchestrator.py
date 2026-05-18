from __future__ import annotations

from src.config import INPUT_EXCEL_PATH
from src.db import BookRepository
from src.gating import GatingDecision
from src.input_excel import read_books, sync_book_to_db
from src.llm import LLMService
from src.notifications import Notifier
from src.stages import ChapterStage, CompileStage, OutlineStage


class BookOrchestrator:
    """Runs the full pipeline with gating at each stage."""

    def __init__(
        self,
        db: BookRepository | None = None,
        llm: LLMService | None = None,
        notifier: Notifier | None = None,
    ) -> None:
        self.db = db or BookRepository()
        self.llm = llm or LLMService()
        self.notifier = notifier or Notifier()
        self.outline_stage = OutlineStage(self.db, self.llm, self.notifier)
        self.chapter_stage = ChapterStage(self.db, self.llm, self.notifier)
        self.compile_stage = CompileStage(self.db, self.notifier)

    def sync_from_excel(self, path=None) -> list[str]:
        path = path or INPUT_EXCEL_PATH
        return [sync_book_to_db(record, self.db) for record in read_books(path)]

    def process_book(self, book_id: str) -> dict:
        results: dict = {"book_id": book_id, "stages": {}}

        outline_result = self.outline_stage.run(book_id)
        results["stages"]["outline"] = outline_result
        if outline_result.get("action") != GatingDecision.PROCEED:
            return results

        book = self.db.get_book(book_id)
        if book.get("stage") not in ("chapters", "final_review", "compiled"):
            self.db.update_book(book_id, stage="chapters")

        chapter_result = self.chapter_stage.run(book_id)
        results["stages"]["chapters"] = chapter_result
        if chapter_result.get("action") != GatingDecision.PROCEED:
            return results

        compile_result = self.compile_stage.run(book_id)
        results["stages"]["compile"] = compile_result
        return results

    def process_all_from_excel(self) -> list[dict]:
        return [self.process_book(bid) for bid in self.sync_from_excel()]
