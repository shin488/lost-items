STORAGE_KEY = "lost_items_v4"
CATEGORIES_KEY = "lost_items_categories_v1"
MEMBERS_KEY = "lost_items_members_v1"
SYNC_CONFIG_KEY = "lost_items_sync_v1"
DELETED_IDS_KEY = "lost_items_deleted_v1"
BACKUP_SNAPSHOT_KEY = "lost_items_backup_snapshot_v1"
# Cloudflare 同期サーバーのURL（デプロイ済み。空なら設定画面で入力）
SYNC_WORKER_URL = "https://lost-items-sync.shin488.workers.dev"
BACKUP_SCHEMA = 1
FLOORPLAN_KEY = "lost_items_floorplan_v1"
FURNITURE_PALETTE_KEY = "lost_items_furniture_palette_v1"
MAX_GRID = 30
DEFAULT_CATEGORIES = ["財布", "鍵", "スマホ", "イヤホン", "傘", "本", "文房具", "衣類", "カバン", "その他"]
# 大＞中＞小 の3段階ツリー（旧フラット一覧からの移行先）
DEFAULT_CATEGORY_TREE = [
    {"name": "持ち物", "children": [
        {"name": "財布", "children": [
            {"name": "長財布", "children": []},
            {"name": "小銭入れ", "children": []},
        ]},
        {"name": "鍵", "children": [
            {"name": "家の鍵", "children": []},
            {"name": "車の鍵", "children": []},
        ]},
        {"name": "スマホ", "children": [
            {"name": "充電器", "children": []},
            {"name": "イヤホン", "children": []},
        ]},
        {"name": "カバン", "children": []},
    ]},
    {"name": "日用品", "children": [
        {"name": "傘", "children": []},
        {"name": "本", "children": []},
        {"name": "文房具", "children": []},
        {"name": "衣類", "children": []},
    ]},
    {"name": "その他", "children": [
        {"name": "その他", "children": []},
    ]},
]
DEFAULT_MEMBERS = []  # メンバー管理ダイアログで登録する（空でも自由入力なしで「指定しない」が使える）
FLOORPLAN_FURNITURE_PALETTE = ["ソファ", "テーブル", "デスク", "本棚", "ベッド", "椅子", "テレビ", "ラグ", "クローゼット", "収納", "机", "コンロ", "冷蔵庫", "流し場"]
ROOM_NAME_PRESETS = [
    "リビング", "キッチン", "寝室", "子ども部屋", "書斎",
    "玄関", "廊下", "浴室", "洗面所", "トイレ",
    "押入れ", "クローゼット", "ベランダ", "庭", "その他",
]

FLOORPLAN_TEMPLATES = {
    "ワンルーム": {
        "rows": 4, "cols": 4, "cell_size": 80,
        "cells": [
            {"r": 0, "c": 0, "room": "キッチン", "furniture": [
                {"name": "コンロ", "spots": []},
                {"name": "冷蔵庫", "spots": []},
                {"name": "流し場", "spots": []},
            ]},
            {"r": 0, "c": 2, "room": "リビング", "furniture": [
                {"name": "ソファ", "spots": []},
                {"name": "テレビ", "spots": []},
                {"name": "テーブル", "spots": []},
            ]},
            {"r": 2, "c": 0, "room": "寝室", "furniture": [
                {"name": "ベッド", "spots": []},
                {"name": "クローゼット", "spots": []},
            ]},
            {"r": 3, "c": 2, "room": "浴室", "furniture": []},
            {"r": 3, "c": 3, "room": "トイレ", "furniture": []},
        ],
    },
    "1LDK": {
        "rows": 5, "cols": 5, "cell_size": 70,
        "cells": [
            {"r": 0, "c": 0, "room": "玄関", "furniture": []},
            {"r": 0, "c": 2, "room": "キッチン", "furniture": [
                {"name": "コンロ", "spots": []},
                {"name": "冷蔵庫", "spots": []},
                {"name": "流し場", "spots": []},
            ]},
            {"r": 1, "c": 3, "room": "リビング", "furniture": [
                {"name": "ソファ", "spots": []},
                {"name": "テーブル", "spots": []},
                {"name": "テレビ", "spots": []},
            ]},
            {"r": 3, "c": 0, "room": "寝室", "furniture": [
                {"name": "ベッド", "spots": []},
                {"name": "クローゼット", "spots": []},
            ]},
            {"r": 4, "c": 3, "room": "浴室", "furniture": []},
            {"r": 4, "c": 4, "room": "トイレ", "furniture": []},
        ],
    },
    "2LDK": {
        "rows": 6, "cols": 6, "cell_size": 60,
        "cells": [
            {"r": 0, "c": 0, "room": "玄関", "furniture": []},
            {"r": 0, "c": 2, "room": "キッチン", "furniture": [
                {"name": "コンロ", "spots": []},
                {"name": "冷蔵庫", "spots": []},
                {"name": "流し場", "spots": []},
            ]},
            {"r": 1, "c": 3, "room": "リビング", "furniture": [
                {"name": "ソファ", "spots": []},
                {"name": "テーブル", "spots": []},
                {"name": "テレビ", "spots": []},
            ]},
            {"r": 3, "c": 0, "room": "寝室", "furniture": [
                {"name": "ベッド", "spots": []},
                {"name": "クローゼット", "spots": []},
            ]},
            {"r": 5, "c": 0, "room": "子ども部屋", "furniture": [
                {"name": "ベッド", "spots": []},
                {"name": "デスク", "spots": []},
                {"name": "本棚", "spots": []},
            ]},
            {"r": 5, "c": 3, "room": "浴室", "furniture": []},
            {"r": 5, "c": 5, "room": "トイレ", "furniture": []},
        ],
    },
    "実家": {
        "rows": 6, "cols": 6, "cell_size": 60,
        "cells": [
            {"r": 0, "c": 0, "room": "玄関", "furniture": []},
            {"r": 0, "c": 3, "room": "リビング", "furniture": [
                {"name": "ソファ", "spots": []},
                {"name": "テーブル", "spots": []},
                {"name": "テレビ", "spots": []},
            ]},
            {"r": 1, "c": 0, "room": "キッチン", "furniture": [
                {"name": "コンロ", "spots": []},
                {"name": "冷蔵庫", "spots": []},
                {"name": "流し場", "spots": []},
            ]},
            {"r": 3, "c": 0, "room": "寝室", "furniture": [
                {"name": "ベッド", "spots": []},
                {"name": "クローゼット", "spots": []},
            ]},
            {"r": 3, "c": 3, "room": "子ども部屋", "furniture": [
                {"name": "ベッド", "spots": []},
                {"name": "本棚", "spots": []},
            ]},
            {"r": 5, "c": 3, "room": "浴室", "furniture": []},
            {"r": 5, "c": 5, "room": "トイレ", "furniture": []},
        ],
    },
}
WEEKDAYS_JP = ["月曜", "火曜", "水曜", "木曜", "金曜", "土曜", "日曜"]

DEFAULT_TENDENCIES = {
    "財布": ["ズボンのポケット", "カバンの中", "机の上", "ベッドの上"],
    "鍵": ["玄関の鍵穴", "カバンの中", "机の上", "ポケット"],
    "スマホ": ["布団の隙間", "ソファの隙間", "机の上", "ベッドの上"],
    "イヤホン": ["ポケット", "カバンの中", "机の上", "ベッドの上"],
    "傘": ["玄関", "会社/学校", "電車の中", "駐輪場"],
    "本": ["机の上", "カバンの中", "ベッドの上", "リビング"],
    "文房具": ["机の上", "カバンの中", "引き出しの中"],
    "衣類": ["洗濯機", "クローゼット", "ハンガー"],
    "カバン": ["玄関", "机の上", "車の中", "会社/学校"],
    "その他": ["ポケット", "カバンの中", "机の上", "ソファの隙間"],
}

RWR_ALPHA = 0.3
RWR_ITERATIONS = 20
RWR_CONVERGENCE = 1e-8
LOC_SIM_THRESHOLD = 0.15
LOC_SIM_DECAY = 0.3
LOC_TEMPORAL_WEIGHT = 0.4
LOC_TEMPORAL_BASE = 0.6
RECENCY_HALFLIFE_DAYS = 30
DOW_WEIGHTS = {0: 1.0, 1: 0.5, 6: 0.5}
DOW_OTHER = 0.2
HOUR_SIGMA_SQ = 18
RELATED_SCORE_THRESHOLD = 0.01

# --- 予測ロジック v2（名前マッチ段階化・階層バックオフ・直接証拠とグラフ伝搬の融合） ---
NAME_ALIASES = {
    "スマホ": ["スマートフォン", "携帯電話"],
    "イヤホン": ["イヤフォン"],
    "鍵": ["カギ"],
    "眼鏡": ["メガネ"],
    "傘": ["アンブレラ"],
    "財布": ["ウォレット"],
}
MATCH_EXACT = 3.0       # 完全一致
MATCH_ALIAS = 2.5       # 別名（表記ゆれ）一致
MATCH_PREFIX = 2.0      # 前方一致（長財布 ⇄ 財布 など）
MATCH_SUBSTRING = 1.0   # 部分一致
PREDICT_SIM_FLOOR = 0.65  # 類似度シードを許す最低ライン（SequenceMatcher）
PREDICT_DIRECT_WEIGHT = 0.75  # 直接証拠（階層バックオフ）の重み
PREDICT_RWR_WEIGHT = 0.25     # グラフ伝搬（RWR）の重み
BACKOFF_FULL_WEIGHT = 0.35    # 場所全体の一致
BACKOFF_RF_WEIGHT = 0.35      # 部屋＞家具の一致
BACKOFF_ROOM_WEIGHT = 0.30    # 部屋のみの一致
FLOORPLAN_CANDIDATE_LIMIT = 5  # 間取り由来の追加候補の上限

# --- 人別予測（なくした人の癖を優先する） ---
PERSON_WEIGHT_SELF = 1.0       # なくした人が指定者本人
PERSON_WEIGHT_UNSPEC = 0.5     # なくした人が未指定（従来データ・共有証拠）
PERSON_WEIGHT_OTHER = 0.25     # なくした人が別人
FINDER_MATCH_BOOST = 1.15      # 見つけた人も指定者のときの追加ブースト
FINDER_OTHER_FACTOR = 0.95     # 見つけた人が別人のときの減衰
