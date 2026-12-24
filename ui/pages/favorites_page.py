"""Страница избранных товаров."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from services.catalog_service import ProductDTO
from ui.widgets.product_card import ProductCard


class FavoritesPage(QWidget):
    open_product = Signal(int)
    toggle_favorite = Signal(int)
    toggle_compare = Signal(int)
    go_catalog = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        head = QHBoxLayout()
        title = QLabel("♥ Избранные товары")
        title.setProperty("h1", True)
        head.addWidget(title)
        head.addStretch()
        self.count_lbl = QLabel("0 товаров")
        self.count_lbl.setProperty("muted", True)
        head.addWidget(self.count_lbl)
        root.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        host = QWidget()
        self.grid = QGridLayout(host)
        self.grid.setSpacing(14)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.grid.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        scroll.setWidget(host)
        root.addWidget(scroll, 1)

    def update_compare(self, compare_ids):
        for index in range(self.grid.count()):
            card = self.grid.itemAt(index).widget()
            if isinstance(card, ProductCard):
                card.set_selection(True, card.product.id in compare_ids)

    def set_favorites(self, products: list[ProductDTO], compare_ids: list[int]) -> None:
        self.count_lbl.setText(f"{len(products)} шт.")
        existing = {}
        ids = {p.id for p in products}
        while self.grid.count():
            item = self.grid.takeAt(0)
            w = item.widget()
            if isinstance(w, ProductCard) and w.product.id in ids:
                existing[w.product.id] = w
            elif w:
                w.hide()
                w.deleteLater()

        if not products:
            box = QWidget()
            b_lay = QVBoxLayout(box)
            b_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl = QLabel("В избранном пока пусто.\nНажимайте ♡ на карточках товаров, чтобы сохранить их здесь.")
            lbl.setProperty("muted", True)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            b_lay.addWidget(lbl)

            btn = QPushButton("Перейти в каталог")
            btn.setProperty("primary", True)
            btn.setFixedWidth(180)
            btn.clicked.connect(self.go_catalog.emit)
            b_lay.addWidget(btn, alignment=Qt.AlignmentFlag.AlignCenter)
            self.grid.addWidget(box, 0, 0)
            return

        cols = 3
        for idx, prod in enumerate(products):
            card = existing.get(prod.id)
            if card and card.product == prod:
                card.set_selection(True, prod.id in compare_ids)
                self.grid.addWidget(card, idx // cols, idx % cols)
                continue
            if card:
                card.hide()
                card.deleteLater()
            card = ProductCard(prod, is_favorite=True, is_compared=(prod.id in compare_ids),
                               parent=self.grid.parentWidget())
            card.open_details.connect(self.open_product.emit)
            card.toggle_favorite.connect(self.toggle_favorite.emit)
            card.toggle_compare.connect(self.toggle_compare.emit)
            self.grid.addWidget(card, idx // cols, idx % cols)
