#!/usr/bin/env python3
"""저녁판 화면 테스트 — '투자+AI' 갈래 절(2026-12-08).

  있을 때    판에 invest_ai 칸이 있으면 절이 나온다. AI 키워드가 있으면 키워드 → 짧은 요약('AI 키워드' 표시) → 원문 링크(채널 이름) 순서
  키워드 없음 picks에 키워드가 없거나(모델 실패 · 다른 날의 파일) 모두 걸러지면 '키워드 없음'과 규칙이 묶은 링크 묶음만
  비었을 때  묶음도 없으면 '키워드 없음 — …묶음도 없습니다'
  없을 때    갈래를 나누기 전의 판(invest_ai 칸 없음)은 절째 없고 채권 화면은 글자 하나 다르지 않다
  링크       출처 목록의 투자+AI 갈래 채널 · 숨기지 않은 채널의 글만. 링크가 하나도 안 남은 키워드는 요약도 그리지 않는다

도구는 test_evening_site.py의 것을 쓴다. 키워드와 요약은 지어낸 것이다(fixtures.KW_FACTS).
실행:  python -m unittest discover -s scripts/evening   (저장소 루트에서). node가 없으면 그려 보는 테스트는 건너뛴다.
"""
import copy
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import digest_rules as R
import fixtures as F
from test_evening_site import JS, NODE, Screen, blob, calls, draws, flat, posts, rules_block, site
from test_evening_site_more import order

TITLE = "애널·개인 채널 — 키워드 · 짧은 요약 · 원문"
NOTE = "키워드와 요약은 AI(Claude)가 이 채널들의 글을 읽고 뽑은 것이라 틀릴 수 있습니다"
NO_KW = "키워드 없음 — 아래 링크 묶음만 보여 줍니다."
EMPTY = "키워드 없음 — 이번 판에는 두 곳 이상이 함께 다룬 글 묶음도 없습니다."
KW1, SUM1 = F.KW_FACTS[0][0], F.KW_FACTS[0][1]
GLOSS = "이 판에 나온 낱말 가운데"                                           # 낱말 풀이 절 머리의 설명 — 투자+AI 절 바로 뒤


def sec(frame):
    """화면 글자 가운데 투자+AI 절만(절 머리 ~ 낱말 풀이 앞). 절이 없으면 빈 글자."""
    text = frame["text"]
    if TITLE not in text:
        return ""
    return text.split(TITLE, 1)[1].split(GLOSS, 1)[0]


def bond(frame):
    """채권 쪽 절들의 글자(판 머리 ~ 참고 링크) — 투자+AI 절 머리나 낱말 풀이 절 머리 앞까지."""
    text = flat(frame["text"])
    cut = flat("투자+AI" + TITLE) if TITLE in frame["text"] else flat("낱말 풀이" + GLOSS)
    return text.split(cut, 1)[0]


def label(ch):
    return next(c["label"] for c in F.sources()["channels"] if c["handle"] == ch)


class InvestRulesTest(unittest.TestCase):
    def test_numbers_match_the_rules(self):
        rules, ti = rules_block(), R.TH_INVEST
        self.assertEqual(rules["track_bond_analysts"], list(R.TRACK_BOND_ANALYSTS))
        for key in ("kw_max", "kw_chars", "kw_src_max", "kw_posts_max", "kw_post_chars"):
            self.assertEqual(rules[key], ti[key], key)
        self.assertEqual(rules["kw_summary_chars"], R.TH["kw_summary_chars"])
        self.assertEqual((rules["invest_bundles_max"], rules["invest_links_max"]), (ti["bundles_max"], ti["links_max"]))
        self.assertIn("investSection", JS)


@unittest.skipUnless(NODE, "node가 없다")
class InvestGuardTest(unittest.TestCase):
    def test_keyword_guard(self):
        good = ["CPI", "Capex 가이던스", "AI", "HBM4", "가" * R.TH_INVEST["kw_chars"]]
        bad = ["가" * (R.TH_INVEST["kw_chars"] + 1), " CPI", "CPI ", "a  b", "t.me/x", "<b>", "", None, 3]
        self.assertEqual(calls("kwText", *good, *bad), good + [None] * len(bad))

    def test_summary_guard(self):
        good = [SUM1, "가" * (R.TH["kw_summary_chars"] - 2) + "다."]
        bad = ["가" * (R.TH["kw_summary_chars"] - 1) + "다.", "두 문장이다. 또 있다.", SUM1[:-1], SUM1 + " example.org", " " + SUM1, None]
        self.assertEqual(calls("kwSummary", *good, *bad), good + [None] * len(bad))

    def test_track_agrees_with_the_python_rule(self):
        chans = [{"handle": "fxbond1", "group": "bond"}, {"handle": "lim_econ", "group": "analyst"},
                 {"handle": "fxanal1", "group": "analyst"}, {"handle": "fxpers1", "group": "personal"},
                 {"handle": "fxanal1", "group": "analyst", "track": "bond"}, {"handle": "fxbond1", "group": "bond", "track": "invest_ai"}]
        self.assertEqual(calls("trackOf", *[(c,) for c in chans]), [R.track_of(c) for c in chans])


@unittest.skipUnless(NODE, "node가 없다")
class InvestDrawTest(Screen):
    @classmethod
    def setUpClass(cls):
        inv, kw = F.digest_invest(), F.picks_invest()
        empty = copy.deepcopy(inv)
        empty["invest_ai"]["bundles"] = []
        bond_src = F.picks_invest(((KW1, SUM1, [["fxbond1", 501]]),) + F.KW_FACTS[1:])
        bad_sum = F.picks_invest(((KW1, SUM1 + " example.org", F.KW_FACTS[0][2]),) + F.KW_FACTS[1:])
        other_day = {**kw, "date": "2026-10-07"}
        cls.on, cls.no_kw, cls.empty, cls.old, cls.old_kw, cls.plain, cls.half, cls.gone, cls.bond_src, cls.bad_sum, cls.other_day = draws(
            site(digest=inv, picks=kw), site(digest=inv), site(digest=empty), site(picks=F.picks()), site(picks=kw), site(),
            site(digest=inv, picks=kw, overrides=F.overrides(hide_channels=["fxanal4"])),
            site(digest=inv, picks=kw, overrides=F.overrides(hide_channels=["fxanal4", "fxpers4"])),
            site(digest=inv, picks=bond_src), site(digest=inv, picks=bad_sum), site(digest=inv, picks=other_day))

    def test_keyword_then_summary_then_links_after_the_bond_sections(self):
        self.shows(self.on, "투자+AI", TITLE, NOTE, "AI 키워드", KW1, SUM1, "링크 묶음")
        at = order(self.on, "참고 링크", TITLE)
        self.assertEqual(at, sorted(at))                                         # 채권 쪽 절들 뒤
        part = {"text": sec(self.on)}
        at = order(part, KW1, SUM1, label("fxanal4"), label("fxpers4"), F.KW_FACTS[1][0], F.KW_FACTS[1][1], "링크 묶음")
        self.assertEqual(at, sorted(at))                                         # 키워드 → 요약 → 링크(채널 이름), 그다음 링크 묶음
        self.assertIn("https://t.me/fxanal4/905", posts(self.on))
        self.assertEqual(F.leaks(blob(self.on)), [])
        for attr in self.on["attrs"]:
            self.assertNotIn(SUM1[:8], attr)                                     # 요약은 속성에 들어가지 않는다

    def test_no_keywords_shows_the_bundles_only(self):
        self.shows(self.no_kw, "투자+AI", NO_KW, "링크 묶음 2개")
        self.assertNotIn(SUM1, sec(self.no_kw))
        self.assertNotIn("AI 키워드", sec(self.no_kw))
        self.assertIn("https://t.me/fxanal4/905", posts(self.no_kw))
        self.shows(self.empty, EMPTY)
        self.lacks(self.empty, "링크 묶음")

    def test_an_edition_without_the_block_is_drawn_as_before(self):
        self.assertEqual(sec(self.old), "")
        self.lacks(self.old, NO_KW)
        self.assertEqual(self.old["text"], self.old_kw["text"])                 # 키워드가 있어도 판에 칸이 없으면 그리지 않는다
        # 채권 쪽 절(판 머리 ~ 참고 링크)은 글자 하나 다르지 않다 — 투자+AI 절은 그 뒤에 붙기만 한다. 낱말 풀이는 두 갈래가 함께 쓰는
        # 절이라 투자+AI 묶음의 낱말만큼 늘 수 있다
        self.assertEqual(bond(self.on), bond(self.old))
        self.assertEqual(bond(self.no_kw), bond(self.plain))
        self.assertEqual(bond(self.empty), bond(self.plain))

    def test_links_follow_the_hide_list_and_the_track(self):
        self.assertIn(SUM1, sec(self.half))                                      # 근거 하나가 남으면 키워드는 남는다
        self.assertNotIn("https://t.me/fxanal4/905", posts(self.half))
        self.assertIn(label("fxpers4"), sec(self.half))
        self.assertNotIn(KW1, sec(self.gone))                                    # 하나도 안 남으면 요약도 없다
        self.assertNotIn(SUM1, sec(self.gone))
        self.assertIn(F.KW_FACTS[1][1], sec(self.gone))
        self.assertNotIn(SUM1, sec(self.bond_src))                               # 채권 갈래 채널의 글은 근거로 그리지 않는다
        self.assertNotIn("https://t.me/fxbond1/501", sec(self.bond_src))
        self.assertNotIn(SUM1[:10], sec(self.bad_sum))                           # 꼴이 어긋난 키워드는 그것만 빠진다
        self.assertIn(F.KW_FACTS[1][1], sec(self.bad_sum))
        self.assertNotIn(SUM1, sec(self.other_day))                              # 다른 날의 파일은 읽지 않는다
        self.shows(self.other_day, NO_KW)


if __name__ == "__main__":
    unittest.main()
