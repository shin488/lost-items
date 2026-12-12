from datetime import datetime
import uuid

import flet as ft

import storage
from constants import MAX_GRID
from mixins.search import SearchMixin
from mixins.records import RecordsMixin
from mixins.floorplan import FloorplanMixin
from mixins.analysis import AnalysisMixin
from mixins.refresh import RefreshMixin
from mixins.sync import SyncMixin
from ui_components import (
    make_card,
    make_memo_header,
    PAPER_BG,
    RULE_COLOR,
    INK_DARK,
    INK_TEAL,
    INK_MUTED,
    ACCENT_CORAL,
    ACCENT_MUSTARD,
    ACCENT_SKY,
    ACCENT_SAGE,
    ACCENT_LILAC,
    ACCENT_ROSE,
    HAND_FONT,
    category_options,
    migrate_record_category_paths,
    make_dashed_rule,
)


class LostItemsApp(
    SearchMixin,
    RecordsMixin,
    FloorplanMixin,
    AnalysisMixin,
    RefreshMixin,
    SyncMixin,
):
    def __init__(self, page: ft.Page):
        self.page = page
        page.title = "なくしもの探知機"

        _btn_style = ft.ButtonStyle(
            shape=ft.RoundedRectangleBorder(radius=14),
            text_style=ft.TextStyle(font_family="Klee One", size=14),
        )
        page.theme = ft.Theme(
            color_scheme=ft.ColorScheme(
                primary=INK_TEAL,
                on_primary="#ffffff",
                primary_container="#dcecef",
                secondary=ACCENT_CORAL,
                on_secondary="#ffffff",
                secondary_container="#fcebe5",
                surface="#faf5ea",
                on_surface=INK_DARK,
                surface_container=PAPER_BG,
            ),
            font_family="Klee One",
            use_material3=True,
            button_theme=ft.ButtonTheme(style=_btn_style),
            filled_button_theme=ft.ButtonTheme(style=_btn_style),
            text_button_theme=ft.ButtonTheme(style=_btn_style),
            dialog_theme=ft.DialogTheme(
                shape=ft.RoundedRectangleBorder(radius=16),
                bgcolor=PAPER_BG,
                title_text_style=ft.TextStyle(font_family=HAND_FONT, size=20),
                content_text_style=ft.TextStyle(font_family="Klee One", size=14),
            ),
        )

        self.page.fonts = {
            "Klee One": "assets/fonts/klee-ui.woff2",
            "Yomogi": "assets/fonts/yomogi-ui.woff2",
            "Zen Maru Gothic": "assets/fonts/zenmaru-user.woff2",
        }

        self.records = storage.load_records(page)
        needs_save = False
        for r in self.records:
            if "id" not in r:
                r["id"] = str(uuid.uuid4())
                needs_save = True
            if "lost_by" not in r or "found_by" not in r:
                r.setdefault("lost_by", "")
                r.setdefault("found_by", "")
                needs_save = True
        if needs_save:
            storage.save_records(page, self.records)

        self.categories = storage.load_categories()
        if migrate_record_category_paths(self.records, self.categories):
            storage.save_records(page, self.records)
        self.members = storage.load_members()
        self.floorplan = storage.load_floorplan()
        self.floorplan.setdefault("name", "マイ間取り")
        self.floorplan.setdefault("cell_size", 80)
        if storage.migrate_floorplan_cells(self.floorplan.get("cells", [])):
            storage.save_floorplan(self.floorplan)
        if self._clean_empty_floorplan_cells():
            storage.save_floorplan(self.floorplan)
        self.search_val = ""
        self.search_cat = ""
        self.search_person = ""
        self.results = None
        self.search_context_info = ""
        self.search_loading = False

        self.cal_year = datetime.now().year
        self.cal_month = datetime.now().month

        self.search_ref = ft.Ref[ft.TextField]()
        self.name_ref = ft.Ref[ft.TextField]()
        self.date_ref = ft.Ref[ft.TextField]()
        self.location_ref = ft.Ref[ft.TextField]()
        self.category_ref = ft.Ref[ft.Dropdown]()
        self.search_person_ref = ft.Ref[ft.Dropdown]()
        self.lost_by_ref = ft.Ref[ft.Dropdown]()
        self.found_by_ref = ft.Ref[ft.Dropdown]()
        self.member_input_ref = ft.Ref[ft.TextField]()
        self.sync_status_ref = ft.Ref[ft.Text]()
        self.found_flag = "いいえ"
        self.search_dropdown_ref = ft.Ref[ft.Dropdown]()

        self.chips_container = ft.Column(spacing=4)
        self.location_chips_container = ft.Column(spacing=4)
        self.results_container = ft.Column(spacing=6)
        self.simulation_container = ft.Column(spacing=4)
        self.found_list_container = ft.Column(spacing=4)
        self.lost_list_container = ft.Column(spacing=4)
        self.member_list_container = ft.Column(spacing=4)
        self.member_records_container = ft.Column(spacing=10)
        self.ranking_container = ft.Column(spacing=8)
        self.analysis_container = ft.Column(spacing=8)
        self.analysis_progress = ft.ProgressBar(visible=False, color=ft.Colors.TEAL_600)
        self.floorplan_grid_container = ft.Column(spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        self.furniture_palette = ft.Row(spacing=6, wrap=True, run_spacing=6, alignment=ft.MainAxisAlignment.START)
        self.furniture_chips = {}
        self.furniture_palette_names = storage.load_furniture_palette()
        self.furn_placing = None
        self._cell_tap_guard_ts = 0.0
        self._floorplan_history = []
        self.undo_button = ft.TextButton(
            "元に戻す", on_click=self.undo_floorplan, disabled=True,
        )

        self.date_picker = ft.DatePicker(
            on_change=self.on_date_selected,
            first_date=datetime(2000, 1, 1),
            last_date=datetime.now(),
        )

        self.rows_input = ft.TextField(
            value=str(self.floorplan.get("rows", 3)), label="行", width=70,
            keyboard_type=ft.KeyboardType.NUMBER, text_align=ft.TextAlign.CENTER,
        )
        self.cols_input = ft.TextField(
            value=str(self.floorplan.get("cols", 3)), label="列", width=70,
            keyboard_type=ft.KeyboardType.NUMBER, text_align=ft.TextAlign.CENTER,
        )
        cell_size_options = [ft.dropdown.Option(str(s)) for s in (60, 70, 80, 100, 120, 140)]
        self.cell_size_input = ft.Dropdown(
            label="セルサイズ",
            value=str(self.floorplan.get("cell_size", 80)),
            options=cell_size_options,
            width=100,
        )
        self.floorplan_name_input = ft.TextField(
            value=self.floorplan.get("name", ""),
            label="間取りの名前",
            hint_text="例: 1階, 2階, 実家",
            expand=True,
            on_change=self.on_floorplan_name_change,
        )

        self.build_furniture_palette()
        self._install_sync_hooks()
        self._build_views()

    def on_date_selected(self, e):
        val = e.control.value
        if val:
            if hasattr(val, "strftime"):
                self.date_ref.current.value = val.strftime("%Y-%m-%d")
            else:
                self.date_ref.current.value = str(val)[:10]
            self.date_ref.current.update()

    def open_date_picker(self, e=None):
        self.date_picker.last_date = datetime.now()
        self.date_picker.open = True
        self.date_picker.update()

    def on_page_load(self, e):
        self.refresh()

    def _wrap_tab_view(self, controls):
        return ft.Container(
            content=ft.Column(
                [
                    ft.ResponsiveRow(
                        [
                            ft.Column(
                                controls,
                                spacing=16,
                                col={"xs": 12, "sm": 11, "md": 9, "lg": 7, "xl": 6},
                            )
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                    )
                ],
                scroll=ft.ScrollMode.AUTO,
            ),
            padding=ft.Padding.symmetric(horizontal=16, vertical=14),
            expand=True,
        )

    def _build_views(self):
        page = self.page

        search_person_dropdown = ft.Dropdown(
            ref=self.search_person_ref,
            label="なくした人",
            options=([ft.dropdown.Option("", "全員")]
                     + [ft.dropdown.Option(m) for m in self.members]),
            value="",
            expand=True,
            on_select=self.on_search_person_change,
        )

        search_dropdown = ft.Dropdown(
            ref=self.search_dropdown_ref,
            label="カテゴリで絞り込み",
            options=category_options(self.categories, "すべて"),
            expand=True,
            on_select=self.on_search_cat_change,
        )

        search_form_card = make_card(
            ft.Column([
                ft.Row([search_person_dropdown]),
                ft.Row([search_dropdown]),
                ft.Row([
                    ft.TextField(ref=self.search_ref, label="なくした物は？",
                                 hint_text="例: 財布、鍵、スマホ", expand=True),
                    ft.FilledButton("探す", on_click=self.on_search_click),
                ]),
                self.chips_container,
            ], spacing=10, tight=True),
            accent_color=INK_TEAL,
        )

        search_view = self._wrap_tab_view([
            make_memo_header("焦らず、ゆっくり思い出しましょう", "なくしものを探す"),
            search_form_card,
            self.results_container,
            self.simulation_container,
        ])

        found_loc_col = ft.Column([
            ft.Row([
                ft.TextField(ref=self.location_ref, label="見つかった場所", hint_text="例: ソファの隙間", expand=True),
            ]),
            ft.Row([
                ft.Dropdown(
                    ref=self.found_by_ref,
                    label="見つけた人",
                    options=([ft.dropdown.Option("", "指定しない")]
                             + [ft.dropdown.Option(m) for m in self.members]),
                    value="",
                    expand=True,
                ),
            ]),
            ft.Column([
                self.location_chips_container,
                ft.Row([
                    ft.TextButton("間取りから選ぶ", on_click=self.show_floorplan_selector, style=ft.ButtonStyle(color=ft.Colors.TEAL_700)),
                ]),
            ]),
        ], visible=True, spacing=8)
        self.found_loc_container = ft.Container(content=found_loc_col, visible=(self.found_flag == "はい"))

        self.found_yes_btn = ft.FilledButton("見つかった", on_click=lambda e: self._set_found("はい"))
        self.found_no_btn = ft.FilledButton("まだ見つかっていない", on_click=lambda e: self._set_found("いいえ"))
        self._sync_found_buttons()

        record_form_card = make_card(
            ft.Column([
                ft.Row([
                    ft.TextField(ref=self.name_ref, label="なくした物", hint_text="例: 鍵、スマホ、財布", expand=True),
                ]),
                ft.Column([
                    ft.Row([
                        ft.Dropdown(
                            ref=self.category_ref,
                            label="カテゴリ",
                            options=category_options(self.categories, "選択してください"),
                            expand=True,
                        ),
                    ]),
                    ft.Row([
                        ft.TextButton("カテゴリ管理", on_click=self.show_category_dialog),
                        ft.TextButton("メンバー管理", on_click=lambda e: self._goto_member_tab()),
                    ], alignment=ft.MainAxisAlignment.END, spacing=4),
                ], spacing=2),
                ft.Row([
                    ft.Dropdown(
                        ref=self.lost_by_ref,
                        label="なくした人",
                        options=([ft.dropdown.Option("", "指定しない")]
                                 + [ft.dropdown.Option(m) for m in self.members]),
                        value="",
                        expand=True,
                    ),
                ]),
                ft.Row([
                    ft.TextField(
                        ref=self.date_ref,
                        label="なくした日 (任意)",
                        hint_text="タップしてカレンダーから選択",
                        value=datetime.now().strftime("%Y-%m-%d"),
                        expand=True,
                        read_only=True,
                        on_focus=lambda _: self.open_date_picker(),
                        suffix=ft.TextButton("日付選択", on_click=lambda _: self.open_date_picker()),
                    ),
                ]),
                self.found_loc_container,
                ft.Row([
                    self.found_yes_btn,
                    self.found_no_btn,
                ], spacing=8, wrap=True, run_spacing=6),
                ft.Row([
                    ft.FilledButton("記録する", on_click=self.on_add_record),
                ], alignment=ft.MainAxisAlignment.END),
            ], spacing=10, tight=True),
            accent_color=ACCENT_CORAL,
        )

        record_view = self._wrap_tab_view([
            make_memo_header("見つけたらすぐに記録しましょう", "新しい記録"),
            record_form_card,
        ])

        found_view = self._wrap_tab_view([
            make_memo_header("なくしたもの＋見つかった場所", "見つかったもの一覧"),
            self.found_list_container,
        ])

        lost_view = self._wrap_tab_view([
            make_memo_header("見つけたら「解決」ボタンで記録しましょう", "まだ見つかっていないもの一覧"),
            self.lost_list_container,
        ])

        self.room_link_button = ft.TextButton(
            "部屋をつなげる", on_click=self.toggle_room_link_mode
        )
        floorplan_settings_card = make_card(
            ft.Column([
                ft.Row([self.floorplan_name_input]),
                ft.Row([
                    self.rows_input,
                    ft.Text("×", size=16),
                    self.cols_input,
                    self.cell_size_input,
                    ft.FilledButton("更新", on_click=self.on_resize_click),
                ], spacing=6, wrap=True, run_spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Text("グリッドサイズ: 最大 30×30", size=11, color=INK_MUTED),
                ft.Row([
                    ft.TextButton("テンプレートから作成", on_click=self.open_template_selector),
                    self.undo_button,
                    self.room_link_button,
                ], spacing=4, wrap=True),
                ft.Text("対角のセルを選ぶと範囲をまとめて広げられます",
                        size=11, color=INK_MUTED, italic=True),
            ], spacing=10, tight=True),
            accent_color=ACCENT_MUSTARD,
        )

        floorplan_grid_card = make_card(
            ft.Row([self.floorplan_grid_container], scroll=ft.ScrollMode.AUTO, alignment=ft.MainAxisAlignment.CENTER),
            padding=12,
            accent_color=ACCENT_LILAC,
        )

        floorplan_palette_card = make_card(
            ft.Column([
                ft.Row([
                    ft.Text("家具を並べる", size=14, weight=ft.FontWeight.BOLD, color=INK_TEAL, expand=True),
                    ft.TextButton("パレット編集", on_click=self.open_palette_editor),
                ]),
                ft.Text("家具を選んでから部屋（セル）をタップして配置", size=11, color=INK_MUTED, italic=True),
                self.furniture_palette,
                ft.Row([make_dashed_rule("#cbbfa5", height=3, expand=True)], spacing=0),
                ft.TextButton("すべてリセット",
                    on_click=lambda e: (
                        self.resize_floorplan(3, 3, 80),
                        self.sync_floorplan_inputs(),
                    ),
                    style=ft.ButtonStyle(color=ft.Colors.RED_400)),
            ], spacing=8, tight=True),
            accent_color=ACCENT_SAGE,
        )

        floorplan_view = self._wrap_tab_view([
            make_memo_header("セルをタップして編集", "間取りを設定"),
            floorplan_settings_card,
            floorplan_grid_card,
            floorplan_palette_card,
        ])

        analysis_view = self._wrap_tab_view([
            make_memo_header("記録を振り返るノート", "分析"),
            self.ranking_container,
            self.analysis_progress,
            self.analysis_container,
        ])

        member_card = make_card(
            ft.Column([
                ft.Row([
                    ft.TextField(ref=self.member_input_ref, label="メンバー名",
                                 hint_text="例: リナ", expand=True),
                    ft.FilledButton("追加", on_click=self.on_add_member),
                ], spacing=6),
                ft.Text("登録したメンバーは、記録・編集・検索の「なくした人」選択肢になります。",
                        size=11, color=INK_MUTED, italic=True),
                self.member_list_container,
            ], spacing=10, tight=True),
            accent_color=ACCENT_SKY,
        )

        member_assign_card = make_card(
            ft.Column([
                ft.Text("記録の「なくした人」を選ぶ", size=14, weight=ft.FontWeight.BOLD, color=INK_TEAL),
                ft.Text("各記録のプルダウンで、なくした人を付け直せます。その人の癖で予測されます。",
                        size=11, color=INK_MUTED, italic=True),
                self.member_records_container,
            ], spacing=10, tight=True),
            accent_color=ACCENT_ROSE,
        )

        sync_card = make_card(
            ft.Column([
                ft.Text("クラウド同期", size=14, weight=ft.FontWeight.BOLD, color=INK_TEAL),
                ft.Text("記録・間取り・メンバーなどを家族の端末同士で自動共有します。"
                        "設定は初回だけ（同期コード＋合言葉）で、あとは自動です。",
                        size=11, color=INK_MUTED, italic=True),
                ft.Text(ref=self.sync_status_ref, value=self._sync_status_text(),
                        size=12, color=INK_MUTED),
                ft.Row([
                    ft.TextButton("同期を設定", on_click=self.show_sync_setup_dialog),
                    ft.FilledButton("いますぐ同期", on_click=self.sync_now),
                ], spacing=6),
                ft.Row([make_dashed_rule("#cbbfa5", height=3, expand=True)], spacing=0),
                ft.Text("バックアップの書き出し・読み込み", size=12, weight=ft.FontWeight.BOLD, color=INK_TEAL),
                ft.Row([
                    ft.TextButton("エクスポート", on_click=self.show_export_dialog),
                    ft.TextButton("インポート", on_click=self.show_import_dialog),
                ], spacing=6),
            ], spacing=8, tight=True),
            accent_color=INK_TEAL,
        )

        member_view = self._wrap_tab_view([
            make_memo_header("家族メンバーの登録と記録への人物付け", "メンバー管理"),
            member_card,
            member_assign_card,
        ])

        sync_view = self._wrap_tab_view([
            make_memo_header("家族の端末同士でデータを自動共有", "同期"),
            sync_card,
        ])

        tabs = ft.Tabs(
            content=ft.Column([
                ft.Container(
                    content=ft.TabBar(
                        tabs=[
                            ft.Tab(label="探す"),
                            ft.Tab(label="記録"),
                            ft.Tab(label="メンバー"),
                            ft.Tab(label="発見"),
                            ft.Tab(label="未解決"),
                            ft.Tab(label="間取り"),
                            ft.Tab(label="分析"),
                            ft.Tab(label="同期"),
                        ],
                        scrollable=False,
                        tab_alignment=ft.TabAlignment.FILL,
                        label_text_style=ft.TextStyle(size=10, weight=ft.FontWeight.BOLD),
                        unselected_label_text_style=ft.TextStyle(size=10),
                        label_padding=ft.Padding.symmetric(horizontal=0, vertical=0),
                        indicator_color=ACCENT_CORAL,
                        label_color=INK_TEAL,
                        unselected_label_color=INK_MUTED,
                    ),
                    bgcolor="#f3ebda",
                    border=ft.Border.only(bottom=ft.BorderSide(1, RULE_COLOR)),
                ),
                ft.TabBarView(
                    controls=[search_view, record_view, member_view, found_view, lost_view, floorplan_view, analysis_view, sync_view],
                    expand=True,
                ),
            ], expand=True, spacing=0),
            length=8,
            selected_index=0,
            expand=True,
            on_change=lambda e: self.refresh_analysis()
            if e.control.selected_index == 6 else None,
        )

        page.appbar = ft.AppBar(
            title=ft.Row([
                ft.Container(
                    content=ft.Row([
                        ft.Icon(ft.Icons.SEARCH_ROUNDED, size=19, color=INK_TEAL),
                        ft.Text("なくしもの探知機", font_family=HAND_FONT, size=24, color=INK_TEAL),
                    ], spacing=4, tight=True),
                    padding=ft.Padding.symmetric(horizontal=12, vertical=4),
                    bgcolor=ft.Colors.with_opacity(0.92, "#f2d492"),
                    border_radius=12,
                    rotate=ft.Rotate(angle=-0.015),
                ),
            ], tight=True),
            bgcolor=INK_TEAL,
            color="#fdfaf3",
            center_title=True,
        )

        # ノートの罫線風背景（横縞グラデーション）
        _rule_colors = []
        _rule_stops = []
        for _i in range(28):
            _f = _i / 28
            _w = 1 / 28
            _t = _i / 27
            _line = "#%02x%02x%02x" % (
                round(238 + (247 - 238) * _t),
                round(227 + (239 - 227) * _t),
                round(203 + (219 - 203) * _t),
            )
            _rule_colors += ["#fdf8ec", "#fdf8ec", _line, _line]
            _rule_stops += [_f, _f + _w * 0.92, _f + _w * 0.92, _f + _w]
        _rule_colors[-1] = "#fdf8ec"
        paper_gradient = ft.LinearGradient(
            begin=ft.Alignment.TOP_CENTER,
            end=ft.Alignment.BOTTOM_CENTER,
            colors=_rule_colors,
            stops=_rule_stops,
        )

        page.overlay.append(self.date_picker)
        page.add(
            ft.Container(
                expand=True,
                gradient=paper_gradient,
                content=ft.SafeArea(expand=True, content=tabs),
            )
        )

        page.update()
        self.refresh()
        self.build_floorplan_grid()
        self._start_sync_pull()
        page.on_load = self.on_page_load
