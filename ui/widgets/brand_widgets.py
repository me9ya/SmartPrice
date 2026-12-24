"""Кастомные векторные виджеты на QPainter: логотип, Hero-баннер, AI-датчик, аватары."""

from __future__ import annotations

import math
from config import ASSETS_DIR

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import (
    QColor,
    QFont, QPixmap,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.theme import get_palette
from ui.i18n import active


class BrandLogoWidget(QWidget):
    """Фирменный градиентный значок приложения SmartPrice."""

    def __init__(self, size: int = 38, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self.width()

        path = QPainterPath()
        path.addRoundedRect(1, 1, s - 2, s - 2, s * 0.28, s * 0.28)
        grad = QLinearGradient(0, 0, s, s)
        grad.setColorAt(0.0, QColor("#bf89ff"))
        grad.setColorAt(0.55, QColor("#8244ed"))
        grad.setColorAt(1.0, QColor("#5c41db"))
        p.fillPath(path, grad)

        # Тонкий внутренний блик
        p.setPen(QPen(QColor(255, 255, 255, 70), 1.2))
        p.drawPath(path)

        # Геометрическая молния / ценовой тег в центре
        bolt = QPainterPath()
        bolt.moveTo(s * 0.56, s * 0.20)
        bolt.lineTo(s * 0.30, s * 0.54)
        bolt.lineTo(s * 0.49, s * 0.54)
        bolt.lineTo(s * 0.43, s * 0.80)
        bolt.lineTo(s * 0.71, s * 0.45)
        bolt.lineTo(s * 0.52, s * 0.45)
        bolt.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawPath(bolt)


class AvatarCircle(QWidget):
    """Круглый градиентный аватар с инициалами или значком."""

    def __init__(
        self,
        text: str = "S",
        size: int = 34,
        color_a: str = "#bf89ff",
        color_b: str = "#5c41db",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._text = text
        self._color_a = color_a
        self._color_b = color_b
        self.setFixedSize(size, size)

    def set_text(self, text: str) -> None:
        self._text = text
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self.width()
        grad = QLinearGradient(0, 0, s, s)
        grad.setColorAt(0.0, QColor(self._color_a))
        grad.setColorAt(1.0, QColor(self._color_b))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawEllipse(1, 1, s - 2, s - 2)

        p.setPen(QColor("#ffffff"))
        p.setFont(QFont("Segoe UI", max(9, int(s * 0.36)), QFont.Weight.Bold))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._text)


class PulsingDot(QWidget):
    """Живой пульсирующий зелёный индикатор активного подключения (PostgreSQL)."""

    def __init__(self, color_hex: str = "#10b981", size: int = 14, parent=None) -> None:
        super().__init__(parent)
        self._color = QColor(color_hex)
        self._phase = 0.0
        self.setFixedSize(size, size)
        self._timer = QTimer(self)
        self._timer.setInterval(45)
        self._timer.timeout.connect(self._tick)

    def _tick(self) -> None:
        self._phase = (self._phase + 0.08) % (2 * math.pi)
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._timer.start()

    def hideEvent(self, event) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        pulse = 0.5 + 0.5 * math.sin(self._phase)

        halo = QColor(self._color)
        halo.setAlpha(int(120 * (1.0 - pulse)))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), 3.2 + 3.4 * pulse, 3.2 + 3.4 * pulse)

        p.setBrush(self._color)
        p.drawEllipse(QPointF(cx, cy), 3.3, 3.3)


class DealScoreGauge(QWidget):
    """Анимированный круговой индикатор выгодности сделки (0..100) для блока ИИ-анализа."""

    def __init__(self, score: int = 80, theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self.target_score = max(0, min(100, score))
        self.score = 0.0
        self.theme = theme
        self._animated = False
        self.setFixedSize(76, 76)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._animated:
            self._animated = True
            anim = QVariantAnimation(self)
            anim.setStartValue(0.0)
            anim.setEndValue(float(self.target_score))
            anim.setDuration(850)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.valueChanged.connect(self._on_val)
            self._gauge_anim = anim
            anim.start(QVariantAnimation.DeletionPolicy.DeleteWhenStopped)

    def _on_val(self, val: float) -> None:
        self.score = float(val)
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = get_palette(self.theme)
        rect = QRectF(7, 7, self.width() - 14, self.height() - 14)

        # Фон кольца
        bg_pen = QPen(QColor(pal["border_strong"]), 6.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(bg_pen)
        p.drawArc(rect, 0, 360 * 16)

        # Активная дуга
        if self.target_score >= 82:
            arc_color = QColor("#10b981")
        elif self.target_score >= 68:
            arc_color = QColor("#bf89ff")
        else:
            arc_color = QColor("#f59e0b")

        fg_pen = QPen(arc_color, 6.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(fg_pen)
        shown = self.score if self._animated else float(self.target_score)
        span = int(-360 * 16 * (shown / 100.0))
        p.drawArc(rect, 90 * 16, span)

        # Число в центре
        p.setPen(QColor(pal["text"]))
        p.setFont(QFont("Segoe UI", 14, QFont.Weight.ExtraBold))
        p.drawText(self.rect().adjusted(0, -5, 0, -5), Qt.AlignmentFlag.AlignCenter, str(int(round(shown))))

        p.setPen(QColor(pal["muted"]))
        p.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
        p.drawText(self.rect().adjusted(0, 22, 0, 0), Qt.AlignmentFlag.AlignCenter, "/ 100" if active() else "ИЗ 100")


class HeroBannerWidget(QFrame):
    """Обзор цен и переход к подбору техники."""
    open_ai_clicked = Signal()
    top_deals_clicked = Signal()

    def __init__(self, theme="dark", parent=None):
        super().__init__(parent)
        self.art = QPixmap(str(ASSETS_DIR / "hero.png"))
        self.setFixedHeight(184)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 14, 22, 14)
        layout.setSpacing(6)
        layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.summary = QLabel()
        self.summary.setStyleSheet("color:#dfd2ff; font-size:13px; font-weight:600")
        layout.addWidget(self.summary)
        self.title = QLabel()
        self.title.setStyleSheet("color:white; font-weight:800; font-size:31px;")
        layout.addWidget(self.title)
        layout.addSpacing(6)
        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.best = QPushButton()
        self.ask = QPushButton()
        self.best.clicked.connect(self.top_deals_clicked)
        self.ask.clicked.connect(self.open_ai_clicked)
        for button, bg, hover, fg in [(self.best, "#ffffff", "#efe7ff", "#46228b"),
                                      (self.ask, "#52349e", "#6743bf", "#ffffff")]:
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setStyleSheet(f"""
                QPushButton {{background:{bg}; color:{fg}; border:1px solid #c5a6ff;
                    font-size:13px; font-weight:700; padding:9px 15px; border-radius:12px;}}
                QPushButton:hover {{background:{hover};}}
            """)
            actions.addWidget(button)
        actions.addStretch()
        layout.addLayout(actions)
        self.set_theme(theme)

    def set_compact(self, compact: bool) -> None:
        if getattr(self, "_compact", None) == compact:
            return
        self._compact = compact
        self.setFixedHeight(106 if compact else 152)
        self.summary.setVisible(not compact)
        self.layout().setContentsMargins(24, 7 if compact else 12, 22, 7 if compact else 12)
        size = 24 if compact else 31
        self.title.setStyleSheet(f"color:white; font-weight:800; font-size:{size}px;")

    def set_stats(self, products, stores, offers, saving, kz=False):
        from services.catalog_service import format_price
        if kz:
            self.summary.setText(f"{products} тауар    /    {stores} дүкен    /    {offers} ұсыныс")
            self.title.setText(f"{format_price(saving)} дейін үнемдеңіз" if saving else "Техника бағаларын салыстыру")
            self.best.setText("Ұсыныстарды көру")
            self.ask.setText("ЖИ көмегімен таңдау")
        else:
            self.summary.setText(f"Товаров  {products}     /     Магазинов  {stores}     /     Предложений  {offers}")
            self.title.setText(f"Экономия до {format_price(saving)}" if saving else "Сравните цены на технику")
            self.best.setText("Лучшие предложения  →")
            self.ask.setText("Подобрать с ИИ")
        self.best.setVisible(bool(saving))

    def set_theme(self, theme):
        self.theme = theme
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        clip = QPainterPath()
        clip.addRoundedRect(0, 0, w, h, 21, 21)
        p.setClipPath(clip)
        art_width = max(1, min(w - 300, h * 3))
        x = max(0, w - art_width)
        p.drawPixmap(x, 0, art_width, h, self.art)
        bg = QLinearGradient(0, 0, x + art_width * .21, 0)
        bg.setColorAt(0, QColor("#29165d" if self.theme == "dark" else "#44218c"))
        bg.setColorAt(x / (x + art_width * .21), QColor("#421e86"))
        bg.setColorAt(1, QColor(66, 30, 134, 0))
        p.fillRect(0, 0, int(x + art_width * .21) + 1, h, bg)
        p.end()
