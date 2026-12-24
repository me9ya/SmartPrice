"""Контурные иконки интерфейса, координаты в сетке 24 × 24."""

from functools import lru_cache

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_PATHS = {
    "pause": "M8 5v14 M16 5v14",
    "play": "M6 4L20 12L6 20Z",
    "discover": "M12 2a10 10 0 1 0 0 20a10 10 0 1 0 0-20 M17 7l-3 7-7 3 3-7z",
    "home": "M3 10L12 3L21 10V21H15V14H9V21H3Z",
    "catalog": "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    "favorites": "M12 21 4 13C-2 6 7 0 12 6C17 0 26 6 20 13Z",
    "compare": "M4 20V10 M12 20V3 M20 20V7",
    "ai": "M10 3Q10 12 2 12Q10 12 10 21Q10 12 18 12Q10 12 10 3Z M19 2v6 M16 5h6",
    "cabinet": "M8 7a4 4 0 1 0 8 0a4 4 0 1 0 -8 0 M4 21c0-9 16-9 16 0",
    "admin": "M3 7h5m4 0h9 M3 17h9m4 0h5 M8 5h4v4H8z M12 15h4v4h-4z",
    "search": "M3 10a7 7 0 1 0 14 0a7 7 0 1 0 -14 0 M15 15l6 6",
    "sun": "M8 12a4 4 0 1 0 8 0a4 4 0 1 0 -8 0 M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1",
    "moon": "M21 14A9 9 0 0 1 10 3A9 9 0 1 0 21 14Z",
    "refresh": "M20 9A8 8 0 0 0 5 7M20 4v5h-5 M4 15a8 8 0 0 0 15 2 M4 20v-5h5",
    "bell": "M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9 M13.73 21a2 2 0 0 1-3.46 0",
    "user": "M8 7a4 4 0 1 0 8 0a4 4 0 1 0 -8 0 M4 21c0-9 16-9 16 0",
    "mail": "M3 6h18v12H3z M3 7l9 6 9-6",
    "lock": "M5 11h14v10H5z M8 11V7a4 4 0 0 1 8 0v4",
    "check": "M5 13l4 4L19 7",
}


@lru_cache(maxsize=128)
def line_icon(name: str, color: str, filled: bool = False) -> QIcon:
    fill = color if filled else "none"
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 24 24">
        <path d="{_PATHS[name]}" fill="{fill}" stroke="{color}" stroke-width="1.9"
              stroke-linecap="round" stroke-linejoin="round"/>
    </svg>"""
    pixmap = QPixmap(48, 48)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    return QIcon(pixmap)
