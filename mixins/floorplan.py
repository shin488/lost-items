import copy
import json
import time

import flet as ft
import storage
from constants import (
    MAX_GRID,
    FLOORPLAN_FURNITURE_PALETTE,
    FLOORPLAN_TEMPLATES,
    ROOM_NAME_PRESETS,
)
from ui_components import PAPER_BG, RULE_COLOR, INK_DARK, INK_TEAL, ACCENT_CORAL, ACCENT_MUSTARD, USER_FONT, dialog_width

_ROOM_PALETTE = [
    (("リビング", "居間"), ("#fef9e7", "#d9a441")),
    (("キッチン", "台所"), ("#f2f8ee", "#7aa874")),
    (("寝室", "子ども", "書斎"), ("#f4f1fa", "#9a86c8")),
    (("浴室", "洗面", "トイレ", "風呂"), ("#eef5fb", "#5b8db8")),
    (("玄関", "廊下", "ベランダ", "庭"), ("#fdf2ee", "#d96b43")),
]


def _room_note_colors(room_name):
    for keywords, colors in _ROOM_PALETTE:
        if any(k in room_name for k in keywords):
            return colors
    return (PAPER_BG, INK_TEAL)


class FloorplanMixin:
    @staticmethod
    def _safe_update(control):
        """ダイアログ表示前など、まだページに未接続のコントロールは update しない。"""
        try:
            if getattr(control, "page", None):
                control.update()
        except Exception:
            pass

    def build_floorplan_grid(self):
        rows = self.floorplan["rows"]
        cols = self.floorplan["cols"]
        raw_cs = self.floorplan.get("cell_size", 80)
        try:
            page_w = float(getattr(self.page, "width", 0) or 0)
        except Exception:
            page_w = 0
        disp_cs = raw_cs
        if page_w > 0 and cols:
            fit_cs = int((page_w - 72) // cols)
            disp_cs = min(raw_cs, fit_cs) if fit_cs >= 54 else 54
        group_reps = self._room_group_representatives(self.floorplan.get("cells", []))
        grid_rows = []
        for r in range(rows):
            row_cells = []
            for c in range(cols):
                cell = next(
                    (x for x in self.floorplan.get("cells", []) if x.get("r") == r and x.get("c") == c),
                    None,
                )
                label = cell.get("room", "") if cell else ""
                display_label = label
                if cell and cell.get("group") and group_reps.get(cell.get("group")) != (r, c):
                    display_label = ""
                furn_names = [f.get("name", "") for f in cell.get("furniture", [])] if cell else []
                cs = disp_cs
                if furn_names:
                    display = ", ".join(furn_names[:3])
                    if len(furn_names) > 3:
                        display += "…"
                    inner = [
                        ft.Text(display, size=10, font_family=USER_FONT, weight=ft.FontWeight.BOLD, color=INK_TEAL,
                                text_align=ft.TextAlign.CENTER, no_wrap=True,
                                overflow=ft.TextOverflow.ELLIPSIS)
                    ]
                    inner.append(
                        ft.Container(
                            content=ft.Text("✕", size=12, color=ft.Colors.RED_400, text_align=ft.TextAlign.CENTER),
                            width=max(24, cs - 12), height=30,
                            alignment=ft.Alignment.CENTER,
                            bgcolor=ft.Colors.with_opacity(0.8, ft.Colors.RED_50),
                            border=ft.Border.all(1, ft.Colors.RED_200),
                            border_radius=10,
                            on_click=lambda e, rr=r, cc=c: self.prompt_delete_cell_furniture(rr, cc),
                            ink=True,
                        )
                    )
                else:
                    inner = [
                        ft.Text(
                            display_label,
                            size=11, font_family=USER_FONT,
                            weight=ft.FontWeight.BOLD,
                            text_align=ft.TextAlign.CENTER,
                            max_lines=2,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        )
                    ]
                if cell:
                    bg, accent = _room_note_colors(label)
                    _grp = cell.get("group")

                    def _same_group(rr, cc):
                        if not _grp:
                            return False
                        nb = next(
                            (x for x in self.floorplan.get("cells", [])
                             if x.get("r") == rr and x.get("c") == cc),
                            None,
                        )
                        return bool(nb and nb.get("group") == _grp)

                    _none = ft.BorderSide(1, RULE_COLOR, style=ft.BorderStyle.NONE)
                    cell_border = ft.Border.only(
                        left=_none if _same_group(r, c - 1) else ft.BorderSide(4, accent),
                        top=_none if _same_group(r - 1, c) else ft.BorderSide(1, RULE_COLOR),
                        right=_none if _same_group(r, c + 1) else ft.BorderSide(1, RULE_COLOR),
                        bottom=_none if _same_group(r + 1, c) else ft.BorderSide(1, RULE_COLOR),
                    )
                    if (r, c) == getattr(self, "_room_link_source", None):
                        cell_border = ft.Border.all(3, ACCENT_CORAL)
                    cell_radius = ft.BorderRadius.only(top_left=2, bottom_left=2, top_right=6, bottom_right=6)
                else:
                    bg = "#f7f1e3"
                    cell_border = ft.Border.all(1, "#e5dccb")
                    cell_radius = 4
                cont = ft.Container(
                    content=ft.Column(inner, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=1, tight=True),
                    width=cs, height=int(cs * 0.75),
                    bgcolor=bg,
                    border=cell_border,
                    border_radius=cell_radius, alignment=ft.Alignment.CENTER, ink=True,
                    on_click=lambda e, rr=r, cc=c: self.on_floorplan_cell_click(e, rr, cc),
                )
                row_cells.append(cont)
            grid_rows.append(ft.Row(row_cells, spacing=3, alignment=ft.MainAxisAlignment.CENTER))
        controls = grid_rows
        if page_w > 0 and cols and cols * disp_cs + (cols - 1) * 3 > page_w - 72:
            controls = [
                ft.Text("横にスクロールできます", size=11, color=ft.Colors.GREY_600, italic=True)
            ] + grid_rows
        self.floorplan_grid_container.controls = controls
        self.floorplan_grid_container.update()

    def build_furniture_palette(self):
        names = getattr(self, "furniture_palette_names", None) or FLOORPLAN_FURNITURE_PALETTE
        self.furniture_chips = {}
        chips = []
        for name in names:
            chip = ft.Container(
                content=ft.Text(name, size=12, font_family=USER_FONT, weight=ft.FontWeight.W_600, color=INK_DARK, text_align=ft.TextAlign.CENTER),
                width=92, height=38,
                bgcolor="#fef9e7",
                border=ft.Border.only(
                    left=ft.BorderSide(4, ACCENT_MUSTARD),
                    top=ft.BorderSide(1, RULE_COLOR),
                    right=ft.BorderSide(1, RULE_COLOR),
                    bottom=ft.BorderSide(1, RULE_COLOR),
                ),
                border_radius=ft.BorderRadius.only(top_left=2, bottom_left=2, top_right=6, bottom_right=6),
                alignment=ft.Alignment.CENTER, ink=True,
                on_click=lambda e, n=name: self.on_furniture_tap(n),
            )
            self.furniture_chips[name] = chip
            chips.append(chip)
        self.furniture_palette.controls = chips

    def on_furniture_tap(self, name):
        if self.furn_placing == name:
            self.furn_placing = None
            self.update_furniture_palette()
            return
        self.furn_placing = name
        self.update_furniture_palette()

    def update_furniture_palette(self):
        for name, chip in self.furniture_chips.items():
            selected = (self.furn_placing == name)
            chip.bgcolor = "#e3f2ef" if selected else "#fef9e7"
            chip.border = ft.Border.only(
                left=ft.BorderSide(5 if selected else 4, INK_TEAL if selected else ACCENT_MUSTARD),
                top=ft.BorderSide(1, INK_TEAL if selected else RULE_COLOR),
                right=ft.BorderSide(1, INK_TEAL if selected else RULE_COLOR),
                bottom=ft.BorderSide(1, INK_TEAL if selected else RULE_COLOR),
            )
            self._safe_update(chip)

    def register_furniture_name(self, name):
        """新しく入力された家具名を家具パレットに追加する。既にあれば何もしない。"""
        name = (name or "").strip()
        if not name:
            return False
        if name in getattr(self, "furniture_palette_names", []):
            return False
        self._set_palette(self.furniture_palette_names + [name])
        return True

    def on_floorplan_cell_click(self, e, r, c):
        # 「✕」タップからの同じセルへのクリックは、削除済みなので無視する
        if time.time() - self._cell_tap_guard_ts < 0.5:
            return
        if getattr(self, "_room_link_mode", False):
            self._handle_room_link_tap(r, c)
            return
        if self.furn_placing:
            name = self.furn_placing
            self.furn_placing = None
            self.update_furniture_palette()
            self._place_furniture(r, c, name)
            return
        self.edit_cell_dialog(r, c)

    # ---- 部屋をつなげる（複数セルを1つの部屋として扱う）----
    def _find_cell(self, r, c):
        return next(
            (x for x in self.floorplan.get("cells", []) if x.get("r") == r and x.get("c") == c),
            None,
        )

    def _group_cells(self, cell):
        if not cell:
            return []
        group = cell.get("group")
        if not group:
            return [cell]
        return [x for x in self.floorplan.get("cells", []) if x.get("group") == group]

    @staticmethod
    def _room_group_representatives(cells):
        """グループごとの代表セル（最上行の最右セル）。部屋名はここにだけ表示する。"""
        reps = {}
        for x in cells or []:
            g = x.get("group")
            if not g:
                continue
            key = (x.get("r", 0), x.get("c", 0))
            cur = reps.get(g)
            if cur is None or key[0] < cur[0] or (key[0] == cur[0] and key[1] > cur[1]):
                reps[g] = key
        return reps

    def _rename_room_group(self, cell, new_room):
        for x in self._group_cells(cell):
            x["room"] = new_room

    def _link_snack(self, msg, ok=True):
        try:
            self.page.show_snack_bar(ft.SnackBar(
                content=ft.Text(msg),
                bgcolor=ft.Colors.TEAL_400 if ok else ft.Colors.RED_400,
            ))
        except Exception:
            pass

    def unlink_room_cell(self, r, c):
        cell = self._find_cell(r, c)
        if not cell or not cell.get("group"):
            return False
        self._snapshot_floorplan()
        cell.pop("group", None)
        storage.save_floorplan(self.floorplan)
        self.build_floorplan_grid()
        self._link_snack("このセルのつながりを解除しました")
        return True

    def toggle_room_link_mode(self, e=None):
        self._room_link_mode = not getattr(self, "_room_link_mode", False)
        self._room_link_source = None
        if self._room_link_mode:
            self.furn_placing = None
            try:
                self.update_furniture_palette()
            except Exception:
                pass
            self._link_snack("広げたい部屋のセルをタップしてください")
        button = getattr(self, "room_link_button", None)
        if button is not None:
            button.text = "つなげるモード中（タップで終了）" if self._room_link_mode else "部屋をつなげる"
            button.style = (
                ft.ButtonStyle(bgcolor=ACCENT_CORAL, color=ft.Colors.WHITE)
                if self._room_link_mode else None
            )
            try:
                button.update()
            except Exception:
                pass
        self.build_floorplan_grid()

    def _handle_room_link_tap(self, r, c):
        cells = self.floorplan.setdefault("cells", [])
        if self._room_link_source is None:
            cell = self._find_cell(r, c)
            if not cell or not (cell.get("room") or "").strip():
                self._link_snack("先に部屋名を付けたセルをタップしてください", ok=False)
                return
            self._room_link_source = (r, c)
            self.build_floorplan_grid()
            self._link_snack(f"「{cell['room'].strip()}」を広げる範囲の対角のセルをタップしてください")
            return
        src_r, src_c = self._room_link_source
        if (r, c) == (src_r, src_c):
            self._room_link_source = None
            self.build_floorplan_grid()
            self._link_snack("つなげるのをやめました")
            return
        src = self._find_cell(src_r, src_c)
        if not src:
            self._room_link_source = None
            self.build_floorplan_grid()
            return
        src_room = (src.get("room") or "").strip()
        r1, r2 = min(src_r, r), max(src_r, r)
        c1, c2 = min(src_c, c), max(src_c, c)
        area = (r2 - r1 + 1) * (c2 - c1 + 1)
        if area > 400:
            self._link_snack("広すぎます。範囲を分けてつなげてください", ok=False)
            return
        self._snapshot_floorplan()
        gid = src.get("group") or f"g{int(time.time() * 1000)}"
        for rr in range(r1, r2 + 1):
            for cc in range(c1, c2 + 1):
                x = self._find_cell(rr, cc)
                if x is None:
                    cells.append({"r": rr, "c": cc, "room": src_room, "furniture": [], "group": gid})
                else:
                    x["group"] = gid
                    x["room"] = src_room
        self._room_link_source = None
        storage.save_floorplan(self.floorplan)
        self.build_floorplan_grid()
        self._link_snack(f"「{src_room}」を{area}セルに広げました")

    # ---- Undo ----
    def _snapshot_floorplan(self):
        history = getattr(self, "_floorplan_history", None)
        if history is None:
            history = self._floorplan_history = []
        history.append(json.dumps(self.floorplan, ensure_ascii=False))
        if len(history) > 10:
            history.pop(0)
        self._update_undo_button()

    def _update_undo_button(self):
        btn = getattr(self, "undo_button", None)
        if btn is None:
            return
        btn.disabled = not getattr(self, "_floorplan_history", [])
        try:
            btn.update()
        except Exception:
            pass

    def undo_floorplan(self, e=None):
        history = getattr(self, "_floorplan_history", None) or []
        if not history:
            return
        self.floorplan = json.loads(history.pop())
        storage.save_floorplan(self.floorplan)
        self.sync_floorplan_inputs()
        self.build_floorplan_grid()
        self._update_undo_button()
        if self.page:
            self.page.show_snack_bar(ft.SnackBar(content=ft.Text("間取りを元に戻しました")))

    def sync_floorplan_inputs(self):
        """undo・テンプレート適用後に画面上の入力欄を現在の間取りに合わせる。"""
        pairs = [
            (getattr(self, "rows_input", None), str(self.floorplan.get("rows", 3))),
            (getattr(self, "cols_input", None), str(self.floorplan.get("cols", 3))),
            (getattr(self, "cell_size_input", None), str(self.floorplan.get("cell_size", 80))),
            (getattr(self, "floorplan_name_input", None), self.floorplan.get("name", "")),
        ]
        for control, value in pairs:
            if control is None:
                continue
            control.value = value
            try:
                control.update()
            except Exception:
                pass

    def _place_furniture(self, r, c, name):
        cells = self.floorplan.setdefault("cells", [])
        cell = next((x for x in cells if x.get("r") == r and x.get("c") == c), None)
        if cell is not None and any(f.get("name") == name for f in cell.get("furniture", [])):
            return
        self._snapshot_floorplan()
        if cell is None:
            cell = {"r": r, "c": c, "room": "", "furniture": []}
            cells.append(cell)
        furniture = cell.setdefault("furniture", [])
        furniture.append({"name": name, "spots": []})
        storage.save_floorplan(self.floorplan)
        self.build_floorplan_grid()

    def _drop_cell_if_empty(self, cell):
        """家具がなく、部屋名も未設定（または自動の「部屋」）のセルは削除して空白に戻す。"""
        if not cell or cell.get("furniture"):
            return
        if cell.get("group"):
            return
        if (cell.get("room") or "").strip() not in ("", "部屋"):
            return
        cells = self.floorplan.get("cells", [])
        self.floorplan["cells"] = [x for x in cells if x is not cell]

    def _clean_empty_floorplan_cells(self):
        """保存済みデータから、家具も部屋名もない空セル（自動「部屋」含む）を取り除く。"""
        cells = self.floorplan.get("cells", [])
        kept = [
            x for x in cells
            if x.get("furniture") or x.get("group") or (x.get("room") or "").strip() not in ("", "部屋")
        ]
        if len(kept) != len(cells):
            self.floorplan["cells"] = kept
            return True
        return False

    def delete_cell_furniture(self, r, c, name):
        cell = next((x for x in self.floorplan.get("cells", []) if x.get("r") == r and x.get("c") == c), None)
        if not cell:
            return
        furniture = cell.setdefault("furniture", [])
        kept = [f for f in furniture if f.get("name") != name]
        if len(kept) != len(furniture):
            self._snapshot_floorplan()
            cell["furniture"] = kept
            self._drop_cell_if_empty(cell)
            storage.save_floorplan(self.floorplan)
            self._cell_tap_guard_ts = time.time()
            self.build_floorplan_grid()
            self.page.show_snack_bar(ft.SnackBar(content=ft.Text(f"「{name}」を削除しました")))

    def prompt_delete_cell_furniture(self, r, c):
        """セル内の家具を選んで削除する。1件だけなら即削除。"""
        cell = next((x for x in self.floorplan.get("cells", []) if x.get("r") == r and x.get("c") == c), None)
        if not cell or not cell.get("furniture"):
            return
        furniture = cell.get("furniture", [])
        if len(furniture) == 1:
            self.delete_cell_furniture(r, c, furniture[0].get("name", ""))
            return

        def remove(name):
            dlg.open = False
            dlg.update()
            self.delete_cell_furniture(r, c, name)

        items = [
            ft.Container(
                content=ft.Row([
                    ft.Text(f.get("name", ""), size=14, font_family=USER_FONT, expand=True),
                    ft.Text("✕", size=13, color=ft.Colors.RED_400),
                ]),
                padding=10,
                bgcolor=ft.Colors.AMBER_50,
                border=ft.Border.all(1, ft.Colors.AMBER_200),
                border_radius=6,
                ink=True,
                on_click=lambda e, n=f.get("name", ""): remove(n),
            )
            for f in furniture
        ]
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("削除する家具を選択"),
            content=ft.Column(items, tight=True, spacing=4, width=280,
                              scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton("キャンセル",
                                   on_click=lambda e: (setattr(dlg, "open", False), dlg.update()))],
        )
        self.page.show_dialog(dlg)

    def edit_cell_dialog(self, r, c):
        def find_cell():
            return next(
                (x for x in self.floorplan.get("cells", []) if x.get("r") == r and x.get("c") == c),
                None,
            )
        existing = find_cell()
        known_rooms = [
            x.get("room", "").strip()
            for x in self.floorplan.get("cells", [])
            if x.get("room", "").strip()
        ]
        room_options = list(dict.fromkeys(ROOM_NAME_PRESETS + known_rooms))[:24]
        room_input = ft.TextField(
            label="部屋名", hint_text="例: リビング",
            value=existing.get("room", "") if existing else "", width=250,
        )

        def pick_room(name):
            room_input.value = name
            self._safe_update(room_input)

        room_chips = ft.Row(
            [
                ft.Container(
                    content=ft.Text(r, size=11, font_family=USER_FONT),
                    padding=ft.Padding.only(left=8, right=8, top=7, bottom=7),
                    bgcolor=ft.Colors.AMBER_100,
                    border=ft.Border.all(1, ft.Colors.AMBER_200),
                    border_radius=8,
                    ink=True,
                    on_click=lambda e, n=r: pick_room(n),
                )
                for r in room_options
            ],
            wrap=True, spacing=4, run_spacing=4,
        )
        furniture_list = ft.Column(spacing=4)

        def rebuild_furniture_ui():
            cell = find_cell()
            if not cell:
                furniture_list.controls = [
                    ft.Text("先に部屋名を入力して保存してください", size=12, color=ft.Colors.GREY_500, italic=True)
                ]
            else:
                items = []
                for fi, furn in enumerate(cell.get("furniture", [])):
                    spot_chips = []
                    for si, spot in enumerate(furn.get("spots", [])):
                        chip = ft.Container(
                            content=ft.Row([
                                ft.Text(spot, size=11, font_family=USER_FONT),
                                ft.Text("✕", size=10, color=ft.Colors.RED_400),
                            ], spacing=2),
                            padding=ft.Padding.only(left=8, right=6, top=7, bottom=7),
                            bgcolor=ft.Colors.AMBER_100,
                            border_radius=8,
                            on_click=lambda e, f=fi, s=si: delete_spot(f, s),
                            ink=True,
                        )
                        spot_chips.append(chip)
                    items.append(ft.Container(
                        content=ft.Column([
                            ft.Row([
                                ft.Text(furn.get("name", ""), size=14, weight=ft.FontWeight.BOLD, expand=True),
                                ft.TextButton("＋スポット",
                                    on_click=lambda e, fn=furn.get("name", ""): add_spot_dialog(fn)),
                                ft.TextButton("削除",
                                    on_click=lambda e, f=fi: delete_furniture(f),
                                    style=ft.ButtonStyle(color=ft.Colors.RED_400)),
                            ]),
                            ft.Row(spot_chips, wrap=True, spacing=4) if spot_chips
                            else ft.Text("スポット未設定", size=11, color=ft.Colors.GREY_500, italic=True),
                        ], spacing=2),
                        padding=8,
                        bgcolor=ft.Colors.with_opacity(0.8, ft.Colors.AMBER_50),
                        border=ft.Border.all(1, ft.Colors.AMBER_200),
                        border_radius=6,
                    ))
                if not items:
                    items.append(
                        ft.Text("家具がありません。「＋家具を追加」してください",
                                size=12, color=ft.Colors.GREY_500, italic=True)
                    )
                furniture_list.controls = items
            self._safe_update(furniture_list)

        def delete_furniture(fi):
            cell = find_cell()
            if cell and fi < len(cell.get("furniture", [])):
                self._snapshot_floorplan()
                cell["furniture"].pop(fi)
                self._drop_cell_if_empty(cell)
                storage.save_floorplan(self.floorplan)
                rebuild_furniture_ui()

        def delete_spot(fi, si):
            cell = find_cell()
            if cell and fi < len(cell.get("furniture", [])):
                spots = cell["furniture"][fi].get("spots", [])
                if si < len(spots):
                    self._snapshot_floorplan()
                    spots.pop(si)
                    storage.save_floorplan(self.floorplan)
                    rebuild_furniture_ui()

        def add_furniture_dialog(ev):
            furn_input = ft.TextField(label="家具名", hint_text="例: ソファ, 机, 本棚", width=250)

            def confirm(ev2):
                name = (furn_input.value or "").strip()
                if not name:
                    ev2.page.show_snack_bar(ft.SnackBar(content=ft.Text("家具名を入力してください")))
                    return
                self._snapshot_floorplan()
                cell = find_cell()
                if not cell:
                    self.floorplan["cells"].append({
                        "r": r, "c": c,
                        "room": (room_input.value or "").strip(),
                        "furniture": [],
                    })
                    cell = self.floorplan["cells"][-1]
                cell.setdefault("furniture", []).append({"name": name, "spots": []})
                storage.save_floorplan(self.floorplan)
                added_to_palette = self.register_furniture_name(name)
                sub_dlg.open = False
                sub_dlg.update()
                rebuild_furniture_ui()
                if added_to_palette:
                    self.page.show_snack_bar(ft.SnackBar(
                        content=ft.Text(f"「{name}」を家具パレットにも追加しました")))
            sub_dlg = ft.AlertDialog(
                modal=True, title=ft.Text("家具を追加"),
                content=furn_input,
                actions=[
                    ft.TextButton("キャンセル", on_click=lambda e: setattr(sub_dlg, 'open', False) or sub_dlg.update()),
                    ft.FilledButton("追加", on_click=confirm),
                ],
            )
            self.page.show_dialog(sub_dlg)

        def add_spot_dialog(furn_name):
            spot_input = ft.TextField(label="スポット名", hint_text="例: 隙間, 天板, 引き出し", width=250)

            def confirm(ev2):
                name = spot_input.value.strip()
                if not name:
                    ev2.page.show_snack_bar(ft.SnackBar(content=ft.Text("スポット名を入力してください")))
                    return
                cell = find_cell()
                if cell:
                    for f in cell.setdefault("furniture", []):
                        if f.get("name") == furn_name:
                            self._snapshot_floorplan()
                            f.setdefault("spots", []).append(name)
                            break
                    storage.save_floorplan(self.floorplan)
                    sub_dlg.open = False
                    sub_dlg.update()
                    rebuild_furniture_ui()
            sub_dlg = ft.AlertDialog(
                modal=True, title=ft.Text(f"「{furn_name}」にスポットを追加"),
                content=spot_input,
                actions=[
                    ft.TextButton("キャンセル", on_click=lambda e: setattr(sub_dlg, 'open', False) or sub_dlg.update()),
                    ft.FilledButton("追加", on_click=confirm),
                ],
            )
            self.page.show_dialog(sub_dlg)

        def save_cell(ev):
            room = (room_input.value or "").strip()
            if not room:
                ev.page.show_snack_bar(ft.SnackBar(content=ft.Text("部屋名を入力してください")))
                return
            self._snapshot_floorplan()
            cell = find_cell()
            if cell:
                self._rename_room_group(cell, room)
            else:
                self.floorplan["cells"].append({"r": r, "c": c, "room": room, "furniture": []})
            storage.save_floorplan(self.floorplan)
            dlg.open = False
            dlg.update()
            self.build_floorplan_grid()

        def delete_cell(ev):
            self._snapshot_floorplan()
            self.floorplan["cells"] = [
                x for x in self.floorplan.get("cells", [])
                if not (x.get("r") == r and x.get("c") == c)
            ]
            storage.save_floorplan(self.floorplan)
            dlg.open = False
            dlg.update()
            self.build_floorplan_grid()

        rebuild_furniture_ui()
        dlg_actions = [
            ft.FilledButton("保存", on_click=save_cell),
            ft.TextButton("キャンセル", on_click=lambda e: setattr(dlg, 'open', False) or dlg.update()),
        ]
        if existing and existing.get("group"):
            def unlink_ev(ev):
                if self.unlink_room_cell(r, c):
                    dlg.open = False
                    try:
                        dlg.update()
                    except Exception:
                        pass

            dlg_actions.insert(0, ft.TextButton("つながりを解除", on_click=unlink_ev))
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(
                f"「{existing.get('room', '') if existing else f'セル ({r+1},{c+1})'}」を編集"
            ),
            content=ft.Column([
                room_input,
                ft.Text("候補から選ぶ", size=11, color=ft.Colors.GREY_600),
                room_chips,
                ft.Divider(height=4),
                ft.Row([
                    ft.Text("家具・スポット", size=13, weight=ft.FontWeight.BOLD, color=ft.Colors.TEAL_800, expand=True),
                    ft.TextButton("＋家具を追加", on_click=add_furniture_dialog),
                ]),
                furniture_list,
            ], tight=True, spacing=8, width=dialog_width(getattr(self, "page", None), 350), scroll=ft.ScrollMode.AUTO),
            actions=dlg_actions,
        )
        self.page.show_dialog(dlg)

    def on_floorplan_name_change(self, e):
        self.floorplan["name"] = (e.control.value or "").strip()
        storage.save_floorplan(self.floorplan)

    def resize_floorplan(self, rows, cols, cell_size=None):
        old_cells = self.floorplan.get("cells", [])
        new_cells = [c for c in old_cells if c.get("r", 0) < rows and c.get("c", 0) < cols]
        self._snapshot_floorplan()
        self.floorplan["rows"] = rows
        self.floorplan["cols"] = cols
        self.floorplan["cells"] = new_cells
        if cell_size is not None:
            self.floorplan["cell_size"] = cell_size
        storage.save_floorplan(self.floorplan)
        self.build_floorplan_grid()

    # ---- テンプレート ----
    def apply_floorplan_template(self, name):
        tpl = FLOORPLAN_TEMPLATES.get(name)
        if not tpl:
            return
        self._snapshot_floorplan()
        self.floorplan = {
            "name": name,
            "rows": tpl.get("rows", 3),
            "cols": tpl.get("cols", 3),
            "cell_size": tpl.get("cell_size", 80),
            "cells": copy.deepcopy(tpl.get("cells", [])),
        }
        storage.save_floorplan(self.floorplan)
        self.sync_floorplan_inputs()
        self.build_floorplan_grid()
        self.page.show_snack_bar(
            ft.SnackBar(content=ft.Text(f"テンプレート「{name}」を適用しました"))
        )

    def open_template_selector(self, e=None):
        def confirm(name):
            dlg.open = False
            dlg.update()

            def apply(ev):
                confirm_dlg.open = False
                confirm_dlg.update()
                self.apply_floorplan_template(name)

            confirm_dlg = ft.AlertDialog(
                modal=True,
                title=ft.Text(f"「{name}」を適用"),
                content=ft.Text("現在の間取りは上書きされます。よろしいですか？"),
                actions=[
                    ft.TextButton(
                        "キャンセル",
                        on_click=lambda ev: (setattr(confirm_dlg, "open", False), confirm_dlg.update()),
                    ),
                    ft.FilledButton("適用", on_click=apply),
                ],
            )
            self.page.show_dialog(confirm_dlg)

        items = []
        for tpl_name, tpl in FLOORPLAN_TEMPLATES.items():
            items.append(ft.Container(
                content=ft.Row([
                    ft.Text(tpl_name, size=14, weight=ft.FontWeight.BOLD, expand=True),
                    ft.Text(f"{tpl.get('rows', 3)}×{tpl.get('cols', 3)}",
                            size=11, color=ft.Colors.GREY_600),
                ]),
                padding=12,
                bgcolor=ft.Colors.AMBER_50,
                border=ft.Border.all(1, ft.Colors.AMBER_200),
                border_radius=6,
                ink=True,
                on_click=lambda ev, n=tpl_name: confirm(n),
            ))
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("テンプレートから作成"),
            content=ft.Column(items, tight=True, spacing=4, width=280),
            actions=[
                ft.TextButton(
                    "キャンセル",
                    on_click=lambda ev: (setattr(dlg, "open", False), dlg.update()),
                )
            ],
        )
        self.page.show_dialog(dlg)

    # ---- 家具パレット編集 ----
    def _set_palette(self, names):
        cleaned = []
        for n in names:
            s = (n or "").strip()
            if s and s not in cleaned:
                cleaned.append(s)
        if not cleaned:
            cleaned = FLOORPLAN_FURNITURE_PALETTE[:]
        self.furniture_palette_names = cleaned
        if getattr(self, "furn_placing", None) not in cleaned:
            self.furn_placing = None
        storage.save_furniture_palette(cleaned)
        self.build_furniture_palette()
        try:
            self.furniture_palette.update()
        except Exception:
            pass
        self.update_furniture_palette()

    def open_palette_editor(self, e=None):
        list_col = ft.Column(spacing=4)
        name_input = ft.TextField(label="家具名", hint_text="例: 加湿器", width=200)

        def snack(msg, color=ft.Colors.RED_400):
            self.page.show_snack_bar(ft.SnackBar(content=ft.Text(msg), bgcolor=color))

        def move(i, delta):
            names = list(self.furniture_palette_names)
            j = i + delta
            if 0 <= j < len(names):
                names[i], names[j] = names[j], names[i]
                self._set_palette(names)
                refresh_list()

        def remove(name):
            if len(self.furniture_palette_names) <= 1:
                snack("家具は最低1つ必要です")
                return
            self._set_palette([n for n in self.furniture_palette_names if n != name])
            refresh_list()

        def refresh_list():
            names = self.furniture_palette_names
            items = []
            for idx, name in enumerate(names):
                row_controls = [ft.Text(name, size=13, font_family=USER_FONT, expand=True)]
                if idx > 0:
                    row_controls.append(
                        ft.TextButton("↑", on_click=lambda ev, i=idx: move(i, -1))
                    )
                if idx < len(names) - 1:
                    row_controls.append(
                        ft.TextButton("↓", on_click=lambda ev, i=idx: move(i, 1))
                    )
                row_controls.append(
                    ft.TextButton(
                        "✕",
                        on_click=lambda ev, n=name: remove(n),
                        style=ft.ButtonStyle(color=ft.Colors.RED_400),
                    )
                )
                items.append(ft.Container(
                    content=ft.Row(row_controls, spacing=0),
                    padding=ft.Padding.only(left=10, right=4, top=2, bottom=2),
                    bgcolor=ft.Colors.AMBER_50,
                    border=ft.Border.all(1, ft.Colors.AMBER_200),
                    border_radius=6,
                ))
            list_col.controls = items
            try:
                self._safe_update(list_col)
            except Exception:
                pass

        def add(ev):
            name = (name_input.value or "").strip()
            if not name:
                snack("家具名を入力してください")
                return
            if name in self.furniture_palette_names:
                snack("すでに追加されています")
                return
            self._set_palette(self.furniture_palette_names + [name])
            name_input.value = ""
            try:
                name_input.update()
            except Exception:
                pass
            refresh_list()

        def reset_default(ev):
            self._set_palette(FLOORPLAN_FURNITURE_PALETTE[:])
            refresh_list()

        refresh_list()
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("家具パレットを編集"),
            content=ft.Column([
                ft.Row([name_input, ft.FilledButton("追加", on_click=add)], spacing=6),
                ft.Divider(height=4),
                ft.Text("↑↓で並べ替え、✕で削除（既存の配置は消えません）",
                        size=11, color=ft.Colors.GREY_600),
                list_col,
            ], tight=True, spacing=6, width=dialog_width(getattr(self, "page", None), 320), scroll=ft.ScrollMode.AUTO),
            actions=[
                ft.TextButton("初期に戻す", on_click=reset_default),
                ft.TextButton(
                    "閉じる",
                    on_click=lambda ev: (setattr(dlg, "open", False), dlg.update()),
                ),
            ],
        )
        self.page.show_dialog(dlg)

    def show_floorplan_selector(self, e):
        rows = max(1, int(self.floorplan.get("rows", 3) or 3))
        cols = max(1, int(self.floorplan.get("cols", 3) or 3))
        cells = self.floorplan.get("cells", [])

        def find_cell(rr, cc):
            return next(
                (x for x in cells if x.get("r") == rr and x.get("c") == cc),
                None,
            )

        def room_of(cell):
            return ((cell or {}).get("room") or "").strip()

        def furniture_names(cell):
            return [
                (f.get("name") or "").strip()
                for f in (cell or {}).get("furniture", [])
                if (f.get("name") or "").strip()
            ]

        def cell_label(cell, rr, cc):
            room = room_of(cell)
            if room:
                return room
            names = furniture_names(cell)
            if names:
                return "・".join(names[:2])
            return f"({rr+1},{cc+1})"

        def join_path(*parts):
            return " > ".join(p for p in parts if p)

        path_text = ft.Text("場所を選んでください", size=14, weight=ft.FontWeight.BOLD, color=ft.Colors.TEAL_800)
        content_area = ft.Column(spacing=4)

        def show_room_grid():
            path_text.value = "場所を選んでください"
            self._safe_update(path_text)
            if not cells:
                content_area.controls = [
                    ft.Text("まだ間取りが作られていません", size=13, weight=ft.FontWeight.BOLD),
                    ft.Text("「間取り」タブで部屋や家具を配置すると、ここから選べます。",
                            size=11, color=ft.Colors.GREY_600),
                    ft.Text("入力欄に直接入力することもできます。",
                            size=11, color=ft.Colors.GREY_600),
                ]
                self._safe_update(content_area)
                return
            # ダイアログ幅に収まるようセルサイズを自動調整（大きい間取りでも全セルを表示）
            cs_w = max(26, min(72, (300 - (cols - 1) * 3) // cols))
            cs_h = max(30, int(cs_w * 0.72))
            grid_rows = []
            for r in range(rows):
                row_cells = []
                for c in range(cols):
                    cell = find_cell(r, c)
                    label = cell_label(cell, r, c)
                    furn = furniture_names(cell)
                    texts = [
                        ft.Text(
                            label,
                            size=max(8, min(11, cs_w // 6)), font_family=USER_FONT,
                            weight=ft.FontWeight.BOLD,
                            text_align=ft.TextAlign.CENTER,
                            max_lines=2,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        )
                    ]
                    if furn and cs_w >= 48:
                        texts.append(ft.Text(
                            "・".join(furn[:2]),
                            size=7, font_family=USER_FONT,
                            color=ft.Colors.GREY_700,
                            text_align=ft.TextAlign.CENTER,
                            max_lines=2,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ))
                    cont = ft.Container(
                        content=ft.Column(
                            texts, spacing=0,
                            alignment=ft.MainAxisAlignment.CENTER,
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        width=cs_w, height=cs_h,
                        bgcolor=ft.Colors.AMBER_50 if cell else ft.Colors.GREY_200,
                        border=ft.Border.all(1, ft.Colors.TEAL_300 if cell else ft.Colors.GREY_400),
                        border_radius=6, alignment=ft.Alignment.CENTER, ink=True,
                        on_click=lambda ev, rr=r, cc=c: show_furniture_list(rr, cc),
                    )
                    row_cells.append(cont)
                grid_rows.append(ft.Row(row_cells, spacing=3, alignment=ft.MainAxisAlignment.CENTER))
            content_area.controls = [
                ft.Text("タップして部屋を選択", size=11, color=ft.Colors.GREY_600),
                ft.Column(
                    grid_rows, spacing=3,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    scroll=ft.ScrollMode.AUTO,
                    height=min(400, rows * (cs_h + 3)),
                ),
            ]
            self._safe_update(content_area)

        def show_furniture_list(rr, cc):
            cell = find_cell(rr, cc)
            if not cell:
                set_location(f"({rr+1},{cc+1})")
                return
            room = room_of(cell)
            furn_map = {}
            for gc in self._group_cells(cell):
                for f in gc.get("furniture", []):
                    fname = (f.get("name") or "").strip()
                    if not fname:
                        continue
                    spots = furn_map.setdefault(fname, [])
                    for sp in f.get("spots", []):
                        if sp not in spots:
                            spots.append(sp)
            furn = list(furn_map.keys())
            if not furn:
                set_location(cell_label(cell, rr, cc))
                return
            display = room or cell_label(cell, rr, cc)
            path_text.value = display
            self._safe_update(path_text)
            items = [
                ft.Container(
                    content=ft.Row([
                        ft.Text(f"「{display}」をそのまま選ぶ", size=13, weight=ft.FontWeight.W_500, expand=True),
                        ft.Text("›", size=16, color=ft.Colors.GREY_500),
                    ]),
                    padding=10,
                    bgcolor=ft.Colors.TEAL_50,
                    border=ft.Border.all(1, ft.Colors.TEAL_200),
                    border_radius=6,
                    ink=True,
                    on_click=lambda ev: set_location(display),
                )
            ]
            for fname in furn:
                items.append(ft.Container(
                    content=ft.Row([
                        ft.Text(fname, size=14, font_family=USER_FONT, weight=ft.FontWeight.W_500, expand=True),
                        ft.Text("›", size=16, color=ft.Colors.GREY_500),
                    ]),
                    padding=12,
                    bgcolor=ft.Colors.AMBER_50,
                    border=ft.Border.all(1, ft.Colors.AMBER_200),
                    border_radius=6,
                    ink=True,
                    on_click=lambda ev, fn=fname: show_spot_list(rr, cc, fn),
                ))
            content_area.controls = [
                ft.TextButton("← 部屋一覧に戻る", on_click=lambda ev: show_room_grid()),
                ft.Divider(height=2),
                ft.Text("家具を選ぶか、部屋をそのまま選んでください", size=11, color=ft.Colors.GREY_600),
                ft.Column(items, spacing=4, scroll=ft.ScrollMode.AUTO, height=min(320, len(items) * 54)),
            ]
            self._safe_update(content_area)

        def show_spot_list(rr, cc, furn_name):
            cell = find_cell(rr, cc)
            if not cell:
                set_location(f"({rr+1},{cc+1})")
                return
            room = room_of(cell)
            spots_all = []
            for gc in self._group_cells(cell):
                for f in gc.get("furniture", []):
                    if (f.get("name") or "").strip() == furn_name:
                        for sp in f.get("spots", []):
                            if sp not in spots_all:
                                spots_all.append(sp)
            if not spots_all:
                set_location(join_path(room, furn_name))
                return
            path_text.value = join_path(room, furn_name)
            self._safe_update(path_text)
            items = []
            for s in spots_all:
                items.append(ft.Container(
                    content=ft.Text(s, size=13, font_family=USER_FONT),
                    padding=10,
                    bgcolor=ft.Colors.AMBER_100,
                    border_radius=6,
                    ink=True,
                    on_click=lambda ev, sp=s: set_location(join_path(room, furn_name, sp)),
                ))
            content_area.controls = [
                ft.TextButton("← 家具一覧に戻る", on_click=lambda ev: show_furniture_list(rr, cc)),
                ft.Divider(height=2),
                ft.Text("スポットを選んでください", size=11, color=ft.Colors.GREY_600),
                ft.Column(items, spacing=4, scroll=ft.ScrollMode.AUTO, height=min(320, len(items) * 44)),
            ]
            self._safe_update(content_area)

        def set_location(loc_text):
            self.location_ref.current.value = loc_text
            self.location_ref.current.update()
            dlg.open = False
            self._safe_update(dlg)

        show_room_grid()
        dlg = ft.AlertDialog(
            modal=True,
            title=path_text,
            content=ft.Column([content_area], tight=True, spacing=8, width=dialog_width(getattr(self, "page", None), 320)),
            actions=[ft.TextButton("キャンセル", on_click=lambda ev: setattr(dlg, 'open', False) or dlg.update())],
        )
        self.page.show_dialog(dlg)

    def on_resize_click(self, e):
        try:
            r = max(1, min(MAX_GRID, int(self.rows_input.value)))
            c = max(1, min(MAX_GRID, int(self.cols_input.value)))
            cs = max(40, min(200, int(self.cell_size_input.value)))
            self.resize_floorplan(r, c, cs)
            self.rows_input.value = str(r)
            self.cols_input.value = str(c)
            self.cell_size_input.value = str(cs)
            self.rows_input.update()
            self.cols_input.update()
            self.cell_size_input.update()
        except ValueError:
            e.page.show_snack_bar(ft.SnackBar(content=ft.Text("数字を入力してください")))
