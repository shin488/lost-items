import flet as ft


def make_bar(pct, color):
    ratio = max(0.0, min(1.0, float(pct) / 100.0))
    return ft.ProgressBar(
        value=ratio,
        color=color,
        bgcolor=ft.Colors.AMBER_100,
        bar_height=8,
        border_radius=4,
    )


def make_tappable_btn(label, on_click, color=None):
    return ft.Container(
        content=ft.Text(label, size=13, color=color or ft.Colors.TEAL_700, weight=ft.FontWeight.W_500),
        padding=ft.Padding.only(left=8, right=8, top=8, bottom=8),
        border_radius=6,
        ink=True,
        on_click=on_click,
    )
