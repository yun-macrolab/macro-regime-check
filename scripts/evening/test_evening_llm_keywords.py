#!/usr/bin/env python3
"""저녁판 투자+AI 키워드(2026-12-08)의 실행 테스트 — 판의 invest_ai 칸이 있으면 키워드 모델(claude-sonnet-5-5)에 따로 한 번 묻는다.

  물음      투자+AI 갈래 채널의 창 안 글(전달 아님) · 채널은 번호로만 · 같은 격리 인자에 키워드 전용 시스템 글
  검사      근거 번호가 물음에 있는가(link) · 키워드가 근거 글에 있는가(kw) · 요약 문장의 여섯 검사(digest_picks.fact_code)
  실패      키워드 호출이 어디서 걸려도 판과 AI 요약은 그대로 나가고 invest_ai 칸만 코드와 함께 빈다
  칸 없음   판에 invest_ai 칸이 없으면(갈래를 나누기 전의 판) 묻지 않고 파일에도 칸이 없다

네트워크 · 모델 호출 · 실제 git이 없다 — 가짜 수신(Net) · 가짜 claude · 가짜 git으로 돈다. 글은 fixtures.py의 지어낸 글이다.
실행:  python -m unittest discover -s scripts/evening   (저장소 루트에서)
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import digest_picks as K
import digest_rules as R
import digest_schema as S
import evening_llm as L
import fixtures as F
from unittest import mock

from test_evening_llm import GOOD, MUST_ONLY, SHORT_OK, Claude, fx
from test_evening_llm_run import RunCase

KW_HEAD = L.KW_RULES[:40]
# 지어낸 답 — (키워드, 근거 글을 찾을 본문 토막들, 요약). 번호는 물음에서 그 토막이 든 글을 찾아 붙인다
CAPEX = ("Capex 가이던스", ["빅테크 Capex 가이던스", "설비투자 85조원, AI 회사채"], "빅테크 설비투자는 85조원으로 제시됐다.")
CPI = ("CPI", ["미 9월 CPI 3.1%", "CPI 3.1% 나왔네요"], "미국 9월 CPI는 3.1%로 나왔다.")


def setUpModule():
    global _SHORT
    _SHORT = mock.patch.dict(R.TH, {**SHORT_OK, **MUST_ONLY})
    _SHORT.start()


def tearDownModule():
    _SHORT.stop()


def numbered(prompt):
    """물음의 글 번호 → 본문."""
    body, out, n = prompt.split("시작>>>", 1)[1].split("<<<자료", 1)[0], {}, None
    for line in body.split("\n"):
        m = re.fullmatch(r"글 (\d+) \(채널 \d+\)", line)
        if m:
            n = int(m.group(1))
            out[n] = ""
        elif n and line.startswith("| "):
            out[n] += line[2:] + "\n"
    return out


class KwClaude(Claude):
    """키워드 물음(KW_RULES로 시작)에는 kw를 낸다 — [(키워드, 토막들, 요약)]이면 토막이 든 글 번호를 찾아 JSON으로, 글자면 그대로.
    kw_exit이면 키워드 호출만 그 종료 코드로 끝난다."""

    def __init__(self, *a, kw=(), kw_exit=0, **k):
        super().__init__(*a, **k)
        self.kw, self.kw_exit = kw, kw_exit

    def __call__(self, cmd, input=None, **k):
        text = (input or b"").decode("utf-8")
        if not text.startswith(KW_HEAD):
            return super().__call__(cmd, input=input, **k)
        save, code = self.answer, self.code
        if isinstance(self.kw, str):
            self.answer = self.kw
        else:
            posts = numbered(text)
            self.answer = json.dumps({"keywords": [
                {"kw": kw, "posts": [n for n, t in posts.items() if any(b in t for b in bits)], "summary": s} for kw, bits, s in self.kw]},
                ensure_ascii=False)
        self.code = self.kw_exit
        try:
            return super().__call__(cmd, input=input, **k)
        finally:
            self.answer, self.code = save, code

    def kw_calls(self):
        return [c for c in self.calls if c.text.startswith(KW_HEAD)]


class KeywordRunTest(RunCase):
    def setUp(self):
        super().setUp()
        S.write_json(os.path.join(self.data, "digest.json"), F.digest_invest())

    def test_keywords_that_pass_are_written_beside_the_items(self):
        code, out = self.go(claude=KwClaude(GOOD, kw=[CAPEX, CPI]))
        self.assertEqual(code, 0, out)
        d = K.validate_picks(self.doc(), fx("sources"))
        inv = d["invest_ai"]
        self.assertEqual((inv["code"], inv["model"], inv["board"]), ("ok", L.KW_MODEL, K.invest_board(F.digest_invest())))
        self.assertEqual([(x["kw"], x["summary"]) for x in inv["keywords"]], [(CAPEX[0], CAPEX[2]), (CPI[0], CPI[2])])
        self.assertTrue(all(x["n_ch"] == len({c for c, _ in x["src"]}) >= 2 for x in inv["keywords"]))
        self.assertEqual(sorted(inv["keywords"][0]["src"]), [["fxanal4", 905], ["fxpers4", 41]])     # 물음의 글 순서(최근 글부터)대로
        self.assertEqual(len(d["items"]), len(GOOD))                              # 채권 쪽 AI 요약은 그대로
        call = self.claude.kw_calls()
        self.assertEqual(len(call), 1)
        cmd = call[0].cmd
        self.assertEqual(cmd[cmd.index("--model") + 1], "claude-sonnet-5-5")
        self.assertIn(L.KW_SYSTEM, cmd)
        self.assertNotIn(L.ARGS[-1], cmd)                                        # 요약 호출의 시스템 글 대신
        for arg in L.ARGS[:-1]:
            self.assertIn(arg, cmd)                                              # 격리 인자는 요약 호출과 같다
        for ch in [c["handle"] for c in F.sources()["channels"]]:
            self.assertNotIn(ch, call[0].text)                                   # 채널은 번호로만
        self.assertNotIn("fxbond1", json.dumps(inv))
        self.assertIn(" kw=ok", self.logged())
        self.clean(self.logged(), out)

    def test_each_check_drops_only_its_own_keyword(self):
        bad = [("없는 낱말", CAPEX[1], "빅테크 설비투자는 85조원으로 제시됐다."),           # kw — 근거 글에 없다
               ("CPI", CPI[1], "미국 9월 CPI는 4.2%로 나왔다."),                          # number — 원문에 없는 숫자
               ("Capex 가이던스", [], CAPEX[2]),                                           # link — 근거가 없다
               ("관세", ["관세"], "관세 얘기가 나왔다. 두 문장이다.")]                     # shape — 한 문장이 아니다
        code, out = self.go(claude=KwClaude(GOOD, kw=bad + [CPI]))
        self.assertEqual(code, 0, out)
        inv = K.validate_picks(self.doc(), fx("sources"))["invest_ai"]
        self.assertEqual([x["kw"] for x in inv["keywords"]], ["CPI"])
        self.assertEqual({c: n for c, n in inv["dropped"].items() if n}, {"kw": 1, "number": 1, "link": 1, "shape": 1})
        self.assertIn("kwd_number=1", self.logged())

    def failed(self, claude, want=None):
        """키워드 호출이 걸린 날 — 판과 AI 요약 항목은 그대로 나가고 invest_ai 칸만 코드와 함께 빈다."""
        code, out = self.go(claude=claude)
        self.assertEqual(code, 0, out)
        d = K.validate_picks(self.doc(), fx("sources"))
        self.assertEqual(len(d["items"]), len(GOOD))
        inv = d["invest_ai"]
        self.assertEqual((inv["keywords"], inv["model"]), ([], None))
        self.assertNotIn(inv["code"], ("ok", "none", "skip"))
        if want:
            self.assertEqual(inv["code"], want)
        self.clean(self.logged(), out)

    def test_a_keyword_answer_that_is_not_json_keeps_the_edition(self):
        self.failed(KwClaude(GOOD, kw="키워드를 고르지 못했습니다"), "json")

    def test_a_keyword_answer_of_the_wrong_shape_keeps_the_edition(self):
        self.failed(KwClaude(GOOD, kw='{"keywords": 3}'), "json")

    def test_a_keyword_call_that_exits_badly_keeps_the_edition(self):
        self.failed(KwClaude(GOOD, kw=[CPI], kw_exit=1))

    def test_no_invest_posts_is_a_skip(self):
        hide = F.overrides(hide_channels=[c["handle"] for c in F.sources()["channels"] if R.track_of(c) == "invest_ai"])
        S.write_json(os.path.join(self.data, "digest_overrides.json"), hide)
        code, out = self.go(claude=KwClaude(GOOD, kw=[CPI]))
        self.assertEqual(code, 0, out)
        inv = self.doc()["invest_ai"]
        self.assertEqual((inv["code"], inv["keywords"]), ("skip", []))
        self.assertEqual(self.claude.kw_calls(), [])


class SkipEmptyRunTest(RunCase):
    """이 판의 수집에서 창 안 글이 0건이었던 투자+AI 채널은 키워드 받기에서 요청하지 않는다(data/digest_status.json — 같은 판일 때만,
    없거나 다른 판이거나 줄이 없으면 지금처럼 읽는다)."""

    def setUp(self):
        super().setUp()
        budget = mock.patch.dict(R.TH_INVEST, {"kw_requests": 40})              # 지어낸 목록은 투자+AI 채널이 16곳을 넘는다 — 요청 상한에 안 걸리게
        budget.start()
        self.addCleanup(budget.stop)
        S.write_json(os.path.join(self.data, "digest.json"), F.digest_invest())
        self.inv = sorted(c["handle"] for c in F.sources()["channels"] if R.track_of(c) == "invest_ai" and c["role"] != "off")

    def status(self, empty=(), edition=None, drop=()):
        st = F.status()
        st["channels"] = [{**c, "in_window": 0 if c["ch"] in empty else max(c["in_window"], 1),
                           **({"ok": False, "code": "http"} if c["ch"] in empty and c["ch"] == "fxpers6" else {})}
                          for c in st["channels"] if c["ch"] not in drop]
        if edition:
            st["edition"] = edition
        S.write_json(os.path.join(self.data, "digest_status.json"), st)

    def asked(self):
        """키워드 받기가 요청한 채널(요약 받기의 요청은 빼고 — 투자+AI 채널만 본다)."""
        return sorted({u.split("?")[0].rstrip("/").rsplit("/", 1)[-1] for u in self.net.calls} & set(self.inv))

    def run_kw(self):
        code, out = self.go(claude=KwClaude(GOOD, kw=[CPI]))
        self.assertEqual(code, 0, out)
        return self.logged()

    def test_a_channel_with_no_posts_is_not_requested(self):
        self.status(empty=("fxpers5", "fxpers6"))                                # fxpers6은 ok false 줄(창 안 0건)
        log = self.run_kw()
        self.assertEqual(self.asked(), [h for h in self.inv if h not in ("fxpers5", "fxpers6")])
        self.assertIn(" kw_skip=2", log)

    def test_a_missing_status_file_reads_every_channel(self):
        log = self.run_kw()
        self.assertEqual(self.asked(), self.inv)
        self.assertIn(" kw_skip=0", log)

    def test_another_editions_status_reads_every_channel(self):
        self.status(empty=("fxpers5",), edition="2026-10-07")
        log = self.run_kw()
        self.assertEqual(self.asked(), self.inv)
        self.assertIn(" kw_skip=0", log)

    def test_a_channel_missing_from_the_status_is_read(self):
        self.status(empty=("fxpers6",), drop=("fxpers5",))
        log = self.run_kw()
        self.assertIn("fxpers5", self.asked())
        self.assertNotIn("fxpers6", self.asked())
        self.assertIn(" kw_skip=1", log)


class NoBlockRunTest(RunCase):
    def test_an_edition_without_the_block_asks_nothing(self):
        code, out = self.go(claude=KwClaude(GOOD, kw=[CPI]))                    # fx("digest") — invest_ai 칸 없음
        self.assertEqual(code, 0, out)
        self.assertNotIn("invest_ai", self.doc())
        self.assertEqual(self.claude.kw_calls(), [])
        self.assertNotIn(" kw=", self.logged())


class KwCodeTest(unittest.TestCase):
    """키워드 하나의 검사 — 사유마다 한 건씩."""

    def setUp(self):
        texts = {(p["ch"], p["id"]): p["text"] for p in F.posts()}
        self.posts = [("fxanal4", 905, texts[("fxanal4", 905)]), ("fxpers4", 41, texts[("fxpers4", 41)]),
                      ("fxanal2", 77, texts[("fxanal2", 77)])]

    def code(self, kw="Capex 가이던스", posts=(1, 2), summary=CAPEX[2], **more):
        return K.kw_code({"kw": kw, "posts": list(posts), "summary": summary, **more}, self.posts, ("홍길동eve7",))

    def test_pass(self):
        self.assertEqual(self.code(), (None, {"kw": "Capex 가이던스", "summary": CAPEX[2], "src": [["fxanal4", 905], ["fxpers4", 41]],
                                              "n_ch": 2}))
        self.assertEqual(self.code(kw="capex  가이던스")[0], "kw")                # 겹친 칸
        self.assertIsNone(self.code(kw="capex 가이던스")[0])                       # 대소문자는 가리지 않고 본문에서 찾는다

    def test_each_reason(self):
        cases = {"link": [dict(posts=()), dict(posts=(4,)), dict(posts=(1, 1)), dict(posts=("1",))],
                 "kw": [dict(kw="반도체"), dict(kw="x" * (R.TH_INVEST["kw_chars"] + 1)), dict(kw="t.me/fxanal4"), dict(kw=" Capex")],
                 "number": [dict(summary="빅테크 설비투자는 95조원으로 제시됐다.")],
                 "shape": [dict(summary="가" * 130 + "다."), dict(extra=1)],
                 "none": [dict(summary=None)]}
        for want, rows in cases.items():
            for more in rows:
                with self.subTest(want=want, more=more):
                    self.assertEqual(self.code(**more), (want, None))

    def test_two_sentences_are_refused(self):
        self.assertIsNotNone(self.code(summary="빅테크 설비투자는 85조원이다. 숫자가 크다.")[0])

    def test_names_in_the_keyword_are_refused(self):
        posts = self.posts + [("fxanal2", 78, "홍길동EVE7 코멘트 정리")]
        self.assertEqual(K.kw_code({"kw": "홍길동EVE7", "posts": [4], "summary": "코멘트가 정리됐다."}, posts, ("홍길동eve7",))[0], "kw")


if __name__ == "__main__":
    unittest.main()
