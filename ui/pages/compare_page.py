"""Премиальная страница сравнения до 4 товаров с визуальными превью-карточками и таблицей."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from services.catalog_service import ProductDTO, format_price
from ui.icons import line_icon
from ui.widgets.product_card import render_product_pixmap


class ComparePage(QWidget):
    remove_from_compare = Signal(int)
    clear_compare = Signal()
    ask_ai_compare = Signal(str)
    go_catalog = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.products: list[ProductDTO] = []
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(14)

        head = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("Сравнение товаров")
        title.setProperty("h1", True)
        sub = QLabel("Характеристики и цены в магазинах")
        sub.setProperty("muted", True)
        sub.setStyleSheet("font-size: 12px;")
        title_col.addWidget(title)
        title_col.addWidget(sub)
        head.addLayout(title_col)
        head.addStretch()

        self.only_differences = QCheckBox("Только отличия")
        self.only_differences.toggled.connect(self._filter_rows)
        head.addWidget(self.only_differences)
        self.ai_btn = QPushButton("Сравнить с ИИ")
        self.ai_btn.setIcon(line_icon("ai", "#ffffff"))
        self.ai_btn.setProperty("primary", True)
        self.ai_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ai_btn.clicked.connect(self._on_ai_compare)
        head.addWidget(self.ai_btn)

        self.clear_btn = QPushButton("Очистить список")
        self.clear_btn.setProperty("ghost", True)
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(self.clear_compare.emit)
        head.addWidget(self.clear_btn)
        root.addLayout(head)

        # Пустое состояние
        self.empty_card = QFrame()
        self.empty_card.setProperty("card", True)
        ec_lay = QVBoxLayout(self.empty_card)
        ec_lay.setContentsMargins(32, 48, 32, 48)
        ec_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ec_lay.setSpacing(12)
        el = QLabel("Добавьте от 2 до 4 товаров в каталоге с помощью кнопки «Сравнить товары».")
        el.setProperty("muted", True)
        el.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ec_lay.addWidget(el)
        go_btn = QPushButton("Перейти в каталог →")
        go_btn.setProperty("primary", True)
        go_btn.setFixedWidth(200)
        go_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        go_btn.clicked.connect(self.go_catalog.emit)
        ec_lay.addWidget(go_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.empty_card)

        # Верхняя полоса визуальных карточек сравниваемых товаров
        self.cards_strip = QWidget()
        self.cards_row = QHBoxLayout(self.cards_strip)
        self.cards_row.setContentsMargins(0, 0, 0, 0)
        self.cards_row.setSpacing(12)
        root.addWidget(self.cards_strip)

        self.table = QTableWidget()
        self.table.setProperty("parameters", True)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        root.addWidget(self.table, 1)

    def _on_ai_compare(self) -> None:
        if len(self.products) >= 2:
            names = " и ".join(p.name for p in self.products[:2])
            self.ask_ai_compare.emit(f"Сравни {names} — какой вариант выгоднее купить?")

    def set_products(self, products: list[ProductDTO]) -> None:
        self.products = products
        has_items = len(products) > 0
        self.empty_card.setVisible(not has_items)
        self.cards_strip.setVisible(has_items)
        self.table.setVisible(has_items)
        self.ai_btn.setEnabled(len(products) >= 2)
        self.only_differences.setVisible(len(products) >= 2)
        self.clear_btn.setEnabled(has_items)

        while self.cards_row.count():
            item = self.cards_row.takeAt(0)
            w = item.widget()
            if w:
                w.hide()
                w.deleteLater()

        if not has_items:
            return

        # Визуальные превью-карточки товаров сверху
        for prod in products:
            card = QFrame()
            card.setProperty("card", True)
            c_lay = QHBoxLayout(card)
            c_lay.setContentsMargins(12, 10, 12, 10)
            c_lay.setSpacing(10)

            thumb = QLabel()
            thumb.setFixedSize(72, 54)
            big_pix = render_product_pixmap(prod, 216, 162)
            thumb.setPixmap(
                big_pix.scaled(72, 54, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
            c_lay.addWidget(thumb)

            info = QVBoxLayout()
            info.setSpacing(2)
            name = QLabel(prod.name)
            name.setWordWrap(True)
            name.setStyleSheet("font-weight: 700; font-size: 13px;")
            info.addWidget(name)
            price = QLabel(format_price(prod.min_price))
            price.setProperty("priceAccent", True)
            price.setStyleSheet("font-size: 15px; font-weight: 800;")
            info.addWidget(price)
            c_lay.addLayout(info, 1)

            rm = QPushButton("✕")
            rm.setProperty("ghost", True)
            rm.setFixedSize(28, 28)
            rm.setStyleSheet("padding: 0; border-radius: 14px; font-size: 12px;")
            rm.setToolTip("Убрать из сравнения")
            rm.clicked.connect(lambda _=False, pid=prod.id: self.remove_from_compare.emit(pid))
            c_lay.addWidget(rm, alignment=Qt.AlignmentFlag.AlignTop)

            self.cards_row.addWidget(card, 1)

        store_names = sorted({o.store_name for p in products for o in p.offers})

        def best_min_idx(vals: list[int | None]) -> int | None:
            valid = [(v, i) for i, v in enumerate(vals) if v is not None]
            return min(valid)[1] if len(valid) >= 2 else None

        rows_spec: list[tuple[str, list[str], int | None]] = [
            ("Категория", [p.category_label for p in products], None),
            ("Минимальная цена", [format_price(p.min_price) for p in products], best_min_idx([p.min_price for p in products])),
            ("Средняя цена", [format_price(p.avg_price) for p in products], None),
            ("Максимальная цена", [format_price(p.max_price) for p in products], None),
            ("Экономия", [format_price(p.savings) for p in products], None),
            ("Лучший магазин", [p.best_store_name or "—" for p in products], None),
            ("Кол-во предложений", [str(p.offers_count) for p in products], None),
            ("Рейтинг", [f"★ {p.avg_rating:.1f} ({p.reviews_count})" if p.reviews_count else "Нет отзывов" for p in products], None),
        ]

        for label in dict.fromkeys(key for p in products for key in p.specs):
            values = [p.specs.get(label, "—") for p in products]
            winner = None
            if label in {"ОЗУ, ГБ", "Память, ГБ", "Аккумулятор, мАч", "Экран, Гц"}:
                numbers = [int(v) if v.isascii() and v.isdigit() and len(v) < 10 else 0 for v in values]
                if min(numbers) > 0 and numbers.count(max(numbers)) == 1 and len(numbers) > 1:
                    winner = numbers.index(max(numbers))
            rows_spec.append((label, values, winner))

        for sname in store_names:
            vals: list[int | None] = []
            texts: list[str] = []
            for p in products:
                match = next((o.price for o in p.offers if o.store_name == sname), None)
                vals.append(match)
                texts.append(format_price(match) if match is not None else "—")
            rows_spec.append((f"Магазин: {sname}", texts, best_min_idx(vals)))

        self.table.clear()
        self.table.setColumnCount(len(products) + 1)
        self.table.setRowCount(len(rows_spec))

        headers = ["Параметр"] + [p.name for p in products]
        self.table.setHorizontalHeaderLabels(headers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        for col in range(1, len(products) + 1):
            self.table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.Stretch)

        bold_font = QFont("Segoe UI", 10, QFont.Weight.Bold)
        for r_idx, (param, vals, winner_col) in enumerate(rows_spec):
            self.table.setRowHeight(r_idx, 40)
            p_item = QTableWidgetItem(param)
            p_item.setFont(bold_font)
            self.table.setItem(r_idx, 0, p_item)

            for c_idx, val_text in enumerate(vals, start=1):
                item = QTableWidgetItem(val_text)
                item.setToolTip(val_text)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if winner_col is not None and (c_idx - 1) == winner_col:
                    item.setForeground(QColor("#10b981"))
                    item.setBackground(QColor(16, 185, 129, 22))
                    item.setFont(bold_font)
                self.table.setItem(r_idx, c_idx, item)
        self._filter_rows()

    def _filter_rows(self) -> None:
        enabled = self.only_differences.isChecked() and len(self.products) >= 2
        for row in range(self.table.rowCount()):
            values = {self.table.item(row, col).text() for col in range(1, self.table.columnCount())}
            self.table.setRowHidden(row, enabled and len(values) == 1)
