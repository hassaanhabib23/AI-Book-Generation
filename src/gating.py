from __future__ import annotations

from src.config import NOTE_STATUS_VALUES


class GatingDecision:
    PROCEED = "proceed"
    WAIT = "wait"
    PAUSE = "pause"


def evaluate_note_status(status: str | None) -> str:
    """Map outline/chapter/final note status to workflow action."""
    if not status or status not in NOTE_STATUS_VALUES:
        return GatingDecision.PAUSE

    if status == "no_notes_needed":
        return GatingDecision.PROCEED
    if status == "yes":
        return GatingDecision.WAIT
    return GatingDecision.PAUSE


def can_generate_outline(notes_on_outline_before: str | None) -> bool:
    return bool(notes_on_outline_before and notes_on_outline_before.strip())
