"""Современное окно входа и регистрации с промо-панелью, 4-сегментным индикатором и чипами."""

from __future__ import annotations

import math
import re

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSequentialAnimationGroup,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from config import ASSETS_DIR, save_env_values
from services.auth_service import AuthService, UserDTO, check_password_security
from ui.animations import animate_window_open
from ui.icons import line_icon
from ui.theme import build_stylesheet, get_palette
from ui.widgets.brand_widgets import BrandLogoWidget

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


class EyeToggleButton(QPushButton):
    """Чёткая векторная кнопка «Показать / Скрыть пароль» на QPainter."""

    def __init__(self, theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.setCheckable(True)
        self.setFixedSize(34, 30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Показать пароль")
        self.setStyleSheet("background: transparent; border: none; padding: 0;")
        self.toggled.connect(self._update_tooltip)

    def _update_tooltip(self, shown: bool) -> None:
        self.setToolTip("Скрыть пароль" if shown else "Показать пароль")
        self.update()

    def set_theme(self, theme: str) -> None:
        self.theme = theme
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = get_palette(self.theme)

        color = QColor(pal["accent"]) if self.isChecked() else QColor(pal["muted"])
        if self.underMouse() and not self.isChecked():
            color = QColor(pal["text"])

        pen = QPen(color, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        cx, cy = self.width() / 2.0, self.height() / 2.0
        eye = QPainterPath()
        eye.moveTo(cx - 9.0, cy)
        eye.quadTo(cx, cy - 7.5, cx + 9.0, cy)
        eye.quadTo(cx, cy + 7.5, cx - 9.0, cy)
        p.drawPath(eye)

        p.setBrush(color if self.isChecked() else Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), 2.7, 2.7)

        if not self.isChecked():
            p.setPen(QPen(color, 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(cx - 7.5, cy + 6.5), QPointF(cx + 7.5, cy - 6.5))


class PasswordField(QFrame):
    """Поле ввода пароля с иконкой замка, подсветкой состояния и кнопкой просмотра."""

    textChanged = Signal(str)
    returnPressed = Signal()

    def __init__(self, placeholder: str = "Введите пароль", theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self.theme = theme
        self._focused = False
        self._state = "default"  # default | valid | error
        self.setObjectName("PasswordFieldBox")
        self.setFixedHeight(42)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(11, 2, 6, 2)
        lay.setSpacing(6)

        self._icon_lbl = QLabel(self)
        self._icon_lbl.setFixedSize(18, 18)
        self._icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._icon_lbl.setStyleSheet("background: transparent; border: none;")
        lay.addWidget(self._icon_lbl)

        self.line_edit = QLineEdit(self)
        self.line_edit.setPlaceholderText(placeholder)
        self.line_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.line_edit.setProperty("borderless", True)
        self.line_edit.setStyleSheet("background: transparent; border: none; padding: 4px 2px;")
        self.line_edit.textChanged.connect(self.textChanged.emit)
        self.line_edit.returnPressed.connect(self.returnPressed.emit)
        self.line_edit.installEventFilter(self)
        lay.addWidget(self.line_edit, 1)

        self.eye_btn = EyeToggleButton(theme, self)
        self.eye_btn.toggled.connect(self._toggle_visibility)
        lay.addWidget(self.eye_btn)

        self._apply_box_style()

    def set_theme(self, theme: str) -> None:
        self.theme = theme
        self.eye_btn.set_theme(theme)
        self._apply_box_style()

    def set_state(self, state: str) -> None:
        if self._state != state:
            self._state = state
            self._apply_box_style()

    def eventFilter(self, obj, event) -> bool:
        if obj is self.line_edit:
            if event.type() == event.Type.FocusIn:
                self._focused = True
                self._apply_box_style()
            elif event.type() == event.Type.FocusOut:
                self._focused = False
                self._apply_box_style()
        return super().eventFilter(obj, event)

    def _apply_box_style(self) -> None:
        pal = get_palette(self.theme)
        if self._state == "error":
            border = pal["danger"]
            icon_color = pal["danger"]
            width = "1.5px"
        elif self._state == "valid":
            border = pal["success"]
            icon_color = pal["success"]
            width = "1.5px" if self._focused else "1px"
        elif self._focused:
            border = pal["accent"]
            icon_color = pal["accent"]
            width = "1.5px"
        else:
            border = pal["border"]
            icon_color = pal["muted"]
            width = "1px"

        self._icon_lbl.setPixmap(line_icon("lock", icon_color).pixmap(16, 16))
        self.setStyleSheet(
            f"QFrame#PasswordFieldBox {{"
            f"  background-color: {pal['input_bg']};"
            f"  border: {width} solid {border};"
            f"  border-radius: 11px;"
            f"}}"
        )

    def _toggle_visibility(self, visible: bool) -> None:
        self.line_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )

    def is_password_visible(self) -> bool:
        return self.eye_btn.isChecked()

    def set_password_visible(self, visible: bool) -> None:
        self.eye_btn.setChecked(visible)

    def text(self) -> str:
        return self.line_edit.text()

    def setText(self, value: str) -> None:
        self.line_edit.setText(value)

    def clear(self) -> None:
        self.line_edit.clear()


class StrengthMeter(QWidget):
    """4-сегментный индикатор надёжности пароля с совместимым API value()/setValue()."""

    def __init__(self, theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self.theme = theme
        self._value = 0
        self.setFixedHeight(6)
        self.setMinimumWidth(120)

    def value(self) -> int:
        return self._value

    def setValue(self, val: int) -> None:
        clamped = max(0, min(100, int(val)))
        if clamped != self._value:
            self._value = clamped
            self.update()

    def set_theme(self, theme: str) -> None:
        self.theme = theme
        self.update()

    def active_color(self) -> str:
        pal = get_palette(self.theme)
        if self._value == 0:
            return pal["border_strong"]
        if self._value <= 40:
            return pal["danger"]
        if self._value <= 60:
            return pal["warning"]
        if self._value <= 80:
            return pal["accent"]
        return pal["success"]

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = get_palette(self.theme)

        segments = 4
        gap = 6.0
        seg_w = max(8.0, (self.width() - gap * (segments - 1)) / segments)
        h = float(self.height())
        radius = h / 2.0

        if self._value == 0:
            lit = 0
        elif self._value <= 40:
            lit = 1
        elif self._value <= 60:
            lit = 2
        elif self._value <= 80:
            lit = 3
        else:
            lit = 4

        lit_color = QColor(self.active_color())
        idle_color = QColor(pal["secondary"])
        p.setPen(Qt.PenStyle.NoPen)

        for i in range(segments):
            x = i * (seg_w + gap)
            p.setBrush(lit_color if i < lit else idle_color)
            p.drawRoundedRect(QRectF(x, 0.0, seg_w, h), radius, radius)
        p.end()


class RuleChip(QFrame):
    """Компактный тег-чип требования к паролю с векторной галочкой."""

    def __init__(self, text: str, theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self.theme = theme
        self._ok = False
        self.setFixedHeight(25)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(7, 0, 8, 0)
        lay.setSpacing(4)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._icon = QLabel(self)
        self._icon.setFixedSize(12, 12)
        self._icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._icon.setStyleSheet("background: transparent; border: none;")
        lay.addWidget(self._icon)
        self._icon.hide()

        self._label = QLabel(text, self)
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._label)
        self._apply_style()

    def set_state(self, ok: bool, theme: str) -> None:
        self._ok = ok
        self.theme = theme
        self._apply_style()

    def _apply_style(self) -> None:
        pal = get_palette(self.theme)
        if self._ok:
            self._icon.setPixmap(line_icon("check", pal["success"]).pixmap(11, 11))
            self._icon.show()
            self.setStyleSheet(
                f"QFrame {{ background-color: {pal['success_soft']}; "
                f"border: 1px solid {pal['success']}; border-radius: 9px; }}"
            )
            self._label.setStyleSheet(
                f"color: {pal['success']}; font-size: 11px; font-weight: 700; "
                f"background: transparent; border: none;"
            )
        else:
            self._icon.hide()
            self.setStyleSheet(
                f"QFrame {{ background-color: {pal['input_bg']}; "
                f"border: 1px solid {pal['border']}; border-radius: 9px; }}"
            )
            self._label.setStyleSheet(
                f"color: {pal['muted']}; font-size: 11px; font-weight: 600; "
                f"background: transparent; border: none;"
            )


class AuthCoverPanel(QWidget):
    """Левая промо-панель со свечением, орбитами, артом и стеклянными карточками преимуществ."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedWidth(388)
        self._art = QPixmap(str(ASSETS_DIR / "headphones.png"))
        if not self._art.isNull():
            self._art = self._art.scaled(
                210, 210, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )

        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 26)
        lay.setSpacing(12)

        # Верхний бейдж бренда
        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(BrandLogoWidget(32, self))
        brand = QLabel("SmartPrice", self)
        brand.setStyleSheet("color: #ffffff; font-size: 16px; font-weight: 800; background: transparent;")
        top.addWidget(brand)
        top.addStretch()
        lay.addLayout(top)

        # Место под парящий арт
        lay.addSpacing(202)

        heading = QLabel("Цена имеет значение", self)
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading.setStyleSheet("color: #ffffff; font-size: 25px; font-weight: 800; background: transparent;")
        lay.addWidget(heading)

        caption = QLabel("Сравнивайте предложения магазинов\nи узнавайте о снижении цены.", self)
        caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        caption.setStyleSheet("color: #dfd4ff; font-size: 13px; background: transparent;")
        lay.addWidget(caption)

        lay.addStretch(1)

        # 3 стеклянные карточки преимуществ
        features = [
            ("compare", "Сравнение цен в 10+ магазинах"),
            ("bell", "Уведомления о снижении цены"),
            ("ai", "ИИ-подбор техники под бюджет"),
        ]
        for icon_name, text in features:
            pill = QFrame(self)
            pill.setStyleSheet(
                "QFrame { background-color: rgba(255, 255, 255, 18); "
                "border: 1px solid rgba(255, 255, 255, 34); border-radius: 12px; }"
            )
            p_lay = QHBoxLayout(pill)
            p_lay.setContentsMargins(11, 8, 12, 8)
            p_lay.setSpacing(10)

            badge = QLabel(pill)
            badge.setFixedSize(28, 28)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setPixmap(line_icon(icon_name, "#ffffff").pixmap(15, 15))
            badge.setStyleSheet(
                "background-color: rgba(255, 255, 255, 28); border: none; border-radius: 9px;"
            )
            p_lay.addWidget(badge)

            lbl = QLabel(text, pill)
            lbl.setStyleSheet(
                "color: #f6f3ff; font-size: 12.5px; font-weight: 600; border: none; background: transparent;"
            )
            p_lay.addWidget(lbl, 1)
            lay.addWidget(pill)

    def paintEvent(self, event) -> None:
        w, h = self.width(), self.height()
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)

        bg = QLinearGradient(0, 0, w, h)
        bg.setColorAt(0.0, QColor("#171133"))
        bg.setColorAt(0.48, QColor("#301d6b"))
        bg.setColorAt(1.0, QColor("#6739cf"))
        p.fillRect(self.rect(), bg)

        cx, cy = w * 0.5, 152.0

        # Мягкое радиальное свечение за артом
        glow = QRadialGradient(QPointF(cx, cy), 165.0)
        glow.setColorAt(0.0, QColor(206, 152, 255, 145))
        glow.setColorAt(0.55, QColor(124, 72, 238, 65))
        glow.setColorAt(1.0, QColor(124, 72, 238, 0))
        p.fillRect(self.rect(), glow)

        # Лёгкий мятный блик снизу справа
        mint_glow = QRadialGradient(QPointF(w * 0.85, h * 0.88), 180.0)
        mint_glow.setColorAt(0.0, QColor(94, 234, 212, 42))
        mint_glow.setColorAt(1.0, QColor(94, 234, 212, 0))
        p.fillRect(self.rect(), mint_glow)

        # Декоративные орбиты (в стиле главного экрана)
        p.save()
        p.translate(cx, cy)
        p.rotate(-18)
        for radius, angle in ((88.0, 0.55), (116.0, 2.35), (144.0, 4.15)):
            p.setPen(QPen(QColor(235, 224, 255, 42), 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(0, 0), radius, radius * 0.52)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#bafdf4"))
            p.drawEllipse(QPointF(radius * math.cos(angle), radius * 0.52 * math.sin(angle)), 2.8, 2.8)
        p.restore()

        # Парящий арт наушников
        if not self._art.isNull():
            aw, ah = self._art.width(), self._art.height()
            p.drawPixmap(int(cx - aw / 2), int(cy - ah / 2), self._art)

        # Тонкая правая граница-разделитель
        p.setPen(QPen(QColor(255, 255, 255, 24), 1.0))
        p.drawLine(w - 1, 0, w - 1, h)
        p.end()


class AuthDialog(QDialog):
    """Отдельное окно входа и регистрации со скользящими вкладками и живой валидацией."""

    theme_changed = Signal(str)

    def __init__(
        self,
        theme: str = "dark",
        initial_tab: str = "login",
        allow_guest: bool = True,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.theme = theme
        self.allow_guest = allow_guest
        self.authenticated_user: UserDTO | None = None
        self.continued_as_guest: bool = False
        self._mode = "login"
        self._opened_once = False
        self._shake_anim: QSequentialAnimationGroup | None = None

        self.setWindowTitle("SmartPrice — Вход и регистрация")
        screen = self.screen().availableGeometry()
        wide = screen.width() >= 920
        dialog_h = min(668, max(596, screen.height() - 60))
        self.setFixedSize(880 if wide else 496, dialog_h)
        self.setModal(True)

        self._build_ui(wide)
        self._apply_theme_styles()
        self.switch_mode(initial_tab, animate=False)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._opened_once:
            self._opened_once = True
            animate_window_open(self, 210)
        QTimer.singleShot(0, lambda: self._position_seg_indicator(animate=False))

    def _build_ui(self, wide: bool) -> None:
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        if wide:
            self.cover_panel = AuthCoverPanel(self)
            outer.addWidget(self.cover_panel)

        self.form_pane = QWidget(self)
        root = QVBoxLayout(self.form_pane)
        root.setContentsMargins(30, 22, 30, 20)
        root.setSpacing(12)
        outer.addWidget(self.form_pane, 1)

        # ── Шапка с заголовком, темой и языком ───────────────────────────────
        head = QHBoxLayout()
        head.setSpacing(10)
        if not wide:
            head.addWidget(BrandLogoWidget(40, self.form_pane))

        h_txt = QVBoxLayout()
        h_txt.setSpacing(2)
        title = QLabel("SmartPrice ID", self.form_pane)
        title.setProperty("h1", True)
        sub = QLabel("Сохраняйте товары и следите за ценами", self.form_pane)
        sub.setProperty("muted", True)
        sub.setStyleSheet("font-size: 12px;")
        h_txt.addWidget(title)
        h_txt.addWidget(sub)
        head.addLayout(h_txt)
        head.addStretch()

        self.theme_btn = QPushButton(self.form_pane)
        self.theme_btn.setProperty("ghost", True)
        self.theme_btn.setFixedSize(36, 34)
        self.theme_btn.setIconSize(QSize(17, 17))
        self.theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_btn.clicked.connect(self._toggle_theme)
        head.addWidget(self.theme_btn)

        if self.parent() is None:
            from ui.i18n import active, language

            self.lang_btn = QPushButton("РУС" if active() else "ҚАЗ", self.form_pane)
            self.lang_btn.setProperty("ghost", True)
            self.lang_btn.setFixedHeight(34)
            self.lang_btn.setStyleSheet("padding: 4px 10px; font-size: 12px; font-weight: 700;")
            self.lang_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.lang_btn.setCheckable(True)
            self.lang_btn.setChecked(active())
            self.lang_btn.toggled.connect(language().switch)
            self.lang_btn.toggled.connect(lambda checked: self.lang_btn.setText("РУС" if checked else "ҚАЗ"))
            head.addWidget(self.lang_btn)

        root.addLayout(head)

        # ── Скользящий переключатель Вход / Регистрация ──────────────────────
        self.seg_frame = QFrame(self.form_pane)
        self.seg_frame.setObjectName("AuthSegFrame")
        self.seg_frame.setFixedHeight(44)
        seg_lay = QHBoxLayout(self.seg_frame)
        seg_lay.setContentsMargins(4, 4, 4, 4)
        seg_lay.setSpacing(4)

        self.seg_indicator = QFrame(self.seg_frame)
        self.seg_indicator.setObjectName("AuthSegIndicator")
        self.seg_indicator.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.seg_indicator.lower()
        self._seg_anim = QPropertyAnimation(self.seg_indicator, b"geometry", self)
        self._seg_anim.setDuration(210)
        self._seg_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self.tab_login_btn = QPushButton("Вход в профиль", self.seg_frame)
        self.tab_login_btn.setCheckable(True)
        self.tab_login_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tab_login_btn.clicked.connect(lambda: self.switch_mode("login"))

        self.tab_reg_btn = QPushButton("Регистрация", self.seg_frame)
        self.tab_reg_btn.setCheckable(True)
        self.tab_reg_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tab_reg_btn.clicked.connect(lambda: self.switch_mode("register"))

        seg_lay.addWidget(self.tab_login_btn, 1)
        seg_lay.addWidget(self.tab_reg_btn, 1)
        root.addWidget(self.seg_frame)

        # ── Стек форм без лишней внешней рамки ───────────────────────────────
        self.stack = QStackedWidget(self.form_pane)
        self.stack.addWidget(self._build_login_page())
        self.stack.addWidget(self._build_register_page())
        root.addWidget(self.stack, 1)

        # Баннер ошибки
        self.error_lbl = QLabel("", self.form_pane)
        self.error_lbl.setWordWrap(True)
        self.error_lbl.hide()
        root.addWidget(self.error_lbl)

        # ── Вход как гость ───────────────────────────────────────────────────
        if self.allow_guest:
            sep_row = QHBoxLayout()
            sep_row.setSpacing(10)
            self._sep_left = QFrame(self.form_pane)
            self._sep_left.setProperty("divider", True)
            self._sep_left.setFixedHeight(1)
            sep_lbl = QLabel("или", self.form_pane)
            sep_lbl.setProperty("muted", True)
            sep_lbl.setStyleSheet("font-size: 11px; font-weight: 600;")
            self._sep_right = QFrame(self.form_pane)
            self._sep_right.setProperty("divider", True)
            self._sep_right.setFixedHeight(1)
            sep_row.addWidget(self._sep_left, 1)
            sep_row.addWidget(sep_lbl)
            sep_row.addWidget(self._sep_right, 1)
            root.addLayout(sep_row)

            guest_btn = QPushButton("Продолжить как гость", self.form_pane)
            guest_btn.setProperty("ghost", True)
            guest_btn.setFixedHeight(36)
            guest_btn.setStyleSheet("font-size: 13px; font-weight: 600; padding: 4px 12px; border-radius: 10px;")
            guest_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            guest_btn.clicked.connect(self._continue_guest)
            root.addWidget(guest_btn)

    def _make_field_label(self, text: str, parent: QWidget) -> QLabel:
        lbl = QLabel(text, parent)
        lbl.setStyleSheet("font-size: 12.5px; font-weight: 600;")
        return lbl

    def _build_login_page(self) -> QWidget:
        page = QWidget(self.stack)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.setSpacing(8)
        lay.addStretch(1)

        lay.addWidget(self._make_field_label("Электронная почта", page))
        self.login_email = QLineEdit(page)
        self.login_email.setPlaceholderText("name@example.com")
        self.login_email.setFixedHeight(42)
        self._login_email_action = self.login_email.addAction(
            line_icon("mail", get_palette(self.theme)["muted"]),
            QLineEdit.ActionPosition.LeadingPosition,
        )
        self.login_email.returnPressed.connect(self._do_login)
        lay.addWidget(self.login_email)

        lay.addSpacing(6)
        lay.addWidget(self._make_field_label("Пароль", page))
        self.login_password = PasswordField("Введите ваш пароль", self.theme, page)
        self.login_password.returnPressed.connect(self._do_login)
        lay.addWidget(self.login_password)

        lay.addSpacing(12)
        self.login_submit_btn = QPushButton("Войти в профиль →", page)
        self.login_submit_btn.setProperty("primary", True)
        self.login_submit_btn.setFixedHeight(44)
        self.login_submit_btn.setStyleSheet("font-size: 14px; border-radius: 11px;")
        self.login_submit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.login_submit_btn.clicked.connect(self._do_login)
        lay.addWidget(self.login_submit_btn)

        switch_row = QHBoxLayout()
        switch_row.setContentsMargins(0, 8, 0, 0)
        switch_row.setSpacing(6)
        switch_row.addStretch()
        hint_lbl = QLabel("Нет аккаунта?", page)
        hint_lbl.setProperty("muted", True)
        hint_lbl.setStyleSheet("font-size: 12.5px;")
        switch_row.addWidget(hint_lbl)
        self._to_reg_link = QPushButton("Создать профиль", page)
        self._to_reg_link.setCursor(Qt.CursorShape.PointingHandCursor)
        self._to_reg_link.clicked.connect(lambda: self.switch_mode("register"))
        switch_row.addWidget(self._to_reg_link)
        switch_row.addStretch()
        lay.addLayout(switch_row)

        lay.addStretch(2)
        return page

    def _build_register_page(self) -> QWidget:
        page = QWidget(self.stack)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(7)

        lay.addWidget(self._make_field_label("Имя пользователя", page))
        self.reg_name = QLineEdit(page)
        self.reg_name.setPlaceholderText("Например: Медет")
        self.reg_name.setFixedHeight(40)
        self._reg_name_action = self.reg_name.addAction(
            line_icon("user", get_palette(self.theme)["muted"]),
            QLineEdit.ActionPosition.LeadingPosition,
        )
        lay.addWidget(self.reg_name)

        lay.addWidget(self._make_field_label("Электронная почта", page))
        self.reg_email = QLineEdit(page)
        self.reg_email.setPlaceholderText("name@example.com")
        self.reg_email.setFixedHeight(40)
        self._reg_email_action = self.reg_email.addAction(
            line_icon("mail", get_palette(self.theme)["muted"]),
            QLineEdit.ActionPosition.LeadingPosition,
        )
        self._reg_email_ok_action = self.reg_email.addAction(
            line_icon("check", get_palette(self.theme)["success"]),
            QLineEdit.ActionPosition.TrailingPosition,
        )
        self._reg_email_ok_action.setVisible(False)
        self.reg_email.textChanged.connect(self._on_reg_email_changed)
        lay.addWidget(self.reg_email)

        lay.addWidget(self._make_field_label("Пароль", page))
        self.reg_password = PasswordField("Создайте надёжный пароль", self.theme, page)
        self.reg_password.textChanged.connect(self._update_password_checks)
        lay.addWidget(self.reg_password)

        # 4-сегментный индикатор надёжности пароля
        strength_row = QHBoxLayout()
        strength_row.setContentsMargins(2, 2, 2, 0)
        strength_row.setSpacing(10)
        self.strength_bar = StrengthMeter(self.theme, page)
        strength_row.addWidget(self.strength_bar, 1)

        self.strength_label = QLabel("Введите пароль", page)
        self.strength_label.setProperty("muted", True)
        self.strength_label.setStyleSheet("font-size: 11px; font-weight: 700;")
        strength_row.addWidget(self.strength_label)
        lay.addLayout(strength_row)

        # Компактные чипы требований безопасности (2×3)
        chips_grid = QGridLayout()
        chips_grid.setContentsMargins(0, 2, 0, 2)
        chips_grid.setHorizontalSpacing(6)
        chips_grid.setVerticalSpacing(6)

        self.rule_labels: dict[str, RuleChip] = {}
        self._rule_spec = [
            ("len", "8+ симв."),
            ("upper", "A–Z"),
            ("lower", "a–z"),
            ("digit", "0–9"),
            ("special", "!@#…"),
            ("match", "Совпадают"),
        ]
        for index, (key, text) in enumerate(self._rule_spec):
            chip = RuleChip(text, self.theme, page)
            chips_grid.addWidget(chip, index // 3, index % 3)
            self.rule_labels[key] = chip
        lay.addLayout(chips_grid)

        lay.addWidget(self._make_field_label("Подтвердите пароль", page))
        self.reg_confirm = PasswordField("Повторите пароль", self.theme, page)
        self.reg_confirm.textChanged.connect(self._update_password_checks)
        self.reg_confirm.returnPressed.connect(self._do_register)
        lay.addWidget(self.reg_confirm)

        lay.addSpacing(6)
        self.reg_submit_btn = QPushButton("Создать аккаунт →", page)
        self.reg_submit_btn.setProperty("primary", True)
        self.reg_submit_btn.setFixedHeight(44)
        self.reg_submit_btn.setStyleSheet("font-size: 14px; border-radius: 11px;")
        self.reg_submit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reg_submit_btn.clicked.connect(self._do_register)
        lay.addWidget(self.reg_submit_btn)

        lay.addStretch(1)
        self._update_password_checks()
        return page

    # ── Тема и скользящий переключатель ──────────────────────────────────────

    def _toggle_theme(self) -> None:
        new_theme = "light" if self.theme == "dark" else "dark"
        self.theme = new_theme
        app = QApplication.instance()
        if app is not None:
            app.setProperty("sp_theme", new_theme)
            app.setStyleSheet(build_stylesheet(new_theme))
        save_env_values({"APP_THEME": new_theme})
        self._apply_theme_styles()
        self.theme_changed.emit(new_theme)

    def _apply_theme_styles(self) -> None:
        pal = get_palette(self.theme)
        self.theme_btn.setIcon(line_icon("sun" if self.theme == "dark" else "moon", pal["text"]))
        self.theme_btn.setToolTip("Светлая тема" if self.theme == "dark" else "Тёмная тема")

        self.seg_frame.setStyleSheet(
            f"QFrame#AuthSegFrame {{ background-color: {pal['input_bg']}; "
            f"border: 1px solid {pal['border']}; border-radius: 12px; }}"
        )
        self.seg_indicator.setStyleSheet(
            "QFrame#AuthSegIndicator { "
            "background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #8044eb, stop:1 #5f48de); "
            "border: none; border-radius: 9px; }"
        )
        self.error_lbl.setStyleSheet(
            f"background-color: {pal['danger_soft']}; color: {pal['danger']}; "
            f"border: 1px solid {pal['danger']}; border-radius: 10px; "
            f"padding: 8px 12px; font-size: 12px; font-weight: 600;"
        )
        self._to_reg_link.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none; color: {pal['accent']}; "
            f"font-size: 12.5px; font-weight: 700; padding: 2px 4px; }}"
            f"QPushButton:hover {{ text-decoration: underline; }}"
        )

        # Обновляем иконки полей
        self._login_email_action.setIcon(line_icon("mail", pal["muted"]))
        self._reg_name_action.setIcon(line_icon("user", pal["muted"]))
        self._reg_email_action.setIcon(line_icon("mail", pal["muted"]))
        self._reg_email_ok_action.setIcon(line_icon("check", pal["success"]))

        self.login_password.set_theme(self.theme)
        self.reg_password.set_theme(self.theme)
        self.reg_confirm.set_theme(self.theme)
        self.strength_bar.set_theme(self.theme)

        self._style_seg_buttons()
        self._update_password_checks()
        self._on_reg_email_changed(self.reg_email.text())

    def _style_seg_buttons(self) -> None:
        pal = get_palette(self.theme)
        is_reg = self._mode == "register"
        active_css = "background: transparent; color: #ffffff; border: none; border-radius: 9px; padding: 6px; font-weight: 700;"
        idle_css = f"background: transparent; color: {pal['muted']}; border: none; border-radius: 9px; padding: 6px; font-weight: 600;"
        self.tab_login_btn.setStyleSheet(idle_css if is_reg else active_css)
        self.tab_reg_btn.setStyleSheet(active_css if is_reg else idle_css)

    def _position_seg_indicator(self, animate: bool = True) -> None:
        btn = self.tab_reg_btn if self._mode == "register" else self.tab_login_btn
        target = btn.geometry()
        if target.width() <= 1 or target.height() <= 1:
            return
        self._seg_anim.stop()
        self.seg_indicator.show()
        self.seg_indicator.lower()
        if not animate or not self.seg_indicator.geometry().isValid() or self.seg_indicator.width() <= 1:
            self.seg_indicator.setGeometry(target)
            return
        self._seg_anim.setStartValue(self.seg_indicator.geometry())
        self._seg_anim.setEndValue(target)
        self._seg_anim.start()

    def switch_mode(self, mode: str, animate: bool = True) -> None:
        is_reg = mode == "register"
        self._mode = "register" if is_reg else "login"
        self.stack.setCurrentIndex(1 if is_reg else 0)
        self.tab_login_btn.setChecked(not is_reg)
        self.tab_reg_btn.setChecked(is_reg)
        self.error_lbl.hide()
        self.login_password.set_state("default")
        self._style_seg_buttons()
        self._position_seg_indicator(animate=animate and self.isVisible())

    # ── Живая валидация полей ────────────────────────────────────────────────

    def _on_reg_email_changed(self, text: str) -> None:
        cleaned = text.strip()
        ok = bool(_EMAIL_RE.match(cleaned))
        self._reg_email_ok_action.setVisible(ok)
        pal = get_palette(self.theme)
        self._reg_email_action.setIcon(line_icon("mail", pal["success"] if ok else pal["muted"]))

    def _update_password_checks(self) -> None:
        pw = self.reg_password.text()
        confirm = self.reg_confirm.text()
        res = check_password_security(pw)
        matches = bool(pw) and pw == confirm

        pal = get_palette(self.theme)
        status_map = {
            "len": res.has_min_length,
            "upper": res.has_upper,
            "lower": res.has_lower,
            "digit": res.has_digit,
            "special": res.has_special,
            "match": matches,
        }

        for key, ok in status_map.items():
            self.rule_labels[key].set_state(ok, self.theme)

        pct = res.strength_percent
        self.strength_bar.setValue(pct)
        self.strength_label.setText(res.strength_label)

        bar_color = self.strength_bar.active_color()
        self.strength_label.setStyleSheet(
            f"color: {bar_color if pct > 0 else pal['muted']}; font-size: 11px; font-weight: 700;"
        )

        # Подсветка рамки полей пароля
        if not pw:
            self.reg_password.set_state("default")
        elif res.is_valid:
            self.reg_password.set_state("valid")
        else:
            self.reg_password.set_state("default")

        if not confirm:
            self.reg_confirm.set_state("default")
        elif matches:
            self.reg_confirm.set_state("valid")
        else:
            self.reg_confirm.set_state("error")

    # ── Ошибки, встряска и авторизация ───────────────────────────────────────

    def _shake_current_form(self) -> None:
        if not self.isVisible():
            return
        target = self.stack.currentWidget()
        if target is None:
            return
        if self._shake_anim is not None:
            try:
                self._shake_anim.stop()
            except RuntimeError:
                pass
        origin = target.pos()
        seq = QSequentialAnimationGroup(self)
        for dx in (-7, 7, -5, 5, -2, 0):
            step = QPropertyAnimation(target, b"pos", seq)
            step.setDuration(34)
            step.setEndValue(origin + QPoint(dx, 0))
            seq.addAnimation(step)
        self._shake_anim = seq
        seq.start(QSequentialAnimationGroup.DeletionPolicy.DeleteWhenStopped)

    def _show_error(self, message: str) -> None:
        self.error_lbl.setText(f"×  {message}")
        self.error_lbl.show()
        self._shake_current_form()

    def _do_login(self) -> None:
        self.error_lbl.hide()
        self.login_password.set_state("default")
        user, msg = AuthService.login(self.login_email.text(), self.login_password.text())
        if not user:
            self.login_password.set_state("error")
            self._show_error(msg)
            return
        self.authenticated_user = user
        self.accept()

    def _do_register(self) -> None:
        self.error_lbl.hide()
        pw = self.reg_password.text()
        confirm = self.reg_confirm.text()
        if pw != confirm:
            self.reg_confirm.set_state("error")
            self._show_error("Пароли не совпадают. Проверьте ввод (можно нажать значок глаза).")
            return
        user, msg = AuthService.register(self.reg_name.text(), self.reg_email.text(), pw)
        if not user:
            self._show_error(msg)
            return
        self.authenticated_user = user
        self.accept()

    def _continue_guest(self) -> None:
        self.authenticated_user = None
        self.continued_as_guest = True
        self.accept()
