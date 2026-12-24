"""Подтверждение добавления товара поверх открытой карточки."""
from PySide6.QtCore import Qt, QEasingCurve, QPropertyAnimation, QPoint
from PySide6.QtWidgets import QDialog, QFrame, QLabel, QPushButton, QHBoxLayout, QVBoxLayout

from services.catalog_service import format_price
from ui.theme import get_palette
from ui.widgets.product_card import render_product_pixmap


class CartPopup(QDialog):
    def __init__(self, parent, product, item=None, *, guest=False, error=""):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Корзина SmartPrice")
        pal = get_palette(parent.theme)
        self.panel = QFrame(self)
        self.panel.setObjectName("CartPanel")
        self.panel.setStyleSheet(
            f"QFrame#CartPanel {{background:{pal['card']};border-radius:22px;border:1px solid {pal['border_strong']};}}")
        self.panel.setFixedWidth(440)
        layout = QVBoxLayout(self.panel)
        layout.setContentsMargins(24, 22, 24, 24)
        layout.setSpacing(16)
        header = QHBoxLayout()
        icon = QLabel("✓" if item else ("i" if guest else "!"))
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setFixedSize(40, 40)
        bg, fg = ("success_soft", "success") if item else ("accent_soft", "accent")
        icon.setStyleSheet(f"background:{pal[bg]}; color:{pal[fg]}; border-radius:20px; font-size:22px; font-weight:700;")
        header.addWidget(icon)
        heading = QLabel("Товар в корзине" if item else ("Войдите в аккаунт" if guest else "Не удалось добавить"))
        heading.setProperty("h1", True)
        header.addWidget(heading, 1)
        close = QPushButton("×")
        close.setAccessibleName("Закрыть")
        close.setFixedSize(32, 32)
        close.setStyleSheet("padding:0; font-size:21px; border-radius:16px;")
        close.clicked.connect(self.reject)
        header.addWidget(close)
        layout.addLayout(header)
        row = QHBoxLayout()
        row.setSpacing(16)
        photo = QLabel()
        photo.setStyleSheet("background:white;border-radius:13px;")
        photo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        photo.setFixedSize(96, 96)
        photo.setPixmap(render_product_pixmap(product, 88, 80))
        row.addWidget(photo)
        info = QVBoxLayout()
        info.setSpacing(4)
        name = QLabel(product.name)
        name.setTextFormat(Qt.TextFormat.PlainText)
        name.setWordWrap(True)
        name.setStyleSheet("font-weight:700;font-size:16px")
        info.addWidget(name)
        text = (f"{item.store_name}   ·   {item.quantity} шт. × {format_price(item.price)}"
                if item else ("Войдите, чтобы сохранить товар в корзине." if guest else error))
        details = QLabel(text)
        details.setTextFormat(Qt.TextFormat.PlainText)
        details.setWordWrap(True)
        details.setProperty("muted", True)
        info.addWidget(details)
        if item:
            price = QLabel(format_price(item.quantity * item.price))
            price.setProperty("priceAccent", True)
            info.addWidget(price)
        row.addLayout(info, 1)
        layout.addLayout(row)
        actions = QHBoxLayout()
        cancel = QPushButton("Продолжить выбор")
        cancel.setProperty("ghost", True)
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.action = QPushButton("В корзину  →" if item else "Войти")
        self.action.setProperty("primary", True)
        self.action.setDefault(True)
        self.action.clicked.connect(self.accept)
        if item or guest:
            actions.addWidget(self.action, 1)
        else:
            self.action.hide()
        layout.addLayout(actions)
        for button in self.panel.findChildren(QPushButton):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setAutoDefault(False)

    def showEvent(self, event):
        super().showEvent(event)
        parent = self.parentWidget()
        self.resize(parent.size())
        self.move(parent.mapToGlobal(QPoint()))
        self.panel.adjustSize()
        center = self.rect().center() - self.panel.rect().center()
        self.slide = QPropertyAnimation(self.panel, b"pos", self)
        self.slide.setStartValue(center + QPoint(0, 32))
        self.slide.setEndValue(center)
        self.slide.setDuration(250)
        self.slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.slide.start()

    def paintEvent(self, event):
        from PySide6.QtGui import QColor, QPainter
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(8, 5, 21, 164))
        painter.end()

    def mousePressEvent(self, event):
        if not self.panel.geometry().contains(event.position().toPoint()):
            self.reject()
        else:
            super().mousePressEvent(event)
