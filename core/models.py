"""
core/models.py
Internal data model for Dialogue-Localisation-Tool.
"""

from dataclasses import dataclass, field
from enum import Enum


class TranslationStatus(Enum):
    UNTRANSLATED = "untranslated"
    IN_PROGRESS  = "in_progress"
    DONE         = "done"


@dataclass
class DialogueLine:
    """Represents a single line of in-game dialogue."""

    id:               str
    speaker:          str
    original_text:    str
    translated_text:  str                = ""
    context:          str                = ""
    status:           TranslationStatus  = TranslationStatus.UNTRANSLATED

    # ------------------------------------------------------------------ #
    # Helpers                                                              #
    # ------------------------------------------------------------------ #

    def mark_done(self) -> None:
        """Mark this line as fully translated."""
        self.status = TranslationStatus.DONE

    def mark_in_progress(self) -> None:
        self.status = TranslationStatus.IN_PROGRESS

    def is_translated(self) -> bool:
        return bool(self.translated_text.strip())

    def to_dict(self) -> dict:
        """Serialise to a plain dict (used by exporter / importer)."""
        return {
            "id":              self.id,
            "speaker":         self.speaker,
            "original_text":   self.original_text,
            "translated_text": self.translated_text,
            "context":         self.context,
            "status":          self.status.value,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "DialogueLine":
        """Deserialise from a plain dict."""
        return cls(
            id              = data["id"],
            speaker         = data["speaker"],
            original_text   = data["original_text"],
            translated_text = data.get("translated_text", ""),
            context         = data.get("context", ""),
            status          = TranslationStatus(
                                  data.get("status", TranslationStatus.UNTRANSLATED.value)
                              ),
        )

    def __repr__(self) -> str:
        return (
            f"DialogueLine(id={self.id!r}, speaker={self.speaker!r}, "
            f"status={self.status.value!r})"
        )
