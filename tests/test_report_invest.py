"""보고서 페이지 — 투자 유치(외부 자금 유입) 유형과 목적 질의 (2026-12-03).

CB만 보던 것을 「회사가 남의 돈을 받아 오는 공시 전부」로 넓혔다 — 전환사채·신주인수권부사채·
교환사채·유상증자·자기주식 처분·최대주주 지분 양수도. 형태마다 「왜 이 방식·이 투자자·이 조건인가」를
묻는 질문 틀을 붙이고, DART 결정 응답의 자금조달 목적(fdpp_*) 칸을 사실로 옮긴다.
제목 예시는 1년 코퍼스(signal_titles_365d.json)에 실제로 있는 표기다.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REPORT = (ROOT / "docs" / "tool" / "report.html").read_text(encoding="utf-8")
node = pytest.mark.skipif(not shutil.which("node"), reason="node 없음")


def _cut(name: str) -> str:
    for head in (f"function {name}(", f"const {name} = "):
        if head in REPORT:
            i = REPORT.index(head)
            break
    else:
        raise AssertionError(name)
    if head.startswith("const"):
        line = REPORT[i:REPORT.index("\n", i)]
        if line.count("{") == line.count("}") and line.count("[") == line.count("]"):
            return line
    opener = "[" if head.startswith("const") and REPORT[i + len(head)] == "[" else "{"
    closer = "]" if opener == "[" else "}"
    depth, j = 0, REPORT.index(opener, i)
    while True:
        depth += REPORT[j] == opener
        depth -= REPORT[j] == closer
        j += 1
        if depth == 0:
            return REPORT[i:j] + ";"


BASE = ["squash", "toNum", "eok", "fmtDe", "refixFloor", "cbState", "FDPP", "INVEST_KINDS", "investKinds", "investRows"]


def _run(expr, names=BASE):
    code = "\n".join(_cut(n) for n in names) + f"\nconsole.log(JSON.stringify({expr}));"
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


@node
def test_투자_유치_제목을_형태로_가른다():
    titles = {
        "주요사항보고서(전환사채권발행결정)": ["cb"],
        "주요사항보고서(신주인수권부사채권발행결정)": ["bw"],
        "주요사항보고서(교환사채권발행결정)": ["eb"],
        "주요사항보고서(유상증자결정)": ["rights"],
        "유상증자결정": ["rights"],
        "주요사항보고서(자기주식처분결정)": ["treasury"],
        "최대주주변경을수반하는주식양수도계약체결": ["sale"],
        "기타주요경영사항              (제6회차 전환사채권 발행결정 철회)": ["cb"],
        # 이 회사가 돈을 받은 게 아니다 · 정정은 「자금조달 결정 정정」 규칙이 맡는다
        "유상증자결정(종속회사의주요경영사항)": [],
        "주요사항보고서(전환사채권발행결정)(자회사의 주요경영사항)": [],
        "[기재정정]주요사항보고서(전환사채권발행결정)": [],
        "정정명령부과( 2025.10.20. 제출 주요사항보고서(교환사채권 발행결정) )": [],
        "사업보고서 (2025.12)": [],
    }
    got = _run(f"{json.dumps(list(titles), ensure_ascii=False)}.map(investKinds)")
    assert dict(zip(titles, got)) == titles


@node
def test_결정_응답을_한_표로_최신순_정리하고_목적_금액을_옮긴다():
    D = {
        "docs": [], "deep": [],
        "cb": [{"rcept_no": "20260301000001", "bd_tm": "7", "bd_fta": "3,000,000,000", "cv_prc": "1,000",
                "act_mktprcfl_cvprc_lwtrsprc": "700", "bdis_mthn": "사모", "fdpp_op": "2,000,000,000",
                "fdpp_ocsa": "1,000,000,000", "fdpp_fclt": "-"}],
        "bw": [{"rcept_no": "20260501000002", "bd_tm": "3", "bd_fta": "1,000,000,000", "ex_prc": "2,500",
                "bdis_mthn": "사모", "fdpp_dtrp": "1,000,000,000"}],
        "eb": [],
        "piic": [{"rcept_no": "20260601000003", "nstk_ostk_cnt": "1,000,000", "nstk_estk_cnt": "200,000",
                  "ic_mthn": "제3자배정증자", "fdpp_op": "500,000,000", "fdpp_etc": "-"}],
        "tsd": [{"rcept_no": "20260101000004", "dppln_prc_ostk": "300,000,000", "dp_m_otc": "100,000",
                 "dpstk_prc_ostk": "3,000", "dp_pp": "전략적 제휴"}],
    }
    rows = _run(f"investRows({json.dumps(D, ensure_ascii=False)})")
    assert [r["kind"] for r in rows] == ["유상증자", "신주인수권부사채(BW)", "전환사채(CB)", "자기주식 처분"]
    piic, bw, cb, tsd = rows
    # 유상증자는 금액 칸이 없어 목적 합계를 쓰고 그 사실을 적는다
    assert piic["amt"] == 500_000_000 and piic["amtNote"] == "자금조달 목적 합계"
    assert "기타주식(우선주 등) 200,000주" in piic["price"] and piic["method"] == "제3자배정증자"
    assert cb["purposes"] == [["운영자금", 2_000_000_000], ["타법인 증권 취득자금", 1_000_000_000]]
    assert "최저조정가액 700원 (70.00%)" in cb["price"]
    assert bw["purposes"] == [["채무상환자금", 1_000_000_000]]
    assert tsd["amt"] == 300_000_000 and tsd["method"] == "장외 100,000주" and tsd["note"] == "처분목적: 전략적 제휴"


def test_목적_칸에서_나오는_질문은_DART_목적_라벨과_맞는다():
    """INVEST_PURPOSE_QS의 키가 FDPP 라벨과 어긋나면 질문이 조용히 붙지 않는다."""
    fdpp = re.findall(r'\["fdpp_\w+", "([^"]+)"\]', _cut("FDPP"))
    start = REPORT.index("const INVEST_PURPOSE_QS")
    keys = re.findall(r'^\s+"([^"]+)": \[', REPORT[start:REPORT.index("};", start)], re.M)
    assert keys and set(keys) <= set(fdpp)


def test_질문_틀은_판정하지_않는다():
    start, end = REPORT.index("const INVEST_KINDS"), REPORT.index("const RULES = [")
    block = REPORT[start:end] + REPORT[REPORT.index('{ id: "invest"'):REPORT.index("const RULE =")]
    for w in ("위험", "의심", "불법", "편법", "작전", "부당"):
        assert w not in block, w


def test_후보_발굴에서_투자_유치는_기본으로_끈다():
    """자기주식 처분·유상증자는 1년 1,600건이 넘는다 — 켜 두면 후보 목록이 그것으로 덮인다."""
    assert '["control", "mezz", "invest"].includes(r.id) ? "" : "checked"' in REPORT


@pytest.mark.parametrize("path", ["api/[endpoint].js", "relay/worker.js", "scripts/dev_relay.py"])
def test_결정_엔드포인트가_세_릴레이에_모두_있다(path):
    src = (ROOT / path).read_text(encoding="utf-8")
    for ep in ("piicDecsn.json", "tsstkDpDecsn.json", "bdwtIsDecsn.json", "exbdIsDecsn.json"):
        assert f'"{ep}"' in src, (path, ep)


def test_결정_공시는_캐시하지_않는다():
    js = (ROOT / "api" / "[endpoint].js").read_text(encoding="utf-8")
    block = js[js.index("const NO_CACHE_ENDPOINTS"):]
    block = block[:block.index("]);")]
    assert '"piicDecsn.json"' in block and '"tsstkDpDecsn.json"' in block


def test_진단_노트_묶음_세_곳에_실린다():
    assert REPORT.count("investRows(D)") >= 4
    assert "investBundleLine" in REPORT[REPORT.index("■ 투자 유치 결정"):][:400]
