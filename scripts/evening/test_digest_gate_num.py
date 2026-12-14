#!/usr/bin/env python3
"""저녁판 고르는 기준(2026-11-28) 테스트 — 꼭 볼 것의 숫자 경로, 그림자 기록(funnel.shadow), 나머지 표의 같은 점수 순서.

실행:  python -m unittest discover -s scripts/evening   (저장소 루트에서)
네트워크 불필요 — 묶음은 닫힌 값(낱말·숫자)으로 지어낸 것이고 채널은 fixtures.py의 가짜다.
"""
import copy
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import digest_build as B
import digest_rules as R
import digest_schema as S
import digest_score as SC
import fixtures as F
from test_digest_score import ANALS, BONDS, PERS, cluster, member, one, score, team

TH = R.TH


def same_num(term, v="3.1%", n=2):
    return [{"term": term, "result": None, "v": v, "n_ch": n}]


def with_num(chans, lead, term=None, first=1, **kw):
    """채널마다 글 하나씩 + 숫자 칸(두 곳이 같은 낱말 곁에 같은 숫자를 직접 썼다)."""
    ms = [member(ch, first + i, f"08 09:{i:02d}", lead=lead) for i, ch in enumerate(chans)]
    return cluster(*ms, nums=same_num(term or lead[0]), **kw)


class NumPathTest(unittest.TestCase):
    def test_both_thresholds_are_recorded(self):
        self.assertEqual((TH["gate_s"], TH["gate_num_s"]), (4.0, 4.0))                          # 2026-12-14: gate_s 5.0 → 4.0, 숫자 경로는 그대로
        self.assertLessEqual(TH["gate_num_s"], TH["gate_s"])                                    # 숫자 경로의 문턱이 더 높을 수는 없다

    def test_two_bond_channels_on_a_b_word_pass_with_or_without_a_shared_number(self):
        plain = one(team(BONDS[:2], ["미 PPI"]))
        self.assertEqual((plain["score"]["total"], plain["gate"]["pass"]), (4.0, True))         # 3.0 + 1.0 — 5.0 문턱에서 가장 많이 막힌 꼴
        got = one(with_num(BONDS[:2], ["미 PPI"]))
        self.assertEqual((got["score"]["total"], got["gate"]["pass"]), (4.0, True))
        self.assertIn(R.phrase("why_num", n=2), got["why"])                                     # 까닭 칩에 '같은 숫자 2곳'이 남는다
        # 숫자 경로 규칙 자체(문턱이 같아 판에는 드러나지 않는다 — 함수를 직접 부른다): 같은 숫자가 없으면 닫히고, 있으면 열린다
        self.assertFalse(SC.num_path(plain, plain["coverage"], 4.0, 0))
        self.assertTrue(SC.num_path(got, got["coverage"], 4.0, 0))
        self.assertFalse(SC.num_path(got, got["coverage"], TH["gate_num_s"] - 0.25, 0))         # 숫자 경로의 문턱 아래

    def test_bond_plus_another_group_with_a_shared_number(self):
        got = one(with_num(BONDS[:1] + PERS[:1], ["미 PPI"]))
        self.assertEqual((got["score"]["total"], got["gate"]["pass"]), (4.5, True))             # 2.0 + 0.5 + 1.0(X) + 1.0
        self.assertTrue(one(team(BONDS[:1] + PERS[:1], ["미 PPI"]))["gate"]["pass"])             # 4.0 문턱에서는 숫자 없이도 통과

    def test_no_bond_channel_no_path(self):
        got = one(with_num(ANALS[:3], ["미 PPI"]))
        self.assertEqual((got["score"]["total"], got["gate"]["fails"]), (3.0, ["score"]))       # 1.0 + 0.5 + 0.5 + 1.0
        self.assertEqual((got["coverage"]["bond"], bool(got["nums"])), (0, True))               # 애널만 · 같은 숫자는 있다
        self.assertFalse(SC.num_path(got, got["coverage"], 4.0, 0))                             # 채권 원천이 없으면 점수가 4.0이어도 닫힌다
        got = one(with_num(ANALS[:2] + PERS[:2], ["미 PPI"]))
        self.assertIn("score", got["gate"]["fails"])

    def test_below_the_lower_bar_still_fails(self):
        got = one(with_num(BONDS[:1] + ANALS[:1], ["관세"]))                                    # C급 낱말 — 숫자가 있어도 grade
        self.assertIn("grade", got["gate"]["fails"])
        with self.assertRaises(ValueError):                                                     # 한 채널 두 글은 두 곳이 아니다 —
            one(cluster(member("fxbond1", 1, lead=["미 PPI"]), member("fxbond1", 2, "08 09:01", lead=["미 PPI"]),  # 숫자 칸부터 계약 위반
                        nums=same_num("미 PPI")))

    def test_a_penalty_closes_the_path_but_not_the_lowered_gate(self):
        c = with_num(BONDS[:2] + PERS[:1], ["금통위"], keys=[S.key_of("k", "금통위|국내")])
        got = one(c, state=F.state())                                                           # 직전 판의 꼭 볼 것과 같은 열쇠
        self.assertEqual((got["score"]["P"], got["score"]["total"]), (TH["p_repeat"], 4.0))
        self.assertFalse(SC.num_path(got, got["coverage"], 4.0, got["score"]["P"]))              # 감점이 있으면 숫자 경로는 닫힌다
        self.assertTrue(SC.num_path(got, got["coverage"], 4.0, 0))
        self.assertTrue(got["gate"]["pass"])                                                    # 감점 뒤 4.0이면 내린 문턱(gate_s)으로 통과한다
        self.assertTrue(one(c)["gate"]["pass"])                                                  # 감점이 없으면 같은 묶음이 통과

    def test_number_path_candidates_rank_below_the_normal_ones(self):
        hi = team(BONDS[2:4] + ANALS[:1], ["유가"], first=30)                                   # 6.0
        lo = with_num(BONDS[:2], ["미 PPI"], first=10)                                          # 4.0 — 문턱에 딱 닿은 묶음
        got = score(hi, lo)["clusters"]
        picks = sorted((c["rank"], c["terms"][0]["term"]) for c in got if c["pick"] == "must")
        self.assertEqual(picks, [(1, "유가"), (2, "미 PPI")])


class ShadowTest(unittest.TestCase):
    def setUp(self):
        self.scored = score(team(BONDS[2:5] + ANALS[:1], ["유가"], first=30),            # 통과(7.0)
                            with_num(BONDS[:2], ["미 PPI"], first=10),                   # 통과(4.0) · 같은 숫자
                            team(BONDS[:2], ["ISM"], first=20),                          # 통과(4.0) — 5.0 문턱에서는 score 하나만 걸렸다
                            team(BONDS[:1] + PERS[:1], ["ECB"], first=40),               # 통과(4.5) · 채권 + 다른 그룹
                            team(ANALS[:3], ["미 CPI"], first=70),                       # score 하나만(3.0)
                            team(BONDS[:1], [], first=50),                               # 채권 단독, 낱말 없음 → 나머지 표
                            team(PERS[:1], ["미 PPI"], first=60))["clusters"]            # 개인 단독 → none

    def test_counts(self):
        sh = SC.shadow(self.scored)
        self.assertEqual(tuple(sh), S.SHADOW_KEYS)
        self.assertTrue(all(type(v) is int for v in sh.values()))
        # gate_s가 4.0이 된 뒤(2026-12-14): score 하나만 걸린 묶음은 모두 4.0 미만이라 near_s4 · near_s45는 0이고,
        # 숫자 경로의 문턱(gate_num_s 4.0)이 gate_s와 같아 num_path도 0이다
        want = {"only_score": 1, "near_s3": 1, "near_s4": 0, "near_s45": 0, "bond2_ab": 3, "bond2_ab_num": 1, "cross_ab": 2,
                "cross_ab_num": 0, "num_path": 0, "rest_noterm": 1}
        self.assertEqual({k: sh[k] for k in want}, want)
        self.assertEqual(sh["rest_pool"], sum(c["pick"] == "rest" for c in self.scored))
        self.assertEqual(sh["fail_group"], 1)                                            # 개인 단독

    def test_published_funnel_carries_it_and_the_schema_checks_it(self):
        d = copy.deepcopy(F.digest())
        sh = {k: 0 for k in S.SHADOW_KEYS}
        S.validate_digest({**d, "funnel": {**d["funnel"], "shadow": sh}})              # 칸이 있어도 없어도 된다
        S.validate_digest(d)
        bad = {"글자": {**sh, "rest_pool": "3"}, "모르는 칸": {**sh, "x": 1}, "칸 빠짐": {k: 0 for k in S.SHADOW_KEYS[1:]},
               "후보보다 많음": {**sh, "num_path": d["funnel"]["candidates"] + 1},
               "부분이 전체보다 큼": {**sh, "bond2_ab_num": 1}, "묶음보다 많음": {**sh, "rest_pool": d["funnel"]["clusters"] + 1}}
        for name, v in bad.items():
            with self.subTest(name), self.assertRaises(ValueError):
                S.validate_digest({**d, "funnel": {**d["funnel"], "shadow": v}})

    def test_build_writes_it(self):
        sc = F.scored_doc()
        d, _, _ = B.edition(sc, F.collect_status(), F.sources(), F.overrides())
        self.assertEqual(d["funnel"]["shadow"], SC.shadow(sc["clusters"]))
        self.assertEqual(d["funnel"]["shadow"]["num_path"] + sum(c["gate"]["pass"] and c["score"]["total"] >= TH["gate_s"]
                                                                 for c in sc["clusters"]), d["funnel"]["candidates"])
        S.validate_digest(d)


class RestOrderTest(unittest.TestCase):
    def test_same_score_puts_rows_with_words_first(self):
        def c(terms, at, pid):
            return {"pick": "rest", "terms": [{"term": t, "n_ch": 1} for t in terms], "score": {"total": 2.0},
                    "first_at": f"2026-10-08T{at}:00+09:00", "seed": {"ch": "fxbond1", "id": pid}}
        rows = [c([], "09:00", 1), c(["미 PPI"], "10:00", 2), c([], "08:00", 3), {**c([], "11:00", 4), "score": {"total": 2.5}}]
        _, rest = B._pick(rows, False)
        self.assertEqual([x["seed"]["id"] for x in rest], [4, 2, 3, 1])


if __name__ == "__main__":
    unittest.main()
