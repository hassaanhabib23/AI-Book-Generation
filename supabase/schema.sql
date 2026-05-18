-- Automated Book Generation System - Supabase Schema

CREATE TYPE note_status AS ENUM ('yes', 'no', 'no_notes_needed');
CREATE TYPE book_stage AS ENUM (
  'input',
  'outline_pending',
  'outline_review',
  'chapters',
  'final_review',
  'compiled',
  'paused',
  'error'
);

CREATE TABLE books (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  title TEXT NOT NULL,
  notes_on_outline_before TEXT,
  outline TEXT,
  notes_on_outline_after TEXT,
  status_outline_notes note_status,
  chapter_notes_status note_status,
  final_review_notes_status note_status,
  final_review_notes TEXT,
  book_output_status TEXT DEFAULT 'not_started',
  stage book_stage DEFAULT 'input',
  created_at TIMESTAMPTZ DEFAULT now(),
  updated_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE chapters (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  book_id UUID NOT NULL REFERENCES books(id) ON DELETE CASCADE,
  chapter_number INT NOT NULL,
  title TEXT,
  content TEXT,
  summary TEXT,
  chapter_notes TEXT,
  status TEXT DEFAULT 'pending',
  created_at TIMESTAMPTZ DEFAULT now(),
  updated_at TIMESTAMPTZ DEFAULT now(),
  UNIQUE (book_id, chapter_number)
);

CREATE TABLE notes_log (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  book_id UUID NOT NULL REFERENCES books(id) ON DELETE CASCADE,
  stage TEXT NOT NULL,
  note_type TEXT NOT NULL,
  content TEXT,
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE workflow_events (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  book_id UUID REFERENCES books(id) ON DELETE SET NULL,
  event_type TEXT NOT NULL,
  message TEXT,
  metadata JSONB DEFAULT '{}',
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX idx_chapters_book_id ON chapters(book_id);
CREATE INDEX idx_books_stage ON books(stage);
CREATE INDEX idx_notes_log_book_id ON notes_log(book_id);

CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = now();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER books_updated_at
  BEFORE UPDATE ON books
  FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER chapters_updated_at
  BEFORE UPDATE ON chapters
  FOR EACH ROW EXECUTE FUNCTION update_updated_at();
