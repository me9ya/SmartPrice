"""Личный кабинет: стильная авторизация, профиль с аватаром, корзина, заказы и история поисков."""

from __future__ import annotations

from datetime import timedelta
import re

from PySide6.QtCore import QRegularExpression, Qt, Signal
from PySide6.QtGui import QRegularExpressionValidator
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from db.models import utcnow
from services.auth_service import AuthService, UserDTO
from services.catalog_service import ProductDTO, format_price
from services.user_service import (
    DELIVERY_OPTIONS,
    ORDER_STAGES,
    PAYMENT_OPTIONS,
    CartOptimizationDTO,
    OrderDTO,
    UserService,
    detect_card_brand,
    format_delivery_date,
    validate_address,
    validate_card_details,
    validate_phone,
)
from ui.widgets.brand_widgets import AvatarCircle, BrandLogoWidget


def _build_delivery_tracker(order: OrderDTO) -> QWidget:
    """Компактный 4-этапный трекер доставки заказа."""
    wrap = QWidget()
    lay = QVBoxLayout(wrap)
    lay.setContentsMargins(0, 4, 0, 2)
    lay.setSpacing(6)

    stage_idx = order.stage_index
    bar = QProgressBar()
    bar.setRange(0, 100)
    bar.setValue(int(((stage_idx + 1) / len(ORDER_STAGES)) * 100))
    bar.setTextVisible(False)
    bar.setFixedHeight(6)
    bar.setStyleSheet(
        "QProgressBar { border: none; border-radius: 3px; background: rgba(148, 163, 184, 0.22); }"
        "QProgressBar::chunk { border-radius: 3px; background: #10b981; }"
    )
    lay.addWidget(bar)

    steps_row = QHBoxLayout()
    steps_row.setContentsMargins(0, 0, 0, 0)
    steps_row.setSpacing(6)
    for idx, label in enumerate(ORDER_STAGES):
        if idx < stage_idx:
            prefix = "✓ "
            style = "font-size: 11px; font-weight: 700; color: #10b981;"
        elif idx == stage_idx:
            prefix = "● "
            style = "font-size: 11px; font-weight: 800; color: #3b82f6;"
        else:
            prefix = "○ "
            style = "font-size: 11px; color: #94a3b8;"
        lbl = QLabel(f"{prefix}{label}")
        lbl.setStyleSheet(style)
        steps_row.addWidget(lbl)
        if idx < len(ORDER_STAGES) - 1:
            steps_row.addStretch()
    lay.addLayout(steps_row)
    return wrap


class CheckoutDialog(QDialog):
    def __init__(self, user_name: str, total: int, items_count: int = 1, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Оформление и оплата заказа — SmartPrice")
        self.setFixedWidth(510)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(11)

        title = QLabel("Учебный заказ")
        title.setProperty("h1", True)
        lay.addWidget(title)

        lay.addWidget(QLabel("Симуляция без списания денег. Используйте тестовые данные."))
        summary_card = QFrame()
        summary_card.setProperty("insightBox", True)
        sc_lay = QHBoxLayout(summary_card)
        sc_lay.setContentsMargins(14, 10, 14, 10)
        sc_lay.addWidget(QLabel(f"К оплате ({items_count} шт.):"))
        sc_lay.addStretch()
        tot_lbl = QLabel(format_price(total))
        tot_lbl.setProperty("priceAccent", True)
        tot_lbl.setStyleSheet("font-size: 18px; font-weight: 800;")
        sc_lay.addWidget(tot_lbl)
        lay.addWidget(summary_card)

        form = QFormLayout()
        form.setSpacing(9)
        self.name_edit = QLineEdit(user_name)
        self.name_edit.setPlaceholderText("Имя и фамилия получателя")

        self.phone_edit = QLineEdit()
        self.phone_edit.setPlaceholderText("+7 (701) 123-45-67")
        self.phone_edit.setToolTip("Введите полный номер телефона (11 цифр)")
        self.phone_edit.textEdited.connect(self._format_phone_input)

        self.address_label = QLabel("Адрес доставки:")
        self.address_edit = QLineEdit()
        self.address_edit.setPlaceholderText("г. Алматы, ул. Абая, д. 10, кв. 5")
        self.address_edit.textChanged.connect(self._update_eta_preview)

        self.payment_combo = QComboBox()
        for key, ui_label, _, _ in PAYMENT_OPTIONS:
            self.payment_combo.addItem(ui_label, key)
        self.payment_combo.currentIndexChanged.connect(self._on_payment_or_delivery_changed)

        self.delivery_combo = QComboBox()
        for key, ui_label, _, _ in DELIVERY_OPTIONS:
            self.delivery_combo.addItem(ui_label, key)
        self.delivery_combo.currentIndexChanged.connect(self._on_payment_or_delivery_changed)

        form.addRow("Получатель:", self.name_edit)
        form.addRow("Телефон:", self.phone_edit)
        form.addRow("Доставка:", self.delivery_combo)
        form.addRow(self.address_label, self.address_edit)
        form.addRow("Способ оплаты:", self.payment_combo)
        lay.addLayout(form)

        # ── Блок реквизитов банковской карты (виден только при оплате картой) ──
        self.card_box = QFrame()
        self.card_box.setProperty("card", True)
        cb_lay = QVBoxLayout(self.card_box)
        cb_lay.setContentsMargins(14, 11, 14, 11)
        cb_lay.setSpacing(8)

        cb_head = QHBoxLayout()
        cb_title = QLabel("💳 Данные банковской карты")
        cb_title.setStyleSheet("font-weight: 700; font-size: 12px;")
        cb_head.addWidget(cb_title)
        cb_head.addStretch()
        self.card_brand_lbl = QLabel("Visa / Mastercard")
        self.card_brand_lbl.setProperty("badge", "category")
        cb_head.addWidget(self.card_brand_lbl)
        cb_lay.addLayout(cb_head)

        self.card_number_edit = QLineEdit()
        self.card_number_edit.setPlaceholderText("0000 0000 0000 0000")
        self.card_number_edit.setToolTip("16 цифр номера карты")
        self.card_number_edit.textEdited.connect(self._format_card_number_input)
        self.card_number_edit.textChanged.connect(self._update_card_brand)
        cb_lay.addWidget(self.card_number_edit)

        exp_cvv_row = QHBoxLayout()
        exp_cvv_row.setSpacing(8)
        self.card_expiry_edit = QLineEdit()
        self.card_expiry_edit.setPlaceholderText("MM/YY")
        self.card_expiry_edit.setToolTip("Срок действия: месяц/год (например 08/28)")
        self.card_expiry_edit.setFixedWidth(104)
        self.card_expiry_edit.textEdited.connect(self._format_expiry_input)
        exp_cvv_row.addWidget(QLabel("Срок:"))
        exp_cvv_row.addWidget(self.card_expiry_edit)

        exp_cvv_row.addSpacing(8)
        self.card_cvv_edit = QLineEdit()
        self.card_cvv_edit.setPlaceholderText("CVV")
        self.card_cvv_edit.setMaxLength(3)
        self.card_cvv_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.card_cvv_edit.setValidator(QRegularExpressionValidator(QRegularExpression(r"\d{0,3}"), self))
        self.card_cvv_edit.setFixedWidth(84)
        exp_cvv_row.addWidget(QLabel("CVV:"))
        exp_cvv_row.addWidget(self.card_cvv_edit)
        exp_cvv_row.addStretch()
        cb_lay.addLayout(exp_cvv_row)

        self.card_holder_edit = QLineEdit()
        self.card_holder_edit.setPlaceholderText("Имя держателя карты (например: MEDET ALIMOV)")
        cb_lay.addWidget(self.card_holder_edit)

        lay.addWidget(self.card_box)

        # Предварительный расчёт даты прибытия (только после ввода адреса!)
        eta_box = QFrame()
        eta_box.setProperty("card", True)
        eta_lay = QVBoxLayout(eta_box)
        eta_lay.setContentsMargins(14, 10, 14, 10)
        eta_lay.setSpacing(3)
        self.eta_lbl = QLabel("")
        self.eta_lbl.setWordWrap(True)
        self.pay_hint_lbl = QLabel("")
        self.pay_hint_lbl.setProperty("muted", True)
        self.pay_hint_lbl.setWordWrap(True)
        self.pay_hint_lbl.setStyleSheet("font-size: 11px;")
        eta_lay.addWidget(self.eta_lbl)
        eta_lay.addWidget(self.pay_hint_lbl)
        lay.addWidget(eta_box)

        # Поле ошибки валидации (не закрывает диалог при неверном вводе)
        self.error_lbl = QLabel("")
        self.error_lbl.setWordWrap(True)
        self.error_lbl.setStyleSheet(
            "background-color: rgba(239, 68, 68, 0.14); color: #ef4444; "
            "border: 1px solid #ef4444; border-radius: 10px; "
            "padding: 7px 10px; font-size: 12px; font-weight: 600;"
        )
        self.error_lbl.hide()
        lay.addWidget(self.error_lbl)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel_btn = QPushButton("Отмена")
        cancel_btn.setProperty("ghost", True)
        cancel_btn.clicked.connect(self.reject)
        btns.addWidget(cancel_btn)

        self.pay_btn = QPushButton("Оплатить и оформить →")
        self.pay_btn.setProperty("primary", True)
        self.pay_btn.clicked.connect(self._on_submit)
        btns.addWidget(self.pay_btn)
        lay.addLayout(btns)

        self._on_payment_or_delivery_changed()

    def _format_phone_input(self, raw: str) -> None:
        digits = re.sub(r"\D", "", raw)
        if not digits:
            formatted = ""
        else:
            if digits[0] == "8":
                digits = "7" + digits[1:]
            elif digits[0] != "7":
                digits = "7" + digits
            digits = digits[:11]
            if len(digits) == 1:
                formatted = "+7"
            elif len(digits) <= 4:
                formatted = f"+7 ({digits[1:]}"
            elif len(digits) <= 7:
                formatted = f"+7 ({digits[1:4]}) {digits[4:]}"
            elif len(digits) <= 9:
                formatted = f"+7 ({digits[1:4]}) {digits[4:7]}-{digits[7:]}"
            else:
                formatted = f"+7 ({digits[1:4]}) {digits[4:7]}-{digits[7:9]}-{digits[9:11]}"

        if formatted != raw:
            self.phone_edit.blockSignals(True)
            self.phone_edit.setText(formatted)
            self.phone_edit.setCursorPosition(len(formatted))
            self.phone_edit.blockSignals(False)

    def _format_card_number_input(self, raw: str) -> None:
        digits = re.sub(r"\D", "", raw)[:16]
        formatted = " ".join(digits[i : i + 4] for i in range(0, len(digits), 4))
        if formatted != raw:
            self.card_number_edit.blockSignals(True)
            self.card_number_edit.setText(formatted)
            self.card_number_edit.setCursorPosition(len(formatted))
            self.card_number_edit.blockSignals(False)
        self._update_card_brand()

    def _format_expiry_input(self, raw: str) -> None:
        digits = re.sub(r"\D", "", raw)[:4]
        formatted = f"{digits[:2]}/{digits[2:]}" if len(digits) > 2 else digits
        if formatted != raw:
            self.card_expiry_edit.blockSignals(True)
            self.card_expiry_edit.setText(formatted)
            self.card_expiry_edit.setCursorPosition(len(formatted))
            self.card_expiry_edit.blockSignals(False)

    def _update_card_brand(self) -> None:
        digits = re.sub(r"\D", "", self.card_number_edit.text())
        if not digits:
            self.card_brand_lbl.setText("Visa / Mastercard")
        else:
            self.card_brand_lbl.setText(detect_card_brand(digits))

    def _on_payment_or_delivery_changed(self) -> None:
        pay_key = str(self.payment_combo.currentData() or "card")
        del_key = str(self.delivery_combo.currentData() or "courier")
        self.card_box.setVisible(pay_key == "card")

        if del_key == "pickup":
            self.address_label.setText("Пункт выдачи:")
            self.address_edit.setPlaceholderText("г. Алматы, ТРЦ Mega / пункт выдачи")
        else:
            self.address_label.setText("Адрес доставки:")
            self.address_edit.setPlaceholderText("г. Алматы, ул. Абая, д. 10, кв. 5")

        self._update_eta_preview()
        self.adjustSize()

    def _update_eta_preview(self) -> None:
        del_key = str(self.delivery_combo.currentData() or "courier")
        pay_key = str(self.payment_combo.currentData() or "card")
        del_meta = next((d for d in DELIVERY_OPTIONS if d[0] == del_key), DELIVERY_OPTIONS[0])
        pay_meta = next((p for p in PAYMENT_OPTIONS if p[0] == pay_key), PAYMENT_OPTIONS[0])

        ok_addr, _ = validate_address(self.address_edit.text(), del_key)
        if not ok_addr:
            self.eta_lbl.setStyleSheet("font-size: 12px; font-weight: 600; color: #94a3b8;")
            if del_key == "pickup":
                self.eta_lbl.setText("📍 Укажите город и пункт выдачи, чтобы рассчитать дату готовности заказа")
            else:
                self.eta_lbl.setText("📍 Введите адрес доставки, чтобы рассчитать дату и время прибытия")
        else:
            eta = utcnow() + timedelta(days=del_meta[3])
            window = "10:00–21:00" if del_key == "pickup" else "10:00–18:00"
            self.eta_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #10b981;")
            self.eta_lbl.setText(f"📅 Ожидаемое прибытие: {format_delivery_date(eta)} ({window})")

        if pay_key == "card":
            self.pay_hint_lbl.setText("✅ Онлайн-оплата картой · Сохраняются только последние 4 цифры (маскирование).")
            self.pay_btn.setText("Оплатить картой →")
        elif pay_meta[3] == "Оплачен":
            self.pay_hint_lbl.setText(f"✅ Статус после оформления: «Оплачен» ({pay_meta[2]}) · Заказ сразу уйдёт в сборку.")
            self.pay_btn.setText("Оплатить и оформить →")
        else:
            self.pay_hint_lbl.setText("💵 Статус после оформления: «Оплата при получении» · Оплатите курьеру при доставке.")
            self.pay_btn.setText("Подтвердить заказ →")

    def _show_error(self, msg: str) -> None:
        self.error_lbl.setText(msg)
        self.error_lbl.show()
        self.adjustSize()

    def _on_submit(self) -> None:
        self.error_lbl.hide()
        if len(self.name_edit.text().strip()) < 2:
            self._show_error("Укажите имя и фамилию получателя.")
            self.name_edit.setFocus()
            return

        ok_phone, _, phone_err = validate_phone(self.phone_edit.text())
        if not ok_phone:
            self._show_error(phone_err)
            self.phone_edit.setFocus()
            return

        del_key = str(self.delivery_combo.currentData() or "courier")
        ok_addr, addr_err = validate_address(self.address_edit.text(), del_key)
        if not ok_addr:
            self._show_error(addr_err)
            self.address_edit.setFocus()
            return

        pay_key = str(self.payment_combo.currentData() or "card")
        if pay_key == "card":
            ok_card, _, card_err = validate_card_details(
                self.card_number_edit.text(),
                self.card_expiry_edit.text(),
                self.card_cvv_edit.text(),
                self.card_holder_edit.text(),
            )
            if not ok_card:
                self._show_error(card_err)
                return

        self.accept()


class OrderConfirmationDialog(QDialog):
    """Чек подтверждения оплаты и детальный трекер доставки заказа."""

    def __init__(self, order: OrderDTO, just_created: bool = True, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Учебный заказ №{order.id} ({order.tracking_code}) — SmartPrice")
        self.setFixedWidth(520)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(12)

        # Статус оплаты и заголовок
        badge_row = QHBoxLayout()
        pay_badge = QLabel("✅ ОПЛАЧЕНО" if order.is_paid else "💵 ОПЛАТА ПРИ ПОЛУЧЕНИИ")
        pay_badge.setStyleSheet(
            "background-color: rgba(16, 185, 129, 0.16); color: #10b981; "
            "border: 1px solid #10b981; border-radius: 10px; padding: 4px 10px; "
            "font-size: 11px; font-weight: 800;"
            if order.is_paid
            else "background-color: rgba(245, 158, 11, 0.16); color: #f59e0b; "
            "border: 1px solid #f59e0b; border-radius: 10px; padding: 4px 10px; "
            "font-size: 11px; font-weight: 800;"
        )
        badge_row.addWidget(pay_badge)

        track_badge = QLabel(f"Трек: {order.tracking_code}")
        track_badge.setProperty("badge", "category")
        badge_row.addWidget(track_badge)
        badge_row.addStretch()
        lay.addLayout(badge_row)

        heading = QLabel(
            f"Спасибо! Заказ №{order.id} успешно оформлен"
            if just_created
            else f"Детали заказа №{order.id}"
        )
        heading.setProperty("h1", True)
        lay.addWidget(heading)

        # Карточка «Когда приедет»
        eta_card = QFrame()
        eta_card.setProperty("insightBox", True)
        e_lay = QVBoxLayout(eta_card)
        e_lay.setContentsMargins(16, 12, 16, 12)
        e_lay.setSpacing(5)

        eta_top = QHBoxLayout()
        eta_title = QLabel(f"📅 Приедет: {order.delivery_date_label}")
        eta_title.setStyleSheet("font-size: 14px; font-weight: 800; color: #10b981;")
        eta_top.addWidget(eta_title)
        eta_top.addStretch()
        eta_days = QLabel(order.days_remaining_label)
        eta_days.setProperty("badge", "best")
        eta_top.addWidget(eta_days)
        e_lay.addLayout(eta_top)

        details = QLabel(
            f"<b>Доставка:</b> {order.delivery_type}<br>"
            f"<b>Адрес:</b> {order.address}<br>"
            f"<b>Получатель:</b> {order.recipient_name} ({order.phone})<br>"
            f"<b>Оплата:</b> {order.payment_method} · <b>{format_price(order.total_amount)}</b> ({order.payment_status})"
        )
        details.setWordWrap(True)
        details.setStyleSheet("font-size: 12px;")
        e_lay.addWidget(details)
        lay.addWidget(eta_card)

        # Трекер этапов доставки
        track_card = QFrame()
        track_card.setProperty("card", True)
        t_lay = QVBoxLayout(track_card)
        t_lay.setContentsMargins(14, 10, 14, 10)
        t_lay.setSpacing(4)
        t_head = QLabel(f"Статус доставки: <b>{order.status}</b>")
        t_lay.addWidget(t_head)
        t_lay.addWidget(_build_delivery_tracker(order))
        lay.addWidget(track_card)

        # Состав заказа
        items_card = QFrame()
        items_card.setProperty("card", True)
        ic_lay = QVBoxLayout(items_card)
        ic_lay.setContentsMargins(14, 10, 14, 10)
        ic_lay.setSpacing(4)
        ic_lay.addWidget(QLabel("<b>Состав заказа:</b>"))
        for line in order.items_summary:
            it_lbl = QLabel(f"• {line}")
            it_lbl.setWordWrap(True)
            it_lbl.setStyleSheet("font-size: 12px;")
            ic_lay.addWidget(it_lbl)
        lay.addWidget(items_card)

        btns = QHBoxLayout()
        btns.addStretch()
        ok_btn = QPushButton("Перейти к моим заказам →" if just_created else "Закрыть")
        ok_btn.setProperty("primary", True)
        ok_btn.clicked.connect(self.accept)
        btns.addWidget(ok_btn)
        lay.addLayout(btns)


class CabinetPage(QWidget):
    savings_requested = Signal()
    go_catalog = Signal()
    user_changed = Signal(object)  # UserDTO | None
    cart_changed = Signal()
    alerts_changed = Signal()
    open_product = Signal(int)
    search_clicked = Signal(str)
    open_auth_requested = Signal(str)  # "login" | "register"

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.current_user: UserDTO | None = None
        self.all_products_by_id: dict[int, ProductDTO] = {}
        self._last_opt: CartOptimizationDTO | None = None
        self._latest_active_order: OrderDTO | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_auth_view())
        self.stack.addWidget(self._build_profile_view())
        root.addWidget(self.stack)

    def _build_auth_view(self) -> QWidget:
        wrap = QWidget()
        lay = QVBoxLayout(wrap)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = QFrame()
        card.setProperty("cardElevated", True)
        card.setFixedWidth(440)
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(28, 28, 28, 28)
        c_lay.setSpacing(14)

        logo_row = QHBoxLayout()
        logo_row.addStretch()
        logo_row.addWidget(BrandLogoWidget(50))
        logo_row.addStretch()
        c_lay.addLayout(logo_row)

        title = QLabel("Личный кабинет SmartPrice")
        title.setProperty("h1", True)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c_lay.addWidget(title)

        subtitle = QLabel(
            "Войдите в профиль или зарегистрируйтесь, чтобы сохранять корзину, "
            "избранное, заказы, отзывы и историю поисков в PostgreSQL."
        )
        subtitle.setProperty("muted", True)
        subtitle.setWordWrap(True)
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c_lay.addWidget(subtitle)

        login_btn = QPushButton("Войти в профиль →")
        login_btn.setProperty("primary", True)
        login_btn.setFixedHeight(42)
        login_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        login_btn.clicked.connect(lambda: self.open_auth_requested.emit("login"))
        c_lay.addWidget(login_btn)

        reg_btn = QPushButton("Создать новый аккаунт")
        reg_btn.setFixedHeight(40)
        reg_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reg_btn.clicked.connect(lambda: self.open_auth_requested.emit("register"))
        c_lay.addWidget(reg_btn)

        lay.addWidget(card)
        return wrap

    def _build_profile_view(self) -> QWidget:
        wrap = QWidget()
        lay = QVBoxLayout(wrap)
        lay.setSpacing(14)

        # Профиль
        profile_card = QFrame()
        profile_card.setProperty("card", True)
        p_lay = QHBoxLayout(profile_card)
        p_lay.setContentsMargins(18, 16, 18, 16)
        p_lay.setSpacing(16)

        self.profile_avatar = AvatarCircle("М", 52)
        p_lay.addWidget(self.profile_avatar)

        left_info = QVBoxLayout()
        left_info.setSpacing(3)
        self.profile_name_lbl = QLabel("Пользователь")
        self.profile_name_lbl._user_content = True
        self.profile_name_lbl.setProperty("h1", True)
        self.profile_meta_lbl = QLabel("")
        self.profile_meta_lbl.setProperty("muted", True)
        left_info.addWidget(self.profile_name_lbl)
        left_info.addWidget(self.profile_meta_lbl)
        p_lay.addLayout(left_info)
        p_lay.addStretch()

        switch_btn = QPushButton("Сменить аккаунт")
        switch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        switch_btn.clicked.connect(lambda: self.open_auth_requested.emit("login"))
        savings = QPushButton("Моя экономия")
        savings.clicked.connect(self.savings_requested)
        p_lay.addWidget(savings)
        p_lay.addWidget(switch_btn)

        logout_btn = QPushButton("Выйти")
        logout_btn.setProperty("ghost", True)
        logout_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        logout_btn.clicked.connect(self._do_logout)
        p_lay.addWidget(logout_btn)
        lay.addWidget(profile_card)

        # Корзина
        cart_card = QFrame()
        cart_card.setProperty("card", True)
        cc_lay = QVBoxLayout(cart_card)
        cc_lay.setContentsMargins(18, 16, 18, 16)
        cc_lay.setSpacing(10)

        cart_head = QHBoxLayout()
        cart_title = QLabel("Корзина покупок")
        cart_title.setProperty("h2", True)
        cart_head.addWidget(cart_title)
        cart_head.addStretch()

        self.cart_total_lbl = QLabel("Итого: 0 ₸")
        self.cart_total_lbl.setStyleSheet("font-weight: 800; font-size: 15px;")
        cart_head.addWidget(self.cart_total_lbl)

        self.checkout_btn = QPushButton("Оформить заказ →")
        self.checkout_btn.setProperty("primary", True)
        self.checkout_btn.clicked.connect(self._do_checkout)
        cart_head.addWidget(self.checkout_btn)

        self.clear_cart_btn = QPushButton("Очистить")
        self.clear_cart_btn.setProperty("ghost", True)
        self.clear_cart_btn.clicked.connect(self._clear_cart)
        cart_head.addWidget(self.clear_cart_btn)
        cc_lay.addLayout(cart_head)

        self.cart_table = QTableWidget(0, 5)
        self.cart_table.setHorizontalHeaderLabels(["Товар", "Магазин", "Кол-во", "Сумма", ""])
        self.cart_table.verticalHeader().setVisible(False)
        self.cart_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.cart_table.setAlternatingRowColors(True)
        self.cart_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.cart_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.cart_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.cart_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.cart_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.cart_table.setColumnWidth(4, 128)
        self.cart_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.cart_table.setMinimumHeight(150)
        cc_lay.addWidget(self.cart_table)
        self.empty_cart = QPushButton("Корзина пуста   ·   Перейти в каталог →")
        self.empty_cart.setProperty("ghost", True)
        self.empty_cart.clicked.connect(self.go_catalog)
        cc_lay.addWidget(self.empty_cart)

        # ── Оптимизатор корзины (2 сценария) ─────────────────────────────────
        self.optimizer_box = QFrame()
        self.optimizer_box.setProperty("insightBox", True)
        opt_root = QVBoxLayout(self.optimizer_box)
        opt_root.setContentsMargins(14, 10, 14, 10)
        opt_root.setSpacing(8)

        opt_header = QLabel("⚡ Оптимизатор корзины — сравнение стратегий покупки")
        opt_header.setStyleSheet("font-weight: 800; font-size: 13px;")
        opt_root.addWidget(opt_header)

        opt_cols = QHBoxLayout()
        opt_cols.setSpacing(12)

        # Сценарий 1: Абсолютный минимум (разные магазины)
        split_card = QFrame()
        split_card.setProperty("card", True)
        sp_lay = QHBoxLayout(split_card)
        sp_lay.setContentsMargins(12, 10, 12, 10)
        sp_lay.setSpacing(10)
        sp_info = QVBoxLayout()
        sp_info.setSpacing(2)
        sp_title = QLabel("Абсолютный минимум")
        sp_title.setStyleSheet("font-weight: 700; font-size: 12px;")
        self.opt_split_lbl = QLabel("")
        self.opt_split_lbl.setProperty("muted", True)
        self.opt_split_lbl.setWordWrap(True)
        self.opt_split_lbl.setStyleSheet("font-size: 11px;")
        sp_info.addWidget(sp_title)
        sp_info.addWidget(self.opt_split_lbl)
        sp_lay.addLayout(sp_info, 1)

        self.opt_split_btn = QPushButton("Применить")
        self.opt_split_btn.setProperty("primary", True)
        self.opt_split_btn.setFixedHeight(32)
        self.opt_split_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.opt_split_btn.clicked.connect(self._apply_split_optimization)
        sp_lay.addWidget(self.opt_split_btn)
        opt_cols.addWidget(split_card, 1)

        # Сценарий 2: Всё в одном магазине
        single_card = QFrame()
        single_card.setProperty("card", True)
        sg_lay = QHBoxLayout(single_card)
        sg_lay.setContentsMargins(12, 10, 12, 10)
        sg_lay.setSpacing(10)
        sg_info = QVBoxLayout()
        sg_info.setSpacing(2)
        sg_title = QLabel("Всё в одном магазине")
        sg_title.setStyleSheet("font-weight: 700; font-size: 12px;")
        self.opt_single_lbl = QLabel("")
        self.opt_single_lbl.setProperty("muted", True)
        self.opt_single_lbl.setWordWrap(True)
        self.opt_single_lbl.setStyleSheet("font-size: 11px;")
        sg_info.addWidget(sg_title)
        sg_info.addWidget(self.opt_single_lbl)
        sg_lay.addLayout(sg_info, 1)

        self.opt_single_btn = QPushButton("В 1 магазин")
        self.opt_single_btn.setProperty("ghost", True)
        self.opt_single_btn.setFixedHeight(32)
        self.opt_single_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.opt_single_btn.clicked.connect(self._apply_single_optimization)
        sg_lay.addWidget(self.opt_single_btn)
        opt_cols.addWidget(single_card, 1)

        opt_root.addLayout(opt_cols)
        self.optimizer_box.hide()
        cc_lay.addWidget(self.optimizer_box)

        # Плашка последнего активного (оплаченного) заказа — чтобы покупка не «пропадала»
        self.active_order_banner = QFrame()
        self.active_order_banner.setProperty("insightBox", True)
        ab_lay = QHBoxLayout(self.active_order_banner)
        ab_lay.setContentsMargins(14, 10, 14, 10)
        ab_lay.setSpacing(10)
        self.active_order_lbl = QLabel("")
        self.active_order_lbl.setWordWrap(True)
        self.active_order_lbl.setStyleSheet("font-size: 12px; font-weight: 600;")
        ab_lay.addWidget(self.active_order_lbl, 1)

        self.track_active_btn = QPushButton("Отследить →")
        self.track_active_btn.setProperty("primary", True)
        self.track_active_btn.setFixedHeight(30)
        self.track_active_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.track_active_btn.clicked.connect(self._open_latest_active_order)
        ab_lay.addWidget(self.track_active_btn)
        self.active_order_banner.hide()
        cc_lay.addWidget(self.active_order_banner)

        lay.addWidget(cart_card, 1)

        # Нижняя панель с вкладками: Отслеживание цен / Мои заказы / История поисков
        self.bottom_tabs = QTabWidget()

        # Вкладка 1: Отслеживание цен (Price Alerts)
        alerts_tab = QWidget()
        al_lay = QVBoxLayout(alerts_tab)
        al_lay.setContentsMargins(10, 10, 10, 10)
        al_lay.setSpacing(8)

        al_head = QHBoxLayout()
        al_hint = QLabel("Уведомим вас автоматически, как только цена опустится до целевой или ниже.")
        al_hint.setProperty("muted", True)
        al_head.addWidget(al_hint)
        al_head.addStretch()
        self.mark_read_btn = QPushButton("Отметить прочитанными")
        self.mark_read_btn.setProperty("ghost", True)
        self.mark_read_btn.setStyleSheet("padding: 4px 10px; font-size: 11px;")
        self.mark_read_btn.clicked.connect(self._mark_all_alerts_read)
        al_head.addWidget(self.mark_read_btn)
        al_lay.addLayout(al_head)

        self.alerts_table = QTableWidget(0, 5)
        self.alerts_table.setHorizontalHeaderLabels(["Товар", "Текущая мин.", "Целевая цена", "Статус", "Действия"])
        self.alerts_table.verticalHeader().setVisible(False)
        self.alerts_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.alerts_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.alerts_table.setAlternatingRowColors(True)
        ah = self.alerts_table.horizontalHeader()
        ah.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        ah.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        ah.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        ah.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        ah.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.alerts_table.setColumnWidth(4, 170)
        al_lay.addWidget(self.alerts_table)
        self.empty_alerts = QPushButton("Выберите товар в каталоге и нажмите «Следить за ценой» →")
        self.empty_alerts.clicked.connect(self.go_catalog)
        self.empty_alerts.setProperty("ghost", True)
        al_lay.addWidget(self.empty_alerts)
        self.bottom_tabs.addTab(alerts_tab, "🔔 Отслеживание цен")

        # Вкладка 2: Мои заказы (карточки с оплатой, датой доставки и трекером)
        orders_tab = QWidget()
        o_lay = QVBoxLayout(orders_tab)
        o_lay.setContentsMargins(8, 8, 8, 8)
        orders_scroll = QScrollArea()
        orders_scroll.setWidgetResizable(True)
        orders_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.orders_container = QWidget()
        self.orders_layout = QVBoxLayout(self.orders_container)
        self.orders_layout.setContentsMargins(2, 2, 2, 2)
        self.orders_layout.setSpacing(10)
        orders_scroll.setWidget(self.orders_container)
        o_lay.addWidget(orders_scroll)
        self.bottom_tabs.addTab(orders_tab, "📦 Мои заказы")

        # Вкладка 3: История поисков
        hist_tab = QWidget()
        h_lay = QVBoxLayout(hist_tab)
        h_lay.setContentsMargins(10, 10, 10, 10)
        h_head = QHBoxLayout()
        h_head.addStretch()
        clr_hist = QPushButton("Очистить историю")
        clr_hist.setProperty("ghost", True)
        clr_hist.setStyleSheet("padding: 4px 10px; font-size: 11px;")
        clr_hist.clicked.connect(self._clear_history)
        h_head.addWidget(clr_hist)
        h_lay.addLayout(h_head)
        self.history_list = QListWidget()
        self.history_list.itemClicked.connect(self._on_history_clicked)
        h_lay.addWidget(self.history_list)
        self.bottom_tabs.addTab(hist_tab, "История поисков")

        lay.addWidget(self.bottom_tabs, 1)
        return wrap

    def set_context(self, user: UserDTO | None, products: list[ProductDTO]) -> None:
        self.current_user = user
        self.all_products_by_id = {p.id: p for p in products}
        if not user:
            self.stack.setCurrentIndex(0)
            return

        self.stack.setCurrentIndex(1)
        self.profile_avatar.set_text((user.name[:1] or "U").upper())
        self.profile_name_lbl.setText(user.name)
        self.profile_meta_lbl.setText(
            f"{user.email}  ·  Роль: {user.role_label} ({user.role})  ·  С нами с {user.created_at.strftime('%d.%m.%Y')}"
        )
        self._refresh_user_data()

    def _refresh_user_data(self) -> None:
        if not self.current_user:
            return

        items = UserService.get_cart(self.current_user.id)
        opt = UserService.optimize_cart(self.current_user.id) if items else None
        self._last_opt = opt
        opt_by_item = {x.cart_item_id: x for x in opt.split_items} if opt else {}

        self.cart_table.setVisible(bool(items))
        self.empty_cart.setVisible(not items)
        self.cart_table.setRowCount(len(items))
        total = 0
        savings = 0
        for row, it in enumerate(items):
            self.cart_table.setRowHeight(row, 48)
            subtotal = it.price * it.quantity
            total += subtotal
            prod = self.all_products_by_id.get(it.product_id)
            if prod and prod.max_price:
                savings += max(0, prod.max_price - it.price) * it.quantity

            store_label = it.store_name
            opt_it = opt_by_item.get(it.id)
            if opt_it and opt_it.saving > 0:
                store_label = f"{it.store_name}  (дешевле в {opt_it.optimal_store_name}: −{format_price(opt_it.saving)})"

            self.cart_table.setItem(row, 0, QTableWidgetItem(it.product_name))
            self.cart_table.setItem(row, 1, QTableWidgetItem(store_label))
            qty_item = QTableWidgetItem(str(it.quantity))
            qty_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.cart_table.setItem(row, 2, qty_item)
            self.cart_table.setItem(row, 3, QTableWidgetItem(format_price(subtotal)))

            act_cell = QWidget()
            act_lay = QHBoxLayout(act_cell)
            act_lay.setContentsMargins(0, 0, 0, 0)
            act_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
            rm_btn = QPushButton("Удалить", act_cell)
            rm_btn.setProperty("danger", True)
            rm_btn.setFixedSize(90, 30)
            rm_btn.setStyleSheet("padding: 2px 10px; font-size: 12px; border-radius: 8px;")
            rm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            rm_btn.clicked.connect(lambda _=False, cid=it.id: self._remove_cart_item(cid))
            act_lay.addWidget(rm_btn)
            self.cart_table.setCellWidget(row, 4, act_cell)

        sav_txt = f"  ·  экономия {format_price(savings)}" if savings > 0 else ""
        self.cart_total_lbl.setText(f"Итого: {format_price(total)}{sav_txt}")
        self.checkout_btn.setEnabled(len(items) > 0)
        self.clear_cart_btn.setEnabled(len(items) > 0)

        # Обновление блока оптимизатора корзины
        if opt and items:
            self.optimizer_box.show()
            if opt.split_savings > 0:
                self.opt_split_lbl.setText(
                    f"<b>{format_price(opt.split_best_total)}</b> ({opt.split_stores_count} маг.) · "
                    f"экономия <b>{format_price(opt.split_savings)}</b> от текущей корзины"
                )
                self.opt_split_btn.setText("Оптимизировать")
                self.opt_split_btn.setEnabled(True)
            else:
                self.opt_split_lbl.setText(
                    f"<b>{format_price(opt.split_best_total)}</b> ({opt.split_stores_count} маг.) · "
                    f"✓ Уже выбраны лучшие цены"
                )
                self.opt_split_btn.setText("✓ Оптимально")
                self.opt_split_btn.setEnabled(False)

            if opt.best_single_store:
                bs = opt.best_single_store
                extra = bs.diff_vs_split
                extra_txt = (
                    f"+{format_price(extra)} к минимуму" if extra > 0 else "равен минимуму!"
                )
                already_same = (
                    opt.current_stores_count == 1
                    and all(i.store_id == bs.store_id for i in items)
                )
                self.opt_single_lbl.setText(
                    f"<b>{bs.store_name}</b>: <b>{format_price(bs.total_price)}</b> ({extra_txt})"
                )
                self.opt_single_btn.setText("✓ Уже здесь" if already_same else f"Всё в {bs.store_name}")
                self.opt_single_btn.setEnabled(not already_same)
            elif opt.single_store_options:
                best_part = opt.single_store_options[0]
                self.opt_single_lbl.setText(
                    f"Нет магазина со всеми товарами (макс. {best_part.store_name}: "
                    f"{best_part.covered_count} из {best_part.total_count})"
                )
                self.opt_single_btn.setText("Недоступно")
                self.opt_single_btn.setEnabled(False)
            else:
                self.opt_single_lbl.setText("Нет данных по магазинам.")
                self.opt_single_btn.setEnabled(False)
        else:
            self.optimizer_box.hide()

        # Обновление таблицы отслеживания цен (Price Alerts)
        alerts = UserService.get_price_alerts(self.current_user.id)
        triggered_cnt = sum(1 for a in alerts if a.is_triggered)
        unread_cnt = sum(1 for a in alerts if a.is_triggered and not a.notified)
        self.mark_read_btn.setVisible(unread_cnt > 0)
        self.bottom_tabs.setTabText(
            0,
            f"🔔 Отслеживание цен ({len(alerts)})" + (f" · 🔥{triggered_cnt}" if triggered_cnt else ""),
        )
        self.alerts_table.setVisible(bool(alerts))
        self.empty_alerts.setVisible(not alerts)
        self.alerts_table.setRowCount(len(alerts))
        for row, al in enumerate(alerts):
            self.alerts_table.setRowHeight(row, 44)
            self.alerts_table.setItem(row, 0, QTableWidgetItem(al.product_name))
            cur_txt = f"{format_price(al.current_min_price)} ({al.best_store_name})" if al.current_min_price else "—"
            self.alerts_table.setItem(row, 1, QTableWidgetItem(cur_txt))
            self.alerts_table.setItem(row, 2, QTableWidgetItem(f"≤ {format_price(al.target_price)}"))

            if al.is_triggered:
                st_text = "🔥 Цель достигнута!" if not al.notified else "✅ Достигнута"
            else:
                diff = (al.current_min_price - al.target_price) if al.current_min_price else 0
                st_text = f"Ожидание (−{format_price(diff)})" if diff > 0 else "Ожидание"
            self.alerts_table.setItem(row, 3, QTableWidgetItem(st_text))

            act = QWidget()
            al_row = QHBoxLayout(act)
            al_row.setContentsMargins(4, 4, 4, 4)
            al_row.setSpacing(6)
            open_btn = QPushButton("Открыть")
            open_btn.setProperty("ghost", True)
            open_btn.setStyleSheet("padding: 3px 8px; font-size: 11px;")
            open_btn.clicked.connect(lambda _=False, pid=al.product_id: self.open_product.emit(pid))
            al_row.addWidget(open_btn)

            del_btn = QPushButton("Удалить")
            del_btn.setProperty("danger", True)
            del_btn.setStyleSheet("padding: 3px 8px; font-size: 11px;")
            del_btn.clicked.connect(lambda _=False, aid=al.id: self._delete_alert(aid))
            al_row.addWidget(del_btn)
            self.alerts_table.setCellWidget(row, 4, act)

        # Обновление карточек заказов и плашки активного заказа
        orders = UserService.get_orders(self.current_user.id)
        active_orders = [o for o in orders if o.status != "Доставлен"]
        self._latest_active_order = active_orders[0] if active_orders else None

        if self._latest_active_order:
            ao = self._latest_active_order
            pay_ico = "✅ Оплачен" if ao.is_paid else "💵 Оплата при получении"
            self.active_order_lbl.setText(
                f"<b>{pay_ico} · Заказ №{ao.id} ({ao.tracking_code})</b> — "
                f"статус: <b>{ao.status}</b> · 📅 Приедет: <b>{ao.delivery_date_label}</b> ({ao.days_remaining_label})"
            )
            self.active_order_banner.show()
        else:
            self.active_order_banner.hide()

        self.bottom_tabs.setTabText(
            1,
            f"📦 Мои заказы ({len(orders)})" + (f" · в пути: {len(active_orders)}" if active_orders else ""),
        )
        self._render_order_cards(orders)

        self.history_list.clear()
        searches = UserService.get_search_history(self.current_user.id)
        if not searches:
            self.history_list.addItem("История поисков пуста.")
        else:
            for q, dt in searches:
                item = QListWidgetItem(f"⌕  {q}   ({dt.strftime('%d.%m %H:%M')})")
                item.setData(Qt.ItemDataRole.UserRole, q)
                self.history_list.addItem(item)

    def _do_logout(self) -> None:
        self.user_changed.emit(None)

    def _remove_cart_item(self, cart_item_id: int) -> None:
        if not self.current_user:
            return
        UserService.remove_from_cart(self.current_user.id, cart_item_id)
        self._refresh_user_data()
        self.cart_changed.emit()

    def _clear_cart(self) -> None:
        if not self.current_user:
            return
        UserService.clear_cart(self.current_user.id)
        self._refresh_user_data()
        self.cart_changed.emit()

    def _do_checkout(self) -> None:
        if not self.current_user:
            return
        items = UserService.get_cart(self.current_user.id)
        total = sum(i.price * i.quantity for i in items)
        items_cnt = sum(i.quantity for i in items)
        dlg = CheckoutDialog(self.current_user.name, total, items_count=items_cnt, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            order, msg = UserService.checkout(
                self.current_user.id,
                dlg.name_edit.text(),
                dlg.phone_edit.text(),
                dlg.address_edit.text(),
                payment_key=str(dlg.payment_combo.currentData() or "card"),
                delivery_key=str(dlg.delivery_combo.currentData() or "courier"),
                card_number=dlg.card_number_edit.text(),
                card_expiry=dlg.card_expiry_edit.text(),
                card_cvv=dlg.card_cvv_edit.text(),
                card_holder=dlg.card_holder_edit.text(),
            )
            if order:
                self._refresh_user_data()
                self.bottom_tabs.setCurrentIndex(1)  # Сразу показать вкладку «Мои заказы»
                self.cart_changed.emit()
                receipt = OrderConfirmationDialog(order, just_created=True, parent=self)
                receipt.exec()
            else:
                QMessageBox.warning(self, "Ошибка", msg)

    def _render_order_cards(self, orders: list[OrderDTO]) -> None:
        while self.orders_layout.count():
            item = self.orders_layout.takeAt(0)
            w = item.widget()
            if w:
                w.hide()
                w.deleteLater()

        if not orders:
            empty = QLabel("Заказов пока нет. Оформите покупку из корзины — здесь появится чек и отслеживание доставки.")
            empty.setProperty("muted", True)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setWordWrap(True)
            self.orders_layout.addWidget(empty)
            self.orders_layout.addStretch()
            return

        for order in orders:
            card = QFrame()
            card.setProperty("card", True)
            c_lay = QVBoxLayout(card)
            c_lay.setContentsMargins(14, 12, 14, 12)
            c_lay.setSpacing(6)

            # Верхняя строка: номер, дата оформления, трек, бейдж оплаты, сумма
            top = QHBoxLayout()
            top.setSpacing(8)
            created_str = order.created_at.strftime("%d.%m.%Y %H:%M")
            title = QLabel(f"<b>Заказ №{order.id}</b>  ·  {order.tracking_code}  ·  <span style='color:#94a3b8;font-size:11px'>от {created_str}</span>")
            title.setStyleSheet("font-size: 13px;")
            top.addWidget(title)

            pay_lbl = QLabel("✅ Оплачен" if order.is_paid else "💵 При получении")
            pay_lbl.setStyleSheet(
                "color: #10b981; font-weight: 800; font-size: 11px; "
                "background: rgba(16, 185, 129, 0.14); border-radius: 8px; padding: 2px 8px;"
                if order.is_paid
                else "color: #f59e0b; font-weight: 800; font-size: 11px; "
                "background: rgba(245, 158, 11, 0.14); border-radius: 8px; padding: 2px 8px;"
            )
            top.addWidget(pay_lbl)

            status_lbl = QLabel(order.status)
            status_lbl.setProperty("badge", "best" if order.status == "Доставлен" else "category")
            top.addWidget(status_lbl)

            top.addStretch()
            amt_lbl = QLabel(format_price(order.total_amount))
            amt_lbl.setProperty("priceAccent", True)
            amt_lbl.setStyleSheet("font-size: 14px; font-weight: 800;")
            top.addWidget(amt_lbl)
            c_lay.addLayout(top)

            # Когда приедет + доставка + адрес
            eta_line = QLabel(
                f"📅 <b>Когда приедет:</b> {order.delivery_date_label} "
                f"(<span style='color:#10b981; font-weight:700'>{order.days_remaining_label}</span>)  ·  "
                f"{order.delivery_type}  ·  {order.address}"
            )
            eta_line.setWordWrap(True)
            eta_line.setStyleSheet("font-size: 12px;")
            c_lay.addWidget(eta_line)

            # Трекер этапов доставки
            c_lay.addWidget(_build_delivery_tracker(order))

            # Состав заказа и кнопки
            foot = QHBoxLayout()
            foot.setSpacing(8)
            items_lbl = QLabel("Состав: " + ", ".join(order.items_summary))
            items_lbl.setProperty("muted", True)
            items_lbl.setWordWrap(True)
            items_lbl.setStyleSheet("font-size: 11px;")
            foot.addWidget(items_lbl, 1)

            if self.current_user and self.current_user.can_access_admin and order.stage_index < len(ORDER_STAGES) - 1:
                next_stage = ORDER_STAGES[order.stage_index + 1]
                adv_btn = QPushButton(f"Этап → {next_stage}")
                adv_btn.setProperty("ghost", True)
                adv_btn.setStyleSheet("padding: 4px 8px; font-size: 11px;")
                adv_btn.clicked.connect(
                    lambda _=False, oid=order.id, st=next_stage: self._advance_order_stage(oid, st)
                )
                foot.addWidget(adv_btn)

            receipt_btn = QPushButton("Чек и трекинг")
            receipt_btn.setProperty("ghost", True)
            receipt_btn.setStyleSheet("padding: 4px 10px; font-size: 11px;")
            receipt_btn.clicked.connect(lambda _=False, o=order: self._show_order_receipt(o))
            foot.addWidget(receipt_btn)
            c_lay.addLayout(foot)

            self.orders_layout.addWidget(card)

        self.orders_layout.addStretch()

    def _open_latest_active_order(self) -> None:
        if self._latest_active_order:
            self.bottom_tabs.setCurrentIndex(1)
            self._show_order_receipt(self._latest_active_order)

    def _show_order_receipt(self, order: OrderDTO) -> None:
        dlg = OrderConfirmationDialog(order, just_created=False, parent=self)
        dlg.exec()

    def _advance_order_stage(self, order_id: int, next_stage: str) -> None:
        ok, msg = UserService.advance_order_status(order_id, next_stage)
        if ok:
            self._refresh_user_data()
        else:
            QMessageBox.warning(self, "Ошибка", msg)

    def _clear_history(self) -> None:
        if not self.current_user:
            return
        UserService.clear_search_history(self.current_user.id)
        self._refresh_user_data()

    def _apply_split_optimization(self) -> None:
        if not self.current_user:
            return
        ok, msg = UserService.apply_cart_optimization(self.current_user.id, mode="split")
        if ok:
            self._refresh_user_data()
            self.cart_changed.emit()
            QMessageBox.information(self, "Оптимизатор корзины", msg)
        else:
            QMessageBox.warning(self, "Ошибка", msg)

    def _apply_single_optimization(self) -> None:
        if not self.current_user or not self._last_opt or not self._last_opt.best_single_store:
            return
        bs = self._last_opt.best_single_store
        ok, msg = UserService.apply_cart_optimization(
            self.current_user.id,
            mode="single",
            store_id=bs.store_id,
        )
        if ok:
            self._refresh_user_data()
            self.cart_changed.emit()
            QMessageBox.information(self, "Оптимизатор корзины", msg)
        else:
            QMessageBox.warning(self, "Ошибка", msg)

    def _delete_alert(self, alert_id: int) -> None:
        if not self.current_user:
            return
        UserService.delete_price_alert(self.current_user.id, alert_id)
        self._refresh_user_data()
        self.alerts_changed.emit()

    def _mark_all_alerts_read(self) -> None:
        if not self.current_user:
            return
        UserService.mark_alerts_notified(self.current_user.id)
        self._refresh_user_data()
        self.alerts_changed.emit()

    def _on_history_clicked(self, item: QListWidgetItem) -> None:
        q = item.data(Qt.ItemDataRole.UserRole)
        if q:
            self.search_clicked.emit(str(q))
