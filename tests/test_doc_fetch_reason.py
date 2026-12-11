"""원문 ZIP을 못 받은 이유를 가른다 (보고서 페이지 2026-12 제보).

「DART에서 공시 원문을 받지 못했습니다」가 자꾸 떴는데, 그 한 문장이 한도 초과(다시
하면 된다) · 시간 초과 · DART에 파일이 없음(다시 해도 같다)을 전부 뭉쳤다. core가 이유를
남기고, 원문 함수 셋이 그 이유를 싣고, 보고서 페이지가 일시 실패만 한 번 더 시도한다.
"""
import io
import json
import shutil
import subprocess
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest
import requests

import dart_risk_mcp.core.dart_client as dc
from tool_server.fetch_reason import fetch_failed

ROOT = Path(__file__).resolve().parents[1]


class _Resp:
    def __init__(self, body: bytes, ct: str, status: int = 200):
        self.content, self.status_code, self.headers = body, status, {"Content-Type": ct}
        self.text = body.decode("utf-8", "replace")


def _zip_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("a.xml", "<html>본문</html>")
    return buf.getvalue()


def _err(code, msg="x"):
    return _Resp(f"<?xml version='1.0'?><result><status>{code}</status><message>{msg}</message></result>".encode(), "text/xml;charset=UTF-8")


@pytest.fixture(autouse=True)
def _clean():
    dc._zip_cache.clear(); dc._doc_fetch_reason.clear()
    with patch.object(dc.time, "sleep"):
        yield
    dc._zip_cache.clear(); dc._doc_fetch_reason.clear()


def test_파일이_없으면_014이고_다시_시도하지_않는다():
    with patch.object(dc, "_retry", return_value=_err("014", "파일이 존재하지 않습니다")) as m:
        assert dc._fetch_document_zip("20260101000001", "k") is None
    assert m.call_count == 1
    r = dc.document_fetch_reason("20260101000001")
    assert r["code"] == "014" and r["retryable"] is False
    st, body = fetch_failed("20260101000001", "기본")
    assert st == 404 and "원문 파일이 없습니다" in body["error"] and "다시 시도해도 같습니다" in body["error"]


def test_한도_초과는_한_번_더_시도하고_풀리면_성공한다():
    seq = [_err("020"), _Resp(_zip_bytes(), "application/zip")]
    with patch.object(dc, "_retry", side_effect=seq) as m:
        assert dc._fetch_document_zip("20260101000002", "k") is not None
    assert m.call_count == 2
    assert dc.document_fetch_reason("20260101000002") is None   # 성공하면 지운다


def test_한도_초과가_계속되면_다시_하라고_말한다():
    with patch.object(dc, "_retry", return_value=_err("020")):
        assert dc._fetch_document_zip("20260101000003", "k") is None
    st, body = fetch_failed("20260101000003", "기본")
    assert st == 502 and body["retryable"] is True and "한도" in body["error"] and "잠시 후 다시" in body["error"]


def test_시간_초과를_따로_말한다():
    with patch.object(dc, "_retry", side_effect=requests.exceptions.Timeout()):
        assert dc._fetch_document_zip("20260101000004", "k") is None
    assert dc.document_fetch_reason("20260101000004")["code"] == "timeout"


def test_이유를_모르면_옛_문구와_다시_시도_가능():
    st, body = fetch_failed("20269999999999", "기본 문구")
    assert st == 502 and body == {"error": "기본 문구", "reason": "unknown", "retryable": True}


def test_원문_함수_셋이_이유를_싣는다():
    for f in ("doc", "grep", "control"):
        src = (ROOT / "tool_server" / f"{f}.py").read_text(encoding="utf-8")
        assert "return fetch_failed(rcept_no," in src and 'return 502, {"error": _' not in src, f


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
@pytest.mark.parametrize("first,expect_calls", [
    ({"status": 502, "body": {"error": "한도", "retryable": True}}, 2),
    ({"status": 404, "body": {"error": "파일 없음", "retryable": False}}, 1),
    ({"status": 502, "body": {"error": "파일 없음", "retryable": False}}, 1),
])
def test_보고서_페이지는_일시_실패만_한_번_더_부른다(first, expect_calls):
    report = (ROOT / "docs" / "tool" / "report.html").read_text(encoding="utf-8")
    i = report.index("async function docApi(")
    depth, j = 0, report.index("{", i)
    while True:
        depth += report[j] == "{"; depth -= report[j] == "}"; j += 1
        if depth == 0:
            break
    fn = report[i:j]
    code = f"""
const RELAY = ""; const key = () => "k"; const sleep = () => Promise.resolve();
let calls = 0; const first = {json.dumps(first, ensure_ascii=False)};
globalThis.fetch = async () => {{ calls++; const ok = calls > 1;
  return {{ ok, status: ok ? 200 : first.status, json: async () => ok ? {{ fine: 1 }} : first.body }}; }};
{fn}
docApi("grep", {{ rcept_no: "1" }}, "실패").then(j => console.log(JSON.stringify({{ calls, j }})), e => console.log(JSON.stringify({{ calls, err: e.message }})));
"""
    out = json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)
    assert out["calls"] == expect_calls
    if expect_calls == 1:
        assert out["err"] == first["body"]["error"]
