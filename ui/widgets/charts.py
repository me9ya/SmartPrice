"""Современные анимированные графики на QPainter (плавная кривая Безье и растущие столбцы)."""

from __future__ import annotations

from PySide6.QtCore import Signal, QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ui.theme import get_palette
from ui.i18n import localized


class LineChartWidget(QWidget):
    """Плавный линейный график с кривой Безье, градиентной заливкой и анимацией прорисовки."""

    hovered = Signal(str)

    def mouseMoveEvent(self, event):
        if self.data:
            fraction = (event.position().x() - 68) / max(1, self.width() - 90)
            index = round(max(0, min(1, fraction)) * (len(self.data) - 1))
            day, value = self.data[index]
            self.hovered.emit(f"{day}    ·    {value:,.0f}{self.value_suffix}".replace(",", " "))

    def __init__(self, title: str = "", value_suffix: str = "", theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.title = title
        self.value_suffix = value_suffix
        self.theme = theme
        self.data: list[tuple[str, float]] = []
        self._progress = 1.0
        self._anim: QVariantAnimation | None = None
        self.setMinimumHeight(220)

    def set_data(self, points: list[tuple[str, float | int]]) -> None:
        self.data = [(str(k), float(v)) for k, v in points]
        self._start_reveal()

    def set_theme(self, theme: str) -> None:
        self.theme = theme
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._start_reveal()

    def _start_reveal(self) -> None:
        if not self.data or not self.isVisible():
            self._progress = 1.0
            self.update()
            return
        if self._anim is not None:
            try:
                self._anim.stop()
            except RuntimeError:
                pass
        anim = QVariantAnimation(self)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setDuration(680)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.valueChanged.connect(self._on_progress)
        anim.start(QVariantAnimation.DeletionPolicy.DeleteWhenStopped)
        self._anim = anim

    def _on_progress(self, val: float) -> None:
        self._progress = float(val)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = get_palette(self.theme)

        w, h = self.width(), self.height()
        frame_path = QPainterPath()
        frame_path.addRoundedRect(0.5, 0.5, w - 1, h - 1, 14, 14)
        painter.fillPath(frame_path, QColor(pal["card"]))
        painter.setPen(QPen(QColor(pal["border"]), 1))
        painter.drawPath(frame_path)

        margin_l, margin_r, margin_t, margin_b = 68, 22, 42, 34
        plot_w = max(10, w - margin_l - margin_r)
        plot_h = max(10, h - margin_t - margin_b)

        painter.setPen(QColor(pal["text"]))
        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        painter.drawText(16, 25, localized(self.title))

        if not self.data:
            painter.setPen(QColor(pal["muted"]))
            painter.setFont(QFont("Segoe UI", 10))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Нет данных для графика")
            return

        values = [v for _, v in self.data]
        min_v = min(values)
        max_v = max(values)
        if min_v == max_v:
            min_v = max(0.0, min_v * 0.9)
            max_v = max_v * 1.1 if max_v > 0 else 10.0

        grid_pen = QPen(QColor(pal["chart_grid"]), 1, Qt.PenStyle.DashLine)
        painter.setFont(QFont("Segoe UI", 8))

        steps = 4
        for i in range(steps + 1):
            frac = i / steps
            y = margin_t + plot_h - frac * plot_h
            val = min_v + frac * (max_v - min_v)
            painter.setPen(grid_pen)
            painter.drawLine(int(margin_l), int(y), int(margin_l + plot_w), int(y))

            painter.setPen(QColor(pal["muted"]))
            label = f"{int(round(val)):,}".replace(",", " ")
            painter.drawText(
                QRectF(6, y - 9, margin_l - 12, 18),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                label,
            )

        n = len(self.data)
        coords: list[QPointF] = []
        for idx, (_, val) in enumerate(self.data):
            x = margin_l + (plot_w * idx / max(1, n - 1)) if n > 1 else margin_l + plot_w / 2
            y = margin_t + plot_h - ((val - min_v) / (max_v - min_v)) * plot_h
            coords.append(QPointF(x, y))

        accent = QColor(pal["accent"])

        # Анимированное обрезание кривой слева направо
        painter.save()
        reveal_w = margin_l + plot_w * self._progress + 12
        painter.setClipRect(QRectF(0, 0, reveal_w, h))

        if len(coords) >= 2:
            line_path = QPainterPath()
            line_path.moveTo(coords[0])
            for i in range(len(coords) - 1):
                p0, p1 = coords[i], coords[i + 1]
                mid_x = (p0.x() + p1.x()) / 2.0
                line_path.cubicTo(QPointF(mid_x, p0.y()), QPointF(mid_x, p1.y()), p1)

            area_path = QPainterPath(line_path)
            area_path.lineTo(coords[-1].x(), margin_t + plot_h)
            area_path.lineTo(coords[0].x(), margin_t + plot_h)
            area_path.closeSubpath()

            grad = QLinearGradient(0, margin_t, 0, margin_t + plot_h)
            c1 = QColor(accent)
            c1.setAlpha(100)
            c2 = QColor(accent)
            c2.setAlpha(6)
            grad.setColorAt(0.0, c1)
            grad.setColorAt(1.0, c2)
            painter.fillPath(area_path, grad)

            painter.setPen(QPen(accent, 2.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawPath(line_path)

        for idx, (pt, (lbl, val)) in enumerate(zip(coords, self.data)):
            painter.setPen(QPen(QColor(pal["card"]), 2.2))
            painter.setBrush(accent)
            if n <= 31:
                painter.drawEllipse(pt, 4.6, 4.6)

            if idx in (0, n - 1) or (n < 12 and idx == values.index(min(values))):
                val_txt = f"{int(round(val)):,}".replace(",", " ") + self.value_suffix
                painter.setPen(QColor(pal["text"]))
                painter.drawText(
                    QRectF(pt.x() - 44, pt.y() - 23, 88, 16),
                    Qt.AlignmentFlag.AlignCenter,
                    val_txt,
                )
        painter.restore()

        # Подписи оси X всегда видны
        stride = max(1, (n + 8) // 9)
        for pt, (lbl, _) in zip(coords[::stride], self.data[::stride]):
            painter.setPen(QColor(pal["muted"]))
            painter.drawText(
                QRectF(pt.x() - 28, margin_t + plot_h + 6, 56, 20),
                Qt.AlignmentFlag.AlignCenter,
                lbl,
            )


class BarChartWidget(QWidget):
    """Современный градиентный столбчатый график с плавным ростом столбцов вверх."""

    def __init__(self, title: str = "", value_suffix: str = "", theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self.title = title
        self.value_suffix = value_suffix
        self.theme = theme
        self.data: list[tuple[str, float]] = []
        self.highlight_min = False
        self._progress = 1.0
        self._anim: QVariantAnimation | None = None
        self.setMinimumHeight(220)

    def set_data(self, items: list[tuple[str, float | int]], highlight_min: bool = False) -> None:
        self.data = [(str(k), float(v)) for k, v in items]
        self.highlight_min = highlight_min
        self._start_reveal()

    def set_theme(self, theme: str) -> None:
        self.theme = theme
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._start_reveal()

    def _start_reveal(self) -> None:
        if not self.data or not self.isVisible():
            self._progress = 1.0
            self.update()
            return
        if self._anim is not None:
            try:
                self._anim.stop()
            except RuntimeError:
                pass
        anim = QVariantAnimation(self)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setDuration(680)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.valueChanged.connect(self._on_progress)
        anim.start(QVariantAnimation.DeletionPolicy.DeleteWhenStopped)
        self._anim = anim

    def _on_progress(self, val: float) -> None:
        self._progress = float(val)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = get_palette(self.theme)

        w, h = self.width(), self.height()
        frame_path = QPainterPath()
        frame_path.addRoundedRect(0.5, 0.5, w - 1, h - 1, 14, 14)
        painter.fillPath(frame_path, QColor(pal["card"]))
        painter.setPen(QPen(QColor(pal["border"]), 1))
        painter.drawPath(frame_path)

        painter.setPen(QColor(pal["text"]))
        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        painter.drawText(16, 25, localized(self.title))

        if not self.data:
            painter.setPen(QColor(pal["muted"]))
            painter.setFont(QFont("Segoe UI", 10))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Нет данных")
            return

        margin_l, margin_r, margin_t, margin_b = 18, 18, 46, 42
        plot_w = max(10, w - margin_l - margin_r)
        plot_h = max(10, h - margin_t - margin_b)

        values = [v for _, v in self.data]
        max_v = max(values) if max(values) > 0 else 1.0
        min_v = min(values)
        n = len(self.data)
        slot_w = plot_w / max(1, n)
        bar_w = min(44.0, slot_w * 0.56)

        painter.setFont(QFont("Segoe UI", 8))

        for idx, (label, val) in enumerate(self.data):
            ratio = (val / max_v) * self._progress
            bh = max(4.0, ratio * plot_h)
            cx = margin_l + slot_w * idx + slot_w / 2.0
            bx = cx - bar_w / 2.0
            by = margin_t + plot_h - bh

            grad = QLinearGradient(bx, by, bx, by + bh)
            if self.highlight_min and val == min_v:
                grad.setColorAt(0.0, QColor("#34d399"))
                grad.setColorAt(1.0, QColor("#059669"))
            else:
                grad.setColorAt(0.0, QColor(pal["accent_2"]))
                grad.setColorAt(1.0, QColor(pal["accent"]))

            rect = QRectF(bx, by, bar_w, bh)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(grad)
            painter.drawRoundedRect(rect, 7, 7)

            val_txt = f"{int(round(val)):,}".replace(",", " ") + self.value_suffix
            painter.setPen(QColor(pal["text"]))
            painter.drawText(
                QRectF(cx - slot_w / 2.0, by - 19, slot_w, 16),
                Qt.AlignmentFlag.AlignCenter,
                val_txt,
            )

            short_lbl = label if len(label) <= 11 else label[:10] + "…"
            painter.setPen(QColor(pal["muted"]))
            painter.drawText(
                QRectF(cx - slot_w / 2.0, margin_t + plot_h + 6, slot_w, 28),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                short_lbl,
            )
