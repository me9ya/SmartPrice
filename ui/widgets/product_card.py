"""Премиальные карточки товаров с плавным зумом фото и быстрыми действиями."""

from __future__ import annotations

from functools import lru_cache

from config import ASSETS_DIR
from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QRectF,
    Qt,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QImageReader,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from services.catalog_service import ProductDTO, format_price
from services.photos import photos
from ui.icons import line_icon


def _draw_category_silhouette(painter: QPainter, category_key: str, w: int, h: int) -> None:
    """Рисует аккуратный минималистичный векторный силуэт устройства по центру."""
    cx, cy = w / 2.0, h / 2.0 - 4
    dark_body = QColor(15, 23, 42, 225)
    screen_fill = QColor(255, 255, 255, 232)
    subtle_stroke = QColor(255, 255, 255, 78)

    painter.save()
    painter.setPen(QPen(subtle_stroke, 1.2))

    if category_key == "mice":
        painter.setBrush(dark_body)
        painter.drawRoundedRect(QRectF(cx - 28, cy - 44, 56, 88), 26, 26)
        painter.setBrush(screen_fill)
        painter.drawRoundedRect(QRectF(cx - 3, cy - 31, 6, 16), 3, 3)
        painter.drawLine(QPointF(cx, cy-44), QPointF(cx, cy-12))

    elif category_key == "smartphones":
        body = QRectF(cx - 24, cy - 42, 48, 84)
        painter.setBrush(dark_body)
        painter.drawRoundedRect(body, 10, 10)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(screen_fill)
        painter.drawRoundedRect(body.adjusted(4, 5, -4, -5), 7, 7)
        painter.setBrush(QColor(15, 23, 42, 180))
        painter.drawRoundedRect(QRectF(cx - 8, cy - 34, 16, 4), 2, 2)

    elif category_key == "laptops":
        lid = QRectF(cx - 42, cy - 32, 84, 52)
        painter.setBrush(dark_body)
        painter.drawRoundedRect(lid, 6, 6)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(screen_fill)
        painter.drawRoundedRect(lid.adjusted(5, 5, -5, -5), 3, 3)
        base = QPainterPath()
        base.moveTo(cx - 54, cy + 22)
        base.lineTo(cx + 54, cy + 22)
        base.lineTo(cx + 48, cy + 31)
        base.lineTo(cx - 48, cy + 31)
        base.closeSubpath()
        painter.setBrush(QColor(226, 232, 240, 235))
        painter.drawPath(base)

    elif category_key == "tablets":
        body = QRectF(cx - 46, cy - 32, 92, 64)
        painter.setBrush(dark_body)
        painter.drawRoundedRect(body, 9, 9)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(screen_fill)
        painter.drawRoundedRect(body.adjusted(5, 5, -5, -5), 5, 5)

    elif category_key in ("tv", "monitors"):
        frame = QRectF(cx - 50, cy - 34, 100, 58)
        painter.setBrush(dark_body)
        painter.drawRoundedRect(frame, 6, 6)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(screen_fill)
        painter.drawRoundedRect(frame.adjusted(4, 4, -4, -4), 3, 3)
        painter.setBrush(QColor(226, 232, 240, 220))
        painter.drawRect(QRectF(cx - 5, cy + 24, 10, 10))
        painter.drawRoundedRect(QRectF(cx - 24, cy + 33, 48, 5), 2.5, 2.5)

    elif category_key == "audio":
        painter.setPen(QPen(QColor(255, 255, 255, 235), 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(QRectF(cx - 32, cy - 34, 64, 64), 0, 180 * 16)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(dark_body)
        painter.drawRoundedRect(QRectF(cx - 38, cy - 4, 16, 34), 8, 8)
        painter.drawRoundedRect(QRectF(cx + 22, cy - 4, 16, 34), 8, 8)
        painter.setBrush(screen_fill)
        painter.drawRoundedRect(QRectF(cx - 34, cy + 2, 7, 22), 3.5, 3.5)
        painter.drawRoundedRect(QRectF(cx + 27, cy + 2, 7, 22), 3.5, 3.5)

    elif category_key == "wearables":
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(15, 23, 42, 185))
        painter.drawRoundedRect(QRectF(cx - 14, cy - 44, 28, 88), 10, 10)
        painter.setBrush(dark_body)
        painter.setPen(QPen(subtle_stroke, 1.2))
        painter.drawRoundedRect(QRectF(cx - 23, cy - 26, 46, 52), 14, 14)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(screen_fill)
        painter.drawRoundedRect(QRectF(cx - 17, cy - 20, 34, 40), 10, 10)

    elif category_key == "gaming":
        painter.setBrush(dark_body)
        painter.drawRoundedRect(QRectF(cx - 46, cy - 18, 92, 38), 19, 19)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(screen_fill)
        painter.drawRoundedRect(QRectF(cx - 30, cy - 3, 18, 6), 3, 3)
        painter.drawRoundedRect(QRectF(cx - 24, cy - 9, 6, 18), 3, 3)
        painter.drawEllipse(QPointF(cx + 20, cy - 5), 4, 4)
        painter.drawEllipse(QPointF(cx + 30, cy + 3), 4, 4)

    elif category_key == "camera":
        painter.setBrush(dark_body)
        painter.drawRoundedRect(QRectF(cx - 44, cy - 22, 88, 52), 11, 11)
        painter.drawRoundedRect(QRectF(cx - 26, cy - 32, 26, 14), 5, 5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(screen_fill)
        painter.drawEllipse(QPointF(cx + 2, cy + 4), 19, 19)
        painter.setBrush(dark_body)
        painter.drawEllipse(QPointF(cx + 2, cy + 4), 12, 12)
        painter.setBrush(QColor(255, 255, 255, 160))
        painter.drawEllipse(QPointF(cx - 2, cy), 4, 4)

    elif category_key == "home":
        painter.setBrush(dark_body)
        painter.drawEllipse(QPointF(cx, cy + 2), 34, 34)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(screen_fill)
        painter.drawEllipse(QPointF(cx, cy + 2), 23, 23)
        painter.setBrush(dark_body)
        painter.drawEllipse(QPointF(cx, cy + 2), 10, 10)

    else:
        painter.setBrush(dark_body)
        painter.drawRoundedRect(QRectF(cx - 32, cy - 26, 64, 52), 10, 10)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(screen_fill)
        painter.drawRoundedRect(QRectF(cx - 18, cy - 8, 36, 16), 5, 5)

    painter.restore()


@lru_cache(maxsize=2)
def _sheet(name: str) -> QPixmap:
    return QPixmap(str(ASSETS_DIR / name))


@lru_cache(maxsize=32)
def device_art(cell: int, sheet_name: str = "devices.png") -> QPixmap:
    sheet = _sheet(sheet_name)
    row, col = divmod(cell, 4)
    width, height = sheet.width() // 4, sheet.height() // 4
    return sheet.copy(col * width, row * height, width, height)


def _category_art_key(product: ProductDTO) -> tuple[int, str] | None:
    name = product.name.lower()
    for token, index in (("iphone", 0), ("s24 ultra", 1), ("galaxy a", 2), ("pixel", 3),
                         ("macbook", 4), ("thinkpad", 4), ("nitro", 5), ("loq", 5),
                         ("tuf", 5), ("zephyrus", 5), ("ultrasharp", 6), ("proart", 6),
                         ("tab s", 7), ("meta quest", 8), ("tp-link", 9), ("osmo action", 10),
                         ("sony wh", 11), ("playstation", 12), ("xbox series x", 13),
                         ("garmin", 14), ("huawei watch", 14), ("apple watch", 15)):
        if token in name:
            return (index, "devices.png")
    cells = {"laptops": 0, "monitors": 1, "tablets": 2, "smartphones": 3, "audio": 4,
             "wearables": 7, "tv": 8, "camera": 9, "gaming": 12, "home": 15}
    cell = cells.get(product.category_key)
    for token, index in (("buds", 5), ("airpods", 5), ("sony wf", 5), ("jbl charge", 6),
                         ("jbl flip", 6), ("jbl go", 6), ("dji", 10), ("gopro", 11),
                         ("steam deck", 13), ("switch", 13), ("rog ally", 13),
                         ("vacuum", 14), ("roborock", 14)):
        if token in name:
            cell = index
            break
    return (cell, "categories.png") if cell is not None else None


def category_art(product: ProductDTO) -> QPixmap:
    """Иллюстрации типов устройств для товаров без фотографий."""
    key = _category_art_key(product)
    return device_art(key[0], key[1]) if key is not None else QPixmap()


def highlights(product: ProductDTO) -> str:
    keys = {
        "smartphones": ("Диагональ", "ОЗУ, ГБ", "Память, ГБ", "Экран, Гц"),
        "laptops": ("Диагональ", "ОЗУ, ГБ", "SSD"),
        "tablets": ("Диагональ", "Память, ГБ", "Экран, Гц"),
        "monitors": ("Диагональ", "Разрешение", "Экран, Гц"),
        "tv": ("Диагональ", "Дисплей", "Экран, Гц"),
        "wearables": ("Корпус", "Дисплей", "Водостойкость"),
        "audio": ("Мощность", "Автономность", "Защита"),
        "camera": ("Матрица", "Фото", "Видео"),
        "gaming": ("Накопитель", "Частота вывода"),
        "home": ("Всасывание", "Навигация", "Площадь", "Очистка воздуха", "Стандарт", "Класс скорости"),
    }
    units = {"ОЗУ, ГБ": " ГБ", "Память, ГБ": " ГБ", "Экран, Гц": " Гц"}
    values = [product.specs[k] + units.get(k, "") for k in keys.get(product.category_key, ())
              if product.specs.get(k)]
    return "  ·  ".join(values or list(product.specs.values())[:2])


_LEGACY_COVERS = frozenset({"iphone16.png", "macbookpro14.jpg", "ipad.jpg", "apple.jpg", "macbookpro16m4.jpg"})


@lru_cache(maxsize=256)
def _thumbnail(path: str) -> QPixmap:
    reader = QImageReader(path)
    size = reader.size()
    if size.isValid() and (size.width() > 360 or size.height() > 260):
        size.scale(360, 260, Qt.AspectRatioMode.KeepAspectRatio)
        reader.setScaledSize(size)
    image = reader.read()
    if not image.isNull():
        return QPixmap.fromImage(image)
    pix = QPixmap(path)
    if not pix.isNull() and (pix.width() > 360 or pix.height() > 260):
        return pix.scaled(360, 260, Qt.AspectRatioMode.KeepAspectRatio,
                          Qt.TransformationMode.SmoothTransformation)
    return pix


def _frame_pixmap(src: QPixmap, width: int, height: int) -> QPixmap:
    result = QPixmap(width, height)
    result.fill(Qt.GlobalColor.white)
    painter = QPainter(result)
    scaled = src.scaled(width - 12, height - 10, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)
    painter.drawPixmap((width - scaled.width()) // 2, (height - scaled.height()) // 2, scaled)
    painter.end()
    return result


@lru_cache(maxsize=256)
def _render_file_pixmap(path: str, width: int, height: int) -> QPixmap:
    src = _thumbnail(path)
    return _frame_pixmap(src, width, height) if not src.isNull() else QPixmap()


@lru_cache(maxsize=128)
def _render_art_pixmap(cell: int, sheet_name: str, width: int, height: int) -> QPixmap:
    src = device_art(cell, sheet_name)
    return _frame_pixmap(src, width, height) if not src.isNull() else QPixmap()


@lru_cache(maxsize=64)
def _render_vector_pixmap(category_key: str, category_color: str, width: int, height: int) -> QPixmap:
    pix = QPixmap(width, height)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    base = QColor(category_color or "#0d9488")
    dark_end = base.darker(225)
    mid = base.darker(135)

    path = QPainterPath()
    path.addRoundedRect(0, 0, width, height, 13, 13)
    grad = QLinearGradient(0, 0, width, height)
    grad.setColorAt(0.0, dark_end)
    grad.setColorAt(0.55, mid)
    grad.setColorAt(1.0, base)
    painter.fillPath(path, grad)
    painter.setClipPath(path)

    glow = QRadialGradient(QPointF(width * 0.82, height * 0.18), width * 0.58)
    glow.setColorAt(0.0, QColor(255, 255, 255, 82))
    glow.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.fillRect(0, 0, width, height, glow)

    _draw_category_silhouette(painter, category_key, width, height)

    painter.end()
    return pix


def render_product_pixmap(product: ProductDTO, width: int = 236, height: int = 148) -> QPixmap:
    """Рендерит реальное фото товара или премиальный векторный постер категории."""
    images = photos(product.name)
    if images and (not product.image_path or product.image_path in _LEGACY_COVERS):
        pix = _render_file_pixmap(str(images[0]), width, height)
        if not pix.isNull():
            return pix

    img_path = product.full_image_path
    if img_path:
        pix = _render_file_pixmap(str(img_path), width, height)
        if not pix.isNull():
            return pix

    if images:
        pix = _render_file_pixmap(str(images[0]), width, height)
        if not pix.isNull():
            return pix

    art_key = _category_art_key(product)
    if art_key is not None:
        pix = _render_art_pixmap(art_key[0], art_key[1], width, height)
        if not pix.isNull():
            return pix

    return _render_vector_pixmap(product.category_key, product.category_color or "#0d9488", width, height)


class ZoomableMediaView(QWidget):
    """Отображает фото товара с плавным зумом 1.0 → 1.07 при наведении."""

    def __init__(self, pixmap: QPixmap, parent=None) -> None:
        super().__init__(parent)
        self._pixmap = pixmap
        self._scale = 1.0
        self._zoom_anim: QVariantAnimation | None = None
        self.setFixedSize(pixmap.size())

    def set_hovered(self, hovered: bool) -> None:
        if self._zoom_anim is not None:
            try:
                self._zoom_anim.stop()
            except RuntimeError:
                pass
        anim = QVariantAnimation(self)
        anim.setStartValue(self._scale)
        anim.setEndValue(1.07 if hovered else 1.0)
        anim.setDuration(260)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.valueChanged.connect(self._on_scale)
        anim.start(QVariantAnimation.DeletionPolicy.DeleteWhenStopped)
        self._zoom_anim = anim

    def _on_scale(self, val: float) -> None:
        self._scale = float(val)
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        w, h = self.width(), self.height()
        clip = QPainterPath()
        clip.addRoundedRect(0, 0, w, h, 13, 13)
        p.setClipPath(clip)

        p.translate(w / 2.0, h / 2.0)
        p.scale(self._scale, self._scale)
        p.translate(-w / 2.0, -h / 2.0)
        p.drawPixmap(self.rect(), self._pixmap)


class ProductCard(QFrame):
    open_details = Signal(int)
    preview_requested = Signal(int)
    toggle_favorite = Signal(int)
    toggle_compare = Signal(int)

    def __init__(
        self,
        product: ProductDTO,
        is_favorite: bool = False,
        is_compared: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.product = product
        self.setProperty("productCard", True)
        self.setMinimumWidth(230)
        self.setFixedHeight(386)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 13)
        layout.setSpacing(5)

        # ── Блок изображения с зумом, оверлей-кнопками и бейджем скидки ──────
        self.media_wrap = media_wrap = QFrame(self)
        media_wrap.setObjectName("ProductPhoto")
        media_wrap.setStyleSheet("QFrame#ProductPhoto {background: white; border-radius: 12px;}")
        media_wrap.setFixedHeight(154)
        media = QHBoxLayout(media_wrap)
        media.setContentsMargins(0, 0, 0, 0)
        self.media_view = ZoomableMediaView(render_product_pixmap(product, 164, 152), media_wrap)
        if not photos(product.name) and not product.full_image_path:
            self.media_view.setAccessibleDescription("Иллюстрация категории. Внешний вид модели может отличаться.")
        media.addWidget(self.media_view, 1, Qt.AlignmentFlag.AlignCenter)
        tools = QVBoxLayout()
        tools.setContentsMargins(0, 8, 7, 0)
        tools.setSpacing(6)
        self.actions = {}
        for icon, signal in (("favorites", self.toggle_favorite), ("compare", self.toggle_compare)):
            button = QPushButton(media_wrap)
            button.setFixedSize(30, 30)
            button.setProperty("overlayBtn", True)
            button.clicked.connect(lambda _=False, action=signal: action.emit(self.product.id))
            self.actions[icon] = button
            tools.addWidget(button)
        self.preview = QPushButton("i", media_wrap)
        self.preview.setProperty("overlayBtn", True)
        self.preview.setStyleSheet("font-size:16px;color:#5535a6;font-weight:800;padding:0")
        self.preview.setAccessibleName("Быстрый просмотр характеристик")
        self.preview.setFixedSize(30, 30)
        self.preview.clicked.connect(lambda: self.preview_requested.emit(product.id))
        tools.addWidget(self.preview)
        self.preview.hide()
        self.set_selection(is_favorite, is_compared)
        tools.addStretch()
        media.addLayout(tools)

        layout.addWidget(media_wrap)

        # ── Категория + рейтинг / кол-во магазинов ───────────────────────────
        meta_row = QHBoxLayout()
        meta_row.setSpacing(6)
        self.category_badge = cat_lbl = QLabel(product.category_label)
        cat_lbl.setProperty("badge", "category")
        meta_row.addWidget(cat_lbl)
        meta_row.addStretch()
        if product.reviews_count > 0:
            rate_lbl = QLabel(f"★ {product.avg_rating:.1f}")
            rate_lbl.setStyleSheet("color: #e69a14; font-weight: 700; font-size: 11px;")
            meta_row.addWidget(rate_lbl)
        elif product.max_price and product.savings:
            percent = product.savings / product.max_price
            difference = QLabel(f"{percent:.0%}" if percent >= .01 else "< 1%")
            difference.setProperty("badge", "savings")
            difference.setAccessibleDescription("Разница между минимальной и максимальной ценой")
            meta_row.addWidget(difference)
        layout.addLayout(meta_row)

        # ── Название товара ──────────────────────────────────────────────────
        title_lbl = QLabel(product.name)
        title_lbl._user_content = True
        title_lbl.setAccessibleDescription(product.name)
        title_lbl.setWordWrap(True)
        title_lbl.setFixedHeight(39)
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        title_lbl.setStyleSheet("font-size: 15px; font-weight: 700;")
        layout.addWidget(title_lbl)
        self.feature_line = QLabel(self)
        self.feature_line.setProperty("muted", True)
        self.feature_line.setStyleSheet("font-size:12px")
        self.feature_line.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.feature_line.setAccessibleDescription(highlights(product))
        self.feature_line.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.feature_line)
        self.feature_line.setVisible(bool(self.feature_line.accessibleDescription()))

        # ── Цена + старая/максимальная цена ──────────────────────────────────
        price_row = QHBoxLayout()
        price_row.setSpacing(8)
        price_lbl = QLabel(format_price(product.min_price))
        price_lbl.setStyleSheet("font-size: 23px; font-weight: 700;")
        price_row.addWidget(price_lbl)
        price_row.addStretch()
        layout.addLayout(price_row)

        # Тонкий разделитель для чистоты чтения
        divider = QFrame()
        divider.setProperty("divider", True)
        divider.setFixedHeight(1)
        layout.addWidget(divider)

        # ── Лучший магазин и экономия ────────────────────────────────────────
        store_row = QHBoxLayout()
        store_row.setSpacing(5)
        dot = QLabel("●")
        dot.setStyleSheet("color: #10b981; font-size: 8px;")
        store_row.addWidget(dot)
        store_txt = f"{product.best_store_name}" if product.best_store_name else "Нет предложений"
        store_lbl = QLabel(store_txt)
        store_lbl.setProperty("muted", True)
        store_lbl.setStyleSheet("font-size: 12px; font-weight: 600;")
        store_row.addWidget(store_lbl)
        store_row.addStretch()
        if product.savings > 0:
            sav_lbl = QLabel(f"↓ {format_price(product.savings)}")
            sav_lbl.setAccessibleDescription(f"Разница с максимальной ценой {format_price(product.max_price)}")
            sav_lbl.setProperty("badge", "savings")
            store_row.addWidget(sav_lbl)
        layout.addLayout(store_row)

        layout.addStretch()

        # ── Кнопка действия ──────────────────────────────────────────────────
        self.details_button = details_btn = QPushButton(f"Сравнить цены  ·  {product.offers_count}" if product.offers_count > 1 else "Подробнее  →")
        details_btn.setProperty("offerAction", True)
        details_btn.setFixedHeight(36)
        details_btn.clicked.connect(lambda: self.open_details.emit(self.product.id))
        layout.addWidget(details_btn)

    def set_compact(self, compact):
        self.setFixedHeight(326 if compact else 386)
        self.media_wrap.setFixedHeight(114 if compact else 154)
        self.media_view.setFixedSize(113 if compact else 164, 104 if compact else 152)
        self.feature_line.setVisible(not compact and bool(self.feature_line.accessibleDescription()))

    def set_selection(self, favorite: bool, compared: bool) -> None:
        for icon, active, color, label in (
            ("favorites", favorite, "#e11d48", "Убрать из избранного" if favorite else "В избранное"),
            ("compare", compared, "#7340df", "Убрать из сравнения" if compared else "Сравнить товары"),
        ):
            button = self.actions[icon]
            if button.accessibleName() != label:
                button.setAccessibleName(label)
                button.setIcon(line_icon(icon, color if active else "#344568", active))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        label = self.feature_line
        label.setText(label.fontMetrics().elidedText(
            label.accessibleDescription(), Qt.TextElideMode.ElideRight, self.width() - 28))

    def enterEvent(self, event) -> None:
        self.media_view.set_hovered(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.media_view.set_hovered(False)
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.open_details.emit(self.product.id)
        else:
            super().mouseReleaseEvent(event)
