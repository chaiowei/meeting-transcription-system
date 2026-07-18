"""Notion sync layer.

Writes are best-effort: if NOTION_API_TOKEN or the relevant database ID is
missing, or the Notion API call fails, calls are silently skipped so local
JSON storage (corrections_store.py / terminology.py) remains the source of
truth for the MVP.
"""
from notion_client import Client

from app.config import (
    NOTION_API_TOKEN,
    NOTION_DB_CORRECTIONS,
    NOTION_DB_MEETINGS,
    NOTION_DB_TERMINOLOGY,
)

_client = Client(auth=NOTION_API_TOKEN) if NOTION_API_TOKEN else None


def notion_enabled() -> bool:
    return _client is not None


def create_meeting_archive(meeting_name: str, date_iso: str, engine: str) -> str | None:
    """Create a page in the 會議摘要 database and return its page ID, or None if skipped/failed."""
    if not _client or not NOTION_DB_MEETINGS:
        return None
    try:
        page = _client.pages.create(
            parent={"database_id": NOTION_DB_MEETINGS},
            properties={
                "會議名稱": {"title": [{"text": {"content": meeting_name}}]},
                "日期": {"date": {"start": date_iso}},
                "使用引擎": {"select": {"name": engine}},
                "狀態": {"select": {"name": "待整理"}},
            },
        )
        return page["id"]
    except Exception as exc:
        print(f"[notion_store] 建立會議摘要頁面失敗，已忽略：{exc}")
        return None


def save_correction_to_notion(
    wrong_text: str,
    correct_text: str,
    language: str,
    timestamp_range: str,
    meeting_page_id: str = "",
) -> None:
    if not _client or not NOTION_DB_CORRECTIONS:
        return
    properties = {
        "錯誤文字": {"title": [{"text": {"content": wrong_text or "(空白)"}}]},
        "正確文字": {"rich_text": [{"text": {"content": correct_text}}]},
        "音訊段落時間戳": {"rich_text": [{"text": {"content": timestamp_range}}]},
    }
    if language:
        properties["語言"] = {"select": {"name": language}}
    if meeting_page_id:
        properties["會議"] = {"relation": [{"id": meeting_page_id}]}

    try:
        _client.pages.create(parent={"database_id": NOTION_DB_CORRECTIONS}, properties=properties)
    except Exception as exc:
        print(f"[notion_store] 寫入修正紀錄失敗，已忽略：{exc}")


def add_terminology_to_notion(term: str, language: str, category: str, note: str = "") -> None:
    if not _client or not NOTION_DB_TERMINOLOGY:
        return
    properties = {
        "術語": {"title": [{"text": {"content": term}}]},
        "備註": {"rich_text": [{"text": {"content": note}}]},
    }
    if language:
        properties["語言"] = {"select": {"name": language}}
    if category:
        properties["領域分類"] = {"select": {"name": category}}

    try:
        _client.pages.create(parent={"database_id": NOTION_DB_TERMINOLOGY}, properties=properties)
    except Exception as exc:
        print(f"[notion_store] 寫入術語表失敗，已忽略：{exc}")


_TEXT_CHUNK_SIZE = 1900


def _chunk_text(text: str) -> list[str]:
    text = text or ""
    if not text:
        return [""]
    return [text[i:i + _TEXT_CHUNK_SIZE] for i in range(0, len(text), _TEXT_CHUNK_SIZE)]


def _rich_text(text: str) -> list[dict]:
    return [{"text": {"content": chunk}} for chunk in _chunk_text(text)]


def finalize_meeting_archive(
    meeting_page_id: str,
    summary: str,
    todos: str,
    polished_text: str,
    audio_url: str = "",
    transcript_url: str = "",
) -> None:
    """Write the 會後整理三件套 (summary/todos/polished text) back into the meeting archive page.

    Unlike the other writers in this module, this is triggered by an explicit
    user action ("一鍵會後整理"), so failures are raised instead of swallowed —
    the caller should surface them to Jerry. audio_url/transcript_url are
    optional since Google Drive backup may not be configured yet.
    """
    if not _client:
        raise RuntimeError("Notion 尚未設定 NOTION_API_TOKEN")
    if not meeting_page_id:
        raise RuntimeError("缺少 meeting_page_id")

    properties = {
        "重點摘要": {"rich_text": _rich_text(summary)},
        "待辦事項": {"rich_text": _rich_text(todos)},
        "狀態": {"select": {"name": "已整理"}},
    }
    if audio_url:
        properties["原始音檔連結"] = {"url": audio_url}
    if transcript_url:
        properties["逐字稿連結"] = {"url": transcript_url}

    _client.pages.update(page_id=meeting_page_id, properties=properties)

    paragraphs = [p for p in (polished_text or "").split("\n") if p.strip()] or [polished_text or ""]
    blocks = [
        {"object": "block", "type": "paragraph", "paragraph": {"rich_text": _rich_text(p)}}
        for p in paragraphs
    ]
    for i in range(0, len(blocks), 90):
        _client.blocks.children.append(block_id=meeting_page_id, children=blocks[i:i + 90])
