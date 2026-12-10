"""Cloudflare同期・フルバックアップ（統合・更新日時・削除控え）のロジックテスト。"""
import unittest

from mixins.sync import (
    SyncMixin,
    build_bundle,
    merge_record_lists,
    record_signature,
    stamp_updated,
)
import storage


class StampUpdatedTest(unittest.TestCase):
    def test_stamps_only_changed_and_new_records(self):
        r1 = {"id": "a", "name": "財布", "updated_at": "2026-01-01 00:00:00"}
        r2 = {"id": "b", "name": "鍵"}
        baseline = {"a": record_signature(r1)}
        new_baseline, tomb = stamp_updated([r1, r2], baseline, [], "2026-12-10 12:00:00")
        self.assertEqual(r1["updated_at"], "2026-01-01 00:00:00")  # 未変更はそのまま
        self.assertEqual(r2["updated_at"], "2026-12-10 12:00:00")  # 新規は付与
        self.assertEqual(tomb, [])
        # a を削除すると tombstone に入る
        _nb, tomb2 = stamp_updated([r2], new_baseline, tomb, "2026-12-10 13:00:00")
        self.assertIn("a", tomb2)


class MergeRecordsTest(unittest.TestCase):
    def test_union_newer_wins_and_tombstone_excluded(self):
        local = [
            {"id": "a", "name": "旧財布", "updated_at": "2026-12-01 00:00:00"},
            {"id": "b", "name": "鍵", "updated_at": "2026-12-01 00:00:00"},
        ]
        remote = [
            {"id": "a", "name": "新財布", "updated_at": "2026-12-05 00:00:00"},
            {"id": "c", "name": "傘", "updated_at": "2026-12-05 00:00:00"},
        ]
        merged = merge_record_lists(local, remote, ["b"])
        by_id = {r["id"]: r for r in merged}
        self.assertEqual(by_id["a"]["name"], "新財布")
        self.assertIn("c", by_id)
        self.assertNotIn("b", by_id)


class _StubPage:
    def __init__(self):
        self.snackbars = []
        self.client_storage = type("CS", (), {"set": lambda self, k, v: True})()

    def show_snack_bar(self, snack):
        self.snackbars.append(snack)


class _StubApp(SyncMixin):
    def __init__(self):
        self.page = _StubPage()
        self.records = [
            {"id": "a", "name": "財布", "category": "財布", "location": "机の上",
             "location_parts": {}, "lost_by": "リナ", "found_by": "",
             "lost_date": "2026-12-01", "found_date": "2026-12-02 10:00",
             "resolved": True, "resolution_date": None,
             "updated_at": "2026-12-02 10:00:00"},
        ]
        self.categories = ["財布"]
        self.members = ["リナ"]
        self.floorplan = {"name": "local", "rows": 3, "cols": 3, "cell_size": 80, "cells": []}
        self.furniture_palette_names = ["ソファ"]
        self._deleted_ids = []
        self._local_updated_at = "2026-12-01 00:00:00"
        self._sync_applying = False

    # UI 系はテストでは何もしない
    def refresh(self):
        pass

    def build_furniture_palette(self):
        pass

    def sync_floorplan_inputs(self):
        pass

    def build_floorplan_grid(self):
        pass

    def rebuild_person_dropdowns(self):
        pass

    def rebuild_category_dropdowns(self):
        pass


def _remote_bundle(**overrides):
    data = {
        "records": [
            {"id": "a", "name": "新財布", "category": "財布", "location": "カバンの中",
             "location_parts": {}, "lost_by": "リナ", "found_by": "",
             "lost_date": "2026-12-01", "found_date": "2026-12-03 10:00",
             "resolved": True, "resolution_date": None,
             "updated_at": "2026-12-09 00:00:00"},
            {"id": "z", "name": "時計", "category": "その他", "location": "玄関",
             "location_parts": {}, "lost_by": "ケン", "found_by": "",
             "lost_date": "2026-12-04", "found_date": "",
             "resolved": False, "resolution_date": None,
             "updated_at": "2026-12-09 00:00:00"},
        ],
        "deleted_ids": [],
        "categories": ["財布", "時計"],
        "members": ["リナ", "ケン"],
        "floorplan": {"name": "remote", "rows": 4, "cols": 4, "cell_size": 70, "cells": []},
        "furniture_palette": ["テーブル", "ソファ"],
    }
    data.update(overrides.get("data", {}))
    extra = {k: v for k, v in overrides.items() if k != "data"}
    bundle = build_bundle(data, exported_at="2026-12-10 00:00:00",
                          payload_updated_at="2026-12-09 00:00:00")
    bundle.update(extra)
    return bundle


class ApplyBundleTest(unittest.TestCase):
    def test_merge_prefers_newer_remote_settings_and_records(self):
        app = _StubApp()
        app._apply_bundle(_remote_bundle(), mode="merge")
        names = {r["id"]: r["name"] for r in app.records}
        self.assertEqual(names["a"], "新財布")   # 更新が新しい方を採用
        self.assertEqual(names["z"], "時計")     # 遠隔の新規記録を追加
        self.assertEqual(app.members, ["リナ", "ケン"])  # 設定は新しい遠隔側
        self.assertEqual(app.floorplan["name"], "remote")

    def test_replace_uses_bundle_as_is(self):
        app = _StubApp()
        app._apply_bundle(_remote_bundle(), mode="replace")
        self.assertEqual({r["id"] for r in app.records}, {"a", "z"})
        self.assertEqual(app.furniture_palette_names, ["テーブル", "ソファ"])

    def test_merge_keeps_local_settings_when_local_newer(self):
        app = _StubApp()
        app._local_updated_at = "2026-12-20 00:00:00"  # ローカルが新しい
        app._apply_bundle(_remote_bundle(), mode="merge")
        self.assertEqual(app.members, ["リナ"])
        self.assertEqual(app.floorplan["name"], "local")


class SyncInfraTest(unittest.TestCase):
    def test_sync_config_default_shape(self):
        cfg = storage.load_sync_config()
        self.assertEqual(set(cfg.keys()),
                         {"url", "household", "pass_hash", "last_sync_at", "revision", "updated_at"})

    def test_http_unavailable_without_js(self):
        app = _StubApp()
        results = []
        app._http_post_async(
            "https://example.invalid/push", {},
            lambda status, data, err: results.append((status, data, err)),
        )
        self.assertEqual(len(results), 1)
        self.assertIsNotNone(results[0][2])  # エラーとして通知される

    def test_build_bundle_shape(self):
        bundle = build_bundle({"records": []}, exported_at="2026-12-10 00:00:00")
        self.assertEqual(bundle["app"], "lost-items")
        self.assertIn("data", bundle)


if __name__ == "__main__":
    unittest.main()
