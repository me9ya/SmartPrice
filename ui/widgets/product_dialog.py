"""Премиальный диалог карточки товара: круговой ИИ-датчик сделки, офферы, графики и отзывы."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ai.manager import AIManager
from services.auth_service import UserDTO
from services.catalog_service import CatalogService, ProductDTO, format_price, price_summary
from services.user_service import UserService
from ui.animations import animate_window_open
from ui.icons import line_icon
from ui.theme import get_palette
from ui.widgets.brand_widgets import AvatarCircle, DealScoreGauge
from ui.widgets.buying import Buying, Gallery
from services.photos import photos
from ui.widgets.charts import BarChartWidget, LineChartWidget
from ui.widgets.product_card import render_product_pixmap


class PriceAlertDialog(QDialog):
    """Диалог настройки целевой цены для уведомления о снижении."""

    def __init__(
        self,
        product: ProductDTO,
        current_target: int | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Следить за ценой — SmartPrice")
        self.setFixedWidth(430)
        self.delete_requested = False

        cur_min = product.min_price or 100_000
        default_target = current_target if current_target else max(1000, int(cur_min * 0.95 // 1000 * 1000))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        title = QLabel(f"Следить за ценой")
        title.setProperty("h2", True)
        lay.addWidget(title)

        sub = QLabel(
            f"<b>{product.name}</b><br>"
            f"Текущая минимальная цена: <b>{format_price(cur_min)}</b> ({product.best_store_name})"
        )
        sub.setWordWrap(True)
        lay.addWidget(sub)

        info = QLabel("Укажите целевую цену — мы уведомим вас, как только товар станет дешевле или равен этой сумме:")
        info.setProperty("muted", True)
        info.setWordWrap(True)
        lay.addWidget(info)

        self.price_spin = QSpinBox()
        self.price_spin.setRange(1_000, 50_000_000)
        self.price_spin.setSingleStep(5_000)
        self.price_spin.setSuffix(" ₸")
        self.price_spin.setGroupSeparatorShown(True)
        self.price_spin.setValue(default_target)
        self.price_spin.setFixedHeight(38)
        lay.addWidget(self.price_spin)

        # Быстрые пресеты скидки
        preset_row = QHBoxLayout()
        preset_row.setSpacing(8)
        for pct in (5, 10, 15):
            val = max(1000, int(cur_min * (100 - pct) / 100 // 1000 * 1000))
            btn = QPushButton(f"−{pct}% ({format_price(val)})")
            btn.setProperty("ghost", True)
            btn.setStyleSheet("padding: 4px 8px; font-size: 11px;")
            btn.clicked.connect(lambda _=False, v=val: self.price_spin.setValue(v))
            preset_row.addWidget(btn)
        lay.addLayout(preset_row)

        btns = QHBoxLayout()
        if current_target is not None:
            del_btn = QPushButton("Удалить подписку")
            del_btn.setProperty("danger", True)
            del_btn.clicked.connect(self._on_delete)
            btns.addWidget(del_btn)
        btns.addStretch()

        cancel_btn = QPushButton("Отмена")
        cancel_btn.setProperty("ghost", True)
        cancel_btn.clicked.connect(self.reject)
        btns.addWidget(cancel_btn)

        save_btn = QPushButton("Сохранить")
        save_btn.setProperty("primary", True)
        save_btn.clicked.connect(self.accept)
        btns.addWidget(save_btn)
        lay.addLayout(btns)

    def _on_delete(self) -> None:
        self.delete_requested = True
        self.accept()


class ProductDetailDialog(QDialog):
    related = Signal(int)
    ask_ai_about_product = Signal(str)
    cart_navigation = Signal(str)
    cart_changed = Signal()
    data_changed = Signal()

    def __init__(
        self,
        product: ProductDTO,
        current_user: UserDTO | None,
        ai_manager: AIManager,
        theme: str = "dark",
        parent=None, products=None, profile=None,
    ) -> None:
        super().__init__(parent)
        self.products = products or []
        self.profile = profile
        self.product = product
        self.current_user = current_user
        self.ai_manager = ai_manager
        self.theme = theme

        self.setWindowTitle(f"{product.name} — SmartPrice")
        self.resize(920, min(840, self.screen().availableGeometry().height() - 60))
        self._opened_once = False
        self._build_ui()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._opened_once:
            self._opened_once = True
            animate_window_open(self, 210)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        # ── Шапка товара ─────────────────────────────────────────────────────
        header_card = QFrame()
        header_card.setProperty("card", True)
        h_lay = QHBoxLayout(header_card)
        h_lay.setContentsMargins(16, 16, 16, 16)
        h_lay.setSpacing(18)

        img_lbl = QLabel()
        img_lbl.setFixedSize(236, 148)
        if not self.product.full_image_path and not photos(self.product.name):
            img_lbl.setToolTip("Иллюстрация категории. Внешний вид модели может отличаться.")
        img_lbl.setPixmap(render_product_pixmap(self.product, 236, 148))
        h_lay.addWidget(img_lbl)

        info_col = QVBoxLayout()
        info_col.setSpacing(6)

        cat_row = QHBoxLayout()
        cat_badge = QLabel(self.product.category_label)
        cat_badge.setProperty("badge", "category")
        cat_row.addWidget(cat_badge)
        if self.product.savings > 0:
            sav_badge = QLabel(f"Экономия до {format_price(self.product.savings)}")
            sav_badge.setProperty("badge", "savings")
            cat_row.addWidget(sav_badge)
        if self.product.reviews_count > 0:
            rt = QLabel(f"★ {self.product.avg_rating:.1f} ({self.product.reviews_count})")
            rt.setStyleSheet("color: #f59e0b; font-weight: 700; font-size: 12px;")
            cat_row.addWidget(rt)
        cat_row.addStretch()
        info_col.addLayout(cat_row)

        title = QLabel(self.product.name)
        title._user_content = True
        title.setProperty("h1", True)
        title.setWordWrap(True)
        info_col.addWidget(title)

        desc = QLabel(self.product.description)
        desc.setProperty("muted", True)
        desc.setWordWrap(True)
        info_col.addWidget(desc)

        price_row = QHBoxLayout()
        price_row.setSpacing(12)
        min_lbl = QLabel(f"от {format_price(self.product.min_price)}")
        min_lbl.setProperty("priceAccent", True)
        min_lbl.setStyleSheet("font-size: 24px; font-weight: 800;")
        price_row.addWidget(min_lbl)

        range_lbl = QLabel(
            f"Средняя: {format_price(self.product.avg_price)}  ·  Макс: {format_price(self.product.max_price)}"
        )
        range_lbl.setProperty("muted", True)
        price_row.addWidget(range_lbl, alignment=Qt.AlignmentFlag.AlignBottom)
        price_row.addStretch()

        self.alert_btn = QPushButton("Следить за ценой")
        self.alert_btn.setIcon(line_icon("bell", get_palette(self.theme)["text"]))
        self.alert_btn.setProperty("ghost", True)
        self.alert_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.alert_btn.setFixedHeight(34)
        self.alert_btn.clicked.connect(self._open_price_alert_dialog)
        price_row.addWidget(self.alert_btn)
        info_col.addLayout(price_row)

        self._refresh_alert_button()

        h_lay.addLayout(info_col, 1)
        root.addWidget(header_card)

        # ── Блок ИИ-оценки сделки с круговым датчиком ────────────────────────
        history = CatalogService.get_price_history_daily(self.product.id)
        insight = self.ai_manager.analyze_product(self.product, history)

        ai_box = QFrame()
        ai_box.setProperty("insightBox", True)
        ai_lay = QHBoxLayout(ai_box)
        ai_lay.setContentsMargins(16, 12, 16, 12)
        ai_lay.setSpacing(16)

        gauge = DealScoreGauge(insight.score, self.theme)
        ai_lay.addWidget(gauge)

        ai_text_col = QVBoxLayout()
        ai_text_col.setSpacing(4)
        top_ai = QHBoxLayout()
        ai_tag = QLabel("ОЦЕНКА ИИ")
        ai_tag.setProperty("badge", "ai")
        top_ai.addWidget(ai_tag)

        verdict_lbl = QLabel(f"{insight.verdict}  ·  {insight.trend_label}")
        verdict_lbl.setStyleSheet("font-weight: 800; font-size: 14px;")
        top_ai.addWidget(verdict_lbl)
        top_ai.addStretch()
        ai_text_col.addLayout(top_ai)

        ai_desc = QLabel(insight.explanation)
        ai_desc.setWordWrap(True)
        ai_desc.setStyleSheet("font-size: 12px;")
        ai_text_col.addWidget(ai_desc)
        ai_lay.addLayout(ai_text_col, 1)

        ask_ai_btn = QPushButton("Спросить ИИ →")
        ask_ai_btn.setProperty("primary", True)
        ask_ai_btn.setFixedHeight(36)
        ask_ai_btn.clicked.connect(self._on_ask_ai)
        ai_lay.addWidget(ask_ai_btn)
        root.addWidget(ai_box)

        # ── Вкладки ──────────────────────────────────────────────────────────
        self.tabs = tabs = QTabWidget()
        tabs.setStyleSheet("QTabBar::tab{padding:8px 10px;font-size:13px;margin-right:0px}")
        tabs.addTab(self._build_offers_tab(), f"Магазины ({len(self.product.offers)})")
        if self.product.specs:
            table = QTableWidget(len(self.product.specs), 2)
            table.setProperty("parameters", True)
            table.setHorizontalHeaderLabels(["Параметр", "Значение"])
            table.setShowGrid(False)
            table.setAlternatingRowColors(True)
            table.verticalHeader().setMinimumSectionSize(38)
            table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
            table.verticalHeader().hide()
            table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            for row, (label, value) in enumerate(self.product.specs.items()):
                table.setItem(row, 0, QTableWidgetItem(label))
                table.setItem(row, 1, QTableWidgetItem(value))
            table.resizeRowsToContents()
            tabs.addTab(table, f"Характеристики ({len(self.product.specs)})")
        self.buying = Buying(self.product, self.products, self.profile)
        self.buying.related.connect(self._related)
        tabs.addTab(self.buying, "Анализ и рассрочка")
        tabs.addTab(self._build_charts_tab(history), "Графики")
        tabs.addTab(Gallery(self.product), "Галерея")
        tabs.addTab(self._build_reviews_tab(), f"Отзывы ({self.product.reviews_count})")
        root.addWidget(tabs, 1)

        self.cart_notice = QFrame(self)
        self.cart_notice.setProperty("card", True)
        row = QHBoxLayout(self.cart_notice)
        self.cart_message = QLabel()
        self.cart_message.setWordWrap(True)
        row.addWidget(self.cart_message, 1)
        self.cart_action = QPushButton("В корзину  →" if self.current_user else "Войти")
        self.cart_action.setProperty("primary", True)
        self.cart_action.clicked.connect(self._go_to_cart)
        row.addWidget(self.cart_action)
        close = QPushButton("×")
        close.setProperty("ghost", True)
        close.setAccessibleName("Скрыть сообщение")
        close.clicked.connect(self.cart_notice.hide)
        row.addWidget(close)
        root.addWidget(self.cart_notice)
        self.cart_notice.hide()

    def _related(self, pid):
        self.accept()
        self.related.emit(pid)

    def _on_ask_ai(self) -> None:
        self.ask_ai_about_product.emit(f"Расскажи подробнее про {self.product.name} и где его выгоднее купить")
        self.accept()

    def _refresh_alert_button(self) -> None:
        if not self.current_user:
            self.alert_btn.setText("Следить за ценой")
            self.alert_btn.setToolTip("Войдите в аккаунт, чтобы настроить уведомление о снижении цены")
            return
        alert = UserService.get_product_alert(self.current_user.id, self.product.id)
        if alert is None:
            self.alert_btn.setText("Следить за ценой")
            self.alert_btn.setToolTip("Настроить целевую цену для уведомления")
        elif alert.is_triggered:
            self.alert_btn.setText(f"🔥 Цель {format_price(alert.target_price)} достигнута!")
            self.alert_btn.setToolTip("Нажмите, чтобы изменить или удалить отслеживание")
        else:
            self.alert_btn.setText(f"Цель: {format_price(alert.target_price)}")
            self.alert_btn.setToolTip("Нажмите, чтобы изменить или удалить отслеживание")

    def _open_price_alert_dialog(self) -> None:
        if not self.current_user:
            QMessageBox.information(
                self,
                "Нужен вход",
                "Войдите в аккаунт, чтобы включить отслеживание цены и получать уведомления.",
            )
            return

        existing = UserService.get_product_alert(self.current_user.id, self.product.id)
        dlg = PriceAlertDialog(
            self.product,
            current_target=existing.target_price if existing else None,
            parent=self,
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        if dlg.delete_requested:
            UserService.delete_product_alert(self.current_user.id, self.product.id)
            self._refresh_alert_button()
            self.data_changed.emit()
            QMessageBox.information(self, "Отслеживание цены", "Подписка на цену удалена.")
            return

        ok, msg = UserService.upsert_price_alert(
            self.current_user.id,
            self.product.id,
            dlg.price_spin.value(),
        )
        if ok:
            self._refresh_alert_button()
            self.data_changed.emit()
            QMessageBox.information(self, "Отслеживание цены", msg)
        else:
            QMessageBox.warning(self, "Ошибка", msg)

    def _build_offers_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(6, 6, 6, 6)

        table = QTableWidget(len(self.product.offers), 5)
        table.setHorizontalHeaderLabels(["Магазин", "Рейтинг", "Цена", "Статус", "Действия"])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        table.setAlternatingRowColors(True)

        header = table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        table.setColumnWidth(1, 86)
        table.setColumnWidth(2, 128)
        table.setColumnWidth(3, 136)
        table.setColumnWidth(4, 248)

        min_price = self.product.min_price or 0

        for row_idx, offer in enumerate(self.product.offers):
            table.setRowHeight(row_idx, 52)

            store_item = QTableWidgetItem(offer.store_name)
            if row_idx == 0:
                font = store_item.font()
                font.setBold(True)
                store_item.setFont(font)
            table.setItem(row_idx, 0, store_item)

            rating_txt = f"★ {offer.store_rating:.1f}" if offer.store_rating > 0 else "—"
            r_item = QTableWidgetItem(rating_txt)
            r_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            table.setItem(row_idx, 1, r_item)

            price_item = QTableWidgetItem(format_price(offer.price))
            pf = price_item.font()
            pf.setBold(True)
            price_item.setFont(pf)
            table.setItem(row_idx, 2, price_item)

            # Бейдж разницы
            diff = offer.price - min_price
            diff_wrap = QWidget()
            d_lay = QHBoxLayout(diff_wrap)
            d_lay.setContentsMargins(6, 4, 6, 4)
            if diff == 0:
                b = QLabel("ЛУЧШАЯ ЦЕНА")
                b.setProperty("badge", "best")
            else:
                b = QLabel(f"+{format_price(diff)}")
                b.setProperty("muted", True)
            d_lay.addWidget(b, alignment=Qt.AlignmentFlag.AlignCenter)
            table.setCellWidget(row_idx, 3, diff_wrap)

            # Кнопки действий
            act_widget = QWidget()
            act_lay = QHBoxLayout(act_widget)
            act_lay.setContentsMargins(6, 4, 6, 4)
            act_lay.setSpacing(6)

            cart_btn = QPushButton("В корзину")
            cart_btn.setProperty("primary", row_idx == 0)
            cart_btn.setFixedSize(98, 32)
            cart_btn.setStyleSheet("padding: 4px 10px; font-size: 12px;")
            cart_btn.clicked.connect(lambda _=False, sid=offer.store_id: self._add_to_cart(sid))
            act_lay.addWidget(cart_btn)

            rate_btn = QPushButton("★")
            rate_btn.setToolTip("Оценить магазин")
            rate_btn.setFixedSize(34, 32)
            rate_btn.setStyleSheet("padding: 0px; font-size: 13px;")
            rate_btn.clicked.connect(
                lambda _=False, sid=offer.store_id, sname=offer.store_name: self._rate_store(sid, sname)
            )
            act_lay.addWidget(rate_btn)

            target_url = offer.product_url or offer.store_url
            if target_url:
                open_btn = QPushButton("Сайт ↗")
                open_btn.setProperty("ghost", True)
                open_btn.setFixedSize(76, 32)
                open_btn.setStyleSheet("padding: 4px 8px; font-size: 12px;")
                open_btn.clicked.connect(lambda _=False, u=target_url: QDesktopServices.openUrl(QUrl(u)))
                act_lay.addWidget(open_btn)

            table.setCellWidget(row_idx, 4, act_widget)

        lay.addWidget(table)
        return tab

    def _build_charts_tab(self, history: list[tuple[str, int]]) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(12)

        periods = QHBoxLayout()
        periods.addWidget(QLabel("Период"))
        self.period = QComboBox()
        for days in (7, 30, 90, 365):
            self.period.addItem(f"{days} дн.", days)
        periods.addWidget(self.period)
        point = QLabel()
        periods.addWidget(point, 1)
        lay.addLayout(periods)
        note = QLabel(price_summary(self.product.min_price, history))
        note.setWordWrap(True)
        note.setProperty("insightBox", True)
        lay.addWidget(note)
        line_chart = LineChartWidget("Динамика минимальной цены за 7 дней", " ₸", self.theme)
        def update_period():
            days = self.period.currentData()
            data = history if days == 7 else CatalogService.get_price_history_daily(self.product.id, days)
            line_chart.title = f"Минимальные цены · Дней с данными — {len(data)}"
            line_chart.set_data(data)
            note.setText(price_summary(self.product.min_price, data))
            point.setText("Наведите курсор на график" if data else "За период нет данных")
        line_chart.hovered.connect(point.setText)
        self.period.currentIndexChanged.connect(update_period)
        update_period()
        lay.addWidget(line_chart)

        bar_chart = BarChartWidget("Сравнение цен по магазинам", "", self.theme)
        bar_chart.set_data([(o.store_name, o.price) for o in self.product.offers], highlight_min=True)
        lay.addWidget(bar_chart)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(tab)
        return scroll

    def _build_reviews_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(10)

        form_frame = QFrame()
        form_frame.setProperty("card", True)
        f_lay = QVBoxLayout(form_frame)
        f_lay.setContentsMargins(14, 12, 14, 12)
        f_lay.setSpacing(8)

        top_row = QHBoxLayout()
        top_row.addWidget(QLabel("<b>Ваш отзыв о товаре</b>"))
        top_row.addStretch()
        top_row.addWidget(QLabel("Оценка:"))
        self.rating_combo = QComboBox()
        self.rating_combo.addItems(["5 ★ — Отлично", "4 ★ — Хорошо", "3 ★ — Нормально", "2 ★ — Плохо", "1 ★ — Ужасно"])
        top_row.addWidget(self.rating_combo)
        f_lay.addLayout(top_row)

        self.review_edit = QTextEdit()
        self.review_edit.setPlaceholderText("Поделитесь опытом использования и качеством обслуживания в магазине...")
        self.review_edit.setFixedHeight(64)
        f_lay.addWidget(self.review_edit)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        submit_btn = QPushButton("Опубликовать отзыв")
        submit_btn.setProperty("primary", True)
        submit_btn.clicked.connect(self._submit_review)
        btn_row.addWidget(submit_btn)
        f_lay.addLayout(btn_row)

        lay.addWidget(form_frame)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.reviews_container = QWidget()
        self.reviews_layout = QVBoxLayout(self.reviews_container)
        self.reviews_layout.setSpacing(8)
        scroll.setWidget(self.reviews_container)
        lay.addWidget(scroll, 1)

        self._reload_reviews()
        return tab

    def _reload_reviews(self) -> None:
        while self.reviews_layout.count():
            item = self.reviews_layout.takeAt(0)
            w = item.widget()
            if w:
                w.hide()
                w.deleteLater()

        reviews = UserService.get_product_reviews(self.product.id)
        if not reviews:
            empty = QLabel("Отзывов пока нет. Станьте первым, кто оценит этот товар!")
            empty.setProperty("muted", True)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.reviews_layout.addWidget(empty)
            self.reviews_layout.addStretch()
            return

        for rev in reviews:
            card = QFrame()
            card.setProperty("card", True)
            c_lay = QHBoxLayout(card)
            c_lay.setContentsMargins(14, 12, 14, 12)
            c_lay.setSpacing(12)

            initial = (rev.user_name[:1] or "U").upper()
            c_lay.addWidget(AvatarCircle(initial, 34), alignment=Qt.AlignmentFlag.AlignTop)

            content = QVBoxLayout()
            content.setSpacing(4)
            head = QHBoxLayout()
            stars = "★" * rev.rating + "☆" * (5 - rev.rating)
            head.addWidget(QLabel(f"<b>{rev.user_name}</b>"))
            head.addWidget(QLabel(f"<span style='color:#f59e0b'>{stars}</span>"))
            head.addStretch()
            date_lbl = QLabel(rev.created_at.strftime("%d.%m.%Y"))
            date_lbl.setProperty("muted", True)
            head.addWidget(date_lbl)
            content.addLayout(head)

            body = QLabel(rev.text)
            body._user_content = True
            body.setWordWrap(True)
            content.addWidget(body)
            c_lay.addLayout(content, 1)

            self.reviews_layout.addWidget(card)

        self.reviews_layout.addStretch()

    def _add_to_cart(self, store_id: int) -> None:
        if self.current_user:
            ok, message = UserService.add_to_cart(self.current_user.id, self.product.id, store_id)
            self.cart_action.setVisible(ok)
            if ok:
                self.cart_changed.emit()
        else:
            message = "Войдите, чтобы добавить товар в корзину."
        self.cart_message.setText(message)
        self.cart_notice.show()

    def _go_to_cart(self) -> None:
        self.accept()
        self.cart_navigation.emit("cabinet" if self.current_user else "login")

    def _rate_store(self, store_id: int, store_name: str) -> None:
        if not self.current_user:
            QMessageBox.information(self, "Нужен вход", "Войдите в аккаунт в разделе «Кабинет», чтобы оценить магазин.")
            return

        dlg = QDialog(self)
        dlg.setWindowTitle(f"Оценка магазина: {store_name}")
        dlg.setFixedWidth(340)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(12)
        lay.addWidget(QLabel(f"Оцените магазин <b>{store_name}</b> от 1 до 5:"))
        combo = QComboBox()
        combo.addItems(["5 ★ — Отлично", "4 ★ — Хорошо", "3 ★ — Нормально", "2 ★ — Плохо", "1 ★ — Плохой сервис"])
        lay.addWidget(combo)
        ok_btn = QPushButton("Сохранить оценку")
        ok_btn.setProperty("primary", True)
        ok_btn.clicked.connect(dlg.accept)
        lay.addWidget(ok_btn)

        if dlg.exec() == QDialog.DialogCode.Accepted:
            val = 5 - combo.currentIndex()
            ok, msg = UserService.rate_store(self.current_user.id, store_id, val)
            if ok:
                self.data_changed.emit()
                QMessageBox.information(self, "Рейтинг", msg)

    def _submit_review(self) -> None:
        if not self.current_user:
            QMessageBox.information(self, "Нужен вход", "Войдите в аккаунт в разделе «Кабинет», чтобы оставить отзыв.")
            return
        rating = 5 - self.rating_combo.currentIndex()
        ok, msg = UserService.upsert_review(self.current_user.id, self.product.id, rating, self.review_edit.toPlainText())
        if ok:
            self.review_edit.clear()
            self.buying.refresh_analysis()
            self._reload_reviews()
            self.data_changed.emit()
            QMessageBox.information(self, "Отзыв", msg)
        else:
            QMessageBox.warning(self, "Ошибка", msg)
