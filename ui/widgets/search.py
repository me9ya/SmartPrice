"""Подсказка внутри строки поиска, без отдельного окна."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLineEdit, QLabel

from services.catalog_service import format_price


class ProductSearch(QLineEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.products = []
        self.hint = QLabel(self)
        self.hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hint.setProperty("muted", True)
        self.hint.setStyleSheet("font-size:12px; background:transparent")
        self.hint.hide()
        self.textChanged.connect(self._refresh)

    def set_products(self, products):
        self.products = products
        self._refresh()

    def _refresh(self):
        query = self.text().strip().casefold()
        matches = [p for p in self.products if query in p.name.casefold()] if query else []
        if matches:
            price = min((p.min_price for p in matches if p.min_price), default=None)
            text = f"Найдено: {len(matches)}"
            if price:
                text += f"   ·   от {format_price(price)}"
            self.hint.setText(text)
            self.hint.adjustSize()
        room = self.width() - self.fontMetrics().horizontalAdvance(self.text()) - 104
        show = bool(matches) and room > self.hint.width()
        self.hint.setVisible(show)
        margin = self.hint.width() + 10 if show else 0
        if self.textMargins().right() != margin:
            self.setTextMargins(0, 0, margin, 0)
        if show:
            self.hint.move(self.width() - self.hint.width() - 42,
                           (self.height() - self.hint.height()) // 2)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refresh()
