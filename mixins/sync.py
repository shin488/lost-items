import asyncio
import copy
import hashlib
import json
import uuid
from datetime import datetime

import flet as ft

import storage
from constants import (
    BACKUP_SCHEMA,
    BACKUP_SNAPSHOT_KEY,
    CATEGORIES_KEY,
    DELETED_IDS_KEY,
    FLOORPLAN_KEY,
    FURNITURE_PALETTE_KEY,
    MEMBERS_KEY,
    STORAGE_KEY,
    SYNC_CONFIG_KEY,
    SYNC_WORKER_URL,
)
from ui_components import HAND_FONT, dialog_width, migrate_record_category_paths

def _resolve_js_global():
    """ブラウザ/ワーカー共通のグローバル参照を得る（Workerには window が無い）。"""
    try:
        import js as _js_module
    except Exception:
        return None
    for _name in ("globalThis", "self", "window"):
        try:
            _val = getattr(_js_module, _name)
        except Exception:
            continue
        if _val is not None:
            return _val
    return None


_js_window = _resolve_js_global()


def _now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def record_signature(record):
    body = {k: v for k, v in record.items() if k != "updated_at"}
    return json.dumps(body, ensure_ascii=False, sort_keys=True)


def stamp_updated(records, baseline, tombstones, now_str):
    """変更された記録にだけ updated_at を付け、削除されたIDを控え(tombstone)にする。"""
    new_baseline = {}
    ids = set()
    tomb = list(tombstones)
    for r in records:
        rid = r.get("id")
        if not rid:
            continue
        ids.add(rid)
        sig = record_signature(r)
        if baseline.get(rid) != sig:
            r["updated_at"] = now_str
        new_baseline[rid] = sig
    for rid in baseline:
        if rid not in ids and rid not in tomb:
            tomb.append(rid)
    return new_baseline, tomb


def _recency_key(record):
    return (
        record.get("updated_at")
        or record.get("resolution_date")
        or record.get("found_date")
        or record.get("lost_date")
        or ""
    )


def merge_record_lists(local_records, remote_records, tombstones):
    """ID単位で統合する。同じIDは更新日時の新しい方、削除済みIDは除外。"""
    tomb = set(tombstones or [])
    by_id = {}
    for r in list(local_records or []) + list(remote_records or []):
        rid = r.get("id")
        if not rid or rid in tomb:
            continue
        current = by_id.get(rid)
        if current is None or _recency_key(r) >= _recency_key(current):
            by_id[rid] = r
    merged = list(by_id.values())
    merged.sort(key=lambda r: (r.get("lost_date") or "", r.get("id") or ""))
    return merged


def build_bundle(data, exported_at=None, payload_updated_at=None):
    exported_at = exported_at or _now_str()
    return {
        "app": "lost-items",
        "schema": BACKUP_SCHEMA,
        "exported_at": exported_at,
        "payload_updated_at": payload_updated_at or exported_at,
        "data": data,
    }


class SyncMixin:
    # ---- 設定 ----
    def _sync_config(self):
        # JSコールバック内では client_storage へのアクセス（セッション文脈）が
        # 効かない場合があるため、メモリ内キャッシュを優先する
        cached = getattr(self, "_sync_cfg_cache", None)
        if cached is not None:
            return dict(cached)
        cfg = storage.load_sync_config(getattr(self, "page", None))
        self._sync_cfg_cache = dict(cfg)
        return cfg

    def _save_sync_config(self, cfg):
        self._sync_cfg_cache = dict(cfg)
        storage.save_sync_config(cfg, getattr(self, "page", None))
        self._schedule_prefs_set(SYNC_CONFIG_KEY, json.dumps(cfg, ensure_ascii=False))

    # ---- SharedPreferences による永続化（Flet 0.85 では client_storage が廃止）----
    def _schedule_prefs_set(self, key, value_text):
        if getattr(self, "page", None) is None:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        prefs = ft.SharedPreferences()

        async def _do():
            try:
                await prefs.set(key, value_text)
            except Exception:
                pass

        loop.create_task(_do())

    def _schedule_prefs_load(self):
        if getattr(self, "page", None) is None:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        loop.create_task(self._load_prefs_apply())

    async def _load_prefs_apply(self):
        prefs = ft.SharedPreferences()

        async def _get(key):
            try:
                v = await prefs.get(key)
            except Exception:
                return None
            return v if isinstance(v, str) else None

        changed = False
        raw_cfg = await _get(SYNC_CONFIG_KEY)
        if raw_cfg:
            try:
                parsed = json.loads(raw_cfg)
                if isinstance(parsed, dict):
                    self._sync_cfg_cache = {
                        "url": (parsed.get("url") or "").strip(),
                        "household": (parsed.get("household") or "").strip(),
                        "pass_hash": (parsed.get("pass_hash") or "").strip(),
                        "last_sync_at": parsed.get("last_sync_at") or "",
                        "revision": parsed.get("revision") or 0,
                        "updated_at": parsed.get("updated_at") or "",
                    }
                    self._local_updated_at = self._sync_cfg_cache.get("updated_at") or ""
                    changed = True
            except Exception:
                pass
        raw_del = await _get(DELETED_IDS_KEY)
        if raw_del:
            try:
                ids = json.loads(raw_del)
                if isinstance(ids, list):
                    merged = list(dict.fromkeys(list(getattr(self, "_deleted_ids", [])) + [str(i) for i in ids]))
                    if merged != getattr(self, "_deleted_ids", []):
                        self._deleted_ids = merged
                        changed = True
            except Exception:
                pass
        raw_snap = await _get(BACKUP_SNAPSHOT_KEY)
        if raw_snap:
            try:
                parsed_snap = json.loads(raw_snap)
                if isinstance(parsed_snap, dict) and "data" in parsed_snap:
                    self._backup_snapshot_cache = parsed_snap
            except Exception:
                pass
        raw_records = await _get(STORAGE_KEY)
        if raw_records:
            try:
                parsed_records = json.loads(raw_records)
                if isinstance(parsed_records, list) and parsed_records:
                    self.records = parsed_records
                    self._rec_baseline = {
                        r.get("id"): record_signature(r)
                        for r in self.records if isinstance(r, dict) and r.get("id")
                    }
                    changed = True
            except Exception:
                pass
        raw_categories = await _get(CATEGORIES_KEY)
        if raw_categories:
            try:
                parsed_categories = json.loads(raw_categories)
                if isinstance(parsed_categories, list) and parsed_categories:
                    self.categories = storage.migrate_category_tree(parsed_categories)
                    changed = True
            except Exception:
                pass
        raw_members = await _get(MEMBERS_KEY)
        if raw_members:
            try:
                parsed_members = json.loads(raw_members)
                if isinstance(parsed_members, list):
                    self.members = [str(m) for m in parsed_members]
                    changed = True
            except Exception:
                pass
        raw_floorplan = await _get(FLOORPLAN_KEY)
        if raw_floorplan:
            try:
                parsed_floorplan = json.loads(raw_floorplan)
                if isinstance(parsed_floorplan, dict) and parsed_floorplan.get("cells") is not None:
                    parsed_floorplan.setdefault("name", "マイ間取り")
                    parsed_floorplan.setdefault("cell_size", 80)
                    parsed_floorplan.setdefault("rows", 3)
                    parsed_floorplan.setdefault("cols", 3)
                    self.floorplan = parsed_floorplan
                    changed = True
            except Exception:
                pass
        raw_palette = await _get(FURNITURE_PALETTE_KEY)
        if raw_palette:
            try:
                parsed_palette = json.loads(raw_palette)
                if isinstance(parsed_palette, list) and parsed_palette:
                    self.furniture_palette_names = [str(x) for x in parsed_palette]
                    changed = True
            except Exception:
                pass
        if changed:
            for method in ("rebuild_person_dropdowns", "rebuild_category_dropdowns",
                           "build_furniture_palette", "sync_floorplan_inputs",
                           "build_floorplan_grid", "refresh"):
                fn = getattr(self, method, None)
                if callable(fn):
                    try:
                        fn()
                    except Exception:
                        pass
        self._update_sync_status()
        if self._sync_configured():
            self._start_sync_pull()

    def _get_backup_snapshot(self):
        cached = getattr(self, "_backup_snapshot_cache", None)
        if cached:
            return cached
        return storage.load_backup_snapshot(getattr(self, "page", None))

    def _sync_configured(self, cfg=None):
        cfg = cfg if cfg is not None else self._sync_config()
        return bool(cfg.get("url") and cfg.get("household") and cfg.get("pass_hash"))

    def _sync_status_text(self, cfg=None):
        cfg = cfg if cfg is not None else self._sync_config()
        if not self._sync_configured(cfg):
            return "未設定（この端末の中だけに保存されています）"
        last = cfg.get("last_sync_at") or "まだ同期していません"
        return f"設定済み / 最終同期: {last}"

    def _update_sync_status(self):
        ref = getattr(self, "sync_status_ref", None)
        if ref is None or getattr(ref, "current", None) is None:
            return
        ref.current.value = self._sync_status_text()
        try:
            ref.current.update()
        except Exception:
            pass

    def _sync_snack(self, msg, ok=True):
        page = getattr(self, "page", None)
        if page is None:
            return
        try:
            page.show_snack_bar(ft.SnackBar(
                content=ft.Text(msg),
                bgcolor=ft.Colors.TEAL_400 if ok else ft.Colors.RED_400,
            ))
        except Exception:
            pass

    def _show_dialog(self, dlg):
        page = getattr(self, "page", None)
        if page is None:
            return
        try:
            page.show_dialog(dlg)
        except Exception:
            try:
                page.overlay.append(dlg)
                dlg.open = True
                page.update()
            except Exception:
                pass

    @staticmethod
    def _close_dialog(dlg):
        try:
            dlg.open = False
            if getattr(dlg, "page", None):
                dlg.update()
        except Exception:
            pass

    # ---- 保存フック（updated_at 付与と自動プッシュ）----
    def _install_sync_hooks(self):
        if getattr(self, "_hooks_installed", False):
            return
        self._hooks_installed = True
        self._deleted_ids = storage.load_deleted_ids(getattr(self, "page", None))
        self._rec_baseline = {
            r.get("id"): record_signature(r)
            for r in self.records if r.get("id")
        }
        self._sync_applying = False
        self._sync_inflight = False
        self._sync_dirty = False
        cfg = self._sync_config()
        self._local_updated_at = cfg.get("updated_at") or ""

        orig_save_records = storage.save_records

        def wrapped_save_records(page, records):
            if not getattr(self, "_sync_applying", False):
                baseline, tomb = stamp_updated(
                    records, self._rec_baseline, self._deleted_ids, _now_str()
                )
                self._rec_baseline = baseline
                if tomb != self._deleted_ids:
                    self._deleted_ids = tomb
                    storage.save_deleted_ids(tomb, getattr(self, "page", None))
                    self._schedule_prefs_set(DELETED_IDS_KEY, json.dumps(tomb, ensure_ascii=False))
                self._note_local_mutation()
            result = orig_save_records(page, records)
            self._schedule_prefs_set(STORAGE_KEY, json.dumps(records, ensure_ascii=False))
            return result

        storage.save_records = wrapped_save_records

        _prefs_keys = {
            "save_floorplan": FLOORPLAN_KEY,
            "save_categories": CATEGORIES_KEY,
            "save_members": MEMBERS_KEY,
            "save_furniture_palette": FURNITURE_PALETTE_KEY,
        }

        def wrap(name):
            orig = getattr(storage, name)

            def wrapped(*args, **kwargs):
                result = orig(*args, **kwargs)
                value = args[0] if args else kwargs.get("fp") or kwargs.get("cats") or kwargs.get("members") or kwargs.get("names")
                if value is not None:
                    try:
                        self._schedule_prefs_set(_prefs_keys[name], json.dumps(value, ensure_ascii=False))
                    except Exception:
                        pass
                if not getattr(self, "_sync_applying", False):
                    self._note_local_mutation()
                return result

            return wrapped

        storage.save_floorplan = wrap("save_floorplan")
        storage.save_categories = wrap("save_categories")
        storage.save_members = wrap("save_members")
        storage.save_furniture_palette = wrap("save_furniture_palette")
        self._schedule_prefs_load()

    def _note_local_mutation(self):
        cfg = self._sync_config()
        cfg["updated_at"] = _now_str()
        self._save_sync_config(cfg)
        self._local_updated_at = cfg["updated_at"]
        self._push_async(manual=False)

    # ---- バンドル構築 / 反映 ----
    def _current_data(self):
        return {
            "records": copy.deepcopy(getattr(self, "records", [])),
            "deleted_ids": list(getattr(self, "_deleted_ids", [])),
            "categories": list(getattr(self, "categories", [])),
            "members": list(getattr(self, "members", [])),
            "floorplan": copy.deepcopy(getattr(self, "floorplan", {})),
            "furniture_palette": list(getattr(self, "furniture_palette_names", [])),
        }

    def _build_bundle(self, exported_at=None):
        cfg = self._sync_config()
        return build_bundle(
            self._current_data(),
            exported_at=exported_at,
            payload_updated_at=cfg.get("updated_at") or "",
        )

    def _apply_bundle(self, bundle, mode="merge"):
        data = bundle.get("data") or {}
        remote_records = data.get("records") or []
        remote_tomb = list(data.get("deleted_ids") or [])
        local_tomb = list(getattr(self, "_deleted_ids", []))
        if mode == "replace":
            tomb = remote_tomb
            records = copy.deepcopy(remote_records)
            settings_data = data
        else:
            tomb = list(dict.fromkeys(local_tomb + remote_tomb))
            records = merge_record_lists(
                getattr(self, "records", []), remote_records, tomb
            )
            remote_newer = (bundle.get("payload_updated_at") or "") >= (
                getattr(self, "_local_updated_at", "") or ""
            )
            settings_data = data if remote_newer else self._current_data()
        records = copy.deepcopy(records) if mode == "merge" else records
        now = _now_str()
        for r in records:
            if isinstance(r, dict) and r.get("id") and not r.get("updated_at"):
                r["updated_at"] = now
        records = [r for r in records if isinstance(r, dict) and r.get("id") not in set(tomb)]

        self._sync_applying = True
        try:
            self.records = records
            self._deleted_ids = tomb
            if settings_data.get("categories") is not None:
                self.categories = storage.migrate_category_tree(settings_data.get("categories"))
            if settings_data.get("members") is not None:
                self.members = list(settings_data.get("members") or [])
            if settings_data.get("floorplan"):
                self.floorplan = copy.deepcopy(settings_data["floorplan"])
                self.floorplan.setdefault("name", "マイ間取り")
                self.floorplan.setdefault("cell_size", 80)
                self.floorplan.setdefault("cells", [])
            if settings_data.get("furniture_palette"):
                self.furniture_palette_names = list(settings_data["furniture_palette"])
            migrate_record_category_paths(self.records, getattr(self, "categories", []))
            storage.save_records(self.page, self.records)
            storage.save_deleted_ids(tomb, getattr(self, "page", None))
            self._schedule_prefs_set(DELETED_IDS_KEY, json.dumps(tomb, ensure_ascii=False))
            if getattr(self, "categories", None):
                storage.save_categories(self.categories)
            storage.save_members(getattr(self, "members", []))
            if getattr(self, "floorplan", None):
                storage.save_floorplan(self.floorplan)
            if getattr(self, "furniture_palette_names", None):
                storage.save_furniture_palette(self.furniture_palette_names)
        finally:
            self._sync_applying = False
        self._rec_baseline = {
            r.get("id"): record_signature(r) for r in self.records if r.get("id")
        }
        # UI 再描画（あるものだけでよい）
        for method in ("rebuild_person_dropdowns", "rebuild_category_dropdowns",
                       "build_furniture_palette", "sync_floorplan_inputs",
                       "build_floorplan_grid", "refresh"):
            fn = getattr(self, method, None)
            if callable(fn):
                try:
                    fn()
                except Exception:
                    pass
        self._update_sync_status()

    # ---- HTTP（JS XMLHttpRequest 非同期）----
    def _http_post_async(self, url, payload, on_done):
        if _js_window is None:
            on_done(0, None, "この環境では通信できません")
            return
        try:
            from pyodide.ffi import create_proxy

            xhr = _js_window.XMLHttpRequest.new()
            xhr.open("POST", url, True)
            xhr.setRequestHeader("Content-Type", "application/json")

            # JS コールバックのプロキシは参照を保持しないと GC で消えて二度と呼ばれなくなる。
            # また JS からはイベント引数が渡るため、受け側は *args で受けること。
            proxies = []
            finished = []

            def _release_proxies():
                keep = getattr(self, "_http_proxies", None)
                if keep is not None:
                    for p in proxies:
                        try:
                            keep.remove(p)
                        except ValueError:
                            pass

            def _finish(status, data, err):
                if finished:
                    return
                finished.append(True)
                _release_proxies()
                # JSコールバック内では Flet のページコンテキストが外れているため復元する
                token = None
                try:
                    from flet.controls.context import _context_page

                    token = _context_page.set(getattr(self, "page", None))
                except Exception:
                    token = None
                try:
                    on_done(status, data, err)
                finally:
                    if token is not None:
                        try:
                            _context_page.reset(token)
                        except Exception:
                            pass

            def _load(*_args):
                try:
                    data = json.loads(xhr.responseText or "{}")
                except Exception:
                    data = None
                _finish(
                    int(xhr.status or 0), data,
                    None if data is not None else "応答の読み取りに失敗しました",
                )

            def _err(*_args):
                _finish(0, None, "ネットワークエラー")

            p_load = create_proxy(_load)
            p_err = create_proxy(_err)
            proxies.extend([p_load, p_err])
            if not hasattr(self, "_http_proxies"):
                self._http_proxies = []
            self._http_proxies.extend(proxies)
            xhr.onload = p_load
            xhr.onerror = p_err
            xhr.ontimeout = p_err
            xhr.timeout = 15000
            xhr.send(json.dumps(payload, ensure_ascii=False))
        except Exception as ex:
            on_done(0, None, str(ex))

    def _push_async(self, manual=False):
        cfg = self._sync_config()
        if not self._sync_configured(cfg):
            if manual:
                self._sync_snack("同期設定がされていません（メンバー管理タブで設定できます）", ok=False)
            return False
        if getattr(self, "_sync_inflight", False):
            self._sync_dirty = True
            return True
        self._sync_inflight = True
        bundle = self._build_bundle()

        def done(status, data, err):
            self._sync_inflight = False
            if err is None and status == 200 and data and data.get("ok"):
                cfg2 = self._sync_config()
                cfg2["last_sync_at"] = _now_str()
                cfg2["revision"] = data.get("revision") or cfg2.get("revision") or 0
                self._save_sync_config(cfg2)
                self._update_sync_status()
                if manual:
                    self._sync_snack("クラウドへ同期しました")
            elif manual:
                self._sync_snack(f"同期に失敗しました（{err or status}）", ok=False)
            if getattr(self, "_sync_dirty", False):
                self._sync_dirty = False
                self._push_async(manual=False)

        self._http_post_async(
            cfg["url"].rstrip("/") + "/push",
            {
                "id": cfg["household"],
                "passHash": cfg["pass_hash"],
                "payload": bundle,
                "updated_at": bundle.get("payload_updated_at") or _now_str(),
            },
            done,
        )
        return True

    def _pull_async(self, manual=False, then_push=False):
        cfg = self._sync_config()
        if not self._sync_configured(cfg):
            if manual:
                self._sync_snack("同期設定がされていません（メンバー管理タブで設定できます）", ok=False)
            return False
        if manual:
            self._sync_snack("同期しています…")

        def done(status, data, err):
            if err is not None or status != 200 or not data:
                if manual:
                    self._sync_snack(f"同期に失敗しました（{err or status}）", ok=False)
                return
            remote = data.get("payload")
            if remote and isinstance(remote, dict) and isinstance(remote.get("data"), dict):
                self._apply_bundle(remote, mode="merge")
            cfg2 = self._sync_config()
            cfg2["last_sync_at"] = _now_str()
            cfg2["revision"] = data.get("revision") or cfg2.get("revision") or 0
            self._save_sync_config(cfg2)
            self._update_sync_status()
            if manual:
                if remote:
                    self._sync_snack(f"同期しました（記録 {len(getattr(self, 'records', []))}件）")
                else:
                    self._sync_snack("クラウドにまだデータがありません。現在のデータを送ります")
            if then_push or not remote:
                self._push_async(manual=False)

        self._http_post_async(
            cfg["url"].rstrip("/") + "/pull",
            {"id": cfg["household"], "passHash": cfg["pass_hash"]},
            done,
        )
        return True

    def sync_now(self, e=None):
        self._pull_async(manual=True, then_push=True)

    def _start_sync_pull(self):
        if self._sync_configured():
            self._pull_async(manual=False)

    # ---- 同期設定ダイアログ ----
    def show_sync_setup_dialog(self, e=None):
        cfg = self._sync_config()
        dlg_w = dialog_width(getattr(self, "page", None), 320)
        url_input = ft.TextField(
            label="サーバーURL",
            hint_text="https://lost-items-sync.example.workers.dev",
            value=cfg.get("url") or SYNC_WORKER_URL or "",
            width=dlg_w,
        )
        household_input = ft.TextField(
            label="同期コード",
            hint_text="家族共通の識別コード",
            value=cfg.get("household") or uuid.uuid4().hex[:12],
            width=dlg_w,
        )
        pass_input = ft.TextField(
            label="合言葉", hint_text="家族だけが知っている合言葉",
            password=True, width=dlg_w,
        )

        def save(ev):
            url = (url_input.value or "").strip().rstrip("/")
            household = (household_input.value or "").strip()
            passphrase = pass_input.value or ""
            if not url or not household or not passphrase.strip():
                self._sync_snack("URL・同期コード・合言葉をすべて入力してください", ok=False)
                return
            pass_hash = hashlib.sha256(passphrase.encode("utf-8")).hexdigest()
            new_cfg = self._sync_config()
            new_cfg.update({"url": url, "household": household, "pass_hash": pass_hash})
            self._save_sync_config(new_cfg)
            self._close_dialog(dlg)
            self._sync_snack("接続しています…")

            def done(status, data, err):
                self._update_sync_status()
                if err is None and status == 200 and data and data.get("ok"):
                    self._sync_snack("同期を設定しました。現在のデータを送ります")
                    self._push_async(manual=False)
                else:
                    self._sync_snack(f"サーバーに接続できませんでした（{err or status}）。設定は保存されています", ok=False)

            self._http_post_async(url + "/register", {"id": household, "passHash": pass_hash}, done)

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("クラウド同期の設定"),
            content=ft.Column([
                url_input,
                household_input,
                pass_input,
                ft.Text("合言葉は端末の中にハッシュ化して保存され、通信はHTTPSで行われます。"
                        "他の端末では同じ同期コードと合言葉を入れてください。",
                        size=11, color=ft.Colors.GREY_600),
            ], tight=True, spacing=8),
            actions=[
                ft.TextButton("閉じる", on_click=lambda ev: self._close_dialog(dlg)),
                ft.FilledButton("保存して同期", on_click=save),
            ],
        )
        self._show_dialog(dlg)

    # ---- フルバックアップ（エクスポート / インポート）----
    def _download_text(self, filename, text):
        if _js_window is not None:
            try:
                from js import document
                from pyodide.ffi import to_js

                blob = _js_window.Blob.new(
                    [text], to_js({"type": "application/json"})
                )
                url = _js_window.URL.createObjectURL(blob)
                anchor = document.createElement("a")
                anchor.href = url
                anchor.download = filename
                document.body.appendChild(anchor)
                anchor.click()
                anchor.remove()
                _js_window.URL.revokeObjectURL(url)
                self._sync_snack("バックアップファイルをダウンロードしました")
                return
            except Exception:
                pass
        self._sync_snack("ダウンロードできない環境です。テキストをコピーして保存してください", ok=False)

    def show_export_dialog(self, e):
        bundle = self._build_bundle()
        text_data = json.dumps(bundle, ensure_ascii=False, indent=2)
        filename = "lost-items-backup-" + datetime.now().strftime("%Y%m%d-%H%M") + ".json"
        dlg_w = dialog_width(getattr(self, "page", None), 500)
        text_field = ft.TextField(
            value=text_data, multiline=True, min_lines=10, max_lines=20,
            width=dlg_w, read_only=True,
        )
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("データをエクスポート"),
            content=ft.Column([
                ft.Text("記録・間取り・メンバー・カテゴリ・家具パレットをすべて含むバックアップです。"
                        "ファイルをダウンロードするか、テキストをコピーして保存してください:",
                        size=13),
                text_field,
            ], tight=True, spacing=8),
            actions=[
                ft.TextButton("閉じる", on_click=lambda ev: self._close_dialog(dlg)),
                ft.FilledButton("ダウンロード", on_click=lambda ev: self._download_text(filename, text_data)),
            ],
        )
        self._show_dialog(dlg)

    def _normalize_imported(self, raw):
        if isinstance(raw, list):
            return {"app": "lost-items", "schema": 0, "exported_at": "",
                    "payload_updated_at": "", "data": {"records": raw}}
        if isinstance(raw, dict) and isinstance(raw.get("data"), dict):
            if not isinstance(raw["data"].get("records", []), list):
                raise ValueError("records がリストではありません")
            return raw
        raise ValueError("JSONの形式が違います（バックアップファイルではありません）")

    def show_import_dialog(self, e):
        dlg_w = dialog_width(getattr(self, "page", None), 500)
        text_field = ft.TextField(
            multiline=True, min_lines=5, max_lines=15, width=dlg_w,
            hint_text="バックアップJSONを貼り付け",
        )

        def do_restore(bundle):
            snap_bundle = self._build_bundle()
            storage.save_backup_snapshot(snap_bundle, getattr(self, "page", None))
            self._backup_snapshot_cache = snap_bundle
            self._schedule_prefs_set(BACKUP_SNAPSHOT_KEY, json.dumps(snap_bundle, ensure_ascii=False))
            self._apply_bundle(bundle, mode="replace")
            self._sync_snack(
                f"復元しました（記録 {len(getattr(self, 'records', []))}件）。"
                "インポート前の状態は退避されています"
            )

        def confirm_restore(bundle):
            data = bundle.get("data") or {}
            preview = ft.AlertDialog(
                modal=True,
                title=ft.Text("バックアップを復元しますか？"),
                content=ft.Text(
                    f"記録 {len(data.get('records') or [])}件 / "
                    f"メンバー {len(data.get('members') or [])}人"
                    + (" / 間取りあり" if data.get("floorplan") else "")
                    + (f"\n書き出し日時: {bundle.get('exported_at')}" if bundle.get("exported_at") else "")
                    + "\n\n現在のデータは上書きされます（直前の状態は自動で退避されます）。",
                    size=13,
                ),
                actions=[
                    ft.TextButton("キャンセル", on_click=lambda ev: self._close_dialog(preview)),
                    ft.FilledButton("復元する", on_click=lambda ev: (self._close_dialog(preview), self._close_dialog(dlg), do_restore(bundle))),
                ],
            )
            self._show_dialog(preview)

        def do_import(ev):
            try:
                raw = json.loads(text_field.value or "")
                bundle = self._normalize_imported(raw)
                for item in bundle["data"].get("records") or []:
                    if not isinstance(item, dict) or "name" not in item:
                        raise ValueError("各アイテムに name フィールドが必要です")
                    item.setdefault("id", str(uuid.uuid4()))
                    item.setdefault("category", "その他")
                    item.setdefault("location", "")
                    item.setdefault("location_parts", {})
                    item.setdefault("lost_by", "")
                    item.setdefault("found_by", "")
                    item.setdefault("lost_date", "")
                    item.setdefault("found_date", "")
                    item.setdefault("resolved", False)
                    item.setdefault("resolution_date", None)
                confirm_restore(bundle)
            except Exception as ex:
                self._sync_snack(f"インポートエラー: {ex}", ok=False)

        def restore_snapshot(ev):
            snap = self._get_backup_snapshot()
            self._close_dialog(dlg)
            if snap:
                self._apply_bundle(snap, mode="replace")
                self._sync_snack("インポート前の状態に戻しました")

        actions = []
        if self._get_backup_snapshot():
            actions.append(ft.TextButton("インポート前の状態に戻す", on_click=restore_snapshot))
        actions += [
            ft.TextButton("キャンセル", on_click=lambda ev: self._close_dialog(dlg)),
            ft.FilledButton("読み込む", on_click=do_import),
        ]
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("データをインポート"),
            content=ft.Column([
                ft.Text("バックアップJSONを貼り付けてください:", size=13),
                text_field,
            ], tight=True, spacing=8),
            actions=actions,
        )
        self._show_dialog(dlg)
