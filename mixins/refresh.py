import flet as ft
from ui_components import make_sticky_note, INK_MUTED


class RefreshMixin:
    def refresh(self):
        self._render_location_chips()
        self._render_search_chips()
        done = self._render_results()
        if not done:
            self._build_result_cards()
        self._render_history()
        self._render_ranking()
        self._render_members()
        self._update_all()

    def _render_location_chips(self):
        locs = list(
            dict.fromkeys(
                r.get("location", "").strip()
                for r in self.records if r.get("location", "").strip()
            )
        )
        loc_chips = []
        for idx, loc in enumerate(locs[:10]):
            chip = make_sticky_note(
                loc,
                lambda e, l=loc: (
                    setattr(self.location_ref.current, 'value', l),
                    self.location_ref.current.update(),
                ),
                index=idx,
                size=12,
            )
            loc_chips.append(chip)
        if loc_chips:
            self.location_chips_container.controls = [
                ft.Text("よく使う場所 (タップで入力):", size=11, color=INK_MUTED),
                ft.Row(loc_chips, wrap=True, spacing=6, run_spacing=6),
            ]
        else:
            self.location_chips_container.controls = []
        self.location_chips_container.update()

    def _render_search_chips(self):
        unique = list(
            dict.fromkeys(
                r.get("name", "") for r in self.get_filtered() if r.get("name", "")
            )
        )
        chips = []
        for idx, name in enumerate(unique):
            chip = make_sticky_note(
                name,
                lambda e, n=name: self.search_from_history(n),
                index=idx,
                size=13,
            )
            chips.append(chip)
        self.chips_container.controls = (
            [ft.Row(chips, wrap=True, spacing=6, run_spacing=6)] if chips else []
        )

    def _update_all(self):
        self.chips_container.update()
        self.results_container.update()
        self.simulation_container.update()
        self.found_list_container.update()
        self.lost_list_container.update()
        self.member_list_container.update()
        self.member_records_container.update()
        self.ranking_container.update()
