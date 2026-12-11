"""원문 ZIP을 못 받았을 때 응답 본문 — /api/doc·/api/grep·/api/control이 함께 쓴다.

옛 응답은 이유와 무관하게 「DART에서 공시 원문을 받지 못했습니다」 한 문장이라,
한도 초과(다시 하면 된다)와 DART에 파일이 없음(다시 해도 같다)이 같은 화면으로
보였다. core `document_fetch_reason`이 남긴 이유를 그대로 싣는다.
"""
from dart_risk_mcp.core.dart_client import document_fetch_reason


def fetch_failed(rcept_no: str, default_msg: str) -> tuple[int, dict]:
    r = document_fetch_reason(rcept_no)
    if not r:
        return 502, {"error": default_msg, "reason": "unknown", "retryable": True}
    tail = " 잠시 후 다시 시도하세요." if r["retryable"] else " 다시 시도해도 같습니다 — DART 원문 링크로 확인하세요."
    status = 404 if r["code"] == "014" else 502
    return status, {"error": f"원문을 받지 못했습니다 — {r['text']}.{tail}",
                    "reason": r["code"], "retryable": r["retryable"]}
