"""間取り Phase 1（Undo / 空セル整理 / テンプレート / パレット）のロジックテスト。"""
import unittest

import flet as ft

from mixins.floorplan import FloorplanMixin
from mixins.records import RecordsMixin
from mixins.analysis import AnalysisMixin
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

    # ---- 記録タブ: 間取りから場所を選ぶ ----
    def _open_selector(self):
        class FakeRef:
            def __init__(self):
                self.current = type("C", (), {"value": "", "update": lambda self: None})()

        class FakeEvent:
            page = self.app.page

        self.app.location_ref = FakeRef()
        self.app.show_floorplan_selector(FakeEvent())
        dlg = self.app.page.dialogs[-1]
        return dlg, dlg.content.controls[0], self.app.location_ref

    def _user_floorplan(self):
        self.app.floorplan = {
            "name": "わが家", "rows": 2, "cols": 2, "cell_size": 80,
            "cells": [
                {"r": 0, "c": 0, "room": "リビング",
                 "furniture": [{"name": "ソファ", "spots": ["クッションの下"]}]},
                {"r": 0, "c": 1, "room": "キッチン", "furniture": []},
            ],
        }

    def _grid_cell(self, content_area, r, c):
        grid = content_area.controls[1]
        return grid.controls[r].controls[c]

    def test_selector_shows_user_floorplan_cells(self):
        self._user_floorplan()
        _, content_area, _ = self._open_selector()
        living = self._grid_cell(content_area, 0, 0)
        texts = [t.value for t in living.content.controls]
        self.assertIn("リビング", texts)
        # セル内に家具名も表示される
        self.assertIn("ソファ", texts)
        kitchen = self._grid_cell(content_area, 0, 1)
        self.assertEqual(kitchen.content.controls[0].value, "キッチン")

    def test_selector_picks_cell_without_furniture(self):
        self._user_floorplan()
        _, content_area, ref = self._open_selector()
        self._grid_cell(content_area, 0, 1).on_click(None)
        self.assertEqual(ref.current.value, "キッチン")

    def test_selector_picks_room_directly(self):
        self._user_floorplan()
        _, content_area, ref = self._open_selector()
        self._grid_cell(content_area, 0, 0).on_click(None)
        # 家具一覧の先頭「そのまま選ぶ」
        content_area.controls[3].controls[0].on_click(None)
        self.assertEqual(ref.current.value, "リビング")

    def test_selector_picks_furniture_and_spot(self):
        self._user_floorplan()
        _, content_area, ref = self._open_selector()
        self._grid_cell(content_area, 0, 0).on_click(None)
        # 家具「ソファ」を選択
        content_area.controls[3].controls[1].on_click(None)
        # スポット「クッションの下」を選択
        content_area.controls[3].controls[0].on_click(None)
        self.assertEqual(ref.current.value, "リビング > ソファ > クッションの下")

    def test_room_link_fills_rectangle(self):
        app = self.app
        app.floorplan["cells"] = [{"r": 0, "c": 0, "room": "リビング", "furniture": []}]
        app._room_link_mode = True
        app._room_link_source = None
        app._handle_room_link_tap(0, 0)
        self.assertEqual(app._room_link_source, (0, 0))
        # 対角のセルを選ぶと矩形範囲をまとめて広げる
        app._handle_room_link_tap(1, 2)
        cells = app.floorplan["cells"]
        self.assertEqual(len(cells), 6)
        self.assertTrue(all(x.get("group") for x in cells))
        self.assertEqual(len({x["group"] for x in cells}), 1)
        self.assertTrue(all(x["room"] == "リビング" for x in cells))
        # 部屋名変更はグループ全体に効く
        app._rename_room_group(cells[0], "居間")
        self.assertTrue(all(x["room"] == "居間" for x in app.floorplan["cells"]))
        # 1セルだけ外せる
        self.assertTrue(app.unlink_room_cell(0, 1))
        self.assertNotIn("group", app._find_cell(0, 1))
        self.assertIn("group", app._find_cell(0, 0))

    def test_room_group_representative_is_top_right(self):
        cells = [
            {"r": 1, "c": 0, "group": "g1"},
            {"r": 0, "c": 0, "group": "g1"},
            {"r": 1, "c": 1, "group": "g1"},
            {"r": 0, "c": 1, "group": "g1"},
            {"r": 2, "c": 2},  # グループなし
        ]
        reps = self.app._room_group_representatives(cells)
        self.assertEqual(reps["g1"], (0, 1))

    def test_selector_group_furniture(self):
        self.app.floorplan = {
            "name": "わが家", "rows": 2, "cols": 2, "cell_size": 80,
            "cells": [
                {"r": 0, "c": 0, "room": "リビング", "group": "g1", "furniture": []},
                {"r": 0, "c": 1, "room": "リビング", "group": "g1",
                 "furniture": [{"name": "ソファ", "spots": ["隙間"]}]},
            ],
        }
        _, content_area, ref = self._open_selector()
        self._grid_cell(content_area, 0, 0).on_click(None)
        # グループ内の別セルにある家具も選べる
        content_area.controls[3].controls[1].on_click(None)
        content_area.controls[3].controls[0].on_click(None)
        self.assertEqual(ref.current.value, "リビング > ソファ > 隙間")

    def test_selector_empty_floorplan_shows_guidance(self):
        self.app.floorplan = {
            "name": "空", "rows": 3, "cols": 3, "cell_size": 80, "cells": [],
        }
        _, content_area, _ = self._open_selector()
        texts = [c.value for c in content_area.controls if hasattr(c, "value")]
        self.assertIn("まだ間取りが作られていません", texts)


class HistoryTabSplitTest(unittest.TestCase):
    """「見つかったもの」「まだ見つかっていないもの」タブへの振り分け確認。"""

    class _TabApp(RecordsMixin):
        def __init__(self, records):
            self.records = records
            self.found_list_container = ft.Column(spacing=4)
            self.lost_list_container = ft.Column(spacing=4)

    def _rec(self, name, resolved, location="リビング > ソファ"):
        return {
            "id": name, "name": name, "category": "その他",
            "location": location if resolved else "",
            "location_parts": {}, "lost_by": "", "found_by": "",
            "lost_date": "2026-12-01",
            "found_date": "2026-12-02 10:00" if resolved else "",
            "resolved": resolved, "resolution_date": None,
        }

    def test_splits_found_and_lost_lists(self):
        app = self._TabApp([
            self._rec("財布", True),
            self._rec("鍵", True, location="玄関 > 鍵置きトレイ"),
            self._rec("イヤホン", False),
        ])
        app._render_history()
        self.assertEqual(len(app.found_list_container.controls), 2)
        self.assertEqual(len(app.lost_list_container.controls), 1)

    def test_only_found_records_lost_tab_shows_empty_state(self):
        app = self._TabApp([self._rec("財布", True)])
        app._render_history()
        self.assertEqual(len(app.found_list_container.controls), 1)
        # 未解決側はカードではなく空状態表示が1件
        self.assertEqual(len(app.lost_list_container.controls), 1)
        self.assertIsNot(app.found_list_container.controls[0],
                         app.lost_list_container.controls[0])

    def test_no_records_both_tabs_empty_state(self):
        app = self._TabApp([])
        app._render_history()
        self.assertEqual(len(app.found_list_container.controls), 1)
        self.assertEqual(len(app.lost_list_container.controls), 1)


class MemberTabTest(unittest.TestCase):
    """メンバー管理タブ（登録・削除・記録への「なくした人」付け）確認。"""

    class _Page:
        def __init__(self):
            self.snackbars = []
            self.client_storage = type("CS", (), {"set": lambda self, k, v: True})()

        def show_snack_bar(self, snack):
            self.snackbars.append(snack)

    class _Val:
        def __init__(self, v=""):
            self.value = v

        def update(self):
            pass

    class _Ref:
        def __init__(self, v=""):
            self.current = MemberTabTest._Val(v)

    class _App(RecordsMixin):
        def __init__(self):
            self.page = MemberTabTest._Page()
            self.members = ["リナ"]
            self.records = [
                {"id": "1", "name": "財布", "category": "財布",
                 "location": "カバンの中", "location_parts": {},
                 "lost_by": "リナ", "found_by": "リナ",
                 "lost_date": "2026-12-01", "found_date": "2026-12-02 10:00",
                 "resolved": True, "resolution_date": None},
                {"id": "2", "name": "鍵", "category": "鍵",
                 "location": "", "location_parts": {},
                 "lost_by": "", "found_by": "",
                 "lost_date": "2026-12-03", "found_date": "",
                 "resolved": False, "resolution_date": None},
            ]
            self.member_list_container = ft.Column(spacing=4)
            self.member_records_container = ft.Column(spacing=10)
            self.member_input_ref = MemberTabTest._Ref(" ユイ ")

        def refresh(self):
            self._render_members()

    def _event(self, app, value=None):
        control = type("C", (), {"value": value})()
        return type("E", (), {"page": app.page, "control": control})()

    def test_render_members_and_assign_list(self):
        app = self._App()
        app._render_members()
        self.assertEqual(len(app.member_list_container.controls), 1)
        # 記録ごとの付け直しリストが全記録分ある（新しい順）
        self.assertEqual(len(app.member_records_container.controls), 2)
        first_dd = app.member_records_container.controls[0].controls[0].controls[1]
        self.assertEqual(first_dd.value, "")  # 鍵（未解決）の現在のなくした人

    def test_add_member_appends_and_clears_input(self):
        app = self._App()
        app.on_add_member(self._event(app))
        self.assertEqual(app.members, ["リナ", "ユイ"])
        self.assertEqual(app.member_input_ref.current.value, "")

    def test_assign_lost_by_updates_record(self):
        app = self._App()
        app.on_assign_lost_by(self._event(app, value="リナ"), "2")
        self.assertEqual(app.records[1]["lost_by"], "リナ")

    def test_delete_member_blocked_when_used(self):
        app = self._App()
        app._delete_member("リナ")
        self.assertEqual(app.members, ["リナ"])

    def test_goto_member_tab_selects_third_tab(self):
        # サイト上部タブ列: 探す(0) / 記録(1) / メンバー管理(2) / ...
        app = self._App()
        app.tabs = type("Tabs", (), {"selected_index": 0, "update": lambda self: None})()
        app._goto_member_tab()
        self.assertEqual(app.tabs.selected_index, 2)

    def test_tabbar_fill_configuration_constructs(self):
        # 全タブが画面幅に収まる設定（スクロールなし・均等幅）で構築できること
        labels = ["探す", "記録", "メンバー", "発見", "未解決", "間取り", "分析", "同期"]
        bar = ft.TabBar(
            tabs=[ft.Tab(label=x) for x in labels],
            scrollable=False,
            tab_alignment=ft.TabAlignment.FILL,
            label_text_style=ft.TextStyle(size=10, weight=ft.FontWeight.BOLD),
            unselected_label_text_style=ft.TextStyle(size=10),
            label_padding=ft.Padding.symmetric(horizontal=2, vertical=0),
        )
        self.assertFalse(bar.scrollable)
        self.assertEqual(len(bar.tabs), 8)
        # 選択中のタブ文字は少し強調（太字）
        self.assertEqual(bar.label_text_style.weight, ft.FontWeight.BOLD)


class NotebookStyleTest(unittest.TestCase):
    """手書きノート風パーツ（和紙テープ・見出しフォント・付箋の傾き）の確認。"""

    def test_make_card_has_washi_tape(self):
        from ui_components import make_card, _TAPE_WIDTHS

        card = make_card(ft.Text("中身"))
        # Stack[カード本体, テープ]
        self.assertEqual(len(card.controls), 2)
        tape = card.controls[1]
        self.assertIn(tape.width, _TAPE_WIDTHS)
        self.assertIsNotNone(tape.rotate)

    def test_tape_color_matches_accent(self):
        from ui_components import make_card

        card = make_card(ft.Text("中身"), accent_color="#d9a441")
        tape = card.controls[1]
        self.assertIn("d9a441", str(tape.bgcolor))

    def test_section_heading_and_dashed_rule(self):
        from ui_components import make_section_heading, make_dashed_rule, HAND_FONT

        heading = make_section_heading("見出し")
        self.assertEqual(heading.controls[0].font_family, HAND_FONT)
        rule = make_dashed_rule("#cbbfa5", expand=True)
        self.assertIsNotNone(rule.gradient)
        self.assertEqual(len(rule.gradient.colors), 96)

    def test_memo_header_uses_hand_font(self):
        from ui_components import make_memo_header, HAND_FONT

        header = make_memo_header("サブ", "タイトル")
        title = header.controls[1]
        self.assertEqual(title.font_family, HAND_FONT)
        # 一番大きな見出し文字は少し強調サイズ
        self.assertEqual(title.size, 32)

    def test_sticky_note_is_slightly_rotated(self):
        from ui_components import make_sticky_note, USER_FONT

        note = make_sticky_note("財布", lambda e: None, index=1)
        self.assertIsNotNone(note.rotate)
        self.assertIsNotNone(note.shadow)
        # 付箋の文字（ユーザー入力）は軽量フォントで表示する
        self.assertEqual(note.content.font_family, USER_FONT)

    def test_subset_font_files_exist_and_are_light(self):
        from pathlib import Path

        root = Path(__file__).resolve().parent / "assets" / "fonts"
        total = 0
        for name in ("yomogi-ui.woff2", "klee-ui.woff2", "zenmaru-user.woff2"):
            p = root / name
            self.assertTrue(p.exists(), name)
            total += p.stat().st_size
        # 従来のフルフォント合計（約10.7MB）より大幅に軽いこと
        self.assertLess(total, 3_000_000)

    def test_empty_state_image_is_compressed(self):
        from pathlib import Path

        p = Path(__file__).resolve().parent / "assets" / "empty_state.jpg"
        self.assertTrue(p.exists())
        # 408px・品質72で圧縮後は十分小さい（従来195KB）
        self.assertLess(p.stat().st_size, 50_000)

    def test_dialog_width_responsive(self):
        from ui_components import dialog_width

        class Wide:
            width = 1280

        class Phone:
            width = 390

        class Unknown:
            width = 0

        self.assertEqual(dialog_width(Wide(), 500), 500)
        self.assertEqual(dialog_width(Phone(), 500), 334)
        self.assertEqual(dialog_width(Phone(), 320), 320)
        self.assertEqual(dialog_width(Unknown(), 500), 500)
        self.assertEqual(dialog_width(None, 500), 500)


class AnalysisPersonTrendTest(unittest.TestCase):
    """分析タブのメンバー別傾向（よくなくす物・場所・曜日）の表示確認。"""

    class _App(AnalysisMixin):
        def __init__(self):
            self.cal_year = 2026
            self.cal_month = 12
            self.members = ["リナ", "ケン", "ユイ"]

    def _collect_texts(self, controls):
        texts = []
        for c in controls:
            if isinstance(c, ft.Text):
                texts.append(str(c.value))
            for attr in ("controls", "content"):
                child = getattr(c, attr, None)
                if isinstance(child, list):
                    texts += self._collect_texts(child)
                elif child is not None and not isinstance(child, (str, int)):
                    texts += self._collect_texts([child])
        return texts

    def test_person_trends_rendered(self):
        def rec(name, loc, lost_by, category, resolved, lost_date):
            parts = loc.split(" > ") if loc else []
            lp = {}
            if parts:
                lp["room"] = parts[0]
            if len(parts) > 1:
                lp["furniture"] = parts[1]
            return {
                "id": name + lost_date, "name": name, "category": category,
                "location": loc, "location_parts": lp,
                "lost_by": lost_by, "found_by": lost_by if resolved else "",
                "lost_date": lost_date,
                "found_date": "2026-12-06 10:00" if resolved else "",
                "resolved": resolved, "resolution_date": None,
            }

        records = [
            # リナ: 財布をソファでよくなくす（土曜に集中）
            rec("財布", "リビング > ソファ", "リナ", "財布", True, "2026-12-05"),
            rec("財布", "リビング > ソファ", "リナ", "財布", True, "2026-12-12"),
            rec("財布", "玄関 > 鍵置きトレイ", "リナ", "財布", False, "2026-12-01"),
            # ケン: 鍵を玄関でなくす
            rec("鍵", "玄関 > 鍵置きトレイ", "ケン", "鍵", True, "2026-12-02"),
            rec("鍵", "玄関 > 鍵置きトレイ", "ケン", "鍵", False, "2026-12-03"),
        ]
        app = self._App()
        sections = app._build_analysis_sections(records)
        texts = self._collect_texts(sections)
        joined = "\n".join(texts)
        self.assertIn("リナさん", joined)
        self.assertIn("よくなくす物", joined)
        self.assertIn("財布", joined)
        self.assertIn("リビング > ソファ", joined)
        self.assertIn("土曜によくなくします", joined)
        self.assertIn("ケンさん", joined)
        self.assertIn("玄関 > 鍵置きトレイ", joined)
        # 登録だけあって記録のないメンバーもカードが出る
        self.assertIn("ユイさん", joined)
        self.assertIn("まだ記録がありません", joined)



if __name__ == "__main__":
    unittest.main()
