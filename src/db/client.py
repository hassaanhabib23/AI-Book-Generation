from __future__ import annotations

from typing import Any

import httpx

from src.config import SUPABASE_KEY, SUPABASE_URL


class BookRepository:
    def __init__(self, base_url: str | None = None, api_key: str | None = None) -> None:
        self.base_url = (base_url or SUPABASE_URL).rstrip("/")
        self.api_key = api_key or SUPABASE_KEY
        if not self.base_url or not self.api_key:
            raise ValueError("SUPABASE_URL and SUPABASE_KEY must be set")
        self._headers = {
            "apikey": self.api_key,
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }

    def _table(self, name: str) -> str:
        return f"{self.base_url}/rest/v1/{name}"

    def _request(self, method: str, table: str, *, params: dict | None = None, json: Any = None) -> list[dict]:
        response = httpx.request(method, self._table(table), headers=self._headers, params=params, json=json, timeout=30.0)
        response.raise_for_status()
        if response.text:
            data = response.json()
            return data if isinstance(data, list) else [data]
        return []

    def create_book(self, title: str, notes_on_outline_before: str | None = None) -> dict[str, Any]:
        rows = self._request(
            "POST",
            "books",
            json={
                "title": title,
                "notes_on_outline_before": notes_on_outline_before,
                "stage": "input",
                "book_output_status": "not_started",
            },
        )
        return rows[0]

    def get_book(self, book_id: str) -> dict[str, Any] | None:
        rows = self._request("GET", "books", params={"id": f"eq.{book_id}", "select": "*"})
        return rows[0] if rows else None

    def update_book(self, book_id: str, **fields: Any) -> dict[str, Any]:
        response = httpx.patch(
            self._table("books"),
            headers=self._headers,
            params={"id": f"eq.{book_id}"},
            json=fields,
            timeout=30.0,
        )
        response.raise_for_status()
        data = response.json()
        return data[0] if isinstance(data, list) else data

    def list_books(self, stage: str | None = None) -> list[dict[str, Any]]:
        params: dict[str, str] = {"select": "*", "order": "created_at.desc"}
        if stage:
            params["stage"] = f"eq.{stage}"
        return self._request("GET", "books", params=params)

    def log_note(self, book_id: str, stage: str, note_type: str, content: str) -> None:
        self._request(
            "POST",
            "notes_log",
            json={"book_id": book_id, "stage": stage, "note_type": note_type, "content": content},
        )

    def log_event(self, book_id: str | None, event_type: str, message: str, metadata: dict | None = None) -> None:
        self._request(
            "POST",
            "workflow_events",
            json={
                "book_id": book_id,
                "event_type": event_type,
                "message": message,
                "metadata": metadata or {},
            },
        )

    def get_chapters(self, book_id: str) -> list[dict[str, Any]]:
        return self._request(
            "GET",
            "chapters",
            params={"book_id": f"eq.{book_id}", "select": "*", "order": "chapter_number.asc"},
        )

    def upsert_chapter(self, book_id: str, chapter_number: int, **fields: Any) -> dict[str, Any]:
        payload = {"book_id": book_id, "chapter_number": chapter_number, **fields}
        headers = {**self._headers, "Prefer": "resolution=merge-duplicates,return=representation"}
        response = httpx.post(
            self._table("chapters"),
            headers=headers,
            params={"on_conflict": "book_id,chapter_number"},
            json=payload,
            timeout=30.0,
        )
        response.raise_for_status()
        data = response.json()
        return data[0] if isinstance(data, list) else data

    def update_chapter(self, chapter_id: str, **fields: Any) -> dict[str, Any]:
        response = httpx.patch(
            self._table("chapters"),
            headers=self._headers,
            params={"id": f"eq.{chapter_id}"},
            json=fields,
            timeout=30.0,
        )
        response.raise_for_status()
        data = response.json()
        return data[0] if isinstance(data, list) else data

    def get_chapter(self, book_id: str, chapter_number: int) -> dict[str, Any] | None:
        rows = self._request(
            "GET",
            "chapters",
            params={
                "book_id": f"eq.{book_id}",
                "chapter_number": f"eq.{chapter_number}",
                "select": "*",
            },
        )
        return rows[0] if rows else None

    @property
    def client(self):
        """Compatibility shim for input_excel.sync_book_to_db."""
        return self
