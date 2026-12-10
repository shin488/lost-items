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

STICKY_THEMES = [
    ("#d99b26", "#fef9e7"),
    ("#2a9d8f", "#eef8f6"),
    ("#d96b43", "#fdf2ee"),
    ("#4c83a6", "#eef5fa"),
]


def make_bar(pct, color):
    ratio = max(0.0, min(1.0, float(pct) / 100.0))
    return ft.ProgressBar(
        value=ratio,
        color=color,
        bgcolor="#efe7d6",
        bar_height=8,
        border_radius=4,
    )


def make_card(
    content,
    padding=16,
    bgcolor=None,
    border_color=None,
    border_radius=8,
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
    return ft.Container(
        content=content,
        padding=padding,
        bgcolor=bgcolor or PAPER_BG,
        border=border,
        border_radius=radius,
        margin=margin,
    )


def make_sticky_note(label, on_click, index=0, accent_color=None, bg_color=None, size=12):
    default_accent, default_bg = STICKY_THEMES[index % len(STICKY_THEMES)]
    accent = accent_color or default_accent
    bg = bg_color or default_bg
    return ft.Container(
        content=ft.Text(label, size=size, color=INK_DARK, weight=ft.FontWeight.W_500),
        padding=ft.Padding.symmetric(horizontal=10, vertical=6),
        bgcolor=bg,
        border=ft.Border.only(
            left=ft.BorderSide(4, accent),
            top=ft.BorderSide(1, RULE_COLOR),
            right=ft.BorderSide(1, RULE_COLOR),
            bottom=ft.BorderSide(1, RULE_COLOR),
        ),
        border_radius=ft.BorderRadius.only(top_left=2, bottom_left=2, top_right=6, bottom_right=6),
        on_click=on_click,
        ink=True,
    )


def make_memo_header(subtitle, title):
    return ft.Column(
        [
            ft.Text(subtitle, size=12, color=INK_MUTED, italic=True),
            ft.Text(title, size=25, weight=ft.FontWeight.BOLD, color=INK_TEAL),
            ft.Row(
                [
                    ft.Container(width=44, height=3, bgcolor=ACCENT_CORAL, border_radius=2),
                    ft.Container(height=1, bgcolor=RULE_COLOR, expand=True),
                ],
                spacing=0,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        ],
        spacing=4,
    )


def make_empty_state(title, subtitle):
    controls = []
    if _EMPTY_STATE_BYTES:
        controls.append(
            ft.Container(
                content=ft.Image(
                    src=_EMPTY_STATE_BYTES,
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
        ft.Text(title, size=15, weight=ft.FontWeight.W_600, color=INK_TEAL, text_align=ft.TextAlign.CENTER),
        ft.Text(subtitle, size=12, color=INK_MUTED, italic=True, text_align=ft.TextAlign.CENTER),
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
        content=ft.Text(label, size=13, color=color or INK_TEAL, weight=ft.FontWeight.W_500),
        padding=ft.Padding.only(left=8, right=8, top=8, bottom=8),
        border_radius=6,
        ink=True,
        on_click=on_click,
    )
