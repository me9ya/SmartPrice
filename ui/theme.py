"""Премиальная дизайн-система (Obsidian Dark & Porcelain Light) для PySide6."""

from __future__ import annotations

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QWidget

PALETTES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#0c0e16",
        "bg_alt": "#151321",
        "surface": "#131622",
        "card": "#191d2b",
        "card_elevated": "#282339",
        "card_hover": "#202436",
        "border": "#2b3042",
        "border_strong": "#53496b",
        "text": "#f8fafc",
        "text_secondary": "#e5e0f6",
        "muted": "#a7afc6",
        "accent": "#c0a4ff",
        "accent_2": "#a08aff",
        "accent_hover": "#6940dc",
        "accent_soft": "#332654",
        "indigo": "#b698ff",
        "indigo_soft": "#271e44",
        "secondary": "#252b3d",
        "secondary_hover": "#352f4f",
        "danger": "#f43f5e",
        "danger_hover": "#e11d48",
        "danger_soft": "#3a1622",
        "warning": "#f59e0b",
        "success": "#45dfb3",
        "success_soft": "#103832",
        "input_bg": "#0e111c",
        "chart_grid": "#302944",
        "shadow": "rgba(0, 0, 0, 120)",
    },
    "light": {
        "bg": "#f4f6fb",
        "bg_alt": "#efedf7",
        "surface": "#ffffff",
        "card": "#ffffff",
        "card_elevated": "#ffffff",
        "card_hover": "#fbfaff",
        "border": "#e4dfef",
        "border_strong": "#cbd5e1",
        "text": "#0f172a",
        "text_secondary": "#334155",
        "muted": "#5a6b82",
        "accent": "#6940dc",
        "accent_2": "#7745eb",
        "accent_hover": "#4b28b7",
        "accent_soft": "#ede6ff",
        "indigo": "#7140d8",
        "indigo_soft": "#f2ecff",
        "secondary": "#f2eff9",
        "secondary_hover": "#e1e9f4",
        "danger": "#e11d48",
        "danger_hover": "#be123c",
        "danger_soft": "#ffe4e6",
        "warning": "#d97706",
        "success": "#047653",
        "success_soft": "#d1fae5",
        "input_bg": "#f8fafd",
        "chart_grid": "#e2e8f0",
        "shadow": "rgba(15, 23, 42, 24)",
    },
}


def get_palette(theme: str) -> dict[str, str]:
    return PALETTES["light" if theme == "light" else "dark"]


def apply_shadow(widget: QWidget, theme: str = "dark", blur: int = 24, y_offset: int = 6) -> None:
    """Добавляет мягкую тень для ощущения глубины и слоёв."""
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(blur)
    shadow.setXOffset(0)
    shadow.setYOffset(y_offset)
    if theme == "light":
        shadow.setColor(QColor(15, 23, 42, 24))
    else:
        shadow.setColor(QColor(0, 0, 0, 105))
    widget.setGraphicsEffect(shadow)


def build_stylesheet(theme: str = "dark") -> str:
    p = get_palette(theme)
    primary = "#7340df" if theme == "light" else "#7846ec"
    return f"""
    * {{
        font-family: "Segoe UI";
        outline: none;
    }}

    QMainWindow, QDialog {{
        background-color: {p['bg']};
        color: {p['text']};
    }}

    QWidget {{
        color: {p['text']};
        font-size: 14px;
    }}

    QFrame[divider="true"] {{
        background-color: {p['border']};
        border: none;
        max-height: 1px;
    }}

    QScrollArea {{
        background-color: transparent;
        border: none;
    }}

    QScrollArea > QWidget > QWidget {{
        background-color: transparent;
    }}

    /* ── Сайдбар ─────────────────────────────────────────── */
    QFrame#Sidebar {{
        background-color: {p['surface']};
        border-right: 1px solid {p['border']};
    }}

    QLabel[navSection="true"] {{
        color: {p['muted']};
        font-size: 12px;
        font-weight: 700;
        letter-spacing: 1px;
        padding: 10px 12px 4px 12px;
    }}

    QPushButton[nav="true"] {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 11px;
        padding: 11px 10px;
        text-align: left;
        font-size: 14px;
        font-weight: 600;
        color: {p['muted']};
    }}

    QPushButton[nav="true"]:hover {{
        background-color: {p['secondary']};
        color: {p['text']};
    }}

    QPushButton[nav="true"][active="true"] {{
        background-color: transparent;
        color: {p['accent']};
        border: 1px solid transparent;
        font-weight: 700;
    }}

    QPushButton[nav="true"][active="true"]:hover {{
        background-color: transparent;
    }}

    /* ── Верхняя панель ──────────────────────────────────── */
    QFrame#TopBar {{
        background-color: {p['surface']};
        border-bottom: 1px solid {p['border']};
    }}

    QMenu {{
        background: {p['card']};
        border: 1px solid {p['border']};
        padding: 5px;
    }}
    QMenu::item {{ padding: 8px 16px; }}
    QMenu::item:selected {{ background: {p['accent_soft']}; color: {p['accent']}; }}
    QPushButton:focus {{ border: 1px solid {p['accent']}; }}
    QLineEdit#GlobalSearch {{
        background-color: {p['input_bg']};
        border: 1px solid {p['border']};
        border-radius: 12px;
        padding: 9px 12px;
        font-size: 14px;
    }}

    QLineEdit#GlobalSearch:focus {{
        border: 1px solid {p['accent']};
    }}

    /* ── Карточки и контейнеры ───────────────────────────── */
    QFrame[card="true"] {{
        background-color: {p['card']};
        border: 1px solid {p['border']};
        border-radius: 16px;
    }}

    QFrame[cardElevated="true"] {{
        background-color: {p['card_elevated']};
        border: 1px solid {p['border_strong']};
        border-radius: 16px;
    }}

    QPushButton[homeOffer="true"] {{
        background: {p['card']};
        border: 1px solid {p['border']};
        border-radius: 19px;
        padding: 0;
    }}
    QPushButton[homeOffer="true"]:hover, QPushButton[homeOffer="true"]:focus {{
        background: {p['card_hover']};
        border-color: {p['accent']};
    }}
    QFrame[productCard="true"] {{
        background-color: {p['card']};
        border: 1px solid {p['border']};
        border-radius: 18px;
    }}

    QFrame[productCard="true"]:hover {{
        border: 1px solid {p['accent']};
        background-color: {p['card_hover']};
    }}

    QFrame[insightBox="true"] {{
        background-color: {p['accent_soft']};
        border: 1px solid {p['accent']};
        border-radius: 14px;
    }}

    QFrame[aiBubbleUser="true"] {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {primary}, stop:1 #5f48de);
        border: none;
        border-radius: 16px;
    }}

    QFrame[chatInputDock="true"] {{
        background-color: {p['card']};
        border: 1px solid {p['border_strong']};
        border-radius: 16px;
    }}

    /* ── Типографика ─────────────────────────────────────── */
    QLabel[muted="true"] {{
        color: {p['muted']};
    }}

    QLabel[h1="true"] {{
        font-size: 24px;
        font-weight: 800;
        color: {p['text']};
    }}

    QLabel[h2="true"] {{
        font-size: 15px;
        font-weight: 700;
        color: {p['text']};
    }}

    QLabel[price="true"] {{
        font-size: 19px;
        font-weight: 800;
        color: {p['text']};
    }}

    QLabel[priceAccent="true"] {{
        font-size: 20px;
        font-weight: 800;
        color: {p['accent']};
    }}

    QLabel[oldPrice="true"] {{
        font-size: 12px;
        color: {p['muted']};
        text-decoration: line-through;
    }}

    QLabel[badge="savings"] {{
        background-color: {p['success_soft']};
        color: {p['success']};
        border-radius: 8px;
        padding: 3px 9px;
        font-size: 12px;
        font-weight: 700;
    }}

    QLabel[badge="category"] {{
        background-color: {p['secondary']};
        color: {p['text_secondary']};
        border-radius: 7px;
        padding: 3px 8px;
        font-size: 12px;
        font-weight: 600;
    }}

    QLabel[badge="best"] {{
        background-color: {p['success_soft']};
        color: {p['success']};
        border: 1px solid {p['success']};
        border-radius: 7px;
        padding: 2px 8px;
        font-size: 12px;
        font-weight: 700;
    }}

    QLabel[badge="ai"] {{
        background-color: {p['indigo_soft']};
        color: {p['indigo']};
        border-radius: 8px;
        padding: 3px 9px;
        font-size: 12px;
        font-weight: 700;
    }}

    /* ── Кнопки ──────────────────────────────────────────── */
    QPushButton {{
        background-color: {p['secondary']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 10px;
        padding: 8px 14px;
        font-weight: 600;
    }}

    QPushButton:hover {{
        background-color: {p['secondary_hover']};
        border-color: {p['accent']};
    }}

    QPushButton:pressed {{
        background-color: {p['border']};
    }}

    QPushButton:disabled {{
        color: {p['muted']};
        background-color: {p['input_bg']};
        border-color: {p['border']};
    }}

    QPushButton[offerAction="true"] {{
        background: {p['accent_soft']};
        color: {p['accent']};
        border: 1px solid transparent;
        border-radius: 10px;
        padding: 5px;
        font-size: 13px;
        font-weight: 700;
    }}
    QPushButton[offerAction="true"]:hover, QPushButton[offerAction="true"]:focus {{
        background: {primary};
        color: white;
    }}
    QPushButton[primary="true"] {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {primary}, stop:1 #5f48de);
        color: #ffffff;
        border: none;
        font-weight: 700;
    }}

    QPushButton[primary="true"]:hover {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6037c9, stop:1 #5033ba);
    }}

    QPushButton[ghost="true"] {{
        background-color: transparent;
        border: 1px solid {p['border']};
        color: {p['text_secondary']};
    }}

    QPushButton[ghost="true"]:hover {{
        background-color: {p['secondary']};
        color: {p['text']};
        border-color: {p['border_strong']};
    }}

    QPushButton[danger="true"] {{
        background-color: {p['danger_soft']};
        color: {p['danger']};
        border: 1px solid {p['danger']};
        font-weight: 700;
    }}

    QPushButton[danger="true"]:hover {{
        background-color: {p['danger']};
        color: #ffffff;
    }}

    QPushButton[chip="true"] {{
        background-color: {p['card']};
        color: {p['text_secondary']};
        border: 1px solid {p['border']};
        border-radius: 15px;
        padding: 7px 13px;
        font-size: 12px;
        font-weight: 600;
    }}

    QPushButton[chip="true"]:hover {{
        border-color: {p['accent']};
        color: {p['text']};
    }}

    QPushButton[chip="true"]:checked {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {primary}, stop:1 #5f48de);
        color: #ffffff;
        border: none;
        font-weight: 700;
    }}

    QPushButton[preset="true"] {{
        background-color: {p['input_bg']};
        color: {p['text_secondary']};
        border: 1px solid {p['border']};
        border-radius: 8px;
        padding: 5px 8px;
        font-size: 12px;
        font-weight: 600;
    }}

    QPushButton[preset="true"]:hover {{
        background-color: {p['accent_soft']};
        color: {p['accent']};
        border-color: {p['accent']};
    }}

    QPushButton[floatingTop="true"] {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {primary}, stop:1 #5f48de);
        color: #ffffff;
        border: 2px solid {p['card']};
        border-radius: 21px;
        font-size: 16px;
        font-weight: 800;
        padding: 0px;
    }}

    QPushButton[floatingTop="true"]:hover {{
        background: {p['accent_hover']};
    }}

    QPushButton[overlayBtn="true"] {{
        background-color: #f3f6fc;
        border: 1px solid #e2e8f3;
        border-radius: 15px;
        padding: 0px;
    }}
    QPushButton[overlayBtn="true"]:hover {{
        background-color: #e5edff;
        border-color: #92acf6;
    }}

    /* ── Поля ввода ──────────────────────────────────────── */
    QLineEdit, QSpinBox, QComboBox, QTextEdit, QPlainTextEdit {{
        background-color: {p['input_bg']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 10px;
        padding: 8px 12px;
        selection-background-color: {p['accent']};
        selection-color: #ffffff;
    }}

    QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QTextEdit:focus {{
        border: 1px solid {p['accent']};
    }}

    QLineEdit[borderless="true"] {{
        background-color: transparent;
        border: none;
        padding: 6px 10px;
        font-size: 14px;
    }}

    QComboBox::drop-down {{
        border: none;
        width: 26px;
    }}

    QComboBox QAbstractItemView {{
        background-color: {p['card_elevated']};
        color: {p['text']};
        border: 1px solid {p['border_strong']};
        border-radius: 8px;
        padding: 4px;
        selection-background-color: {p['accent']};
        selection-color: #ffffff;
    }}

    QCheckBox {{
        spacing: 8px;
        color: {p['text_secondary']};
        padding: 2px 0;
    }}

    QCheckBox:hover {{
        color: {p['text']};
    }}

    QCheckBox::indicator {{
        width: 17px;
        height: 17px;
        border-radius: 5px;
        border: 1px solid {p['border_strong']};
        background-color: {p['input_bg']};
    }}

    QCheckBox::indicator:checked {{
        background-color: {p['accent']};
        border-color: {p['accent']};
    }}

    /* ── Таблицы и списки ────────────────────────────────── */
    QTableWidget {{
        background-color: {p['card']};
        alternate-background-color: {p['bg_alt']};
        gridline-color: {p['border']};
        border: 1px solid {p['border']};
        border-radius: 12px;
        selection-background-color: {p['accent_soft']};
        selection-color: {p['text']};
    }}

    QTableWidget::item {{
        padding: 6px 10px;
    }}

    QHeaderView::section {{
        background-color: {p['secondary']};
        color: {p['muted']};
        padding: 10px 12px;
        border: none;
        border-bottom: 1px solid {p['border']};
        font-weight: 700;
        font-size: 12px;
        text-transform: uppercase;
    }}

    QListWidget {{
        background-color: {p['input_bg']};
        border: 1px solid {p['border']};
        border-radius: 12px;
        padding: 6px;
    }}

    QListWidget::item {{
        padding: 8px 10px;
        border-radius: 8px;
        margin-bottom: 4px;
    }}

    QListWidget::item:hover {{
        background-color: {p['secondary']};
    }}

    QListWidget::item:selected {{
        background-color: {p['accent_soft']};
        color: {p['accent']};
    }}

    /* ── Вкладки ─────────────────────────────────────────── */
    QTabWidget::pane {{
        border: 1px solid {p['border']};
        border-radius: 14px;
        background-color: {p['card']};
        padding: 10px;
        top: -1px;
    }}

    QTabBar::tab {{
        background-color: transparent;
        color: {p['muted']};
        padding: 9px 18px;
        border: 1px solid transparent;
        border-top-left-radius: 10px;
        border-top-right-radius: 10px;
        margin-right: 4px;
        font-weight: 600;
    }}

    QTabBar::tab:hover {{
        color: {p['text']};
        background-color: {p['secondary']};
    }}

    QTabBar::tab:selected {{
        background-color: {p['card']};
        color: {p['accent']};
        border: 1px solid {p['border']};
        border-bottom: 2px solid {p['accent']};
        font-weight: 700;
    }}

    /* ── Полосы прокрутки ────────────────────────────────── */
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 4px 1px;
    }}

    QScrollBar::handle:vertical {{
        background: {p['border_strong']};
        border-radius: 4px;
        min-height: 32px;
    }}

    QScrollBar::handle:vertical:hover {{
        background: {p['accent']};
    }}

    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}

    QScrollBar:horizontal {{
        background: transparent;
        height: 7px;
        margin: 1px 4px;
    }}

    QScrollBar::handle:horizontal {{
        background: {p['border_strong']};
        border-radius: 3px;
        min-width: 32px;
    }}

    QScrollBar::handle:horizontal:hover {{
        background: {p['accent']};
    }}

    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        width: 0px;
    }}
    """
