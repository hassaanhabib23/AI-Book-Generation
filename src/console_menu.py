from __future__ import annotations

import json
from typing import Any

from src.config import INPUT_EXCEL_PATH, NOTE_STATUS_VALUES, OUTPUT_DIR
from src.db import BookRepository
from src.input_excel import read_books, sync_book_to_db, update_excel_field
from src.orchestrator import BookOrchestrator


def _pause() -> None:
    try:
        input("\nPress Enter to continue...")
    except KeyboardInterrupt:
        print("\n")
        raise


def _prompt(text: str, default: str = "") -> str:
    try:
        suffix = f" [{default}]" if default else ""
        value = input(f"{text}{suffix}: ").strip()
        return value or default
    except KeyboardInterrupt:
        print("\n")
        raise


def _print_result(result: dict) -> None:
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))


def _pick_note_status(label: str) -> str | None:
    print(f"\n{label} — choose status:")
    print("  1 = yes          (wait for editor notes)")
    print("  2 = no           (pause)")
    print("  3 = no_notes_needed (approve / proceed)")
    choice = _prompt("Enter 1, 2, or 3")
    return {"1": "yes", "2": "no", "3": "no_notes_needed"}.get(choice)


class ConsoleMenu:
    """Menu aligned with Trial Task workflow stages only."""

    def __init__(self) -> None:
        self.db = BookRepository()
        self.orchestrator: BookOrchestrator | None = None
        self.selected_book_id: str | None = None

    def _orch(self) -> BookOrchestrator:
        if self.orchestrator is None:
            self.orchestrator = BookOrchestrator(db=self.db)
        return self.orchestrator

    def _current_book(self) -> dict[str, Any] | None:
        if not self.selected_book_id:
            return None
        return self.db.get_book(self.selected_book_id)

    def _require_book(self) -> dict[str, Any] | None:
        book = self._current_book()
        if not book:
            print("Select a book first (option 2).")
            return None
        return book

    def _set_field(self, book: dict, field: str, value: str | None) -> None:
        self.db.update_book(book["id"], **{field: value})
        update_excel_field(INPUT_EXCEL_PATH, book["title"], field, value or "")
        print(f"Saved: {field}")

    def _set_note_status(self, book: dict, field: str, value: str) -> None:
        if value not in NOTE_STATUS_VALUES:
            print(f"Invalid. Use: {', '.join(sorted(NOTE_STATUS_VALUES))}")
            return
        self._set_field(book, field, value)

    def _header(self) -> None:
        print("\n" + "=" * 60)
        print("  BOOK GENERATION — Trial Task Workflow")
        print("=" * 60)
        book = self._current_book()
        if book:
            print(f"  Book: {book['title']}  |  stage: {book.get('stage')}")
            print(
                f"  Gates: outline={book.get('status_outline_notes') or '-'}  "
                f"chapters={book.get('chapter_notes_status') or '-'}  "
                f"final={book.get('final_review_notes_status') or '-'}"
            )
        else:
            print("  Book: (select with option 2)")
        print("-" * 60)

    def _menu(self) -> str:
        print(
            """
  INPUT
    1  Sync Excel input → Supabase
    2  Select book
    3  View status (book, outline, chapters)

  STAGE 1 — Input + Outline
    4  Set title & notes_on_outline_before
    5  Generate outline
    6  Set status_outline_notes (yes / no / no_notes_needed)
    7  Add notes_on_outline_after & regenerate outline

  STAGE 2 — Chapter Generation
    8  Generate chapters
    9  Set chapter_notes_status (yes / no / no_notes_needed)
   10  Add chapter_notes (per chapter) & regenerate

  STAGE 3 — Final Compilation
   11  Set final_review_notes_status (yes / no / no_notes_needed)
   12  Set final_review_notes
   13  Compile & export (.docx, .pdf, .txt)

    0  Exit
"""
        )
        return _prompt("Option")

    # --- INPUT ---

    def sync_excel(self) -> None:
        records = read_books(INPUT_EXCEL_PATH)
        if not records:
            print(f"No rows in {INPUT_EXCEL_PATH}")
            return
        ids = [sync_book_to_db(r, self.db) for r in records]
        print(f"Synced {len(ids)} book(s).")
        if len(ids) == 1:
            self.selected_book_id = ids[0]

    def select_book(self) -> None:
        books = self.db.list_books()
        if not books:
            print("No books. Run option 1 (Sync) after filling Excel.")
            return
        print("\nBooks:")
        for i, b in enumerate(books, start=1):
            mark = " *" if b["id"] == self.selected_book_id else ""
            print(f"  {i}. {b['title']}  [{b.get('stage')}]{mark}")
        choice = _prompt("Book number")
        if choice.isdigit() and 1 <= int(choice) <= len(books):
            self.selected_book_id = books[int(choice) - 1]["id"]
            print(f"Selected: {books[int(choice) - 1]['title']}")

    def view_status(self) -> None:
        book = self._require_book()
        if not book:
            return
        chapters = self.db.get_chapters(book["id"])
        print("\n--- Stage 1: Outline ---")
        print(f"  title: {book.get('title')}")
        print(f"  notes_on_outline_before: {book.get('notes_on_outline_before') or '(missing)'}")
        print(f"  status_outline_notes: {book.get('status_outline_notes') or '(empty → pause)'}")
        print(f"  notes_on_outline_after: {book.get('notes_on_outline_after') or '(none)'}")
        if book.get("outline"):
            print(f"  outline: {str(book['outline'])[:300]}...")
        print("\n--- Stage 2: Chapters ---")
        print(f"  chapter_notes_status: {book.get('chapter_notes_status') or '(empty → pause)'}")
        for ch in chapters:
            print(
                f"  Ch.{ch['chapter_number']} {ch.get('title')}: "
                f"content={'yes' if ch.get('content') else 'no'}, "
                f"summary={'yes' if ch.get('summary') else 'no'}, "
                f"notes={ch.get('chapter_notes') or '(none)'}"
            )
        print("\n--- Stage 3: Final ---")
        print(f"  final_review_notes_status: {book.get('final_review_notes_status') or '(empty → pause)'}")
        print(f"  final_review_notes: {book.get('final_review_notes') or '(none)'}")
        print(f"  book_output_status: {book.get('book_output_status')}")

    # --- STAGE 1 ---

    def set_title_and_notes_before(self) -> None:
        book = self._require_book()
        if not book:
            return
        old_title = book["title"]
        title = _prompt("title", old_title or "")
        notes = _prompt("notes_on_outline_before (required for outline)", book.get("notes_on_outline_before") or "")
        if not title or not notes:
            print("title and notes_on_outline_before are required.")
            return
        self.db.update_book(book["id"], title=title, notes_on_outline_before=notes)
        update_excel_field(INPUT_EXCEL_PATH, old_title, "title", title)
        update_excel_field(INPUT_EXCEL_PATH, title, "notes_on_outline_before", notes)
        print("Saved: title, notes_on_outline_before (DB + Excel)")

    def generate_outline(self) -> None:
        book = self._require_book()
        if not book:
            return
        print("\nRunning outline stage...")
        _print_result(self._orch().outline_stage.run(book["id"]))

    def set_status_outline_notes(self) -> None:
        book = self._require_book()
        if not book:
            return
        status = _pick_note_status("status_outline_notes")
        if not status:
            print("Invalid choice.")
            return
        self._set_note_status(book, "status_outline_notes", status)
        if status == "no_notes_needed":
            print("Proceeding — running outline stage to advance...")
            _print_result(self._orch().outline_stage.run(book["id"]))

    def add_outline_after_and_regenerate(self) -> None:
        book = self._require_book()
        if not book:
            return
        notes = _prompt("notes_on_outline_after")
        if not notes:
            return
        self._set_field(book, "notes_on_outline_after", notes)
        print("Regenerating outline...")
        _print_result(self._orch().outline_stage.run(book["id"]))

    # --- STAGE 2 ---

    def generate_chapters(self) -> None:
        book = self._require_book()
        if not book:
            return
        print("\nRunning chapter generation...")
        _print_result(self._orch().chapter_stage.run(book["id"]))

    def set_chapter_notes_status(self) -> None:
        book = self._require_book()
        if not book:
            return
        status = _pick_note_status("chapter_notes_status")
        if not status:
            print("Invalid choice.")
            return
        self._set_note_status(book, "chapter_notes_status", status)
        if status == "no_notes_needed":
            print("Proceeding — running chapters stage...")
            _print_result(self._orch().chapter_stage.run(book["id"]))

    def add_chapter_notes_and_regenerate(self) -> None:
        book = self._require_book()
        if not book:
            return
        num_s = _prompt("Chapter number")
        if not num_s.isdigit():
            print("Invalid chapter number.")
            return
        num = int(num_s)
        notes = _prompt("chapter_notes")
        if not notes:
            return
        orch = self._orch()
        ch = orch.db.get_chapter(book["id"], num)
        if ch:
            orch.db.update_chapter(ch["id"], chapter_notes=notes)
        else:
            orch.db.upsert_chapter(book["id"], num, chapter_notes=notes, status="pending")
        orch.db.log_note(book["id"], "chapters", f"chapter_{num}", notes)
        print("Regenerating chapters...")
        _print_result(orch.chapter_stage.run(book["id"]))

    # --- STAGE 3 ---

    def set_final_review_notes_status(self) -> None:
        book = self._require_book()
        if not book:
            return
        status = _pick_note_status("final_review_notes_status")
        if not status:
            print("Invalid choice.")
            return
        self._set_note_status(book, "final_review_notes_status", status)

    def set_final_review_notes(self) -> None:
        book = self._require_book()
        if not book:
            return
        notes = _prompt("final_review_notes")
        if not notes:
            return
        self._set_field(book, "final_review_notes", notes)

    def compile_and_export(self) -> None:
        book = self._require_book()
        if not book:
            return
        print("\nRunning compile stage...")
        result = self._orch().compile_stage.run(book["id"])
        _print_result(result)
        if result.get("paths"):
            print(f"\nExported to: {OUTPUT_DIR.resolve()}")

    def run(self) -> int:
        print("Trial Task workflow menu. Fill Excel, then option 1 → 2 → stages.\n")
        try:
            BookRepository()
        except ValueError as e:
            print(f"Config error: {e}\nSet SUPABASE_URL and SUPABASE_KEY in .env")
            return 1

        actions = {
            "1": self.sync_excel,
            "2": self.select_book,
            "3": self.view_status,
            "4": self.set_title_and_notes_before,
            "5": self.generate_outline,
            "6": self.set_status_outline_notes,
            "7": self.add_outline_after_and_regenerate,
            "8": self.generate_chapters,
            "9": self.set_chapter_notes_status,
            "10": self.add_chapter_notes_and_regenerate,
            "11": self.set_final_review_notes_status,
            "12": self.set_final_review_notes,
            "13": self.compile_and_export,
        }

        try:
            while True:
                self._header()
                try:
                    choice = self._menu()
                except KeyboardInterrupt:
                    print("\nBye!")
                    return 0
                if choice == "0":
                    print("Bye!")
                    return 0
                action = actions.get(choice)
                if not action:
                    print("Invalid option.")
                else:
                    try:
                        action()
                    except KeyboardInterrupt:
                        print("\nCancelled.")
                    except ValueError as e:
                        print(f"Error: {e}")
                    except Exception as e:
                        print(f"Unexpected error: {e}")
                try:
                    _pause()
                except KeyboardInterrupt:
                    print("\nBye!")
                    return 0
        except KeyboardInterrupt:
            print("\nBye!")
            return 0

        return 0


def run_menu() -> int:
    return ConsoleMenu().run()
