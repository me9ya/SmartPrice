"""Дополнительные разделы товара. Все действия происходят внутри карточки."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QWidget, QLabel, QPushButton, QSpinBox, QComboBox,
    QVBoxLayout, QHBoxLayout, QScrollArea, QLineEdit, QSlider)

from config import ASSETS_DIR
from services.photos import gallery_paths
from ui.i18n import localized
from services.catalog_service import CatalogService, format_price
from services.shopping import check_discount, outlook, similar, coverage
from services.user_service import UserService
from ui.widgets.product_card import render_product_pixmap


class Gallery(QWidget):
    def __init__(self, product):
        super().__init__()
        self.product = product
        self.paths = gallery_paths(product)
        self.index = 0
        layout = QVBoxLayout(self)
        self.scroll = QScrollArea()
        self.image = QLabel()
        self.scroll.setWidget(self.image)
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.scroll)
        row = QHBoxLayout()
        self.caption = QLabel()
        for text, direction in (("←", -1), ("→", 1)):
            btn = QPushButton(text)
            btn.setEnabled(len(self.paths)>1)
            btn.clicked.connect(lambda _, d=direction: self.display(d))
            row.addWidget(btn)
        row.addWidget(self.caption, 1)
        row.addWidget(QLabel("Масштаб"))
        self.zoom = QSlider(Qt.Orientation.Horizontal)
        self.zoom.setRange(100, 350)
        self.zoom.setValue(100)
        self.zoom.valueChanged.connect(self.fit)
        row.addWidget(self.zoom)
        layout.addLayout(row)
        self.source = QPixmap()

    def showEvent(self, event):
        super().showEvent(event)
        self.display(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()

    def display(self, step):
        self.index = (self.index + step) % max(1, len(self.paths))
        self.source = QPixmap(str(self.paths[self.index])) if self.paths else QPixmap()
        if self.source.isNull():
            self.source = render_product_pixmap(self.product, 640, 430)
            self.caption.setText("Иллюстрация категории")
        elif self.paths[self.index].name in {"Смартфон-Demo-One.png", "Смартфон-Demo-Plus.png"}:
            self.caption.setText("Иллюстрация · демо-модель")
        else:
            series = self.paths[self.index].parent == ASSETS_DIR / "gallery"
            self.caption.setText(f"{self.index+1} / {len(self.paths)}" + ("   ·   Серия устройства · " + ("Xiaomi" if self.paths[self.index].suffix != ".jpg" or self.paths[self.index].name.startswith(("xiaomi", "poco", "redmi")) else "Apple Newsroom") if series else ""))
        self.fit()

    def fit(self):
        if self.source.isNull():
            return
        size = self.scroll.viewport().size() * (self.zoom.value()/100)
        self.image.setPixmap(self.source.scaled(size, Qt.AspectRatioMode.KeepAspectRatio,
                                                    Qt.TransformationMode.SmoothTransformation))
        self.image.adjustSize()


class Buying(QScrollArea):
    related = Signal(int)

    def __init__(self, p, products, profile):
        super().__init__()
        self.setWidgetResizable(True)
        content = QWidget()
        self.setWidget(content)
        layout = QVBoxLayout(content)
        layout.setSpacing(12)
        self.product = p
        self.profile = profile
        if p.offers:
            self.store = QComboBox()
            for offer in p.offers:
                self.store.addItem(f"{offer.store_name}   ·   {format_price(offer.price)}")
            layout.addWidget(self.store)
            self.delivery = self.label(layout)
            self.heading(layout, "Рассрочка без процентов и комиссий")
            controls = QHBoxLayout()
            self.deposit = QSpinBox()
            self.deposit.setGroupSeparatorShown(True)
            self.deposit.setSingleStep(10000)
            self.months = QComboBox()
            self.months.addItems(["3", "6", "12", "18", "24", "36"])
            self.months.setCurrentText("12")
            controls.addWidget(QLabel("Первый взнос, ₸"))
            controls.addWidget(self.deposit)
            controls.addWidget(QLabel("Месяцев"))
            controls.addWidget(self.months)
            self.payment = QLabel()
            controls.addWidget(self.payment, 1)
            layout.addLayout(controls)
            self.deposit.valueChanged.connect(self.calculate)
            self.months.currentIndexChanged.connect(self.calculate)
            self.heading(layout, "Проверка скидки по ценам магазина")
            self.discount = self.label(layout)
            self.store.currentIndexChanged.connect(self.update_store)
            self.update_store()
            self.heading(layout, "Покупать сейчас или подождать?")
            self.label(layout, outlook(p.min_price, CatalogService.get_price_history_daily(p.id, 30)))
        if profile is not None:
            self.heading(layout, "Сохранить в список")
            controls = QHBoxLayout()
            self.list_name = QComboBox()
            self.list_name.setEditable(True)
            self.list_name.lineEdit().setMaxLength(48)
            self.list_name.addItems(list(profile.lists) or [localized("Хочу купить")])
            controls.addWidget(self.list_name, 1)
            add = QPushButton("Сохранить")
            add.clicked.connect(self.save)
            controls.addWidget(add)
            self.status = QLabel()
            controls.addWidget(self.status)
            layout.addLayout(controls)
        self.heading(layout, "Сильные стороны и ограничения")
        self.analysis = self.label(layout)
        self.products = products
        self.refresh_analysis()
        self.heading(layout, "Похожие модели и более дешёвые аналоги")
        options = similar(p, products, True)[:2]
        options += [other for other in similar(p, products) if other not in options][:2]
        if not options:
            self.label(layout, "Похожих предложений пока нет.")
        for other in options:
            gap = (p.min_price or 0) - other.min_price
            note = "дешевле на " + format_price(gap) if gap > 0 else "похожая модель"
            btn = QPushButton(f"{other.name}   ·   {format_price(other.min_price)}   ·   {note}   →")
            btn.clicked.connect(lambda _, pid=other.id: self.related.emit(pid))
            layout.addWidget(btn)
            diff = [f"{key} — {value} вместо {p.specs[key]}" for key, value in other.specs.items()
                    if key in p.specs and value != p.specs[key]]
            self.label(layout, "   ·   ".join(diff[:3]) or "Основные параметры совпадают.")
        layout.addStretch()

    @staticmethod
    def label(layout, text=""):
        label = QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        layout.addWidget(label)
        return label

    def heading(self, layout, text):
        self.label(layout, text).setProperty("h2", True)

    def save(self):
        name = self.list_name.currentText().strip()
        if not name:
            self.status.setText("Введите название")
            return
        items = self.profile.lists.setdefault(name, [])
        if self.product.id not in items:
            items.append(self.product.id)
            self.profile.save()
        self.status.setText("В списке")

    def update_store(self):
        o = self.product.offers[self.store.currentIndex()]
        cities, label = coverage(o)
        self.delivery.setText(" · ".join(filter(None, [", ".join(cities), label])))
        self.deposit.setMaximum(o.price)
        self.calculate()
        self.discount.setText(check_discount(o, CatalogService.get_price_history_daily(self.product.id, 30, o.store_id)))

    def calculate(self):
        price = self.product.offers[self.store.currentIndex()].price
        months = int(self.months.currentText())
        payment, remainder = divmod(price-self.deposit.value(), months)
        self.payment.setText(f"{format_price(payment)} / мес.   ·   Последний {format_price(payment+remainder)}")

    def refresh_analysis(self):
        from services.shopping import tradeoffs
        self.analysis.setText(tradeoffs(self.product, self.products, UserService.get_product_reviews(self.product.id)))
