from collections import Counter
import copy
from datetime import datetime
import json
import uuid

import flet as ft
import storage
from ui_components import (
    make_tappable_btn,
    make_empty_state,
    make_card,
    PAPER_BG,
    RULE_COLOR,
    INK_DARK,
    INK_TEAL,
    INK_MUTED,
    ACCENT_MUSTARD,
    ACCENT_SKY,
    ACCENT_SAGE,
    BADGE_OK_BG,
    BADGE_OK_INK,
    BADGE_WARN_BG,
    BADGE_WARN_INK,
    USER_FONT,
    HAND_FONT,
    make_section_heading,
    dialog_width,
    category_options,
    flatten_categories,
    find_category_node,
    remove_category_node,
)


class RecordsMixin:
    def _sync_found_buttons(self):
        yes_btn = getattr(self, "found_yes_btn", None)
        no_btn = getattr(self, "found_no_btn", None)
        if yes_btn is None or no_btn is None:
            return
        is_found = (self.found_flag == "はい")
        active_style = ft.ButtonStyle(bgcolor=INK_TEAL, color=ft.Colors.WHITE)
        inactive_style = ft.ButtonStyle(
            bgcolor=PAPER_BG,
            color=INK_TEAL,
            side=ft.BorderSide(1, RULE_COLOR),
        )
        yes_btn.style = active_style if is_found else inactive_style
        no_btn.style = inactive_style if is_found else active_style
        for btn in (yes_btn, no_btn):
            try:
                if getattr(btn, "page", None):
                    btn.update()
            except Exception:
                pass

    def _set_found(self, val):
        self.found_flag = val
        if getattr(self, "found_loc_container", None) is not None:
            self.found_loc_container.visible = (val == "はい")
            if getattr(self.found_loc_container, "page", None):
                self.found_loc_container.update()
        self._sync_found_buttons()

    def on_add_record(self, e):
        name = self.name_ref.current.value.strip()
        location = self.location_ref.current.value.strip()
        found = (self.found_flag or "はい") == "はい"
        lost_by = ""
        found_by = ""
        if getattr(self, "lost_by_ref", None) is not None and self.lost_by_ref.current is not None:
            lost_by = (self.lost_by_ref.current.value or "").strip()
        if getattr(self, "found_by_ref", None) is not None and self.found_by_ref.current is not None:
            found_by = (self.found_by_ref.current.value or "").strip()
        if not name:
            e.page.show_snack_bar(ft.SnackBar(
                content=ft.Text("「なくした物」を入力してください"), bgcolor=ft.Colors.RED_400))
            return
        lost_date = (self.date_ref.current.value or "").strip() or datetime.now().strftime("%Y-%m-%d")
        if found:
            if not location:
                e.page.show_snack_bar(ft.SnackBar(
                    content=ft.Text("「見つかった場所」を入力してください"), bgcolor=ft.Colors.RED_400))
                return
            parts = location.split(" > ")
            location_parts = {}
            if len(parts) >= 1:
                location_parts["room"] = parts[0]
            if len(parts) >= 2:
                location_parts["furniture"] = parts[1]
            if len(parts) >= 3:
                location_parts["spot"] = parts[2]
            rec = {
                "id": str(uuid.uuid4()),
                "name": name,
                "category": self.category_ref.current.value or "その他",
                "location": location,
                "location_parts": location_parts,
                "lost_by": lost_by,
                "found_by": found_by,
                "lost_date": lost_date,
                "found_date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "resolved": True,
                "resolution_date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
            e.page.show_snack_bar(ft.SnackBar(content=ft.Text("記録しました"), bgcolor=ft.Colors.TEAL_400))
        else:
            rec = {
                "id": str(uuid.uuid4()),
                "name": name,
                "category": self.category_ref.current.value or "その他",
                "location": "",
                "location_parts": {},
                "lost_by": lost_by,
                "found_by": "",
                "lost_date": lost_date,
                "found_date": "",
                "resolved": False,
                "resolution_date": None,
            }
            e.page.show_snack_bar(ft.SnackBar(content=ft.Text("まだ見つかっていないものとして記録しました"), bgcolor=ft.Colors.TEAL_400))
        self.records = self.records + [rec]
        if not storage.save_records(self.page, self.records):
            e.page.show_snack_bar(ft.SnackBar(
                content=ft.Text("保存に失敗しました"), bgcolor=ft.Colors.RED_400))
            return
        self.name_ref.current.value = ""
        self.category_ref.current.value = ""
        self.date_ref.current.value = datetime.now().strftime("%Y-%m-%d")
        self.location_ref.current.value = ""
        if getattr(self, "lost_by_ref", None) is not None and self.lost_by_ref.current is not None:
            self.lost_by_ref.current.value = ""
        if getattr(self, "found_by_ref", None) is not None and self.found_by_ref.current is not None:
            self.found_by_ref.current.value = ""
        self.found_flag = "いいえ"
        if getattr(self, "found_loc_container", None) is not None:
            self.found_loc_container.visible = False
            if getattr(self.found_loc_container, "page", None):
                self.found_loc_container.update()
        self._sync_found_buttons()
        self.name_ref.current.update()
        self.category_ref.current.update()
        self.date_ref.current.update()
        self.location_ref.current.update()
        if getattr(self, "lost_by_ref", None) is not None and self.lost_by_ref.current is not None:
            self.lost_by_ref.current.update()
        if getattr(self, "found_by_ref", None) is not None and self.found_by_ref.current is not None:
            self.found_by_ref.current.update()
        self.refresh()

    def find_record_idx(self, rid):
        for i, r in enumerate(self.records):
            if r.get("id") == rid:
                return i
        return None

    def delete_record(self, rid):
        idx = self.find_record_idx(rid)
        if idx is not None:
            self.records.pop(idx)
            storage.save_records(self.page, self.records)
            self.refresh()

    def confirm_delete(self, rid, name):
        def do_delete(e):
            dlg.open = False
            dlg.update()
            self.delete_record(rid)
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"「{name}」を削除しますか？"),
            content=ft.Text("この操作は元に戻せません", size=13, color=ft.Colors.GREY_600),
            actions=[
                ft.TextButton("キャンセル", on_click=lambda e: setattr(dlg, 'open', False) or dlg.update()),
                ft.FilledButton("削除", on_click=do_delete,
                                style=ft.ButtonStyle(bgcolor=ft.Colors.RED_400, color=ft.Colors.WHITE)),
            ],
        )
        self.page.show_dialog(dlg)

    def show_edit_dialog(self, rid):
        idx = self.find_record_idx(rid)
        if idx is None:
            return
        r = self.records[idx]
        edit_name = ft.TextField(label="なくした物", value=r.get("name", ""), width=300)
        edit_location = ft.TextField(label="見つかった場所", value=r.get("location", ""), width=300)
        edit_lost_date = ft.TextField(
            label="なくした日", value=r.get("lost_date", ""), width=300,
            read_only=True,
            on_focus=lambda _: self._open_edit_date_picker(edit_lost_date),
            suffix=ft.TextButton("日付選択",
                                 on_click=lambda _: self._open_edit_date_picker(edit_lost_date)),
        )
        edit_cat_opts = category_options(self.categories, "選択してください")
        _cur_cat = r.get("category", "その他") or "その他"
        if _cur_cat not in {o.key for o in edit_cat_opts}:
            edit_cat_opts.append(ft.dropdown.Option(_cur_cat))
        edit_category = ft.Dropdown(
            label="カテゴリ", value=r.get("category", "その他"),
            options=edit_cat_opts, width=300,
        )

        def person_options(current):
            values = list(self.members)
            if current and current not in values:
                values.insert(0, current)
            return [ft.dropdown.Option("", "指定しない")] + [ft.dropdown.Option(m) for m in values]

        edit_lost_by = ft.Dropdown(
            label="なくした人", value=r.get("lost_by", "") or "",
            options=person_options(r.get("lost_by", "") or ""), width=300,
        )
        edit_found_by = ft.Dropdown(
            label="見つけた人", value=r.get("found_by", "") or "",
            options=person_options(r.get("found_by", "") or ""), width=300,
        )

        def save_edit(e):
            idx2 = self.find_record_idx(rid)
            if idx2 is None:
                return
            new_name = edit_name.value.strip()
            if not new_name:
                e.page.show_snack_bar(ft.SnackBar(content=ft.Text("名前を入力してください")))
                return
            self.records[idx2]["name"] = new_name
            self.records[idx2]["category"] = edit_category.value or "その他"
            self.records[idx2]["location"] = edit_location.value.strip()
            new_parts = edit_location.value.strip().split(" > ")
            self.records[idx2]["location_parts"] = {}
            if len(new_parts) >= 1:
                self.records[idx2]["location_parts"]["room"] = new_parts[0]
            if len(new_parts) >= 2:
                self.records[idx2]["location_parts"]["furniture"] = new_parts[1]
            if len(new_parts) >= 3:
                self.records[idx2]["location_parts"]["spot"] = new_parts[2]
            self.records[idx2]["lost_date"] = edit_lost_date.value.strip() or self.records[idx2].get("lost_date", "")
            self.records[idx2]["lost_by"] = (edit_lost_by.value or "").strip()
            self.records[idx2]["found_by"] = (edit_found_by.value or "").strip()
            storage.save_records(self.page, self.records)
            dlg.open = False
            dlg.update()
            self.refresh()
            e.page.show_snack_bar(ft.SnackBar(content=ft.Text("更新しました"), bgcolor=ft.Colors.TEAL_400))

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("記録を編集"),
            content=ft.Column([
                edit_name, edit_category, edit_lost_date, edit_location,
                edit_lost_by, edit_found_by,
            ], tight=True, spacing=8, scroll=ft.ScrollMode.AUTO),
            actions=[
                ft.TextButton("キャンセル", on_click=lambda e: setattr(dlg, 'open', False) or dlg.update()),
                ft.FilledButton("保存", on_click=save_edit),
            ],
        )
        self.page.show_dialog(dlg)

    def _open_edit_date_picker(self, field):
        def on_pick(e):
            val = e.control.value
            if val:
                if hasattr(val, "strftime"):
                    field.value = val.strftime("%Y-%m-%d")
                else:
                    field.value = str(val)[:10]
                field.update()
        dp = ft.DatePicker(on_change=on_pick, first_date=datetime(2000, 1, 1), last_date=datetime.now())
        self.page.overlay.append(dp)
        dp.open = True
        dp.update()

    def mark_resolved(self, rid):
        idx = self.find_record_idx(rid)
        if idx is None:
            return
        rec = self.records[idx]
        members = list(getattr(self, "members", []))
        loser = (rec.get("lost_by") or "").strip()
        default_finder = loser if loser in members else (members[0] if members else "")
        finder_opts = [ft.dropdown.Option("", "指定しない")] + [ft.dropdown.Option(m) for m in members]
        if loser and loser not in members:
            finder_opts.append(ft.dropdown.Option(loser))
        finder_input = ft.Dropdown(
            label="見つけた人", value=default_finder,
            options=finder_opts, width=300,
        )
        place_input = ft.TextField(
            label="見つかった場所（任意）", hint_text="例: リビング > ソファ > 隙間",
            width=300,
        )

        def confirm(e):
            idx2 = self.find_record_idx(rid)
            if idx2 is None:
                return
            self.records[idx2]["resolved"] = True
            self.records[idx2]["resolution_date"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            self.records[idx2]["found_by"] = (finder_input.value or "").strip()
            if not self.records[idx2].get("found_date"):
                self.records[idx2]["found_date"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            place = place_input.value.strip()
            if place:
                self.records[idx2]["location"] = place
                parts = place.split(" > ")
                lp = {}
                if len(parts) >= 1 and parts[0]:
                    lp["room"] = parts[0]
                if len(parts) >= 2:
                    lp["furniture"] = parts[1]
                if len(parts) >= 3:
                    lp["spot"] = parts[2]
                self.records[idx2]["location_parts"] = lp
            storage.save_records(self.page, self.records)
            dlg.open = False
            dlg.update()
            self.page.show_snack_bar(ft.SnackBar(
                content=ft.Text(f"「{self.records[idx2].get('name', '')}」を見つけました！"),
                bgcolor=ft.Colors.TEAL_400))
            self.refresh()

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"「{rec.get('name', '')}」を見つけましたか？"),
            content=ft.Column([
                finder_input,
                place_input,
                ft.Text("場所を入れると、人別の予測に使われます。",
                        size=11, color=ft.Colors.GREY_600),
            ], tight=True, spacing=8),
            actions=[
                ft.TextButton("キャンセル", on_click=lambda e: setattr(dlg, 'open', False) or dlg.update()),
                ft.FilledButton("見つけた", on_click=confirm),
            ],
        )
        self.page.show_dialog(dlg)

    def rebuild_category_dropdowns(self):
        opts = category_options(self.categories, "すべて")
        if self.search_dropdown_ref.current:
            self.search_dropdown_ref.current.options = opts
            self.search_dropdown_ref.current.update()
        cat_opts = category_options(self.categories, "選択してください")
        if self.category_ref.current:
            self.category_ref.current.options = cat_opts
            self.category_ref.current.update()

    def rebuild_person_dropdowns(self):
        values = list(getattr(self, "members", []))
        for r in self.records:
            for key in ("lost_by", "found_by"):
                v = (r.get(key) or "").strip()
                if v and v not in values:
                    values.append(v)
        record_opts = [ft.dropdown.Option("", "指定しない")] + [ft.dropdown.Option(m) for m in values]
        search_opts = [ft.dropdown.Option("", "全員")] + [ft.dropdown.Option(m) for m in values]
        for ref, opts in (
            (getattr(self, "lost_by_ref", None), record_opts),
            (getattr(self, "found_by_ref", None), record_opts),
            (getattr(self, "search_person_ref", None), search_opts),
        ):
            if ref is not None and getattr(ref, "current", None) is not None:
                cur = ref.current.value or ""
                valid = {o.key if o.key is not None else o.text for o in opts}
                # Optionの表示名で持つ値も許容する
                valid |= {o.text for o in opts}
                ref.current.options = opts
                if cur not in valid:
                    ref.current.value = ""
                ref.current.update()

    def show_category_dialog(self, e):
        tree = copy.deepcopy(self.categories)
        kind_dd = ft.Dropdown(
            label="種類",
            options=[
                ft.dropdown.Option("大", "大分類"),
                ft.dropdown.Option("中", "中分類"),
                ft.dropdown.Option("小", "小分類"),
            ],
            value="大",
            width=120,
            on_select=lambda ev: refresh_parent_options(),
        )
        parent_dd = ft.Dropdown(
            label="親カテゴリ",
            options=[ft.dropdown.Option("", "（なし）")],
            width=210,
            disabled=True,
        )
        name_input = ft.TextField(label="新しいカテゴリ名", hint_text="例: 長財布", width=200)
        cat_list = ft.Column(spacing=4)

        def _safe_update(control):
            try:
                if getattr(control, "page", None):
                    control.update()
            except Exception:
                pass

        def refresh_parent_options():
            kind = kind_dd.value or "大"
            flat = flatten_categories(tree)
            if kind == "大":
                opts = [ft.dropdown.Option("", "（なし）")]
                parent_dd.disabled = True
            elif kind == "中":
                opts = [ft.dropdown.Option("", "（なし）")] + [
                    ft.dropdown.Option(p, p) for p, d, _n in flat if d == 0
                ]
                parent_dd.disabled = False
            else:
                opts = [ft.dropdown.Option("", "（なし）")] + [
                    ft.dropdown.Option(p, p) for p, d, _n in flat if d <= 1
                ]
                parent_dd.disabled = False
            cur = parent_dd.value or ""
            parent_dd.options = opts
            parent_dd.value = cur if cur in {o.key for o in opts} else ""
            _safe_update(parent_dd)

        def _save_tree():
            self.categories = copy.deepcopy(tree)
            storage.save_categories(self.categories)
            self.rebuild_category_dropdowns()

        def delete_category(path):
            if remove_category_node(tree, path):
                _save_tree()
                refresh_cat_ui()
                refresh_parent_options()

        def refresh_cat_ui():
            used_paths = [(r.get("category") or "") for r in self.records]
            rows = []
            for path, depth, name in flatten_categories(tree):
                in_use = any(
                    c == path or c.startswith(path + " > ") for c in used_paths
                )
                node = find_category_node(tree, path)
                has_children = bool(node and node.get("children"))
                btn = ft.TextButton(
                    "削除",
                    on_click=(
                        (lambda ev, p=path: delete_category(p))
                        if not in_use and not has_children else None
                    ),
                )
                rows.append(ft.Row([
                    ft.Text(
                        "　" * depth + name, expand=True, size=14,
                        weight=ft.FontWeight.BOLD if depth == 0 else ft.FontWeight.NORMAL,
                    ),
                    ft.Text(
                        "使用中" if in_use else ("子あり" if has_children else ""),
                        size=11, color=ft.Colors.GREY_500, italic=True,
                    ),
                    btn,
                ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN))
            cat_list.controls = rows
            _safe_update(cat_list)

        def add_category(ev):
            name = (name_input.value or "").strip()
            if not name:
                ev.page.show_snack_bar(ft.SnackBar(content=ft.Text("カテゴリ名を入力してください")))
                return
            kind = kind_dd.value or "大"
            parent = (parent_dd.value or "").strip()
            if kind == "大":
                siblings = tree
            else:
                if not parent:
                    ev.page.show_snack_bar(ft.SnackBar(content=ft.Text("親カテゴリを選んでください")))
                    return
                parent_node = find_category_node(tree, parent)
                if parent_node is None:
                    ev.page.show_snack_bar(ft.SnackBar(content=ft.Text("親カテゴリが見つかりません")))
                    return
                siblings = parent_node.setdefault("children", [])
            if any(isinstance(x, dict) and x.get("name") == name for x in siblings):
                ev.page.show_snack_bar(ft.SnackBar(content=ft.Text("同じ名前がすでに追加されています")))
                return
            siblings.append({"name": name, "children": []})
            _save_tree()
            name_input.value = ""
            _safe_update(name_input)
            refresh_cat_ui()
            refresh_parent_options()

        def close_dlg(ev):
            dlg.open = False
            _safe_update(dlg)

        refresh_parent_options()
        refresh_cat_ui()
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("カテゴリ管理"),
            content=ft.Column([
                ft.Row([kind_dd, parent_dd], spacing=6, wrap=True, run_spacing=6),
                ft.Row([
                    name_input,
                    ft.FilledButton("追加", on_click=add_category),
                ], tight=True, spacing=6, wrap=True, run_spacing=6),
                ft.Text("大＞中＞小 の3段階まで作れます。子カテゴリがあるもの・使用中のものは削除できません。",
                        size=11, color=ft.Colors.GREY_600, italic=True),
                ft.Divider(height=4),
                cat_list,
            ], tight=True, spacing=8, width=dialog_width(getattr(self, "page", None), 360), scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton("閉じる", on_click=close_dlg)],
        )
        self.page.show_dialog(dlg)

    def _goto_member_tab(self):
        tabs = getattr(self, "tabs", None)
        if tabs is not None:
            tabs.selected_index = 2
            tabs.update()

    def on_add_member(self, e):
        ref = getattr(self, "member_input_ref", None)
        if ref is None or getattr(ref, "current", None) is None:
            return
        name = (ref.current.value or "").strip()
        if not name:
            e.page.show_snack_bar(ft.SnackBar(content=ft.Text("メンバー名を入力してください")))
            return
        if name in self.members:
            e.page.show_snack_bar(ft.SnackBar(content=ft.Text("既に登録されています")))
            return
        self.members = list(self.members) + [name]
        storage.save_members(self.members)
        ref.current.value = ""
        try:
            ref.current.update()
        except Exception:
            pass
        self.rebuild_person_dropdowns()
        self.refresh()

    def _delete_member(self, name):
        for r in self.records:
            if (r.get("lost_by") or "").strip() == name or (r.get("found_by") or "").strip() == name:
                return  # 使用中のメンバーは削除しない
        self.members = [m for m in self.members if m != name]
        storage.save_members(self.members)
        self.rebuild_person_dropdowns()
        self.refresh()

    def on_assign_lost_by(self, e, rid):
        idx = self.find_record_idx(rid)
        if idx is None:
            return
        val = (e.control.value or "").strip()
        self.records[idx]["lost_by"] = val
        storage.save_records(self.page, self.records)
        self.refresh()
        label = val if val else "指定しない"
        e.page.show_snack_bar(ft.SnackBar(
            content=ft.Text(f"なくした人を「{label}」に変更しました"),
            bgcolor=ft.Colors.TEAL_400))

    def _render_members(self):
        if hasattr(self, "_update_sync_status"):
            self._update_sync_status()
        members = list(getattr(self, "members", []))
        lost_counts = Counter()
        found_counts = Counter()
        for r in self.records:
            if (r.get("lost_by") or "").strip():
                lost_counts[r["lost_by"].strip()] += 1
            if (r.get("found_by") or "").strip():
                found_counts[r["found_by"].strip()] += 1

        if not members:
            self.member_list_container.controls = [
                make_empty_state("メンバーがまだ登録されていません",
                                 "上の入力欄に名前を入れて「追加」を押してください"),
            ]
        else:
            rows = []
            for m in members:
                used = lost_counts.get(m, 0) + found_counts.get(m, 0) > 0
                rows.append(ft.Row([
                    ft.Text(m, size=14, weight=ft.FontWeight.W_600, expand=True),
                    ft.Text(f"なくした {lost_counts.get(m, 0)}件 / 見つけた {found_counts.get(m, 0)}件",
                            size=11, color=ft.Colors.GREY_600),
                    ft.TextButton("削除",
                        on_click=(lambda ev, n=m: self._delete_member(n)) if not used else None,
                        style=ft.ButtonStyle(color=ft.Colors.RED_400) if not used else None),
                ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER))
            self.member_list_container.controls = rows

        if not self.records:
            self.member_records_container.controls = [
                make_empty_state("まだ記録がありません",
                                 "「記録」タブからなくし物を追加しましょう"),
            ]
            return

        try:
            _pw = float(getattr(self.page, "width", 0) or 0)
        except Exception:
            _pw = 0
        dd_w = 170 if _pw <= 0 or _pw >= 480 else max(120, int(_pw) - 200)
        items = []
        for r in reversed(self.records):
            rid = r.get("id", "")
            current = (r.get("lost_by") or "").strip()
            opts = [ft.dropdown.Option("", "指定しない")] + [ft.dropdown.Option(m) for m in members]
            if current and current not in members:
                opts.append(ft.dropdown.Option(current))
            dd = ft.Dropdown(
                label="なくした人", value=current, options=opts, width=dd_w,
                on_select=lambda ev, _rid=rid: self.on_assign_lost_by(ev, _rid),
            )
            sub = []
            if r.get("category"):
                sub.append(f"[{r['category'].split(' > ')[-1]}]")
            if r.get("lost_date"):
                sub.append(str(r["lost_date"]))
            if (r.get("found_by") or "").strip():
                sub.append(f"見つけた人: {r['found_by'].strip()}")
            sub.append("見つかったもの" if r.get("resolved") else "まだ見つかっていないもの")
            items.append(ft.Column([
                ft.Row([
                    ft.Text(r.get("name", ""), size=13, font_family=USER_FONT, weight=ft.FontWeight.W_600, expand=True),
                    dd,
                ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Text(" ".join(sub), size=11, font_family=USER_FONT, color=ft.Colors.GREY_600),
            ], spacing=2))
        self.member_records_container.controls = items

    def _render_history(self):
        if not self.records:
            self.found_list_container.controls = [
                make_empty_state("まだ記録がありません", "「記録」タブからなくし物を追加しましょう"),
            ]
            self.lost_list_container.controls = [
                make_empty_state("まだ記録がありません", "見つからなかった場合は「まだ見つかっていない」で記録できます"),
            ]
            return

        found_cards = []
        lost_cards = []
        for i, r in enumerate(reversed(self.records)):
            idx = len(self.records) - 1 - i
            rid = r.get("id", str(idx))
            cat = r.get("category", "")
            loc = r.get("location", "場所不明")
            fd = r.get("found_date", "")
            resolved = r.get("resolved", False)
            subtitle = f"{loc}  ({fd})"
            if cat:
                subtitle = f"[{cat.split(' > ')[-1]}] {subtitle}"
            person_bits = []
            if (r.get("lost_by") or "").strip():
                person_bits.append(f"{r['lost_by'].strip()}がなくした")
            if (r.get("found_by") or "").strip():
                person_bits.append(f"{r['found_by'].strip()}が見つけた")
            if person_bits:
                subtitle += "  " + " / ".join(person_bits)
            if resolved:
                subtitle += " 解決済み"
            trailing_btns = [
                make_tappable_btn("探す",
                    lambda e, n=r.get("name", ""): self.search_from_history(n)),
                make_tappable_btn("編集", lambda e, rid=rid: self.show_edit_dialog(rid)),
            ]
            if not resolved:
                trailing_btns.append(make_tappable_btn("解決",
                    lambda e, rid=rid: self.mark_resolved(rid),
                    color=ft.Colors.TEAL_600))
            trailing_btns.append(make_tappable_btn("削除",
                lambda e, rid=rid, n=r.get("name", ""): self.confirm_delete(rid, n),
                color=ft.Colors.RED_400))
            card = make_card(
                ft.Column([
                    ft.Row([
                        ft.Text(r.get("name", ""), size=15, font_family=USER_FONT, weight=ft.FontWeight.W_600, color=INK_DARK, expand=True),
                        ft.Container(
                            content=ft.Text(
                                "解決済み" if resolved else "未解決",
                                size=10,
                                weight=ft.FontWeight.W_600,
                                color=BADGE_OK_INK if resolved else BADGE_WARN_INK,
                            ),
                            padding=ft.Padding.symmetric(horizontal=7, vertical=2),
                            bgcolor=BADGE_OK_BG if resolved else BADGE_WARN_BG,
                            border_radius=4,
                        ),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    ft.Text(subtitle, size=13, font_family=USER_FONT, color=INK_MUTED),
                    ft.Row(trailing_btns, spacing=4, run_spacing=4, wrap=True, alignment=ft.MainAxisAlignment.END),
                ], spacing=4, tight=True),
                padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                bgcolor=PAPER_BG,
                border_color=RULE_COLOR,
                border_radius=8,
                accent_color=ACCENT_SAGE if resolved else ACCENT_MUSTARD,
                margin=ft.Margin.only(bottom=6),
            )
            if resolved:
                found_cards.append(card)
            else:
                lost_cards.append(card)

        self.found_list_container.controls = (
            found_cards
            if found_cards
            else [make_empty_state(
                "見つかったものの記録はまだありません",
                "見つかったら「記録」タブで場所と一緒に記録しましょう",
            )]
        )
        self.lost_list_container.controls = (
            lost_cards
            if lost_cards
            else [make_empty_state(
                "まだ見つかっていないものはありません",
                "すべて見つかっています",
            )]
        )

    def _render_ranking(self):
        if not self.records:
            self.ranking_container.controls = [
                make_empty_state("まだデータがありません", "記録が増えるとランキングが表示されます"),
            ]
            return

        from collections import Counter
        name_counts = Counter(r.get("name", "") for r in self.records if r.get("name", "")).most_common()
        total = len(self.records)
        rc = [
            ft.Column([
                make_section_heading("よくなくした物ランキング"),
                ft.Text(f"全 {total} 件の記録", size=12, color=INK_MUTED, italic=True),
            ], spacing=2),
            ft.Divider(height=8, color=RULE_COLOR),
        ]
        rank_colors = {
            1: (ACCENT_MUSTARD, BADGE_WARN_BG),
            2: (ACCENT_SKY, "#eef5fa"),
            3: ("#b07a4f", "#faefe6"),
        }
        for rank, (name, cnt) in enumerate(name_counts, 1):
            pct = cnt / total * 100
            accent, badge_bg = rank_colors.get(rank, ("#c8beaa", "#f7f1e3"))
            rc.append(
                make_card(
                    ft.Row([
                        ft.Container(
                            content=ft.Text(
                                f"#{rank}",
                                size=12,
                                weight=ft.FontWeight.BOLD,
                                color=INK_DARK if rank > 3 else accent,
                            ),
                            padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                            bgcolor=badge_bg,
                            border=ft.Border.all(1, accent),
                            border_radius=4,
                        ),
                        ft.Column([
                            ft.Text(name, size=15, font_family=USER_FONT, weight=ft.FontWeight.W_600, color=INK_DARK),
                            ft.Text(f"{cnt}回 ({pct:.1f}%)", size=12, color=INK_MUTED),
                        ], spacing=1, expand=True),
                        make_tappable_btn(
                            "探す",
                            lambda e, n=name: self.search_from_history(n),
                        ),
                    ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                    bgcolor=PAPER_BG,
                    border_color=RULE_COLOR,
                    border_radius=8,
                    accent_color=accent if rank <= 3 else None,
                    margin=ft.Margin.only(bottom=6),
                )
            )
        self.ranking_container.controls = rc
