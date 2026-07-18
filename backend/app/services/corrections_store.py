"""Local correction log.

Writes to local JSON (source of truth) and, when configured, mirrors to Notion
via notion_store so Jerry can review/query corrections there too.
"""
import json
from datetime import datetime

from app.config import CORRECTIONS_FILE
from app.services.notion_store import save_correction_to_notion


def load_corrections(limit: int = 20) -> list[dict]:
    if not CORRECTIONS_FILE.exists():
        return []
    with open(CORRECTIONS_FILE, "r", encoding="utf-8") as f:
        entries = json.load(f)
    return entries[-limit:]


def save_correction(
    wrong_text: str,
    correct_text: str,
    language: str,
    meeting_id: str,
    timestamp_range: str,
    meeting_notion_page_id: str = "",
) -> None:
    entries = []
    if CORRECTIONS_FILE.exists():
        with open(CORRECTIONS_FILE, "r", encoding="utf-8") as f:
            entries = json.load(f)

    entries.append({
        "wrong_text": wrong_text,
        "correct_text": correct_text,
        "language": language,
        "meeting_id": meeting_id,
        "timestamp_range": timestamp_range,
        "date": datetime.now().isoformat(),
    })

    with open(CORRECTIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=2)

    save_correction_to_notion(wrong_text, correct_text, language, timestamp_range, meeting_notion_page_id)


def format_corrections_for_prompt(entries: list[dict]) -> str:
    if not entries:
        return "(尚無修正範例)"
    lines = [
        f"- 將「{e['wrong_text']}」修正為「{e['correct_text']}」"
        for e in entries
    ]
    return "\n".join(lines)
