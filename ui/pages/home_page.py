"""Стартовая страница с анимированной витриной и предложениями из каталога."""
from math import sin, cos

from PySide6.QtCore import Qt, QTimer, QElapsedTimer, QPointF, QRectF, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QLinearGradient, QRadialGradient, QPen, QPixmap
from PySide6.QtWidgets import QWidget, QSizePolicy, QLabel, QPushButton, QVBoxLayout, QHBoxLayout

from config import ASSETS_DIR
from services.catalog_service import format_price
from ui.icons import line_icon
from ui.i18n import active, localized
from ui.widgets.product_card import render_product_pixmap, device_art


class Welcome(QWidget):
    phrases = ("Сравнивайте цены", "Следите за скидками", "Выбирайте выгодно")

    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(236)
        self.setMaximumHeight(390)
        self.art = QPixmap(str(ASSETS_DIR / "headphones.png")).scaledToWidth(
            700, Qt.TransformationMode.SmoothTransformation)
        self.icons = [line_icon(name, "#ffffff").pixmap(26, 26) for name in ("bell", "favorites", "compare")]
        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self.update)
        self.paused = False
        self.time = 0.0
        self.greeting = "Добро пожаловать!"
        self.metrics = ""
        self.catalog = QPushButton("Открыть каталог   →", self)
        self.assistant = QPushButton("Подобрать с ИИ", self)
        self.assistant.setIcon(line_icon("ai", "#ffffff"))
        for btn, color, hover, text in [(self.catalog, "white", "#efe9ff", "#4c219b"),
                                         (self.assistant, "#50319a", "#6746bd", "white")]:
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(f"""
                QPushButton {{background:{color};color:{text};font-size:14px;font-weight:700;
                    border:1px solid #a991e9;border-radius:13px;padding:11px 17px;}}
                QPushButton:hover {{background:{hover};}}
                QPushButton:focus {{border:2px solid #6ff7da;}}
            """)
            btn.adjustSize()
        self.pause = QPushButton(self)
        self.pause.setIcon(line_icon("pause", "#ffffff"))
        self.pause.setFixedSize(32, 32)
        self.pause.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pause.setToolTip("Приостановить анимацию")
        self.pause.setStyleSheet("QPushButton{color:white;background:rgba(24,12,64,110);border-radius:16px;padding:0} QPushButton:hover{background:#45267d}")
        self.pause.clicked.connect(self.toggle_motion)

    def toggle_motion(self):
        self.paused = not self.paused
        if self.paused:
            self.time = int(self.time / 4) * 4 + 1
            self.timer.stop()
        else:
            self.clock.restart()
            self.timer.start()
        self.pause.setIcon(line_icon("play" if self.paused else "pause", "#ffffff"))
        self.pause.setToolTip("Продолжить анимацию" if self.paused else "Приостановить анимацию")
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        if not self.paused:
            self.time = 0
            self.clock.start()
            self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        x = int(self.width() * .048)
        y = self.height() // 2 + 46
        self.catalog.move(x, y)
        self.assistant.move(x + self.catalog.width() + 12, y)
        self.pause.move(self.width() - 48, self.height() - 48)

    def paintEvent(self, event):
        if self.timer.isActive():
            self.time += self.clock.restart() / 1000
        t = self.time
        w, h = self.width(), self.height()
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        clip = QPainterPath()
        clip.addRoundedRect(0, 0, w, h, 25, 25)
        p.setClipPath(clip)
        bg = QLinearGradient(0, 0, w, h)
        for stop, c in [(0, "#191637"), (.46, "#34216d"), (1, "#7851e9")]:
            bg.setColorAt(stop, QColor(c))
        p.fillRect(self.rect(), bg)
        cx, cy = w * .78, h * .5
        size = min(h * .90, w * .32)
        glow = QRadialGradient(QPointF(cx, cy), size * .94)
        glow.setColorAt(0, QColor("#dba7ff"))
        glow.setColorAt(1, QColor(142, 86, 255, 0))
        p.fillRect(self.rect(), glow)
        p.save()
        p.translate(cx, cy)
        p.rotate(-22)
        for r in (.65, .81, 1.03):
            p.setPen(QPen(QColor(235, 221, 255, 48), 1))
            p.drawEllipse(QPointF(), size * r, size * r * .55)
            angle = r * 10 + t * .36
            p.setBrush(QColor("#bafdf4"))
            p.drawEllipse(QPointF(size*r*cos(angle), size*r*.55*sin(angle)), 3, 3)
            p.setBrush(Qt.BrushStyle.NoBrush)
        p.restore()
        p.save()
        p.translate(cx, cy + 7 * sin(t * 1.6))
        p.rotate(3 * sin(t * 1.3))
        p.drawPixmap(QRectF(-size/2, -size/2, size, size), self.art, QRectF(self.art.rect()))
        p.restore()
        for i, (u, v) in enumerate([(-.54, -.31), (.52, -.18), (-.46, .32)]):
            x, y = cx + size*u, cy + size*v + 7*sin(t*1.7 + i*2)
            p.setPen(QPen(QColor(255,255,255,95), 1))
            p.setBrush(QColor(62, 37, 132, 178))
            p.drawRoundedRect(QRectF(x-24,y-24,48,48), 16, 16)
            p.drawPixmap(int(x-13), int(y-13), self.icons[i])

        left, mid = int(w * .048), h // 2
        def line(value, y, pixels, color, bold=False):
            f = self.font()
            f.setPixelSize(pixels)
            f.setBold(bold)
            p.setFont(f)
            p.setPen(QColor(color))
            p.drawText(left, mid + y, value)

        line(self.greeting.replace("Добро пожаловать!", "Қош келдіңіз!").replace("Здравствуйте,", "Сәлеметсіз бе,") if active() else self.greeting, -72, 15, "#c8b8ff", True)
        phase = t % 4
        alpha = min(1, (4-phase)*2.5, phase*2.5 if t >= 4 else 1)
        p.setOpacity(alpha)
        phrases = ("Бағаларды салыстырыңыз", "Жеңілдікті бақылаңыз", "Тиімдісін таңдаңыз") if active() else self.phrases
        line(phrases[int(t/4) % len(phrases)], -20 + int(12*(1-alpha)),
             min(48, int(w*(.035 if active() else .041))), "#ffffff", True)
        p.setOpacity(1)
        line(localized(self.metrics), 15, 15, "#e2dcff")
        p.end()


class OfferImage(QLabel):
    def set_product(self, product):
        self.source = render_product_pixmap(product, 300, 180)
        self._fit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def _fit(self):
        if hasattr(self, "source"):
            self.setPixmap(self.source.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                              Qt.TransformationMode.SmoothTransformation))


class HomePage(QWidget):
    navigate = Signal(str)
    open_product = Signal(int)
    deals_requested = Signal()
    discover = Signal(int)
    category_requested = Signal(str)

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(13)
        self.hero = Welcome()
        self.hero.catalog.clicked.connect(lambda: self.navigate.emit("catalog"))
        self.hero.assistant.clicked.connect(lambda: self.navigate.emit("ai"))
        layout.addWidget(self.hero, 3)
        shortcuts = QHBoxLayout()
        shortcuts.setSpacing(10)
        self.shortcuts = {}
        for key, label, cell in [
            ("smartphones", "Смартфоны", 0), ("laptops", "Ноутбуки", 4),
            ("tablets", "Планшеты", 7), ("audio", "Аудио", 11),
            ("wearables", "Часы", 14), ("gaming", "Консоли", 12),
        ]:
            button = QPushButton()
            button.setProperty("homeOffer", True)
            button.setFixedHeight(68)
            button.setAccessibleName(label)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            content = QHBoxLayout(button)
            content.setContentsMargins(10, 6, 10, 6)
            content.setSpacing(9)
            thumb = QLabel()
            thumb.setFixedSize(46, 46)
            thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb.setStyleSheet("background:white;border-radius:11px")
            thumb.setPixmap(device_art(cell).scaledToWidth(42, Qt.TransformationMode.SmoothTransformation))
            text = QLabel(label)
            text.setStyleSheet("font-size:13px;font-weight:600")
            for child in (thumb, text):
                child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                content.addWidget(child)
            button.clicked.connect(lambda checked=False, k=key: self.category_requested.emit(k))
            self.shortcuts[key] = button
            shortcuts.addWidget(button, 1)
        layout.addLayout(shortcuts)
        head = QHBoxLayout()
        self.offer_title = title = QLabel("Выгодные предложения")
        title.setProperty("h1", True)
        head.addWidget(title)
        head.addStretch()
        for tab, label in [(0, "Подобрать"), (2, "Для вас"), (3, "История")]:
            shortcut = QPushButton(label)
            shortcut.setProperty("ghost", True)
            shortcut.clicked.connect(lambda _, i=tab: self.discover.emit(i))
            head.addWidget(shortcut)
        more = QPushButton("Топ-10   →")
        more.setProperty("ghost", True)
        more.setCursor(Qt.CursorShape.PointingHandCursor)
        more.clicked.connect(self.deals_requested)
        head.addWidget(more)
        layout.addLayout(head)
        row = QHBoxLayout()
        row.setSpacing(14)
        self.cards = []
        for _ in range(3):
            card = QPushButton()
            card.setProperty("homeOffer", True)
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            card.setMinimumHeight(194)
            card.setMaximumHeight(290)
            content = QVBoxLayout(card)
            content.setContentsMargins(12, 12, 12, 12)
            content.setSpacing(5)
            image = OfferImage()
            image.setAlignment(Qt.AlignmentFlag.AlignCenter)
            image.setMinimumHeight(80)
            image.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
            image.setStyleSheet("background:white;border-radius:12px;")
            content.addWidget(image, 1)
            name = QLabel()
            name._user_content = True
            name.setTextFormat(Qt.TextFormat.PlainText)
            name.setStyleSheet("font-size:15px;font-weight:650")
            content.addWidget(name)
            price = QLabel()
            price.setStyleSheet("font-size:21px;font-weight:750")
            prices = QHBoxLayout()
            prices.addWidget(price)
            prices.addStretch()
            saving = QLabel()
            saving.setProperty("badge", "savings")
            prices.addWidget(saving)
            content.addLayout(prices)
            store = QLabel()
            store.setTextFormat(Qt.TextFormat.PlainText)
            store.setProperty("muted", True)
            store.setStyleSheet("font-size:12px")
            content.addWidget(store)
            for label in (image, name, price, saving, store):
                label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                label.setMinimumWidth(1)
            card.clicked.connect(lambda checked=False, c=card: self.open_product.emit(c.product_id))
            self.cards.append((card, image, name, price, saving, store))
            row.addWidget(card, 1)
        self.empty = QLabel("Пока нет предложений для сравнения.")
        row.addWidget(self.empty)
        layout.addLayout(row, 2)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.shortcuts["gaming"].setVisible(self.width() >= 1030)
        self.shortcuts["wearables"].setVisible(self.width() >= 880)

    def set_data(self, user, products, personal=None):
        first = user.name.strip().split() if user else []
        self.hero.greeting = f"Здравствуйте, {first[0][:24]}!" if first else "Добро пожаловать!"
        stores = {offer.store_id for product in products for offer in product.offers}
        total = sum(len(product.offers) for product in products)
        self.hero.metrics = f"Товаров  {len(products)}     ·     Магазинов  {len(stores)}     ·     Предложений  {total}"
        self.hero.update()
        offers = sorted((p for p in products if p.savings > 0), key=lambda p: -p.savings)[:3]
        if personal:
            offers = personal[:3]
        self.offer_title.setText("Рекомендации" if personal else "Выгодные предложения")
        self.empty.setVisible(not offers)
        for i, (card, image, name, price, saving, store) in enumerate(self.cards):
            card.setVisible(i < len(offers))
            if i >= len(offers):
                continue
            product = offers[i]
            card.product_id = product.id
            card.setAccessibleName(product.name)
            card.setAccessibleDescription(product.name + " · Открыть предложения")
            image.set_product(product)
            saving.setText("↓ " + format_price(product.savings))
            saving.setAccessibleDescription("Разница между самой высокой и самой низкой ценой")
            name.setText(product.name)
            price.setText("от " + format_price(product.min_price))
            store.setText(f"{product.best_store_name}   ·   Предложений  {product.offers_count}")
