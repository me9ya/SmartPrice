"""Страница каталога: Hero-баннер, чипы категорий, боковые фильтры и адаптивная сетка."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from config import DEMO_MODE
from db.seed import CATEGORY_META
from services.catalog_service import CatalogService, ProductDTO, StoreDTO
from services.shopping import brand, coverage, numeric
from ui.icons import line_icon
from ui.widgets.brand_widgets import HeroBannerWidget
from ui.widgets.product_card import ProductCard


KZ = {
    "Топ-10 по экономии": "Ең тиімді 10 тауар", "Все": "Барлығы", "Все товары": "Барлық тауарлар", "Смартфоны": "Смартфондар",
    "Ноутбуки": "Ноутбуктер", "Планшеты": "Планшеттер", "Телевизоры": "Теледидарлар",
    "Носимые устройства": "Тағылатын құрылғылар", "Игры и консоли": "Ойындар мен консольдер",
    "Фото и видео": "Фото және бейне", "Мониторы": "Мониторлар", "Умный дом": "Ақылды үй",
    "Другое": "Басқа", "Фильтры": "Сүзгілер", "Сбросить": "Тазалау", "Ещё": "Тағы",
    "ЦЕНА, ₸": "БАҒАСЫ, ₸", "МАГАЗИНЫ": "ДҮКЕНДЕР", "От": "Бастап", "До": "Дейін",
    "До 150к": "≤ 150 мың", "До 350к": "≤ 350 мың", "До 600к": "≤ 600 мың", "От 500к": "≥ 500 мың",
    "По размеру экономии": "Үнем мөлшері бойынша", "Сначала дешевле": "Алдымен арзаны",
    "Сначала дороже": "Алдымен қымбаты", "Высокий рейтинг": "Жоғары рейтинг",
    "По названию (А-Я)": "Атауы бойынша", "Каталог техники": "Техника каталогы",
    "Подобрать с ИИ   →": "ЖИ көмегімен таңдау →",
}


class CatalogPage(QWidget):
    open_product = Signal(int)
    toggle_favorite = Signal(int)
    toggle_compare = Signal(int)
    search_submitted = Signal(str)
    open_ai_requested = Signal()

    def __init__(self, theme: str = "dark", parent=None, *, search: QLineEdit | None = None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.all_products: list[ProductDTO] = []
        self.all_stores: list[StoreDTO] = []
        self.favorite_ids: set[int] = set()
        self.compare_ids: list[int] = []
        self.selected_category: str = "all"
        self.page_limit: int = 18
        self._last_cols: int = 0
        self._cards = {}
        self._grid_ready: bool = False
        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.setInterval(40)
        self._resize_timer.timeout.connect(self._on_delayed_resize)

        self.cat_buttons: dict[str, QPushButton] = {}
        self.store_checks: dict[int, QCheckBox] = {}
        self.search_input = search if search is not None else QLineEdit()
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(170)
        self._search_timer.timeout.connect(self._on_filter_changed)
        self.search_input.textChanged.connect(self._schedule_search)
        self.kz = False
        self._build_ui()
        self._labels = [(w, w.text()) for cls in (QLabel, QPushButton)
                        for w in self.findChildren(cls) if w.text() in KZ]
        self._sort_labels = [self.sort_combo.itemText(i) for i in range(self.sort_combo.count())]
        if search is None:
            self.layout().insertWidget(1, self.search_input)
            self.search_input.returnPressed.connect(
                lambda: self.search_submitted.emit(self.search_input.text().strip())
            )

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 14, 20, 14)
        root.setSpacing(12)

        # ── Hero-баннер ──────────────────────────────────────────────────────
        self.hero_banner = HeroBannerWidget(self.theme)
        self.hero_banner.open_ai_clicked.connect(self.open_ai_requested.emit)
        self.hero_banner.top_deals_clicked.connect(self._show_top_deals)
        root.addWidget(self.hero_banner)

        # ── Чипы категорий ───────────────────────────────────────────────────
        cat_lay = QHBoxLayout()
        cat_lay.setContentsMargins(0, 2, 0, 2)
        cat_lay.setSpacing(8)

        all_btn = QPushButton("Все товары")
        all_btn.setProperty("chip", True)
        all_btn.setCheckable(True)
        all_btn.setChecked(True)
        all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        all_btn.clicked.connect(lambda: self._select_category("all"))
        cat_lay.addWidget(all_btn)
        self.cat_buttons["all"] = all_btn

        for key, meta in CATEGORY_META.items():
            if key == "other":
                continue
            btn = QPushButton(meta["label"])
            btn.setProperty("chip", True)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self._select_category(k))
            cat_lay.addWidget(btn)
            self.cat_buttons[key] = btn

        self.more = QPushButton("Ещё")
        self.more.setProperty("chip", True)
        self.more.setCheckable(True)
        self.more.setFixedWidth(78)
        self.more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.extra_menu = QMenu(self.more)
        self.more.setMenu(self.extra_menu)
        cat_lay.addWidget(self.more)
        cat_lay.addStretch()
        root.addLayout(cat_lay)

        # ── Основная область: Фильтры + Сетка карточек ───────────────────────
        body = QHBoxLayout()
        body.setSpacing(16)

        self.filter_panel = QScrollArea()
        self.filter_panel.setWidgetResizable(True)
        self.filter_panel.setFixedWidth(238)
        self.filter_panel.hide()
        filter_panel = QFrame()
        self.filter_panel.setWidget(filter_panel)

        filter_panel.setProperty("card", True)

        f_lay = QVBoxLayout(filter_panel)
        f_lay.setContentsMargins(15, 15, 15, 15)
        f_lay.setSpacing(10)

        f_head = QHBoxLayout()
        lbl_f = QLabel("Фильтры")
        lbl_f.setProperty("h2", True)
        f_head.addWidget(lbl_f)
        f_head.addStretch()
        self.language = QPushButton("ҚАЗ")
        self.language.setToolTip("Язык каталога / Каталог тілі")
        self.language.setStyleSheet("padding: 4px 6px; font-size: 12px;")
        self.language.setCheckable(True)
        self.language.toggled.connect(self.set_language)

        reset_btn = QPushButton("Сбросить")
        reset_btn.setProperty("ghost", True)
        reset_btn.setStyleSheet("padding: 4px 9px; font-size: 12px;")
        reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_btn.clicked.connect(self.reset_filters)
        f_head.addWidget(reset_btn)
        f_lay.addLayout(f_head)

        self.sort_combo = QComboBox()
        self.sort_combo.addItem("По размеру экономии", "savings")
        self.sort_combo.addItem("Топ-10 по экономии", "deals")
        self.sort_combo.addItem("Сначала дешевле", "price_asc")
        self.sort_combo.addItem("Сначала дороже", "price_desc")
        self.sort_combo.addItem("Высокий рейтинг", "rating")
        self.sort_combo.addItem("По названию (А-Я)", "name")
        self.sort_combo.currentIndexChanged.connect(self._on_filter_changed)
        self.sort_combo.setAccessibleName("Сортировка")
        self.sort_combo.setFixedWidth(226)
        arrow = QLabel("⌄", self.sort_combo)
        arrow.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        arrow.setStyleSheet("color: #788daa; font-size: 16px;")
        arrow.setAlignment(Qt.AlignmentFlag.AlignCenter)
        arrow_layout = QHBoxLayout(self.sort_combo)
        arrow_layout.setContentsMargins(0, 0, 12, 5)
        arrow_layout.addStretch()
        arrow_layout.addWidget(arrow)

        lbl_pr = QLabel("ЦЕНА, ₸")
        lbl_pr.setProperty("navSection", True)
        lbl_pr.setStyleSheet("padding: 4px 0 0 0;")
        f_lay.addWidget(lbl_pr)
        price_row = QHBoxLayout()
        price_row.setSpacing(6)
        self.min_price_spin = QSpinBox()
        self.min_price_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.min_price_spin.setRange(0, 5_000_000)
        self.min_price_spin.setSingleStep(25_000)
        self.min_price_spin.setSpecialValueText("От")
        self.min_price_spin.valueChanged.connect(self._on_filter_changed)
        price_row.addWidget(self.min_price_spin)

        self.max_price_spin = QSpinBox()
        self.max_price_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.max_price_spin.setRange(0, 5_000_000)
        self.max_price_spin.setSingleStep(25_000)
        self.max_price_spin.setSpecialValueText("До")
        self.max_price_spin.valueChanged.connect(self._on_filter_changed)
        price_row.addWidget(self.max_price_spin)
        f_lay.addLayout(price_row)

        # Быстрые пресеты бюджета
        presets_grid = QGridLayout()
        presets_grid.setSpacing(6)
        presets = [
            ("До 150к", 0, 150_000),
            ("До 350к", 0, 350_000),
            ("До 600к", 0, 600_000),
            ("От 500к", 500_000, 0),
        ]
        for idx, (label, p_min, p_max) in enumerate(presets):
            p_btn = QPushButton(label)
            p_btn.setProperty("preset", True)
            p_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            p_btn.clicked.connect(lambda _=False, mn=p_min, mx=p_max: self._apply_price_preset(mn, mx))
            presets_grid.addWidget(p_btn, idx // 2, idx % 2)
        f_lay.addLayout(presets_grid)

        self.facets = {}
        for key in ("Город", "Бренд", "ОЗУ, ГБ", "Память, ГБ", "Процессор", "Дисплей", "Экран, Гц", "Диагональ", "SSD", "Видеокарта"):
            combo = QComboBox()
            combo.setAccessibleName(key)
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(6)
            combo.currentIndexChanged.connect(self._on_filter_changed)
            self.facets[key] = combo
            f_lay.addWidget(combo)
        self.city_note = QLabel()
        self.city_note.setWordWrap(True)
        self.city_note.setProperty("muted", True)
        f_lay.addWidget(self.city_note)
        lbl_st = QLabel("МАГАЗИНЫ")
        lbl_st.setProperty("navSection", True)
        lbl_st.setStyleSheet("padding: 4px 0 0 0;")
        f_lay.addWidget(lbl_st)

        store_scroll = QScrollArea()
        store_scroll.setWidgetResizable(True)
        store_wrap = QWidget()
        self.stores_layout = QVBoxLayout(store_wrap)
        self.stores_layout.setContentsMargins(0, 0, 0, 0)
        self.stores_layout.setSpacing(5)
        store_scroll.setWidget(store_wrap)
        f_lay.addWidget(store_scroll, 1)

        store_scroll.setMinimumHeight(216)
        body.addWidget(self.filter_panel)

        # Правая часть: мета-строка + сетка карточек
        right_col = QVBoxLayout()
        right_col.setSpacing(10)

        meta_bar = QHBoxLayout()
        self.results_label = QLabel("Загрузка каталога...")
        self.results_label.setMinimumWidth(0)
        self.results_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.results_label.setProperty("h2", True)
        self.results_label.setStyleSheet("font-size:20px; font-weight:750;")
        meta_bar.addWidget(self.results_label, 1)
        self.filters_btn = QPushButton("Фильтры")
        self.filters_btn.setIcon(line_icon("admin", "#a782ff"))
        self.filters_btn.setCheckable(True)
        self.filters_btn.setProperty("chip", True)
        self.filters_btn.toggled.connect(self._toggle_filters)
        self.compact = QPushButton("Компактно")
        self.compact.setProperty("chip", True)
        self.compact.setCheckable(True)
        self.compact.toggled.connect(self._set_compact)
        meta_bar.addWidget(self.compact)
        meta_bar.addWidget(self.filters_btn)
        meta_bar.addWidget(self.sort_combo)
        if self.search_input.parent() is None:
            meta_bar.addWidget(self.language)
        right_col.addLayout(meta_bar)

        self.grid_scroll = QScrollArea()
        self.grid_scroll.setWidgetResizable(True)
        self.grid_host = QWidget()
        self.grid_host.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self.grid_host_layout = QVBoxLayout(self.grid_host)
        self.grid_host_layout.setContentsMargins(0, 0, 8, 16)
        self.grid_host_layout.setSpacing(14)
        self.grid_host_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.cards_container = QWidget()
        self.cards_container.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.cards_grid = QGridLayout(self.cards_container)
        self.cards_grid.setContentsMargins(0, 0, 0, 0)
        self.cards_grid.setSpacing(14)
        self.cards_grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.grid_host_layout.addWidget(self.cards_container)

        self.load_more_btn = QPushButton("Показать ещё")
        self.load_more_btn.setFixedWidth(220)
        self.load_more_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.load_more_btn.clicked.connect(self._load_more)
        self.load_more_btn.hide()
        self.grid_host_layout.addWidget(self.load_more_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        self.grid_scroll.setWidget(self.grid_host)
        self.grid_scroll.verticalScrollBar().valueChanged.connect(self._on_catalog_scrolled)
        right_col.addWidget(self.grid_scroll, 1)

        # Плавающая кнопка «Наверх ↑»
        self.scroll_top_btn = QPushButton("↑", self)
        self.scroll_top_btn.setProperty("floatingTop", True)
        self.scroll_top_btn.setFixedSize(42, 42)
        self.scroll_top_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.scroll_top_btn.setToolTip("Вернуться наверх")
        self.scroll_top_btn.clicked.connect(self._smooth_scroll_top)
        self.scroll_top_btn.hide()

        body.addLayout(right_col, 1)
        self.preview_panel = QFrame()
        self.preview_panel.setProperty("card", True)
        self.preview_panel.setFixedWidth(253)
        panel = QVBoxLayout(self.preview_panel)
        close = QPushButton("Закрыть  ×")
        close.clicked.connect(self.preview_panel.hide)
        panel.addWidget(close)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.preview_text = QLabel()
        self.preview_text.setTextFormat(Qt.TextFormat.PlainText)
        self.preview_text.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.preview_text.setWordWrap(True)
        scroll.setWidget(self.preview_text)
        panel.addWidget(scroll)
        self.preview_panel.hide()
        body.addWidget(self.preview_panel)
        self.grid_scroll.viewport().installEventFilter(self)
        root.addLayout(body, 1)

    def eventFilter(self, obj, event):
        from PySide6.QtCore import QEvent
        if event.type() == QEvent.Type.Resize and obj is self.grid_scroll.viewport():
            self._resize_timer.start()
        return super().eventFilter(obj, event)

    def _set_compact(self, compact):
        for card in self._cards.values():
            card.set_compact(compact)

    def preview_specs(self, pid):
        self.filters_btn.setChecked(False)
        p = self._cards[pid].product
        self.preview_text.setText(p.name + "\n\n" + "\n\n".join(f"{k}\n{v}" for k, v in p.specs.items()))
        self.preview_panel.show()

    def fill_facets(self, reset=False):
        rows = [p for p in self.all_products if self.selected_category in ("all", p.category_key)]
        for key, combo in self.facets.items():
            if key == "Бренд":
                values = {brand(p) for p in rows}
            elif key == "Город":
                values = {city for p in rows for offer in p.offers for city in coverage(offer)[0]}
                self.city_note.setText("Демо-условия для магазинов без адресов." if DEMO_MODE else
                                       "Только предложения с указанным городом." if values else "В прайсах нет данных по городам.")
                combo.setEnabled(bool(values))
            else:
                values = {p.specs[key] for p in rows if p.specs.get(key)}
            old = combo.currentData() if not reset else None
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(key, "")
            for value in sorted(values, key=lambda v: (numeric(v), v)):
                combo.addItem(f"{key} · {value}" if key in ("ОЗУ, ГБ", "Память, ГБ", "Экран, Гц") else value, value)
            combo.setCurrentIndex(max(0, combo.findData(old)))
            combo.setVisible(key == "Город" or bool(values))
            combo.blockSignals(False)

    def set_theme(self, theme: str) -> None:
        self.theme = theme
        self.hero_banner.set_theme(theme)
        self._layout_categories()

    def _toggle_filters(self, visible):
        if visible:
            self.preview_panel.hide()
        self.filter_panel.setVisible(visible)
        self._update_banner()
        self._resize_timer.start()

    def _show_top_deals(self) -> None:
        self.reset_filters()
        self.sort_combo.setCurrentIndex(self.sort_combo.findData("deals"))
        self._smooth_scroll_top()

    def local(self, text):
        return KZ.get(text, text) if self.kz else text

    def set_language(self, kz: bool):
        self.kz = kz
        self.language.setText("РУС" if kz else "ҚАЗ")
        for widget, label in self._labels:
            widget.setText(self.local(label))
        for i, label in enumerate(self._sort_labels):
            self.sort_combo.setItemText(i, self.local(label))
        self.search_input.setPlaceholderText("Тауар мен брендті іздеу" if kz else "Поиск товаров и брендов")
        self.min_price_spin.setSpecialValueText(self.local("От"))
        self.max_price_spin.setSpecialValueText(self.local("До"))
        self.set_data(self.all_products, self.all_stores, self.favorite_ids, self.compare_ids)

    def set_data(
        self,
        products: list[ProductDTO],
        stores: list[StoreDTO],
        favorite_ids: set[int],
        compare_ids: list[int],
    ) -> None:
        for card in self._cards.values():
            card.hide()
            card.deleteLater()
        self._cards.clear()
        self._card_signature = None
        self.preview_panel.hide()
        self.all_products = products
        self.fill_facets()
        self.all_stores = stores
        self.favorite_ids = set(favorite_ids)
        self.compare_ids = list(compare_ids)

        stats = CatalogService.get_home_stats(products, stores)
        self.hero_banner.set_stats(
            stats["products"],
            stats["stores"],
            stats["offers"],
            stats["biggest_saving"], kz=self.kz,
        )

        # Обновляем счётчики товаров на чипах категорий
        cat_counts: dict[str, int] = {}
        for p in products:
            cat_counts[p.category_key] = cat_counts.get(p.category_key, 0) + 1
        if "all" in self.cat_buttons:
            self.cat_buttons["all"].setText(f"{self.local('Все')} · {len(products)}")
        for key, meta in CATEGORY_META.items():
            if key in self.cat_buttons:
                cnt = cat_counts.get(key, 0)
                self.cat_buttons[key].setText(f"{self.local(meta['label'])} · {cnt}")

        self._layout_categories()
        checked_ids = {sid for sid, cb in self.store_checks.items() if cb.isChecked()}
        while self.stores_layout.count():
            item = self.stores_layout.takeAt(0)
            w = item.widget()
            if w:
                w.hide()
                w.deleteLater()
        self.store_checks.clear()

        for store in stores:
            cb = QCheckBox(store.name)
            cb.setChecked(store.id in checked_ids)
            cb.stateChanged.connect(self._on_filter_changed)
            self.stores_layout.addWidget(cb)
            self.store_checks[store.id] = cb
        self.stores_layout.addStretch()

        self.render_catalog()

    def update_selection(self, favorites, compared):
        self.favorite_ids = set(favorites)
        self.compare_ids = list(compared)
        for pid, card in self._cards.items():
            card.set_selection(pid in favorites, pid in compared)

    def set_search_query(self, query: str) -> None:
        self.search_input.setText(query)
        self._on_filter_changed()

    def _layout_categories(self) -> None:
        remaining = self.width() - 40 - 90
        self.extra_menu.clear()
        overflow = False
        for key, button in self.cat_buttons.items():
            width = max(button.sizeHint().width(), button.fontMetrics().horizontalAdvance(button.text()) + 36)
            button.setFixedWidth(width)
            remaining -= width + 10
            overflow |= remaining < 0
            button.setVisible(not overflow)
            if overflow:
                action = self.extra_menu.addAction(button.text())
                action.triggered.connect(lambda _=False, k=key: self._select_category(k))
        self.more.setVisible(overflow)
        self.more.setChecked(self.cat_buttons[self.selected_category].isHidden())

    def open_category(self, key: str) -> None:
        self.reset_filters()
        self._select_category(key)

    def _select_category(self, key: str) -> None:
        self.selected_category = key
        self.fill_facets()
        for k, btn in self.cat_buttons.items():
            btn.setChecked(k == key)
        self.more.setChecked(self.cat_buttons[key].isHidden())
        self._grid_ready = False
        self._on_filter_changed()

    def reset_filters(self) -> None:
        self.search_input.blockSignals(True)
        self.min_price_spin.blockSignals(True)
        self.max_price_spin.blockSignals(True)
        self.sort_combo.blockSignals(True)

        self.search_input.clear()
        if hasattr(self.search_input, "_refresh"):
            self.search_input._refresh()
        self.min_price_spin.setValue(0)
        self.max_price_spin.setValue(0)
        self.sort_combo.setCurrentIndex(0)
        self.selected_category = "all"
        self.fill_facets(True)
        for k, btn in self.cat_buttons.items():
            btn.setChecked(k == "all")
        for cb in self.store_checks.values():
            cb.blockSignals(True)
            cb.setChecked(False)
            cb.blockSignals(False)

        self.search_input.blockSignals(False)
        self.min_price_spin.blockSignals(False)
        self.max_price_spin.blockSignals(False)
        self.sort_combo.blockSignals(False)

        self._layout_categories()
        self._on_filter_changed()

    def _schedule_search(self) -> None:
        if self.isVisible():
            self._search_timer.start()
        else:
            self._grid_ready = False

    def _on_filter_changed(self) -> None:
        self.preview_panel.hide()
        self._search_timer.stop()
        self.grid_scroll.verticalScrollBar().setValue(0)
        self.page_limit = 18
        self.render_catalog()

    def _load_more(self) -> None:
        self.page_limit += 18
        self.render_catalog()

    def _update_banner(self):
        show = (not self.filters_btn.isChecked() and not self.search_input.text().strip()
                and self.selected_category == "all" and self.sort_combo.currentData() != "deals")
        self.hero_banner.setVisible(show)
        self.hero_banner.set_compact(self.height() < 710)

    def _compute_columns(self) -> int:
        available = self.grid_scroll.width() - 25
        return max(1, min(6, (available + 14) // 244))

    def render_catalog(self) -> None:
        self._update_banner()
        selected_stores = {sid for sid, cb in self.store_checks.items() if cb.isChecked()}
        min_p = self.min_price_spin.value() or None
        max_p = self.max_price_spin.value() or None
        sort_by = self.sort_combo.currentData() or "savings"
        facets = {k: box.currentData() for k, box in self.facets.items() if box.currentData()}
        count = len(selected_stores) + int(bool(min_p or max_p)) + len(facets)
        city = facets.pop("Город", "")
        maker = facets.pop("Бренд", "")
        matches = [p for p in self.all_products if (not maker or brand(p) == maker)
                   and all(p.specs.get(k) == v for k, v in facets.items())]
        self.filters_btn.setText(self.local("Фильтры") + (f" · {count}" if count else ""))

        filtered = CatalogService.filter_products(
            matches, city=city,
            query=self.search_input.text(),
            category_key=self.selected_category,
            store_ids=selected_stores if selected_stores else None,
            min_price=min_p,
            max_price=max_p,
            sort_by="savings" if sort_by == "deals" else sort_by,
        )

        category = CATEGORY_META.get(self.selected_category, {}).get("label", "Все товары")
        if sort_by == "deals":
            filtered = [p for p in filtered if p.savings > 0][:10]
            category = "Топ-10 по экономии"
        self.result_count = len(filtered)
        self.result_caption = f"{self.local(category)}  ·  {len(filtered)}"
        self._fit_title()
        cols = self._compute_columns()
        visible = filtered[: self.page_limit]
        signature = (len(filtered), tuple(p.id for p in visible),
                     self.kz,
                     frozenset(selected_stores), min_p, max_p, city)
        if visible and signature == getattr(self, "_card_signature", None):
            if cols != self._last_cols:
                self.cards_container.setUpdatesEnabled(False)
                try:
                    cards = [self.cards_grid.takeAt(0).widget() for _ in visible]
                    for col in range(max(cols, self._last_cols)):
                        self.cards_grid.setColumnStretch(col, int(col < cols))
                    for idx, card in enumerate(cards):
                        self.cards_grid.addWidget(card, idx // cols, idx % cols)
                    self._last_cols = cols
                finally:
                    self.cards_container.setUpdatesEnabled(True)
            return
        self._card_signature = signature
        self.cards_container.setUpdatesEnabled(False)
        try:
            for col in range(max(cols, self._last_cols)):
                self.cards_grid.setColumnStretch(col, int(col < cols))
            self._last_cols = cols
            while self.cards_grid.count():
                item = self.cards_grid.takeAt(0)
                w = item.widget()
                if w:
                    w.hide()
                    if not isinstance(w, ProductCard):
                        w.deleteLater()

            self._grid_ready = True
            if not filtered:
                empty = QLabel("Сүзгілерге сәйкес тауар табылмады." if self.kz else "По выбранным фильтрам ничего не найдено. Попробуйте сбросить фильтры.")
                empty.setProperty("muted", True)
                empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
                empty.setMinimumHeight(140)
                empty.setWordWrap(True)
                self.cards_grid.addWidget(empty, 0, 0, 1, cols)
                self.load_more_btn.hide()
                return

            for idx, prod in enumerate(visible):
                card = self._cards.get(prod.id)
                if card is not None and card.product != prod:
                    card.deleteLater()
                    card = None
                if card is None:
                    card = ProductCard(prod, prod.id in self.favorite_ids, prod.id in self.compare_ids,
                                       parent=self.cards_container)
                    if self.kz:
                        card.category_badge.setText(self.local(prod.category_label))
                        card.details_button.setText(f"Бағаларды салыстыру · {prod.offers_count}" if prod.offers_count > 1 else "Толығырақ →")
                    card.set_compact(self.compact.isChecked())
                    card.preview.show()
                    card.preview_requested.connect(self.preview_specs)
                    card.open_details.connect(self.open_product.emit)
                    card.toggle_favorite.connect(self.toggle_favorite.emit)
                    card.toggle_compare.connect(self.toggle_compare.emit)
                    self._cards[prod.id] = card
                self.cards_grid.addWidget(card, idx // cols, idx % cols)
                card.show()

            cache_limit = max(160, len(visible))
            if len(self._cards) > cache_limit:
                active = {prod.id for prod in visible}
                for pid in list(self._cards):
                    if pid not in active:
                        self._cards.pop(pid).deleteLater()
                        if len(self._cards) <= cache_limit:
                            break
        finally:
            self.cards_container.setUpdatesEnabled(True)

        if len(filtered) > self.page_limit:
            rem = len(filtered) - self.page_limit
            self.load_more_btn.setText(f"Тағы көрсету ({rem})" if self.kz else f"Показать ещё ({rem})")
            self.load_more_btn.show()
        else:
            self.load_more_btn.hide()

    def _apply_price_preset(self, min_val: int, max_val: int) -> None:
        self.min_price_spin.blockSignals(True)
        self.max_price_spin.blockSignals(True)
        self.min_price_spin.setValue(min_val)
        self.max_price_spin.setValue(max_val)
        self.min_price_spin.blockSignals(False)
        self.max_price_spin.blockSignals(False)
        self._on_filter_changed()

    def _on_catalog_scrolled(self, value: int) -> None:
        self.scroll_top_btn.setVisible(value > 260)
        self._position_scroll_top_btn()

    def _smooth_scroll_top(self) -> None:
        sb = self.grid_scroll.verticalScrollBar()
        anim = QPropertyAnimation(sb, b"value", self)
        anim.setDuration(320)
        anim.setStartValue(sb.value())
        anim.setEndValue(0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._scroll_anim = anim
        anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)

    def _position_scroll_top_btn(self) -> None:
        self.scroll_top_btn.move(self.width() - 68, self.height() - 68)
        self.scroll_top_btn.raise_()

    def _fit_title(self):
        if hasattr(self, "result_caption"):
            width = self.results_label.fontMetrics().horizontalAdvance(self.result_caption)
            self.results_label.setText(self.result_caption if width <= self.results_label.width()
                                       else f"Σ  {self.result_count}")

    def _on_delayed_resize(self) -> None:
        self._fit_title()
        self._position_scroll_top_btn()
        self._update_banner()
        self._layout_categories()
        if self.all_products and (not self._grid_ready or self._compute_columns() != self._last_cols):
            self.render_catalog()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._resize_timer.start()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._resize_timer.start()
