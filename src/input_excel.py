from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook, load_workbook

BOOK_COLUMNS = [
    "title",
    "notes_on_outline_before",
    "notes_on_outline_after",
    "status_outline_notes",
    "chapter_notes_status",
    "final_review_notes_status",
    "final_review_notes",
    "book_output_status",
]


def ensure_template(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return
    wb = Workbook()
    ws = wb.active
    ws.title = "books"
    ws.append(BOOK_COLUMNS)
    ws.append(
        [
            "The Future of Remote Work",
            "Focus on productivity, async communication, and team culture.",
            "",
            "",
            "",
            "",
            "",
            "not_started",
        ]
    )
    wb.save(path)


def read_books(path: Path) -> list[dict[str, str | None]]:
    ensure_template(path)
    wb = load_workbook(path, read_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    headers = [str(h).strip() if h else "" for h in rows[0]]
    books = []
    for row in rows[1:]:
        if not row or not row[0]:
            continue
        record = {headers[i]: (str(row[i]).strip() if row[i] is not None else None) for i in range(len(headers))}
        books.append(record)
    wb.close()
    return books


def sync_book_to_db(record: dict, db) -> str:
    title = record.get("title")
    if not title:
        raise ValueError("title is required")
    from src.db.client import BookRepository

    assert isinstance(db, BookRepository)
    books = db._request("GET", "books", params={"title": f"eq.{title}", "select": "id"})
    if books:
        book_id = books[0]["id"]
        updates = {k: record.get(k) for k in BOOK_COLUMNS if k != "title" and record.get(k)}
        if updates:
            db.update_book(book_id, **updates)
        return book_id
    book = db.create_book(title, record.get("notes_on_outline_before"))
    book_id = book["id"]
    updates = {k: record.get(k) for k in BOOK_COLUMNS if k not in ("title", "notes_on_outline_before") and record.get(k)}
    if updates:
        db.update_book(book_id, **updates)
    return book_id


def update_excel_field(path: Path, title: str, field: str, value: str | None) -> bool:
    """Update one column for a book row matched by title. Returns True if row found."""
    if field not in BOOK_COLUMNS:
        raise ValueError(f"Unknown column: {field}")
    ensure_template(path)
    wb = load_workbook(path)
    ws = wb.active
    headers = [str(c.value).strip() if c.value else "" for c in ws[1]]
    col_idx = headers.index(field) + 1
    updated = False
    for row in range(2, ws.max_row + 1):
        cell_title = ws.cell(row=row, column=1).value
        if cell_title and str(cell_title).strip() == title.strip():
            ws.cell(row=row, column=col_idx).value = value or ""
            updated = True
            break
    wb.save(path)
    return updated
