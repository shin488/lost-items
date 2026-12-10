from pathlib import Path
import flet as ft

_EMPTY_STATE_PATH = Path(__file__).resolve().parent / "assets" / "empty_state.jpg"
_EMPTY_STATE_BYTES = _EMPTY_STATE_PATH.read_bytes() if _EMPTY_STATE_PATH.exists() else None


def make_bar(pct, color):
    ratio = max(0.0, min(1.0, float(pct) / 100.0))
    return ft.ProgressBar(
        value=ratio,
        color=color,
        bgcolor=ft.Colors.AMBER_100,
        bar_height=8,
        border_radius=4,
    )


def make_card(content, padding=16, bgcolor=None, border_color=None, border_radius=14):
    return ft.Container(
        content=content,
        padding=padding,
        bgcolor=bgcolor or ft.Colors.with_opacity(0.92, ft.Colors.WHITE),
        border=ft.Border.all(1, border_color or ft.Colors.TEAL_100),
        border_radius=border_radius,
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
                border_radius=14,
                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                alignment=ft.Alignment.CENTER,
            )
        )
    controls.extend([
        ft.Text(title, size=15, weight=ft.FontWeight.W_600, color="#0d5563", text_align=ft.TextAlign.CENTER),
        ft.Text(subtitle, size=12, color=ft.Colors.GREY_600, italic=True, text_align=ft.TextAlign.CENTER),
    ])
    return make_card(
        ft.Container(
            content=ft.Column(controls, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=6),
            alignment=ft.Alignment.CENTER,
            padding=ft.Padding.symmetric(vertical=12),
        ),
        padding=18,
    )


def make_tappable_btn(label, on_click, color=None):
    return ft.Container(
        content=ft.Text(label, size=13, color=color or ft.Colors.TEAL_700, weight=ft.FontWeight.W_500),
        padding=ft.Padding.only(left=8, right=8, top=8, bottom=8),
        border_radius=6,
        ink=True,
        on_click=on_click,
    )
