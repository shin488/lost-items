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


class LostItemsApp(
    SearchMixin,
    RecordsMixin,
    FloorplanMixin,
    AnalysisMixin,
    RefreshMixin,
):
    def __init__(self, page: ft.Page):
        self.page = page
        page.title = "なくしもの探知機"

        page.theme = ft.Theme(
            color_scheme=ft.ColorScheme(
                primary="#ff6b6b",
                on_primary="#ffffff",
                primary_container="#ffe3e3",
                secondary="#2e8b57",
                on_secondary="#ffffff",
                secondary_container="#e2f2e7",
                surface="#fff8f0",
                on_surface="#1a1a2e",
                surface_container="#ffffff",
            ),
            use_material3=True,
        )

        # フォントを読み込む（Playfair Display / Inter / Caveat）
        self.page.fonts = {
            "Caveat": "https://fonts.gstatic.com/s/caveat/v23/WnznHAc5bAfYB2QRah7pcpNvOx-pjfJ9SII.ttf",
            "Playfair Display": "https://fonts.gstatic.com/s/playfairdisplay/v40/nuFvD-vYSZviVYUb_rj3ij__anPXJzDwcbmjWBN2PKdFvUDQ.ttf",
            "Inter": "https://fonts.gstatic.com/s/inter/v20/UcCO3FwrK3iLTeHuS_nVMrMxCp50SjIw2boKoduKmMEVuLyeMZg.ttf",
        }

        self.records = storage.load_records(page)
        needs_save = False
        for r in self.records:
            if "id" not in r:
                r["id"] = str(uuid.uuid4())
                needs_save = True
        if needs_save:
            storage.save_records(page, self.records)

        self.categories = storage.load_categories()
        self.floorplan = storage.load_floorplan()
        self.floorplan.setdefault("name", "マイ間取り")
        self.floorplan.setdefault("cell_size", 80)
        if storage.migrate_floorplan_cells(self.floorplan.get("cells", [])):
            storage.save_floorplan(self.floorplan)
        if self._clean_empty_floorplan_cells():
            storage.save_floorplan(self.floorplan)
        self.search_val = ""
        self.search_cat = ""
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
        self.found_flag = "いいえ"
        self.search_dropdown_ref = ft.Ref[ft.Dropdown]()

        self.chips_container = ft.Column(spacing=4)
        self.location_chips_container = ft.Column(spacing=4)
        self.results_container = ft.Column(spacing=6)
        self.simulation_container = ft.Column(spacing=4)
        self.history_container = ft.Column(spacing=4)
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
            width=300,
            on_change=self.on_floorplan_name_change,
        )

        self.build_furniture_palette()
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

    def _build_views(self):
        page = self.page

        search_dropdown = ft.Dropdown(
            ref=self.search_dropdown_ref,
            label="カテゴリで絞り込み",
            options=([ft.dropdown.Option("", "すべて")]
                     + [ft.dropdown.Option(c) for c in self.categories]),
            width=300,
            on_select=self.on_search_cat_change,
        )

        search_view = ft.Container(
            content=ft.Column([
                ft.Row([
                    ft.Text("焦らず、ゆっくり思い出しましょう", size=13, color="#4a7078", italic=True, font_family="Inter"),
                ]),
                ft.Text("なくしものを探す", size=28, weight=ft.FontWeight.BOLD, font_family="Playfair Display", color="#0d5563"),
                ft.Divider(height=8),
                search_dropdown,
                ft.Row([
                    ft.TextField(ref=self.search_ref, label="なくした物は？",
                                 hint_text="例: 財布、鍵、スマホ", expand=True),
                    ft.FilledButton("探す", on_click=self.on_search_click),
                ]),
                self.chips_container,
                ft.Divider(height=8),
                self.results_container,
                ft.Divider(height=8),
                self.simulation_container,
            ], scroll=ft.ScrollMode.AUTO, spacing=12),
            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            expand=True,
        )

        found_loc_col = ft.Column([
            ft.TextField(ref=self.location_ref, label="見つかった場所", hint_text="例: ソファの隙間", width=300),
            ft.Column([
                self.location_chips_container,
                ft.Row([
                    ft.TextButton("間取りから選ぶ", on_click=self.show_floorplan_selector, style=ft.ButtonStyle(color=ft.Colors.TEAL_700)),
                ]),
            ]),
        ], visible=True)
        self.found_loc_container = ft.Container(content=found_loc_col, visible=(self.found_flag == "はい"))

        self.found_yes_btn = ft.FilledButton("見つかった", on_click=lambda e: self._set_found("はい"))
        self.found_no_btn = ft.FilledButton("まだ見つかっていない", on_click=lambda e: self._set_found("いいえ"))
        self._sync_found_buttons()

        record_view = ft.Container(
            content=ft.Column([
                ft.Text("見つけたらすぐに記録しましょう", size=13, color="#4a7078", italic=True, font_family="Inter"),
                ft.Text("新しい記録", size=28, weight=ft.FontWeight.BOLD, font_family="Playfair Display", color="#0d5563"),
                ft.Divider(height=8),
                ft.TextField(ref=self.name_ref, label="なくした物", hint_text="例: 鍵、スマホ、財布", width=300),
                ft.Dropdown(
                    ref=self.category_ref,
                    label="カテゴリ",
                    options=([ft.dropdown.Option("", "選択してください")]
                             + [ft.dropdown.Option(c) for c in self.categories]),
                    width=300,
                ),
                ft.TextButton("カテゴリ管理", on_click=self.show_category_dialog),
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
                ft.ElevatedButton("記録する", on_click=self.on_add_record),
                ft.Divider(height=16),
                ft.Row([
                    ft.Text("記録履歴", size=16, weight=ft.FontWeight.BOLD, font_family="Playfair Display", color="#0d5563"),
                    ft.Row([
                        ft.TextButton("エクスポート", on_click=self.show_export_dialog),
                        ft.TextButton("インポート", on_click=self.show_import_dialog),
                    ]),
                ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True, run_spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                self.history_container,
            ], scroll=ft.ScrollMode.AUTO, spacing=12),
            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            expand=True,
        )

        floorplan_view = ft.Container(
            content=ft.Column([
                ft.Text("間取りを設定", size=28, weight=ft.FontWeight.BOLD, font_family="Playfair Display", color="#0d5563"),
                ft.Text("セルをタップして編集", size=12, color=ft.Colors.GREY_600, italic=True),
                self.floorplan_name_input,
                ft.Divider(height=8),
                ft.Row([
                    self.rows_input,
                    ft.Text("×", size=16),
                    self.cols_input,
                    self.cell_size_input,
                    ft.FilledButton("更新", on_click=self.on_resize_click),
                ], spacing=6, wrap=True, run_spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Text("グリッドサイズ: 最大 30×30", size=11, color=ft.Colors.GREY_500),
                ft.Row([
                    ft.TextButton("テンプレートから作成", on_click=self.open_template_selector),
                    self.undo_button,
                ], spacing=4, wrap=True),
                ft.Divider(height=8),
                ft.Row([self.floorplan_grid_container], scroll=ft.ScrollMode.AUTO, alignment=ft.MainAxisAlignment.CENTER),
                ft.Divider(height=8),
                ft.Row([
                    ft.Text("家具を並べる", size=14, weight=ft.FontWeight.BOLD, font_family="Playfair Display", color="#0d5563", expand=True),
                    ft.TextButton("✎ パレット編集", on_click=self.open_palette_editor),
                ]),
                ft.Text("家具を選んでから部屋（セル）をタップして配置", size=11, color=ft.Colors.GREY_600, italic=True),
                self.furniture_palette,
                ft.Divider(height=8),
                ft.TextButton("すべてリセット",
                    on_click=lambda e: (
                        self.resize_floorplan(3, 3, 80),
                        self.sync_floorplan_inputs(),
                    ),
                    style=ft.ButtonStyle(color=ft.Colors.RED_400)),
            ], scroll=ft.ScrollMode.AUTO, spacing=12),
            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            expand=True,
        )

        ranking_view = ft.Container(
            content=ft.Column([self.ranking_container], scroll=ft.ScrollMode.AUTO, spacing=12),
            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            expand=True,
        )
        analysis_view = ft.Container(
            content=ft.Column(
                [self.analysis_progress, self.analysis_container],
                scroll=ft.ScrollMode.AUTO, spacing=12,
            ),
            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            expand=True,
        )

        tabs = ft.Tabs(
            content=ft.Column([
                ft.TabBar(
                    tabs=[
                        ft.Tab(label="探す"),
                        ft.Tab(label="記録"),
                        ft.Tab(label="間取り"),
                        ft.Tab(label="ランキング"),
                        ft.Tab(label="分析"),
                    ],
                    indicator_color="#2e8b57",
                    label_color="#2e8b57",
                    unselected_label_color=ft.Colors.GREY_600,
                ),
                ft.TabBarView(
                    controls=[search_view, record_view, floorplan_view, ranking_view, analysis_view],
                    expand=True,
                ),
            ], expand=True, spacing=0),
            length=5,
            selected_index=0,
            expand=True,
            on_change=lambda e: self.refresh_analysis()
            if e.control.selected_index == 4 else None,
        )

        page.appbar = ft.AppBar(
            title=ft.Row([ft.Text("なくしもの探知機", weight=ft.FontWeight.BOLD, font_family="Playfair Display")], tight=True),
            bgcolor="#0f7e8c",
            color=ft.Colors.WHITE,
            center_title=True,
            actions=[
                ft.TextButton("エクスポート", on_click=self.show_export_dialog,
                              style=ft.ButtonStyle(color=ft.Colors.WHITE)),
                ft.TextButton("インポート", on_click=self.show_import_dialog,
                              style=ft.ButtonStyle(color=ft.Colors.WHITE)),
            ],
        )

        page.overlay.append(self.date_picker)
        page.add(ft.Stack([
            ft.Container(
                expand=True,
                image=ft.DecorationImage(
                    src="https://images.pexels.com/photos/11789655/pexels-photo-11789655.jpeg?auto=compress&cs=tinysrgb&w=1920&h=1080&fit=crop",
                    fit=ft.BoxFit.COVER,
                ),
                blur=72,
            ),
            ft.Container(expand=True, bgcolor=ft.Colors.with_opacity(0.62, "#f7e8d2")),
            ft.SafeArea(expand=True, content=tabs),
        ], expand=True))

        page.update()
        self.refresh()
        self.build_floorplan_grid()
        page.on_load = self.on_page_load
