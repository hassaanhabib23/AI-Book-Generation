#!/usr/bin/env python3
"""CLI entry point for the Automated Book Generation System."""

import argparse
import json
import sys

from src.config import INPUT_EXCEL_PATH
from src.console_menu import run_menu
from src.db import BookRepository
from src.input_excel import ensure_template, read_books, sync_book_to_db
from src.orchestrator import BookOrchestrator


def main() -> int:
    if len(sys.argv) == 1:
        return run_menu()

    parser = argparse.ArgumentParser(description="Automated Book Generation System")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("menu", help="Interactive console menu (default if no args)")
    sub.add_parser("init-template", help="Create sample Excel input file")

    run_p = sub.add_parser("run", help="Sync Excel and process all books")
    run_p.add_argument("--book-id", help="Process a single book by UUID")

    sub.add_parser("sync", help="Sync Excel rows to Supabase only")

    status_p = sub.add_parser("status", help="List books and their stages")
    status_p.add_argument("--book-id", help="Show one book")

    stage_p = sub.add_parser("stage", help="Run a single pipeline stage")
    stage_p.add_argument("name", choices=["outline", "chapters", "compile"])
    stage_p.add_argument("--book-id", required=True)

    notes_p = sub.add_parser("set-chapter-notes", help="Set notes for a chapter (editor)")
    notes_p.add_argument("--book-id", required=True)
    notes_p.add_argument("--chapter", type=int, required=True)
    notes_p.add_argument("--notes", required=True)

    args = parser.parse_args()

    if args.command == "menu":
        return run_menu()

    if args.command == "init-template":
        ensure_template(INPUT_EXCEL_PATH)
        print(f"Created template: {INPUT_EXCEL_PATH}")
        return 0

    if args.command in ("sync", "status"):
        try:
            db = BookRepository()
        except ValueError as e:
            print(f"Configuration error: {e}", file=sys.stderr)
            print("Set SUPABASE_URL and SUPABASE_KEY in .env", file=sys.stderr)
            return 1
        if args.command == "sync":
            ids = [sync_book_to_db(r, db) for r in read_books(INPUT_EXCEL_PATH)]
            print(json.dumps({"synced": ids}, indent=2))
            return 0
        if args.book_id:
            book = db.get_book(args.book_id)
            chapters = db.get_chapters(args.book_id)
            print(json.dumps({"book": book, "chapters": chapters}, indent=2, default=str))
        else:
            print(json.dumps(db.list_books(), indent=2, default=str))
        return 0

    try:
        orchestrator = BookOrchestrator()
    except ValueError as e:
        print(f"Configuration error: {e}", file=sys.stderr)
        print("Set OPENROUTER_API_KEY, GEMINI_API_KEY, or OPENAI_API_KEY in .env", file=sys.stderr)
        return 1

    if args.command == "run":
        if args.book_id:
            result = orchestrator.process_book(args.book_id)
        else:
            result = orchestrator.process_all_from_excel()
        print(json.dumps(result, indent=2, default=str))
        return 0

    if args.command == "stage":
        stages = {
            "outline": orchestrator.outline_stage,
            "chapters": orchestrator.chapter_stage,
            "compile": orchestrator.compile_stage,
        }
        result = stages[args.name].run(args.book_id)
        print(json.dumps(result, indent=2, default=str))
        return 0

    if args.command == "set-chapter-notes":
        ch = orchestrator.db.get_chapter(args.book_id, args.chapter)
        if ch:
            orchestrator.db.update_chapter(ch["id"], chapter_notes=args.notes)
        else:
            orchestrator.db.upsert_chapter(
                args.book_id, args.chapter, chapter_notes=args.notes, status="pending"
            )
        orchestrator.db.log_note(args.book_id, "chapters", f"chapter_{args.chapter}", args.notes)
        print(json.dumps({"ok": True, "book_id": args.book_id, "chapter": args.chapter}, indent=2))
        return 0

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nBye!")
        raise SystemExit(0)
