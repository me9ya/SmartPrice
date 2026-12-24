"""Набор плавных анимаций для премиального интерфейса SmartPrice (PySide6)."""

from __future__ import annotations

import math
from typing import Callable

from PySide6.QtCore import (
    QEasingCurve,
    QParallelAnimationGroup,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QSequentialAnimationGroup,
    Qt,
    QTimer,
    QVariantAnimation,
)
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QWidget,
)

from ui.theme import get_palette


def fade_in(
    widget: QWidget,
    duration: int = 260,
    delay: int = 0,
    on_finished: Callable[[], None] | None = None,
) -> None:
    """Плавное появление виджета (с необязательной задержкой для каскадного эффекта)."""
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)

    group = QSequentialAnimationGroup(widget)
    if delay > 0:
        group.addPause(delay)

    anim = QPropertyAnimation(effect, b"opacity")
    anim.setDuration(duration)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    group.addAnimation(anim)

    def _done() -> None:
        try:
            widget.setGraphicsEffect(None)
            if getattr(widget, "_sp_fade_anim", None) is group:
                widget._sp_fade_anim = None  # type: ignore[attr-defined]
        except RuntimeError:
            return
        if on_finished is not None:
            on_finished()

    old = getattr(widget, "_sp_fade_anim", None)
    if old is not None:
        try:
            old.stop()
        except RuntimeError:
            pass

    widget._sp_fade_anim = group  # type: ignore[attr-defined]
    group.finished.connect(_done)
    group.start(QSequentialAnimationGroup.DeletionPolicy.DeleteWhenStopped)


def animate_number(
    label: QLabel,
    end_value: int,
    formatter: Callable[[int], str] = str,
    duration: int = 900,
) -> None:
    """Анимированный счётчик: число плавно «набегает» от 0 до значения."""
    old = getattr(label, "_sp_counter_anim", None)
    if old is not None:
        try:
            old.stop()
        except RuntimeError:
            pass

    anim = QVariantAnimation(label)
    anim.setStartValue(0)
    anim.setEndValue(int(end_value))
    anim.setDuration(duration)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    anim.valueChanged.connect(lambda v: label.setText(formatter(int(v))))
    anim.start(QVariantAnimation.DeletionPolicy.DeleteWhenStopped)
    label._sp_counter_anim = anim  # type: ignore[attr-defined]


def animate_window_open(window: QWidget, duration: int = 220) -> None:
    """Плавное проявление окна/диалога при открытии."""
    window.setWindowOpacity(0.0)
    anim = QPropertyAnimation(window, b"windowOpacity", window)
    anim.setDuration(duration)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    window._sp_open_anim = anim  # type: ignore[attr-defined]
    anim.finished.connect(lambda: window.setWindowOpacity(1.0))
    anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)


def show_toast(
    host: QWidget | None,
    text: str,
    kind: str = "success",
    theme: str = "dark",
    duration_ms: int = 2300,
) -> None:
    """Всплывающее уведомление в правом нижнем углу с анимацией выезда и затухания."""
    if host is None or not host.isVisible() or host.width() < 200:
        return
    old = getattr(host, "_sp_toast", None)
    if old is not None:
        try:
            old.deleteLater()
        except RuntimeError:
            pass

    pal = get_palette(theme)
    accent = {
        "success": pal["success"],
        "info": pal["accent"],
        "warning": pal["warning"],
        "danger": pal["danger"],
    }.get(kind, pal["accent"])
    icon_char = {"success": "✓", "info": "i", "warning": "!", "danger": "✕"}.get(kind, "i")

    toast = QFrame(host)
    toast.setObjectName("SpToast")
    toast.setStyleSheet(
        f"QFrame#SpToast {{ background-color: {pal['card_elevated']}; "
        f"border: 1px solid {pal['border_strong']}; border-left: 4px solid {accent}; border-radius: 12px; }}"
        f"QLabel {{ background: transparent; border: none; }}"
    )
    lay = QHBoxLayout(toast)
    lay.setContentsMargins(14, 11, 20, 11)
    lay.setSpacing(11)

    icon = QLabel(icon_char)
    icon.setFixedSize(24, 24)
    icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
    icon.setStyleSheet(
        f"background-color: {accent}; color: #ffffff; border-radius: 12px; font-weight: 800; font-size: 12px;"
    )
    lay.addWidget(icon)

    msg = QLabel(text)
    msg.setStyleSheet(f"color: {pal['text']}; font-weight: 600; font-size: 13px;")
    lay.addWidget(msg)

    toast.adjustSize()
    end = QPoint(host.width() - toast.width() - 26, host.height() - toast.height() - 26)
    start = end + QPoint(0, 26)
    toast.move(start)
    toast.show()
    toast.raise_()

    effect = QGraphicsOpacityEffect(toast)
    effect.setOpacity(0.0)
    toast.setGraphicsEffect(effect)

    seq = QSequentialAnimationGroup(toast)

    par_in = QParallelAnimationGroup()
    a_pos = QPropertyAnimation(toast, b"pos")
    a_pos.setDuration(320)
    a_pos.setStartValue(start)
    a_pos.setEndValue(end)
    a_pos.setEasingCurve(QEasingCurve.Type.OutBack)
    a_op = QPropertyAnimation(effect, b"opacity")
    a_op.setDuration(260)
    a_op.setStartValue(0.0)
    a_op.setEndValue(1.0)
    par_in.addAnimation(a_pos)
    par_in.addAnimation(a_op)
    seq.addAnimation(par_in)

    seq.addPause(duration_ms)

    par_out = QParallelAnimationGroup()
    b_pos = QPropertyAnimation(toast, b"pos")
    b_pos.setDuration(240)
    b_pos.setStartValue(end)
    b_pos.setEndValue(end + QPoint(0, 14))
    b_op = QPropertyAnimation(effect, b"opacity")
    b_op.setDuration(240)
    b_op.setStartValue(1.0)
    b_op.setEndValue(0.0)
    par_out.addAnimation(b_pos)
    par_out.addAnimation(b_op)
    seq.addAnimation(par_out)

    seq.finished.connect(toast.deleteLater)
    toast._sp_toast_seq = seq  # type: ignore[attr-defined]
    seq.start()
    host._sp_toast = toast  # type: ignore[attr-defined]


class TypingIndicator(QWidget):
    """Анимированные «три точки» — ИИ печатает ответ."""

    def __init__(self, theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self.theme = theme
        self._phase = 0.0
        self.setFixedSize(52, 22)
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self) -> None:
        self._phase += 0.32
        self.update()

    def hideEvent(self, event) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def showEvent(self, event) -> None:
        self._timer.start()
        super().showEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        base = QColor(get_palette(self.theme)["accent"])
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(3):
            wave = math.sin(self._phase - i * 0.9)
            c = QColor(base)
            c.setAlpha(int(90 + 165 * (0.5 + 0.5 * wave)))
            p.setBrush(c)
            y = self.height() / 2.0 - 3.5 * max(0.0, wave)
            p.drawEllipse(QPointF(10 + i * 16, y), 4.2, 4.2)
