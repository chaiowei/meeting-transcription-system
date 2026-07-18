from abc import ABC, abstractmethod
from pathlib import Path
from typing import TypedDict


class SttSegment(TypedDict):
    start: float
    end: float
    text: str


class SttAdapter(ABC):
    """STT 引擎介面,規格書 §4.1 要求 adapter pattern 方便日後換引擎"""

    @abstractmethod
    def transcribe(self, audio_path: Path, context_prompt: str = "") -> list[SttSegment]:
        """
        轉錄音檔,回傳分段結果。
        context_prompt: 前一段尾句文字,用於銜接處準確度(§4.2)
        """
        raise NotImplementedError
