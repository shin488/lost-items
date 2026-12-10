import unittest
from datetime import datetime, timedelta

from constants import DEFAULT_TENDENCIES, LOC_SIM_THRESHOLD
from predict import (
    get_default_tendencies,
    build_name_to_category,
    build_item_loc_graph,
    build_loc_sim_graph,
    unified_predict,
    name_match_score,
)


def make_record(name, location, category="その他", found_date="2026-11-20"):
    return {
        "id": "test-id",
        "name": name,
        "location": location,
        "category": category,
        "found_date": found_date,
        "resolved": False,
    }


class TestGetDefaultTendencies(unittest.TestCase):
    def test_known_item_returns_default_places(self):
        result = get_default_tendencies("財布")
        self.assertIsNotNone(result)
        expected = DEFAULT_TENDENCIES["財布"]
        self.assertEqual(len(result), len(expected))
        for (loc, weight, pct, top), exp_loc in zip(result, expected):
            self.assertEqual(loc, exp_loc)
            self.assertEqual(weight, 1)
            self.assertEqual(pct, 100 / len(expected))
            self.assertEqual(top, exp_loc == expected[0])

    def test_unknown_item_returns_none(self):
        self.assertIsNone(get_default_tendencies("存在しない物"))


class TestBuildNameToCategory(unittest.TestCase):
    def test_most_frequent_category_wins(self):
        records = [
            {"name": "ポケットカバン", "category": "カバン"},
            {"name": "ポケットカバン", "category": "カバン"},
            {"name": "ポケットカバン", "category": "財布"},
        ]
        self.assertEqual(build_name_to_category(records)["ポケットカバン"], "カバン")


class TestBuildItemLocGraph(unittest.TestCase):
    def test_builds_item_to_loc_and_loc_to_item(self):
        records = [make_record("財布", "机の上"), make_record("財布", "カバンの中")]
        item_to_loc, loc_to_item = build_item_loc_graph(records)
        self.assertEqual(dict(item_to_loc["財布"]), {"机の上": 1, "カバンの中": 1})
        self.assertEqual(dict(loc_to_item["机の上"]), {"財布": 1})


class TestBuildLocSimGraph(unittest.TestCase):
    def test_similar_locations_are_linked(self):
        records = [make_record("財布", "机の上"), make_record("財布", "ソファ")]
        graph = build_loc_sim_graph(records)
        self.assertIn("机の上", graph)
        self.assertIn("ソファ", graph["机の上"])
        self.assertGreaterEqual(graph["机の上"]["ソファ"], LOC_SIM_THRESHOLD)

    def test_disjoint_locations_are_not_linked(self):
        records = [make_record("財布", "机の上"), make_record("鍵", "ソファ")]
        graph = build_loc_sim_graph(records)
        self.assertNotIn("ソファ", graph.get("机の上", {}))


class TestUnifiedPredict(unittest.TestCase):
    def test_empty_query_returns_none(self):
        results, ctx = unified_predict("", [make_record("財布", "机の上")], None)
        self.assertIsNone(results)
        self.assertEqual(ctx, "")

    def test_no_records_falls_back_to_default_tendencies(self):
        results, ctx = unified_predict("財布", [], None)
        self.assertEqual(len(results), len(DEFAULT_TENDENCIES["財布"]))
        self.assertIn("一般的な傾向", ctx)

    def test_no_records_no_default_returns_empty(self):
        results, ctx = unified_predict("存在しない物", [], None)
        self.assertEqual(results, [])
        self.assertEqual(ctx, "")

    def test_unified_predict_uses_injected_fallback(self):
        fallback = [("車の中", 1, 100.0, True)]
        results, ctx = unified_predict("財布", [], None, fallback=fallback)
        self.assertEqual(results, [fallback[0]])
        self.assertIn("一般的な傾向", ctx)

    def test_unified_predict_multiple_seeds(self):
        records = [
            make_record("財布", "机の上", "財布"),
            make_record("財布ケース", "カバンの中", "財布"),
        ]
        results, ctx = unified_predict("財布", records, None)
        self.assertEqual(len(results), 2)
        self.assertIn("起点2", ctx)
        self.assertIn("直接一致", ctx)
        top_count = sum(1 for r in results if r[3])
        self.assertEqual(top_count, 1)

    def test_no_fuzzy_match_falls_back_to_default_tendencies(self):
        results, ctx = unified_predict("財布", [make_record("鍵", "玄関", "鍵")], None)
        self.assertEqual(len(results), len(DEFAULT_TENDENCIES["財布"]))
        self.assertIn("一般的な傾向", ctx)

    def test_single_record_direct_result(self):
        results, ctx = unified_predict("財布", [make_record("財布", "机の上", "財布")], None)
        self.assertEqual(len(results), 1)
        loc, weight, pct, top = results[0]
        self.assertEqual(loc, "机の上")
        self.assertEqual(pct, 100.0)
        self.assertTrue(top)
        self.assertIn("直接一致", ctx)

    def test_top_location_marked_once(self):
        records = [
            make_record("財布", "机の上", "財布"),
            make_record("財布", "カバンの中", "財布"),
        ]
        results, ctx = unified_predict("財布", records, None)
        self.assertEqual(len(results), 2)
        top_count = sum(1 for r in results if r[3])
        self.assertEqual(top_count, 1)
        pcts = [r[2] for r in results]
        self.assertEqual(pcts, sorted(pcts, reverse=True))

    def test_category_filter_is_applied(self):
        records = [
            make_record("財布", "机の上", "財布"),
            make_record("鍵", "玄関", "鍵"),
        ]
        results, ctx = unified_predict("財布", records, "財布")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0][0], "机の上")
        self.assertIn("直接一致", ctx)


class TestNameMatchScore(unittest.TestCase):
    def test_tiers(self):
        self.assertEqual(name_match_score("財布", "財布"), 3.0)          # 完全一致
        self.assertEqual(name_match_score("スマホ", "スマートフォン"), 2.5)  # 別名
        self.assertEqual(name_match_score("イヤホン", "イヤフォン"), 2.5)   # 別名
        self.assertEqual(name_match_score("財布", "財布ケース"), 2.0)     # 前方一致
        self.assertEqual(name_match_score("財布", "私の財布入れ"), 1.0)    # 部分一致
        self.assertEqual(name_match_score("財布", "鍵"), 0.0)
        self.assertEqual(name_match_score("", "財布"), 0.0)

    def test_typo_similarity_is_weak(self):
        s = name_match_score("スマートフォン", "スマフォン")
        self.assertGreater(s, 0.0)
        self.assertLess(s, 1.0)


class TestUnifiedPredictV2(unittest.TestCase):
    def test_alias_name_is_direct_seed(self):
        records = [make_record("スマートフォン", "寝室 > 布団 > 隙間")] * 2
        results, ctx = unified_predict("スマホ", records, None)
        self.assertEqual(results[0][0], "寝室 > 布団 > 隙間")
        self.assertTrue(results[0][3])
        self.assertIn("直接一致", ctx)

    def test_exact_match_dominates_substring_volume(self):
        # 完全一致の記録が少なくても、部分一致アイテムの大量記録より優先される
        records = (
            [make_record("財布", "カバンの中")] * 2
            + [make_record("財布ケース", "机の上")] * 6
        )
        results, _ctx = unified_predict("財布", records, None)
        self.assertEqual(results[0][0], "カバンの中")

    def test_hierarchical_backoff_aggregates_same_room(self):
        # スポット違いに分散しても同じ部屋に集中していれば、その部屋が上位に来る
        records = (
            [make_record("財布", "リビング > ソファ > 隙間")] * 2
            + [make_record("財布", "リビング > ソファ > クッションの下")] * 2
            + [make_record("財布", "キッチン > テーブル")] * 3
        )
        results, _ctx = unified_predict("財布", records, None)
        self.assertTrue(results[0][0].startswith("リビング"))

    def test_recency_recent_location_wins(self):
        now = datetime.now()
        old = (now - timedelta(days=200)).strftime("%Y-%m-%d %H:%M")
        recent = (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M")
        records = (
            [make_record("財布", "机の上", found_date=old)] * 5
            + [make_record("財布", "カバンの中", found_date=recent)]
        )
        results, _ctx = unified_predict("財布", records, None)
        self.assertEqual(results[0][0], "カバンの中")

    def test_floorplan_candidate_from_known_room(self):
        records = [make_record("財布", "リビング > テーブル")]
        floorplan = {"cells": [
            {"r": 0, "c": 0, "room": "リビング", "furniture": [
                {"name": "テーブル", "spots": []},
                {"name": "本棚", "spots": []},
            ]},
            {"r": 0, "c": 1, "room": "キッチン", "furniture": [
                {"name": "冷蔵庫", "spots": []},
            ]},
        ]}
        results, _ctx = unified_predict("財布", records, None, floorplan=floorplan)
        locs = [r[0] for r in results]
        # 既知の部屋（リビング）の未記録家具は候補に出る
        self.assertIn("リビング > 本棚", locs)
        # 記録の無い部屋の家具は出ない
        self.assertNotIn("キッチン > 冷蔵庫", locs)
        # 間取りを渡さなければ候補は増えない
        plain, _ = unified_predict("財布", records, None)
        self.assertNotIn("リビング > 本棚", [r[0] for r in plain])


if __name__ == "__main__":
    unittest.main()
