from __future__ import annotations

from src.config import (
    GEMINI_API_KEY,
    LLM_MODEL,
    LLM_PROVIDER,
    OPENAI_API_KEY,
    OPENROUTER_API_KEY,
    OPENROUTER_BASE_URL,
)


class LLMService:
    def __init__(
        self,
        provider: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
    ) -> None:
        self.provider = (provider or LLM_PROVIDER).lower()
        self.model = model or LLM_MODEL or self._default_model()

        if self.provider == "gemini":
            key = api_key or GEMINI_API_KEY
            if not key:
                raise ValueError("GEMINI_API_KEY must be set when LLM_PROVIDER=gemini")
            from google import genai

            self._gemini = genai.Client(api_key=key)
        elif self.provider in ("openai", "openrouter"):
            if self.provider == "openrouter":
                key = api_key or OPENROUTER_API_KEY
                if not key:
                    raise ValueError("OPENROUTER_API_KEY must be set when LLM_PROVIDER=openrouter")
                from openai import OpenAI

                self._openai = OpenAI(api_key=key, base_url=OPENROUTER_BASE_URL)
            else:
                key = api_key or OPENAI_API_KEY
                if not key:
                    raise ValueError("OPENAI_API_KEY must be set when LLM_PROVIDER=openai")
                from openai import OpenAI

                self._openai = OpenAI(api_key=key)
        else:
            raise ValueError(
                f"Unsupported LLM_PROVIDER: {self.provider}. Use 'gemini', 'openai', or 'openrouter'."
            )

    def _default_model(self) -> str:
        if self.provider == "gemini":
            return "gemini-2.0-flash"
        if self.provider == "openrouter":
            return "google/gemini-2.0-flash-lite-001"
        return "gpt-4o-mini"

    def complete(self, system: str, user: str, temperature: float = 0.7) -> str:
        if self.provider == "gemini":
            from google.genai.types import GenerateContentConfig

            response = self._gemini.models.generate_content(
                model=self.model,
                contents=user,
                config=GenerateContentConfig(
                    system_instruction=system,
                    temperature=temperature,
                ),
            )
            return response.text or ""

        kwargs: dict = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
        }
        if self.provider == "openrouter":
            kwargs["extra_headers"] = {
                "HTTP-Referer": "https://github.com/ai-book-generation",
                "X-Title": "AI Book Generation",
            }
        response = self._openai.chat.completions.create(**kwargs)
        return response.choices[0].message.content or ""

    def generate_outline(self, title: str, notes_before: str, notes_after: str | None = None) -> str:
        system = (
            "You are an expert book planner. Create a detailed chapter-by-chapter outline "
            "for a non-fiction book. Use clear headings and bullet points."
        )
        user = f"Book title: {title}\n\nEditor notes before outline:\n{notes_before}"
        if notes_after:
            user += f"\n\nEditor revision notes:\n{notes_after}\n\nRegenerate the outline incorporating this feedback."
        return self.complete(system, user)

    def generate_chapter(
        self,
        title: str,
        outline: str,
        chapter_number: int,
        chapter_title: str,
        context_summaries: str,
        chapter_notes: str | None = None,
    ) -> str:
        system = (
            "You are a professional non-fiction author. Write engaging, coherent chapters "
            "that fit the book outline and maintain continuity with prior chapters."
        )
        user = (
            f"Book title: {title}\n"
            f"Full outline:\n{outline}\n\n"
            f"Chapter summaries from previous chapters:\n{context_summaries or '(This is the first chapter.)'}\n\n"
            f"Write Chapter {chapter_number}: {chapter_title}\n"
        )
        if chapter_notes:
            user += f"\nEditor notes for this chapter:\n{chapter_notes}\n"
        return self.complete(system, user, temperature=0.8)

    def summarize_chapter(self, title: str, chapter_number: int, chapter_title: str, content: str) -> str:
        system = "Summarize book chapters concisely for use as context when writing later chapters."
        user = (
            f"Book: {title}\n"
            f"Chapter {chapter_number}: {chapter_title}\n\n"
            f"Chapter text:\n{content}\n\n"
            "Provide a 150-250 word summary capturing key points, tone, and narrative thread."
        )
        return self.complete(system, user, temperature=0.3)

    def parse_outline_chapters(self, outline: str) -> list[dict[str, str | int]]:
        import json
        import re

        system = (
            "Extract chapter titles from a book outline. Return ONLY a JSON array of objects "
            'with keys "number" (int) and "title" (string). No markdown fences.'
        )
        user = f"Outline:\n{outline}"
        raw = self.complete(system, user, temperature=0.0).strip()
        if raw.startswith("```"):
            raw = re.sub(r"^```\w*\n?", "", raw)
            raw = re.sub(r"\n?```$", "", raw)
        return json.loads(raw)
