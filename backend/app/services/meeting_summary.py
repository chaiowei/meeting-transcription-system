"""LLM 會後整理：潤飾版全文 + 重點摘要 + 待辦事項（規格書 §6.2）。"""
from google import genai

DEFAULT_MODEL = "gemini-2.5-flash"

MEETING_SUMMARY_PROMPT = """你是一位會議記錄整理員。以下是一場會議的完整逐字稿(已校正過辨識錯字)，語言可能混用中文、英文、泰文、台語。

請完成三項任務：
1. 潤飾版全文：去除贅字、口語重複、語助詞，適當分段，保留原意與原始語言(不要翻譯成其他語言)。這是逐字稿的潤飾版，不是摘要，內容長度應與原逐字稿相當。
2. 重點摘要：條列 3-8 條重點，涵蓋討論主題與結論。
3. 待辦事項清單：條列式，若能從內容辨識負責人請標註「[負責人] 待辦內容」，辨識不出負責人則只寫待辦內容；若完全沒有待辦事項請寫「(無待辦事項)」。

請用以下格式輸出，不要加入其他說明文字或前後贅語：

===POLISHED===
(潤飾版全文)
===SUMMARY===
(重點摘要，條列式)
===TODOS===
(待辦事項，條列式)

逐字稿：
{full_text}
"""


class MeetingSummaryService:
    def __init__(self, api_key: str, model: str = DEFAULT_MODEL):
        self.client = genai.Client(api_key=api_key)
        self.model = model

    def summarize(self, full_text: str) -> dict:
        prompt = MEETING_SUMMARY_PROMPT.format(full_text=full_text)
        response = self.client.models.generate_content(model=self.model, contents=prompt)
        text = response.text or ""
        return self._parse(text, fallback_text=full_text)

    def _parse(self, text: str, fallback_text: str) -> dict:
        return {
            "polished_text": self._extract(text, "POLISHED", "SUMMARY") or fallback_text,
            "summary": self._extract(text, "SUMMARY", "TODOS"),
            "todos": self._extract(text, "TODOS", None),
        }

    @staticmethod
    def _extract(text: str, start_tag: str, end_tag: str | None) -> str:
        start_marker = f"==={start_tag}==="
        start_idx = text.find(start_marker)
        if start_idx == -1:
            return ""
        start_idx += len(start_marker)
        if end_tag:
            end_marker = f"==={end_tag}==="
            end_idx = text.find(end_marker, start_idx)
            if end_idx == -1:
                end_idx = len(text)
        else:
            end_idx = len(text)
        return text[start_idx:end_idx].strip()
