#!/usr/bin/env python3
"""저녁판 두 갈래(2026-12-08) — 채권 갈래와 투자+AI 갈래의 나눔 · 묶기 · 점수 · 판 · 검사 · 상태.

  갈래      채널의 track 칸이 정본. 없으면 거시 애널 셋(R.TRACK_BOND_ANALYSTS)과 채권 그룹은 bond, 나머지는 invest_ai
  채권 갈래  규칙 · 사전 · 기준 · 꼭 볼 것 · 나머지 · AI 요약 그대로 — 바뀐 것은 채널 묶음뿐(투자+AI 채널의 글을 처음부터 숨긴 것과 같다)
  투자+AI   같은 규칙으로 따로 묶고 채권 전제 없는 기준(R.TH_INVEST)으로 거른다. 꼭 볼 것은 없다. 비어도 판은 나간다
  옛 기록   invest 칸 · inv_topics가 없는 점수 자료 · 상태도 그대로 읽는다

글은 fixtures.py의 지어낸 글이다. 실행:  python -m unittest discover -s scripts/evening   (저장소 루트에서)
"""
import copy
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import digest_build as B
import digest_check as C
import digest_cluster as DC
import digest_rules as R
import digest_schema as S
import digest_score as DS
import fixtures as F

ROOT = os.path.dirname(os.path.dirname(HERE))
TI = R.TH_INVEST


def invest_handles(sources=None):
    return {c["handle"] for c in (sources or F.sources())["channels"] if R.track_of(c) == "invest_ai"}


def scored(clusters):
    return DS.score_doc(clusters, F.calendar(), F.korea(), F.state())


def with_track(status, sources, ch, track):
    """수집 상태와 출처 목록에서 채널 하나의 track 칸을 바꾼 사본."""
    status, sources = copy.deepcopy(status), copy.deepcopy(sources)
    for c in status["channels"]:
        if c["ch"] == ch:
            c["track"] = track
    for c in sources["channels"]:
        if c["handle"] == ch:
            c["track"] = track
    return status, sources


class TrackOfTest(unittest.TestCase):
    def test_without_the_track_field(self):
        self.assertEqual(R.track_of({"handle": "fxbond1", "group": "bond"}), "bond")
        for h in R.TRACK_BOND_ANALYSTS:
            self.assertEqual(R.track_of({"handle": h, "group": "analyst"}), "bond", h)
            self.assertEqual(R.track_of({"ch": h, "group": "analyst"}), "bond", h)          # 수집 상태의 줄(ch)도 같다
        self.assertEqual(R.track_of({"handle": "fxanal1", "group": "analyst"}), "invest_ai")
        self.assertEqual(R.track_of({"handle": "fxpers1", "group": "personal"}), "invest_ai")

    def test_the_track_field_wins(self):
        self.assertEqual(R.track_of({"handle": "fxanal1", "group": "analyst", "track": "bond"}), "bond")
        self.assertEqual(R.track_of({"handle": "lim_econ", "group": "analyst", "track": "invest_ai"}), "invest_ai")
        self.assertEqual(R.track_of({"handle": "fxbond1", "group": "bond", "track": "invest_ai"}), "invest_ai")

    def test_sources_and_status_take_the_field_and_refuse_other_values(self):
        status, sources = with_track(F.collect_status(), F.sources(), "fxanal1", "bond")
        S.validate_sources(sources)
        S.validate_collect_status(status)
        bad = copy.deepcopy(sources)
        bad["channels"][0]["track"] = "equity"
        with self.assertRaises(ValueError):
            S.validate_sources(bad)

    def test_the_real_list_splits_as_decided(self):
        src = S.read_json(os.path.join(ROOT, "data", "sources.json"))
        tracks = {c["handle"]: R.track_of(c) for c in src["channels"] if c["role"] != "off"}
        for h in R.TRACK_BOND_ANALYSTS:
            self.assertEqual(tracks.get(h), "bond", h)
        for c in src["channels"]:
            if c["group"] == "bond" and "track" not in c:
                self.assertEqual(tracks.get(c["handle"], "bond"), "bond")
        self.assertIn("invest_ai", tracks.values())


class SplitTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.status = F.posts_doc(), F.collect_status()
        cls.split = DC.split_tracks(cls.doc, cls.status)

    def test_each_post_goes_to_one_track(self):
        inv = invest_handles()
        bond_chs = {m["ch"] for c in self.split["clusters"] for m in c["members"]}
        inv_chs = {m["ch"] for c in self.split["invest"]["clusters"] for m in c["members"]}
        self.assertFalse(bond_chs & inv)
        self.assertLessEqual(inv_chs, inv)
        self.assertEqual(self.split["stats"]["posts"] + self.split["invest"]["stats"]["posts"], len(self.doc["posts"]))
        S.validate_clusters_doc(self.split)

    def test_the_bond_track_is_the_old_run_with_invest_channels_hidden(self):
        old = DC.cluster_posts(self.doc, self.status, hidden=invest_handles())
        self.assertEqual({k: v for k, v in self.split.items() if k != "invest"}, old)

    def test_a_track_field_moves_a_channel(self):
        status, sources = with_track(self.status, F.sources(), "fxanal1", "bond")
        split = DC.split_tracks(self.doc, status)
        self.assertIn("fxanal1", {m["ch"] for c in split["clusters"] for m in c["members"]})
        self.assertNotIn("fxanal1", {m["ch"] for c in split["invest"]["clusters"] for m in c["members"]})
        old = DC.cluster_posts(self.doc, status, hidden=invest_handles(sources))
        self.assertEqual({k: v for k, v in split.items() if k != "invest"}, old)

    def test_hidden_channels_stay_out_of_both(self):
        split = DC.split_tracks(self.doc, self.status, hidden=("fxanal4", "fxbond1"))
        every = {m["ch"] for part in (split, split["invest"]) for c in part["clusters"] for m in c["members"]}
        self.assertFalse(every & {"fxanal4", "fxbond1"})


class InvestScoreTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = scored(DC.split_tracks(F.posts_doc(), F.collect_status()))

    def test_the_gate_has_no_bond_premise(self):
        inv = self.s["invest"]["clusters"]
        self.assertTrue(inv)
        for c in inv:
            chans = {m["ch"] for m in DS.counted(c)}
            ok = len(chans) >= TI["gate_sources"] and c["score"]["total"] >= TI["gate_s"]
            self.assertEqual(c["pick"], "rest" if ok else "none", c["seed"])
            self.assertEqual((c["score"]["X"], c["score"]["M"], c["score"]["Y"], c["why"], c["rank"]), (0, 0, 0, [], None))
            self.assertEqual(c["score"]["C"], DS.c_score(c, TI["w"]))
        self.assertTrue(any(c["pick"] == "rest" for c in inv))
        self.assertTrue(any(c["pick"] == "none" for c in inv))
        S.validate_scored_doc(self.s)

    def test_one_channel_or_a_forward_only_join_does_not_pass(self):
        self.assertEqual(TI["w"]["bond"], 0.0)
        self.assertGreaterEqual(TI["gate_s"], 1.0 + 0.25 + 0.01)                 # 한 곳 + 전달 한 곳은 못 넘는다
        self.assertLessEqual(TI["gate_s"], 1.0 + 0.5)                            # 같은 그룹 두 곳이 직접 쓰면 넘는다

    def test_a_must_pick_in_the_invest_part_is_refused(self):
        bad = copy.deepcopy(self.s)
        next(c for c in bad["invest"]["clusters"] if c["pick"] == "rest")["pick"] = "must"
        with self.assertRaises(ValueError):
            S.validate_scored_doc(bad)

    def test_old_scored_docs_without_the_part_still_read(self):
        old = scored(DC.cluster_posts(F.posts_doc(), F.collect_status(), hidden=invest_handles()))
        self.assertNotIn("invest", old)
        S.validate_scored_doc(old)


class InvestBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.status, cls.src = F.collect_status(), F.sources()
        cls.new = scored(DC.split_tracks(F.posts_doc(), cls.status))
        cls.old = scored(DC.cluster_posts(F.posts_doc(), cls.status, hidden=invest_handles()))

    def build(self, s):
        return B.edition(s, self.status, self.src, F.overrides())[0]

    def test_the_bond_side_of_the_edition_is_the_old_one(self):
        new, old = self.build(self.new), self.build(self.old)
        self.assertNotIn("invest_ai", old)
        self.assertEqual({k: v for k, v in new.items() if k != "invest_ai"}, old)
        inv = new["invest_ai"]
        self.assertEqual(inv["bundles"], sorted(inv["bundles"], key=lambda x: -x["s"]))
        self.assertLessEqual(len(inv["bundles"]), TI["bundles_max"])
        self.assertTrue(all(ln["ch"] in invest_handles() for x in inv["bundles"] for ln in x["links"]))
        self.assertEqual(C.check_edition(new, self.src), [])

    def test_the_invest_part_is_trimmed_first(self):
        old = self.build(self.old)
        room = len(S.dump(old).encode("utf-8")) + 600                            # 묶음 하나쯤 들어갈 자리
        with mock.patch.object(C, "EDITION_BYTES", room):
            new = self.build(self.new)
        self.assertEqual({k: v for k, v in new.items() if k != "invest_ai"}, old)
        full = self.build(self.new)["invest_ai"]
        self.assertLess(len(new["invest_ai"]["bundles"]), len(full["bundles"]))
        self.assertEqual(new["invest_ai"]["truncated"], len(full["bundles"]) - len(new["invest_ai"]["bundles"]))
        S.validate_digest(new, self.src)

    def test_an_empty_invest_part_does_not_stop_the_edition(self):
        s = copy.deepcopy(self.new)
        for c in s["invest"]["clusters"]:
            c.update(pick="none", gate={"pass": False, "fails": ["sources"]})
        d = self.build(s)
        self.assertEqual(d["invest_ai"]["bundles"], [])
        self.assertEqual(C.check_edition(d, self.src), [])
        self.assertEqual({k: v for k, v in d.items() if k != "invest_ai"}, self.build(self.old))

    def test_links_from_the_bond_track_are_refused(self):
        d = self.build(self.new)
        ln = d["invest_ai"]["bundles"][0]["links"][0]
        ln.update(ch="fxbond1", url="https://t.me/fxbond1/501")
        self.assertTrue(C.check_edition(d, self.src))

    def test_state_keeps_invest_topics_and_reads_old_state(self):
        old_state = F.state()                                                    # 갈래를 나누기 전의 상태 — inv_topics가 없다
        self.assertNotIn("inv_topics", old_state["base"] or {})
        S.validate_state(old_state)
        code, files, _ = B.assemble(self.new, self.status, old_state, F.index(), F.overrides(), self.src, F.calendar())
        self.assertEqual(code, 0)
        state = files["digest_state.json"]
        S.validate_state(state)
        snap, d = state["edition"], files["digest.json"]
        self.assertEqual(len(snap["inv_topics"]), len({x["terms"][0] for x in d["invest_ai"]["bundles"] if R.comparable(x["terms"][0])}))
        self.assertTrue(snap["inv_seen"])
        self.assertEqual(snap["topics"], B._topics(d))                           # 채권 갈래의 topics는 그대로


if __name__ == "__main__":
    unittest.main()
