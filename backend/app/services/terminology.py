"""Local terminology store for the MVP, mirrored to Notion when configured."""
import json

from app.config import TERMINOLOGY_FILE
from app.services.notion_store import add_terminology_to_notion


def load_terminology() -> list[dict]:
    if not TERMINOLOGY_FILE.exists():
        return []
    with open(TERMINOLOGY_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def add_terminology(term: str, language: str, category: str, note: str = "") -> None:
    entries = load_terminology()
    entries.append({"term": term, "language": language, "category": category, "note": note})
    with open(TERMINOLOGY_FILE, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=2)

    add_terminology_to_notion(term, language, category, note)


def format_terminology_for_prompt(entries: list[dict]) -> str:
    if not entries:
        return "(尚無術語)"
    lines = [f"- {e['term']}({e['language']}/{e['category']}): {e.get('note', '')}" for e in entries]
    return "\n".join(lines)
