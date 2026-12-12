import flet as ft
import predict
import utils


class SearchMixin:
    def get_filtered(self):
        if not self.search_cat:
            return self.records
        return [r for r in self.records if predict.category_in_filter(r.get("category", ""), self.search_cat)]

    def search_from_history(self, name):
        self.search_val = name
        self.search_ref.current.value = name
        self.search_ref.current.update()
        self.search_loading = True
        self.refresh()
        self.results, self.search_context_info = predict.unified_predict(
            name, self.records, self.search_cat,
            floorplan=getattr(self, "floorplan", None),
            person=getattr(self, "search_person", "") or None,
        )
        self.search_loading = False
        self.tabs.selected_index = 0
        self.tabs.update()
        self.refresh()

    def on_search_click(self, e):
        q = self.search_ref.current.value.strip()
        if not q:
            e.page.show_snack_bar(ft.SnackBar(content=ft.Text("なくした物を入力してください")))
            self.results = []
            self.refresh()
            return
        self.search_val = q
        self.search_loading = True
        self.refresh()
        self.results, self.search_context_info = predict.unified_predict(
            q, self.records, self.search_cat,
            floorplan=getattr(self, "floorplan", None),
            person=getattr(self, "search_person", "") or None,
        )
        self.search_loading = False
        self.refresh()

    def on_search_cat_change(self, e):
        self.search_cat = e.control.value
        self.results = None
        self.refresh()

    def on_search_person_change(self, e):
        self.search_person = e.control.value or ""
        self.results = None
        self.refresh()

    def _on_record_not_found(self, e):
        q = (self.search_val or "").strip()
        if not q:
            e.page.show_snack_bar(ft.SnackBar(content=ft.Text("検索キーワードが必要です"), bgcolor=ft.Colors.RED_400))
            return
        self.found_flag = "いいえ"
        self.name_ref.current.value = q
        self.date_ref.current.value = ""
        self.location_ref.current.value = ""
        self.name_ref.current.update()
        self.date_ref.current.update()
        self.location_ref.current.update()
        # 検索時の「なくした人」をそのまま記録フォームに引き継ぐ
        lost_ref = getattr(self, "lost_by_ref", None)
        found_ref = getattr(self, "found_by_ref", None)
        if lost_ref is not None and getattr(lost_ref, "current", None) is not None:
            person = (getattr(self, "search_person", "") or "").strip()
            lost_ref.current.value = person if person in getattr(self, "members", []) else ""
            lost_ref.current.update()
        if found_ref is not None and getattr(found_ref, "current", None) is not None:
            found_ref.current.value = ""
            found_ref.current.update()
        self.tabs.selected_index = 1
        self.tabs.update()

    def _render_results(self):
        if self.search_loading:
            self.results_container.controls = [ft.ProgressBar(color=ft.Colors.TEAL_600)]
            self.simulation_container.controls = []
            return True
        if self.results is None:
            self.results_container.controls = [
                ft.Text("アイテムを入力して「探す」を押してください", color=ft.Colors.GREY_600)
            ]
            self.simulation_container.controls = []
            return True
        if not self.results:
            self.results_container.controls = [
                ft.Text("該当する記録がありません", color=ft.Colors.GREY_500),
                ft.Text("見つからなかった場合は「未解決」として記録できます", size=11, color=ft.Colors.GREY_600, italic=True),
                ft.FilledButton("未解決のまま記録する", on_click=self._on_record_not_found),
            ]
            self.simulation_container.controls = []
            return True
        return False

    def _build_result_cards(self):
        name = self.search_val.strip()
        is_default = "一般的な傾向" in self.search_context_info
        rc = [
            ft.Text(
                f"「{name}」が見つかりそうな場所",
                size=17, weight=ft.FontWeight.BOLD, color=ft.Colors.TEAL_800,
            ),
        ]
        if is_default:
            rc.append(
                ft.Text(
                    "まだ記録が少ないため、一般的な傾向を表示しています",
                    size=11, color=BADGE_WARN_INK, italic=True,
                )
            )
        rc.append(ft.Text(self.search_context_info, size=12, color=ft.Colors.GREY_600))
        if is_default:
            rc.append(
                ft.Text(
                    "このアイテムを実際に見つけたら記録しましょう！精度が上がります",
                    size=11, color=ft.Colors.GREY_500, italic=True,
                )
            )
        rc.append(ft.Divider(height=4))

        from ui_components import (
            make_bar, make_card, PAPER_BG, PAPER_ALT_BG, INK_DARK, INK_TEAL, INK_MUTED,
            RULE_COLOR, ACCENT_SKY, BADGE_WARN_INK, USER_FONT,
        )

        matched_records = [
            r for r in self.get_filtered() if utils.fuzzy_match(name, r.get("name", ""))
        ]
        for loc, w, pct, is_top in self.results:
            color = INK_TEAL if is_top else ACCENT_SKY
            contributing = [r for r in matched_records if r.get("location", "") == loc]
            contrib_text = ""
            if contributing:
                tops = contributing[:3]
                names_list = list(dict.fromkeys(r["name"] for r in tops))
                contrib_text = "根拠: " + ", ".join(names_list)
            title_row = [
                ft.Text(
                    loc,
                    size=13, font_family=USER_FONT,
                    color=INK_DARK,
                    weight=(ft.FontWeight.BOLD if is_top else ft.FontWeight.W_500),
                    expand=True,
                ),
            ]
            if is_top:
                title_row.append(
                    ft.Container(
                        content=ft.Text("最有力", size=10, color=ft.Colors.WHITE, weight=ft.FontWeight.BOLD),
                        padding=ft.Padding.symmetric(horizontal=7, vertical=2),
                        bgcolor=INK_TEAL,
                        border_radius=4,
                    )
                )
            title_row.append(ft.Text(f"{pct:.0f}%", size=12, weight=ft.FontWeight.BOLD, color=color))
            card = make_card(
                ft.Column([
                    ft.Row(title_row, spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    make_bar(pct, INK_TEAL if is_top else ACCENT_SKY),
                    ft.Text(contrib_text, size=10, font_family=USER_FONT, color=INK_MUTED, italic=True)
                    if contrib_text else ft.Container(),
                ], spacing=4, tight=True),
                padding=10,
                bgcolor=PAPER_ALT_BG if is_top else PAPER_BG,
                border_color=RULE_COLOR,
                border_radius=12,
                accent_color=INK_TEAL if is_top else RULE_COLOR,
            )
            rc.append(card)
        self.results_container.controls = rc
        self.simulation_container.controls = []
