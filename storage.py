"""ストレージ互換レイヤー。

Flet 0.85 では Pyodide Worker 環境で localStorage / client_storage が
使えないため、実際の永続化は mixins/sync.py のフックが
SharedPreferences（非同期）経由で行う。
ここでは起動時の既定値返却と互換のための no-op 保存だけを提供する。
"""

from constants import (
    DEFAULT_CATEGORY_TREE,
    DEFAULT_MEMBERS,
    FLOORPLAN_FURNITURE_PALETTE,
)


def _default_sync_config():
    return {
        "url": "",
        "household": "",
        "pass_hash": "",
        "last_sync_at": "",
        "revision": 0,
        "updated_at": "",
    }


def load_categories():
    return migrate_category_tree(DEFAULT_CATEGORY_TREE)


def migrate_category_tree(raw):
    """旧フラット一覧（文字列リスト）や混在形式をツリー形式に正規化する。"""
    import copy as _copy

    if isinstance(raw, list) and raw and all(isinstance(x, dict) for x in raw):
        return _copy.deepcopy(raw)
    tree = _copy.deepcopy(DEFAULT_CATEGORY_TREE)
    known = set()

    def _collect(nodes):
        for n in nodes or []:
            if isinstance(n, dict):
                if n.get("name"):
                    known.add(n["name"])
                _collect(n.get("children") or [])

    _collect(tree)
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, str) and item and item not in known:
                tree.append({"name": item, "children": []})
                known.add(item)
            elif isinstance(item, dict) and item.get("name") and item["name"] not in known:
                tree.append({"name": item["name"], "children": item.get("children") or []})
                known.add(item["name"])
    return tree


def save_categories(cats):
    return None


def load_members():
    return DEFAULT_MEMBERS[:]


def save_members(members):
    return None


def load_sync_config(page=None):
    return _default_sync_config()


def save_sync_config(cfg, page=None):
    return True


def load_deleted_ids(page=None):
    return []


def save_deleted_ids(ids, page=None):
    return True


def load_backup_snapshot(page=None):
    return None


def save_backup_snapshot(bundle, page=None):
    return True


def load_floorplan():
    return {"name": "マイ間取り", "rows": 3, "cols": 3, "cell_size": 80, "cells": []}


def save_floorplan(fp):
    return None


def load_furniture_palette():
    return FLOORPLAN_FURNITURE_PALETTE[:]


def save_furniture_palette(names):
    return None


def migrate_floorplan_cells(cells):
    changed = False
    for cell in cells:
        if "spots" in cell and "furniture" not in cell:
            old = cell.pop("spots", "")
            cell["furniture"] = [{"name": "その他", "spots": [s.strip() for s in old.split(",") if s.strip()]}] if old.strip() else []
            changed = True
        cell.setdefault("furniture", [])
    return changed


def load_records(page):
    return []


def save_records(page, records):
    return True
