"""間取り Phase 1（Undo / 空セル整理 / テンプレート / パレット）のロジックテスト。"""
import unittest

import flet as ft

from mixins.floorplan import FloorplanMixin
from constants import FLOORPLAN_TEMPLATES


class FakePage:
    def __init__(self):
        self.snackbars = []
        self.dialogs = []

    def show_snack_bar(self, snack):
        self.snackbars.append(snack)

    def show_dialog(self, dialog):
        self.dialogs.append(dialog)


class FakeApp(FloorplanMixin):
    def __init__(self):
        self.page = FakePage()
        self.floorplan = {
            "name": "テスト", "rows": 3, "cols": 3, "cell_size": 80, "cells": [],
        }
        self.furniture_palette_names = ["ソファ", "テーブル"]
        self.furniture_chips = {}
        self.furn_placing = None
        self._cell_tap_guard_ts = 0.0
        self._floorplan_history = []
        self.floorplan_grid_container = ft.Column()
        self.furniture_palette = ft.Row()
        self.undo_button = ft.TextButton()

    # UI 依存部分を無効化
    def build_floorplan_grid(self):
        pass

    def sync_floorplan_inputs(self):
        pass

    def update_furniture_palette(self):
        pass


class FloorplanPhase1Test(unittest.TestCase):
    def setUp(self):
        self.app = FakeApp()

    def test_place_and_delete_returns_blank(self):
        self.app._place_furniture(0, 0, "ソファ")
        self.assertEqual(len(self.app.floorplan["cells"]), 1)
        self.app.delete_cell_furniture(0, 0, "ソファ")
        self.assertEqual(self.app.floorplan["cells"], [])

    def test_delete_keeps_named_room(self):
        self.app.floorplan["cells"].append(
            {"r": 0, "c": 0, "room": "リビング", "furniture": [{"name": "ソファ", "spots": []}]}
        )
        self.app.delete_cell_furniture(0, 0, "ソファ")
        self.assertEqual(len(self.app.floorplan["cells"]), 1)
        self.assertEqual(self.app.floorplan["cells"][0]["room"], "リビング")

    def test_clean_legacy_auto_room(self):
        self.app.floorplan["cells"] = [
            {"r": 0, "c": 0, "room": "部屋", "furniture": []},
            {"r": 0, "c": 1, "room": "", "furniture": []},
            {"r": 1, "c": 1, "room": "寝室", "furniture": []},
        ]
        changed = self.app._clean_empty_floorplan_cells()
        self.assertTrue(changed)
        self.assertEqual([c["room"] for c in self.app.floorplan["cells"]], ["寝室"])

    def test_undo_restores_previous_state(self):
        self.app._place_furniture(0, 0, "ソファ")
        self.app._place_furniture(1, 1, "テーブル")
        self.assertEqual(len(self.app.floorplan["cells"]), 2)
        self.app.undo_floorplan()
        self.assertEqual(len(self.app.floorplan["cells"]), 1)
        self.app.undo_floorplan()
        self.assertEqual(len(self.app.floorplan["cells"]), 0)

    def test_undo_history_limit(self):
        for i in range(15):
            self.app._place_furniture(i % 3, i // 3, f"家具{i}")
        self.assertEqual(len(self.app._floorplan_history), 10)

    def test_apply_template_and_undo(self):
        self.app._place_furniture(0, 0, "ソファ")
        self.app.apply_floorplan_template("1LDK")
        tpl = FLOORPLAN_TEMPLATES["1LDK"]
        self.assertEqual(self.app.floorplan["rows"], tpl["rows"])
        self.assertEqual(self.app.floorplan["cols"], tpl["cols"])
        self.assertEqual(len(self.app.floorplan["cells"]), len(tpl["cells"]))
        # テンプレート適用前の状態に戻せる
        self.app.undo_floorplan()
        self.assertEqual(len(self.app.floorplan["cells"]), 1)
        self.assertEqual(self.app.floorplan["cells"][0]["furniture"][0]["name"], "ソファ")

    def test_template_is_deep_copied(self):
        self.app.apply_floorplan_template("ワンルーム")
        self.app.floorplan["cells"][0]["furniture"].append({"name": "加湿器", "spots": []})
        self.assertNotIn(
            "加湿器",
            [f["name"] for f in FLOORPLAN_TEMPLATES["ワンルーム"]["cells"][0]["furniture"]],
        )

    def test_set_palette_dedupes_and_keeps_one(self):
        self.app._set_palette(["ソファ", "ソファ", " 机 ", ""])
        self.assertEqual(self.app.furniture_palette_names, ["ソファ", "机"])
        self.app._set_palette([])
        self.assertTrue(self.app.furniture_palette_names)

    def test_register_furniture_name_adds_to_palette(self):
        added = self.app.register_furniture_name(" 加湿器 ")
        self.assertTrue(added)
        self.assertIn("加湿器", self.app.furniture_palette_names)
        # 既存の名前は重複追加しない
        self.assertFalse(self.app.register_furniture_name("加湿器"))
        self.assertEqual(self.app.furniture_palette_names.count("加湿器"), 1)
        # 空文字は無視
        self.assertFalse(self.app.register_furniture_name("   "))


if __name__ == "__main__":
    unittest.main()
