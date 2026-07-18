"""共用的暫時性錯誤自動重試工具。

長會議錄音要切成很多段逐一送 Groq/Gemini，任何一段撞到對方服務暫時
過載(503)、限流(429)就整個工作失敗、前面幾十分鐘處理都白費。這裡對
已知的暫時性錯誤類型做指數退避重試，非暫時性錯誤(如金鑰錯誤、參數
錯誤)不重試，直接往外拋讓使用者看到真正的問題。
"""
import time

import google.genai.errors as genai_errors
import groq as groq_sdk

TRANSIENT_HTTP_CODES = {429, 500, 502, 503, 504}

TRANSIENT_GROQ_EXCEPTIONS = (
    groq_sdk.RateLimitError,
    groq_sdk.InternalServerError,
    groq_sdk.APIConnectionError,
    groq_sdk.APITimeoutError,
)


def is_transient_error(exc: Exception) -> bool:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code in TRANSIENT_HTTP_CODES:
        return True
    if isinstance(exc, genai_errors.ServerError):
        return True
    if isinstance(exc, TRANSIENT_GROQ_EXCEPTIONS):
        return True
    return False


def call_with_retry(func, *args, max_retries: int = 3, base_delay: float = 5, **kwargs):
    """同步呼叫func(*args, **kwargs)，暫時性錯誤時指數退避重試。"""
    for attempt in range(max_retries + 1):
        try:
            return func(*args, **kwargs)
        except Exception as exc:
            if attempt >= max_retries or not is_transient_error(exc):
                raise
            delay = base_delay * (2 ** attempt)
            print(f"[retry_utils] 暫時性錯誤(第{attempt + 1}次)，{delay:.0f}秒後重試：{exc}")
            time.sleep(delay)
