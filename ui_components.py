from itertools import count
from pathlib import Path
import flet as ft

_EMPTY_STATE_PATH = Path(__file__).resolve().parent / "assets" / "empty_state.jpg"
_EMPTY_STATE_BYTES = _EMPTY_STATE_PATH.read_bytes() if _EMPTY_STATE_PATH.exists() else None

PAPER_BG = "#fffdf7"
PAPER_ALT_BG = "#fcf7ea"
RULE_COLOR = "#dfd5c3"
INK_DARK = "#232931"
INK_TEAL = "#1f5f6b"
INK_MUTED = "#687078"
ACCENT_CORAL = "#d96b43"

# 手書きノート風の追加パレット（いずれも紙・インクに馴染む muted な色）
ACCENT_MUSTARD = "#d9a441"
ACCENT_SKY = "#5b8db8"
ACCENT_SAGE = "#7aa874"
ACCENT_LILAC = "#9a86c8"
ACCENT_ROSE = "#d97f9e"

HAND_FONT = "Yomogi"        # 見出し用 手書きフォント
HAND_BODY_FONT = "Klee One"  # 本文用 手書きフォント
USER_FONT = "Zen Maru Gothic"  # ユーザー入力文字用 軽い丸ゴシック

TAPE_COLORS = ["#f2d492", "#a8d5ba", "#f4b8c1", "#a9cce3", "#d5c6e8"]
_TAPE_ANGLES = [-0.05, 0.03, -0.025, 0.045, -0.04]
_TAPE_WIDTHS = [88, 104, 76, 96, 84]
_tape_cycle = count()

# 状態バッジ（解決済み/未解決）の統一色
BADGE_OK_BG = "#e9f4e4"
BADGE_OK_INK = "#4c6b3f"
BADGE_WARN_BG = "#fbeed3"
BADGE_WARN_INK = "#8a6414"

CARD_SHADOW = ft.BoxShadow(
    spread_radius=0, blur_radius=8, color="#14000000", offset=ft.Offset(0, 2)
)


def dialog_width(page, desired):
    """ダイアログ幅を現在の画面幅に合わせて上限を決める（スマホではみ出し防止）。"""
    try:
        w = float(getattr(page, "width", 0) or 0)
    except Exception:
        w = 0
    if w <= 0:
        return desired
    return max(240, min(desired, int(w) - 56))

# Flet 0.85 では Page.show_snack_bar が廃止されたため、互換シムを用意する
if not hasattr(ft.Page, "show_snack_bar"):
    def _page_show_snack_bar(self, snack):
        try:
            self.show_dialog(snack)
        except Exception:
            self.overlay.append(snack)
            snack.open = True
            self.update()

    ft.Page.show_snack_bar = _page_show_snack_bar

def flatten_categories(tree):
    """ツリーを (パス, 深度, 名前) の一覧にする。パスは「大 > 中 > 小」形式。"""
    out = []

    def walk(nodes, prefix, depth):
        for n in nodes or []:
            if isinstance(n, str):
                name, children = n, []
            elif isinstance(n, dict):
                name = n.get("name") or ""
                children = n.get("children") or []
            else:
                continue
            if not name:
                continue
            path = f"{prefix} > {name}" if prefix else name
            out.append((path, depth, name))
            walk(children, path, depth + 1)

    walk(tree, "", 0)
    return out


def category_options(tree, empty_label):
    """ドロップダウン用選択肢（キーはフルパス、表示は深度インデント＋名前）。"""
    opts = [ft.dropdown.Option("", empty_label)]
    for path, depth, name in flatten_categories(tree):
        opts.append(ft.dropdown.Option(path, "　" * depth + name))
    return opts


def find_category_node(tree, path):
    parts = [p.strip() for p in (path or "").split(" > ") if p.strip()]
    nodes = tree or []
    node = None
    for part in parts:
        node = next(
            (n for n in nodes if isinstance(n, dict) and n.get("name") == part), None
        )
        if node is None:
            return None
        nodes = node.get("children") or []
    return node


def remove_category_node(tree, path):
    parts = [p.strip() for p in (path or "").split(" > ") if p.strip()]
    if not parts:
        return False
    nodes = tree or []
    for part in parts[:-1]:
        node = next(
            (n for n in nodes if isinstance(n, dict) and n.get("name") == part), None
        )
        if node is None:
            return False
        nodes = node.setdefault("children", [])
    before = len(nodes)
    nodes[:] = [
        n for n in nodes
        if not (isinstance(n, dict) and n.get("name") == parts[-1])
    ]
    return len(nodes) < before


def migrate_record_category_paths(records, tree):
    """旧フラットなカテゴリ名をツリー内のフルパスへ変換する（件数ではなく有無を返す）。"""
    name_to_path = {}
    for path, _depth, name in flatten_categories(tree):
        name_to_path.setdefault(name, path)
    changed = False
    for r in records or []:
        cat = (r.get("category") or "").strip()
        if cat and " > " not in cat and cat in name_to_path and name_to_path[cat] != cat:
            r["category"] = name_to_path[cat]
            changed = True
    return changed


STICKY_THEMES = [
    (ACCENT_MUSTARD, "#fef9e7"),
    (ACCENT_SAGE, "#eef6ec"),
    (ACCENT_CORAL, "#fdf2ee"),
    (ACCENT_SKY, "#eef5fa"),
]


def make_bar(pct, color):
    ratio = max(0.0, min(1.0, float(pct) / 100.0))
    return ft.ProgressBar(
        value=ratio,
        color=color,
        bgcolor="#efe7d6",
        bar_height=10,
        border_radius=5,
    )


def make_card(
    content,
    padding=16,
    bgcolor=None,
    border_color=None,
    border_radius=12,
    accent_color=None,
    margin=None,
):
    line = border_color or RULE_COLOR
    if accent_color:
        border = ft.Border.only(
            left=ft.BorderSide(5, accent_color),
            top=ft.BorderSide(1, line),
            right=ft.BorderSide(1, line),
            bottom=ft.BorderSide(1, line),
        )
        radius = ft.BorderRadius.only(
            top_left=3, bottom_left=3, top_right=border_radius, bottom_right=border_radius
        )
    else:
        border = ft.Border.all(1, line)
        radius = border_radius
    card = ft.Container(
        content=content,
        padding=padding,
        bgcolor=bgcolor or PAPER_BG,
        border=border,
        border_radius=radius,
        margin=margin,
        shadow=CARD_SHADOW,
    )
    # ノートを留める和紙テープ（色はカードのアクセントに揃え、角度と幅は少しずつ変える）
    tape_idx = next(_tape_cycle)
    tape_color = accent_color or TAPE_COLORS[tape_idx % len(TAPE_COLORS)]
    tape = ft.Container(
        width=_TAPE_WIDTHS[tape_idx % len(_TAPE_WIDTHS)],
        height=20,
        left=18,
        top=-8,
        bgcolor=ft.Colors.with_opacity(0.62, tape_color),
        border_radius=2,
        rotate=ft.Rotate(angle=_TAPE_ANGLES[tape_idx % len(_TAPE_ANGLES)]),
    )
    return ft.Stack([card, tape], clip_behavior=ft.ClipBehavior.NONE)


STICKY_ROTATIONS = [-0.02, 0.015, -0.01, 0.025]


def make_sticky_note(label, on_click, index=0, accent_color=None, bg_color=None, size=12):
    default_accent, default_bg = STICKY_THEMES[index % len(STICKY_THEMES)]
    accent = accent_color or default_accent
    bg = bg_color or default_bg
    return ft.Container(
        content=ft.Text(label, size=size + 1, color=INK_DARK, font_family=USER_FONT),
        padding=ft.Padding.symmetric(horizontal=10, vertical=6),
        bgcolor=bg,
        border=ft.Border.only(
            left=ft.BorderSide(4, accent),
            top=ft.BorderSide(1, RULE_COLOR),
            right=ft.BorderSide(1, RULE_COLOR),
            bottom=ft.BorderSide(1, RULE_COLOR),
        ),
        border_radius=ft.BorderRadius.only(top_left=2, bottom_left=2, top_right=6, bottom_right=6),
        shadow=CARD_SHADOW,
        rotate=ft.Rotate(angle=STICKY_ROTATIONS[index % len(STICKY_ROTATIONS)]),
        on_click=on_click,
        ink=True,
    )


def make_dashed_rule(color, height=3, expand=False):
    """破線の罫線（グラデーションのハードストップで描く軽量な点線）。"""
    colors = []
    stops = []
    n = 24
    for i in range(n):
        f = i / n
        w = 1 / n
        colors += [color, color, "transparent", "transparent"]
        stops += [f, f + w * 0.62, f + w * 0.62, f + w]
    return ft.Container(
        height=height,
        expand=expand,
        gradient=ft.LinearGradient(
            begin=ft.Alignment.CENTER_LEFT,
            end=ft.Alignment.CENTER_RIGHT,
            colors=colors,
            stops=stops,
        ),
    )


def make_section_heading(text, color=INK_TEAL):
    """手書きフォントのセクション見出し＋小さな破線アンダーライン。"""
    return ft.Column([
        ft.Text(text, size=20, font_family=HAND_FONT, color=color),
        ft.Row([
            ft.Container(width=10, height=4, bgcolor=ACCENT_CORAL, border_radius=2),
            ft.Container(width=10, height=4, bgcolor=ACCENT_MUSTARD, border_radius=2),
            ft.Container(width=10, height=4, bgcolor=ACCENT_CORAL, border_radius=2),
        ], spacing=3),
    ], spacing=3)


def make_memo_header(subtitle, title):
    # 手書き風ダッシュ下線（コーラルとマスタードの交互）
    dashes = [
        ft.Container(
            width=11, height=4, border_radius=2,
            bgcolor=ACCENT_CORAL if i % 3 else ACCENT_MUSTARD,
        )
        for i in range(7)
    ]
    return ft.Column(
        [
            ft.Row([
                ft.Text("✎", size=13, color=ACCENT_CORAL, font_family=HAND_BODY_FONT),
                ft.Text(subtitle, size=13, color=INK_MUTED, italic=True, font_family=HAND_BODY_FONT),
            ], spacing=4),
            ft.Text(title, size=32, color=INK_TEAL, font_family=HAND_FONT),
            ft.Row(
                dashes + [make_dashed_rule(RULE_COLOR, height=3, expand=True)],
                spacing=3,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        ],
        spacing=4,
    )


def make_empty_state(title, subtitle):
    controls = []
    # Webビルドでは assets/ がパッケージに含まれないため、
    # ファイルが読めない環境では patch-pwa.sh で配置したURLから読み込む
    image_src = _EMPTY_STATE_BYTES if _EMPTY_STATE_BYTES else "assets/empty_state.jpg"
    controls.append(
        ft.Container(
            content=ft.Image(
                src=image_src,
                width=136,
                height=136,
                fit=ft.BoxFit.CONTAIN,
                scale=1.55,
            ),
            width=128,
            height=116,
            border_radius=12,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            alignment=ft.Alignment.CENTER,
        )
    )
    controls.extend([
        ft.Text(title, size=19, color=INK_TEAL, font_family=HAND_FONT, text_align=ft.TextAlign.CENTER),
        ft.Text(subtitle, size=13, color=INK_MUTED, italic=True, font_family=HAND_BODY_FONT, text_align=ft.TextAlign.CENTER),
    ])
    return make_card(
        ft.Container(
            content=ft.Column(controls, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=6),
            alignment=ft.Alignment.CENTER,
            padding=ft.Padding.symmetric(vertical=12),
        ),
        padding=18,
        accent_color=INK_TEAL,
    )


def make_tappable_btn(label, on_click, color=None):
    return ft.Container(
        content=ft.Text(label, size=14, color=color or INK_TEAL, font_family=HAND_BODY_FONT),
        padding=ft.Padding.only(left=10, right=10, top=10, bottom=10),
        border_radius=6,
        ink=True,
        on_click=on_click,
    )
