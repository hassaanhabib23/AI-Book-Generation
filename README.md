# Automated Book Generation System

Trial task implementation: a modular, human-in-the-loop book pipeline with Supabase persistence, Excel input, LLM generation, and gated workflow stages.

## Stack

| Component | Tool |
|-----------|------|
| Automation | Python 3.11+ (`main.py` CLI orchestrator) |
| Database | Supabase (PostgreSQL via REST API / `httpx`) |
| AI | OpenRouter (default), Google Gemini, or OpenAI |
| Input | Local Excel (`input/books.xlsx`) |
| Notifications | SMTP email + MS Teams webhook (optional) |
| Output | `.docx`, `.pdf`, and `.txt` in `output/` |

## Architecture

```
Excel input → sync to Supabase → Outline stage (gated)
  → Chapter stage (context chaining via summaries) → Compile stage (gated)
  → Export .docx / .txt + notifications
```

### Gating logic

- **Outline**: Requires `notes_on_outline_before`. After generation, respects `status_outline_notes` (`yes` = wait, `no_notes_needed` = proceed, `no`/empty = pause).
- **Chapters**: Uses summaries of chapters 1..N-1 as context. Respects `chapter_notes_status` and per-chapter `chapter_notes`.
- **Compile**: Runs when `final_review_notes_status = no_notes_needed` or `final_review_notes` is set.

## Setup

1. **Supabase**: Create a project, run `supabase/schema.sql` in the SQL editor.
2. **Environment**: Copy `.env.example` to `.env` and fill in credentials.
3. **Install**:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

4. **Input template**:

```bash
python main.py init-template
```

5. **Interactive console menu**:

```bash
python main.py
```

6. **Run pipeline** (sync Excel → process all books):

```bash
python main.py run
```

### CLI commands

| Command | Description |
|---------|-------------|
| `python main.py` or `python main.py menu` | Interactive console menu |
| `python main.py init-template` | Create `input/books.xlsx` |
| `python main.py sync` | Sync Excel rows to Supabase |
| `python main.py run` | Full pipeline for all books |
| `python main.py run --book-id <uuid>` | Process one book |
| `python main.py status` | List books and stages |
| `python main.py stage outline --book-id <uuid>` | Run one stage only |
| `python main.py set-chapter-notes --book-id <uuid> --chapter 2 --notes "..."` | Add per-chapter editor notes |

## Editor workflow (human-in-the-loop)

1. Fill `input/books.xlsx` with `title` and `notes_on_outline_before`.
2. Run `python main.py sync` then `python main.py stage outline --book-id <uuid>`.
3. Review outline in Supabase; set `status_outline_notes` to `yes` / `no` / `no_notes_needed` in Excel and sync again.
4. If revising, add `notes_on_outline_after` and re-run outline stage.
5. Set `chapter_notes_status` to `no_notes_needed` (or add per-chapter notes via CLI) then run chapters stage.
6. Set `final_review_notes_status` to `no_notes_needed` then run compile stage.
7. Find output in `output/` (.docx, .pdf, and .txt).

## Excel columns

`title`, `notes_on_outline_before`, `notes_on_outline_after`, `status_outline_notes`, `chapter_notes_status`, `final_review_notes_status`, `final_review_notes`, `book_output_status`

Set `status_outline_notes` to `no_notes_needed` to auto-approve outline and continue.

## Database tables

- `books` — title, outline, note statuses, workflow stage
- `chapters` — content, summary (for context chaining), per-chapter notes
- `notes_log` — audit trail of editor notes
- `workflow_events` — pipeline events for debugging
