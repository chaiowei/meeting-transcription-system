"""LLM correction service.

Whisper returns many short segments, so the MVP corrects them in small batches to
keep cost predictable while preserving timestamps.
"""
import re

from google import genai

from app.services.corrections_store import format_corrections_for_prompt, load_corrections
from app.services.retry_utils import call_with_retry
from app.services.terminology import format_terminology_for_prompt, load_terminology

DEFAULT_MODEL = "gemini-2.5-flash"

CORRECTION_PROMPT_TEMPLATE = """你是一位會議逐字稿校正員。以下文字來自語音辨識，會議可能混用繁體中文、英文、泰文、台語，以及公司/工程術語。

術語表：
{terminology}

近期修正範例：
{corrections}

前文：
{prev_context}

請只修正辨識錯字、標點、明顯斷句問題與術語拼寫。不要摘要、不要翻譯、不要改寫語氣，也不要把泰文翻成中文。若文字本來是泰文或英文，請保留原語言。

待校正文字：
{raw_text}
"""

BATCH_CORRECTION_PROMPT_TEMPLATE = """你是一位會議逐字稿校正員。以下文字來自語音辨識，依序切成多個短段。會議可能混用繁體中文、英文、泰文、台語，以及公司/工程術語。

術語表：
{terminology}

近期修正範例：
{corrections}

前文：
{prev_context}

請逐段校正，規則如下：
1. 只修正辨識錯字、標點、明顯斷句問題與術語拼寫。
2. 不要摘要、不要翻譯、不要改寫語氣。
3. 若文字本來是泰文或英文，請保留原語言。
4. 輸出段數必須和輸入相同，並保留每段前面的 [[n]] 標記。

待校正段落：
{numbered_segments}
"""

TRANSLATE_PROMPT_TEMPLATE = """請將以下內容翻譯成{target_language}，保留原意，不要加入額外說明。

{text}
"""

BATCH_MAX_SECONDS = 45


class LlmCorrectionService:
    def __init__(self, api_key: str, model: str = DEFAULT_MODEL):
        self.client = genai.Client(api_key=api_key)
        self.model = model

    def correct(self, raw_text: str, prev_context: str = "") -> str:
        terminology = format_terminology_for_prompt(load_terminology())
        corrections = format_corrections_for_prompt(load_corrections())

        prompt = CORRECTION_PROMPT_TEMPLATE.format(
            terminology=terminology,
            corrections=corrections,
            prev_context=prev_context or "(無)",
            raw_text=raw_text,
        )
        response = call_with_retry(self.client.models.generate_content, model=self.model, contents=prompt)
        return (response.text or raw_text).strip()

    def correct_batch(self, texts: list[str], prev_context: str = "") -> list[str]:
        """Correct one small batch and preserve one output per input segment."""
        if not texts:
            return []

        terminology = format_terminology_for_prompt(load_terminology())
        corrections = format_corrections_for_prompt(load_corrections())
        numbered = "\n".join(f"[[{i + 1}]] {t}" for i, t in enumerate(texts))

        prompt = BATCH_CORRECTION_PROMPT_TEMPLATE.format(
            terminology=terminology,
            corrections=corrections,
            prev_context=prev_context or "(無)",
            numbered_segments=numbered,
        )
        response = call_with_retry(self.client.models.generate_content, model=self.model, contents=prompt)
        response_text = response.text or ""

        parsed = dict(re.findall(r"\[\[(\d+)\]\]\s*(.*?)(?=\[\[\d+\]\]|\Z)", response_text, re.DOTALL))
        if len(parsed) != len(texts):
            return texts
        return [parsed[str(i + 1)].strip() for i in range(len(texts))]

    def correct_segments(self, segments: list[dict], prev_context: str = "") -> list[dict]:
        """Group STT segments by time window and attach corrected_text to each segment."""
        batches: list[list[dict]] = []
        current: list[dict] = []
        batch_start = None

        for seg in segments:
            if batch_start is None:
                batch_start = seg["start"]
            current.append(seg)
            if seg["end"] - batch_start >= BATCH_MAX_SECONDS:
                batches.append(current)
                current = []
                batch_start = None
        if current:
            batches.append(current)

        results: list[dict] = []
        context = prev_context
        for batch in batches:
            corrected_texts = self.correct_batch([s["text"] for s in batch], context)
            for seg, corrected in zip(batch, corrected_texts):
                results.append({**seg, "corrected_text": corrected})
            context = corrected_texts[-1] if corrected_texts else context

        return results

    def translate(self, text: str, target_language: str) -> str:
        prompt = TRANSLATE_PROMPT_TEMPLATE.format(target_language=target_language, text=text)
        response = call_with_retry(self.client.models.generate_content, model=self.model, contents=prompt)
        return (response.text or "").strip()
