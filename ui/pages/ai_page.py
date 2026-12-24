"""Современный интерфейс ИИ-Ассистента: диалоговый чат по PostgreSQL + подключение LLM."""

from __future__ import annotations

from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtCore import QSize, QObject, Qt, QThread, QUrl, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ai.base import AIResponse
from ai.manager import AIManager
from config import load_config
from services.catalog_service import ProductDTO, format_price
from ui.icons import line_icon
from ui.widgets.product_card import render_product_pixmap
from ui.animations import TypingIndicator, fade_in
from ui.widgets.brand_widgets import AvatarCircle


class _AIWorker(QObject):
    finished = Signal(object)  # AIResponse

    def __init__(
        self,
        ai_manager: AIManager,
        prompt: str,
        products: list[ProductDTO],
        history: list[dict[str, str]],
    ) -> None:
        super().__init__()
        self.ai_manager = ai_manager
        self.prompt = prompt
        self.products = products
        self.history = history

    def run(self) -> None:
        res = self.ai_manager.ask(self.prompt, self.products, self.history)
        self.finished.emit(res)


class AIPage(QWidget):
    open_product = Signal(int)

    def __init__(self, ai_manager: AIManager, parent=None) -> None:
        super().__init__(parent)
        self.ai_manager = ai_manager
        self.products: list[ProductDTO] = []
        self.products_by_id: dict[int, ProductDTO] = {}
        self.history: list[dict[str, str]] = []
        self._thread: QThread | None = None
        self._worker: _AIWorker | None = None
        self._typing_row: QWidget | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)

        # ── Шапка ИИ-раздела ─────────────────────────────────────────────────
        header_card = QFrame()
        header_card.setProperty("card", True)
        head = QHBoxLayout(header_card)
        head.setContentsMargins(16, 12, 16, 12)
        head.setSpacing(14)

        head.addWidget(AvatarCircle("AI", 42, "#6366f1", "#14b8a6"))

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("Помощник SmartPrice")
        title.setProperty("h1", True)
        title_col.addWidget(title)

        self.engine_lbl = QLabel(f"Активный движок: {self.ai_manager.status_label()}")
        self.engine_lbl.setProperty("muted", True)
        self.engine_lbl.setStyleSheet("font-size: 12px;")
        title_col.addWidget(self.engine_lbl)
        head.addLayout(title_col)
        head.addStretch()

        self.settings_toggle_btn = QPushButton("Настройки ИИ")
        self.settings_toggle_btn.setIcon(line_icon("admin", "#a882fa"))
        self.settings_toggle_btn.setCheckable(True)
        self.settings_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_toggle_btn.toggled.connect(self._toggle_settings)
        head.addWidget(self.settings_toggle_btn)

        clear_btn = QPushButton("Новый чат")
        clear_btn.setProperty("ghost", True)
        clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clear_btn.clicked.connect(self._clear_chat)
        head.addWidget(clear_btn)
        root.addWidget(header_card)

        # ── Панель настроек LLM (раскрывается по кнопке) ─────────────────────
        self.settings_card = QFrame()
        self.settings_card.setProperty("cardElevated", True)
        self.settings_card.hide()
        s_lay = QVBoxLayout(self.settings_card)
        s_lay.setContentsMargins(18, 14, 18, 14)
        s_lay.setSpacing(10)

        s_title = QLabel("Настройка провайдера ИИ (сохраняется в .env)")
        s_title.setProperty("h2", True)
        s_lay.addWidget(s_title)

        cfg = load_config()
        form = QFormLayout()
        form.setSpacing(8)
        self.provider_combo = QComboBox()
        self.provider_combo.addItem("Локальный Smart-движок (работает без API-ключа)", "local")
        self.provider_combo.addItem("OpenAI / OpenAI-совместимый API", "openai")
        self.provider_combo.addItem("Google Gemini API", "gemini")
        self.provider_combo.addItem("Ollama (локальная LLM на ПК)", "ollama")
        idx = self.provider_combo.findData(cfg.ai_provider)
        if idx >= 0:
            self.provider_combo.setCurrentIndex(idx)

        self.api_key_edit = QLineEdit(cfg.ai_api_key)
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText("sk-... или AIza... (не требуется для local / ollama)")

        self.model_edit = QLineEdit(cfg.ai_model)
        self.model_edit.setPlaceholderText("gemini-3.5-flash-lite / gpt-4o-mini / llama3.2")

        self.base_url_edit = QLineEdit(cfg.ai_base_url)
        self.base_url_edit.setPlaceholderText("Необязательно (для Gemini и OpenAI оставьте пустым)")

        form.addRow("Провайдер:", self.provider_combo)
        form.addRow("API-ключ:", self.api_key_edit)
        form.addRow("Модель:", self.model_edit)
        form.addRow("Base URL:", self.base_url_edit)
        s_lay.addLayout(form)

        s_btns = QHBoxLayout()
        self.gemini_key_btn = QPushButton("Получить бесплатный ключ Gemini ↗", self.settings_card)
        self.gemini_key_btn.setProperty("ghost", True)
        self.gemini_key_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.gemini_key_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("https://aistudio.google.com/apikey"))
        )
        s_btns.addWidget(self.gemini_key_btn)
        s_btns.addStretch()
        save_ai_btn = QPushButton("Сохранить и применить", self.settings_card)
        save_ai_btn.setProperty("primary", True)
        save_ai_btn.clicked.connect(self._save_ai_settings)
        s_btns.addWidget(save_ai_btn)
        s_lay.addLayout(s_btns)
        root.addWidget(self.settings_card)
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        self._sync_provider_hints(initial=True)

        # ── Быстрые сценарии (2x3 сетка) ─────────────────────────────────────
        self.welcome = QWidget()
        intro = QVBoxLayout(self.welcome)
        intro.setSpacing(14)
        intro.addStretch()
        mark = QLabel()
        mark.setPixmap(line_icon("ai", "#9864f9", True).pixmap(48, 48))
        intro.addWidget(mark, alignment=Qt.AlignmentFlag.AlignCenter)
        question = QLabel("Какую технику подберём?")
        question.setStyleSheet("font-size: 29px; font-weight: 750;")
        intro.addWidget(question, alignment=Qt.AlignmentFlag.AlignCenter)
        hint = QLabel("Укажите бюджет или назовите две модели для сравнения.")
        hint.setProperty("muted", True)
        intro.addWidget(hint, alignment=Qt.AlignmentFlag.AlignCenter)
        intro.addSpacing(12)
        grid = QGridLayout()
        grid.setSpacing(12)
        prompts = [
            ("catalog", "Топ-5 выгодных предложений", "Топ-5 самых выгодных скидок"),
            ("search", "Комплект до 500 000 ₸", "Собери комплект из ноутбука, мыши и наушников до 500 000"),
            ("compare", "iPhone 16 Pro или Galaxy S25?", "Сравни iPhone 16 Pro и Galaxy S25"),
            ("search", "Где дешевле PlayStation 5 Slim?", "Где дешевле PlayStation 5 Slim?"),
            ("favorites", "Наушники до 150 000 ₸", "Лучшие наушники до 150 000"),
            ("search", "Аналоги iPhone 16 Pro", "Найди аналоги дешевле iPhone 16 Pro"),
        ]
        for idx, (icon, label, query) in enumerate(prompts):
            btn = QPushButton(label)
            btn.setIcon(line_icon(icon, "#9a70ed"))
            btn.setProperty("chip", True)
            btn.setMinimumSize(300, 50)
            btn.setStyleSheet("text-align:left; padding-left:18px; font-size:14px;")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, q=query: self.send_prompt(q))
            grid.addWidget(btn, idx // 2, idx % 2)
        grid.setColumnMinimumWidth(0, 324)
        grid.setColumnMinimumWidth(1, 324)
        intro.addLayout(grid)
        intro.setAlignment(grid, Qt.AlignmentFlag.AlignHCenter)
        intro.addStretch()
        root.addWidget(self.welcome, 1)

        # ── Область сообщений ────────────────────────────────────────────────
        self.chat_scroll = QScrollArea()
        self.chat_scroll.setWidgetResizable(True)
        self.chat_host = QWidget()
        self.chat_layout = QVBoxLayout(self.chat_host)
        self.chat_layout.setContentsMargins(4, 6, 12, 6)
        self.chat_layout.setSpacing(12)
        self.chat_layout.addStretch()
        self.chat_scroll.setWidget(self.chat_host)
        root.addWidget(self.chat_scroll, 1)

        # ── Современный док ввода ────────────────────────────────────────────
        input_dock = QFrame()
        input_dock.setProperty("chatInputDock", True)
        dock_lay = QHBoxLayout(input_dock)
        dock_lay.setContentsMargins(10, 6, 8, 6)
        dock_lay.setSpacing(8)

        self.input_edit = QLineEdit()
        self.input_edit.setProperty("borderless", True)
        self.input_edit.setPlaceholderText("Спросите про бюджет, сравнение моделей или лучшую цену...")
        self.input_edit.returnPressed.connect(self._on_send_clicked)
        dock_lay.addWidget(self.input_edit, 1)

        self.send_btn = QPushButton("Отправить →")
        self.send_btn.setProperty("primary", True)
        self.send_btn.setFixedHeight(36)
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.clicked.connect(self._on_send_clicked)
        dock_lay.addWidget(self.send_btn)
        root.addWidget(input_dock)

        self._add_welcome_message()

    def _add_welcome_message(self) -> None:
        self.chat_scroll.hide()
        self.welcome.setVisible(not self.settings_toggle_btn.isChecked())

    def set_products(self, products: list[ProductDTO]) -> None:
        self.products = products
        self.products_by_id = {p.id: p for p in products}

    def _on_provider_changed(self) -> None:
        self._sync_provider_hints(initial=False)

    def _sync_provider_hints(self, initial: bool = False) -> None:
        prov = str(self.provider_combo.currentData() or "local")
        defaults = {"gemini": "gemini-3.5-flash-lite", "openai": "gpt-4o-mini", "ollama": "llama3.2"}
        known = {"", "gpt-4o-mini", "gemini-2.0-flash", "gemini-2.5-flash", "gemini-3.5-flash-lite", "llama3.2"}
        if not initial and prov in defaults and self.model_edit.text().strip() in known:
            self.model_edit.setText(defaults[prov])
        self.gemini_key_btn.setVisible(prov == "gemini")

    def _toggle_settings(self, checked: bool) -> None:
        self.settings_card.setVisible(checked)
        self.welcome.setVisible(not checked and not self.history)

    def _save_ai_settings(self) -> None:
        self.ai_manager.update_settings(
            provider=self.provider_combo.currentData(),
            api_key=self.api_key_edit.text(),
            model=self.model_edit.text(),
            base_url=self.base_url_edit.text(),
        )
        self.engine_lbl.setText(f"Активный движок: {self.ai_manager.status_label()}")
        self.settings_toggle_btn.setChecked(False)
        QMessageBox.information(
            self,
            "ИИ-модуль",
            f"Настройки сохранены!\nАктивный движок: {self.ai_manager.status_label()}",
        )

    def _clear_chat(self) -> None:
        self.history.clear()
        while self.chat_layout.count() > 1:
            item = self.chat_layout.takeAt(0)
            w = item.widget()
            if w:
                w.hide()
                w.deleteLater()
        self._add_welcome_message()

    def _on_send_clicked(self) -> None:
        text = self.input_edit.text().strip()
        if not text:
            return
        self.input_edit.clear()
        self.send_prompt(text)

    def send_prompt(self, prompt: str) -> None:
        clean = prompt.strip()
        if not clean or not self.send_btn.isEnabled():
            return

        self.welcome.hide()
        self.chat_scroll.show()
        self._append_user_bubble(clean)
        self.history.append({"role": "user", "content": clean})

        self.send_btn.setEnabled(False)
        self.send_btn.setText("Анализирую...")
        self._show_typing()

        self._thread = QThread()
        self._worker = _AIWorker(self.ai_manager, clean, list(self.products), list(self.history))
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._on_ai_response)
        self._worker.finished.connect(self._thread.quit)
        self._thread.finished.connect(self._thread.deleteLater)
        self._thread.start()

    def _show_typing(self) -> None:
        self._hide_typing()
        row = QWidget()
        r_lay = QHBoxLayout(row)
        r_lay.setContentsMargins(0, 0, 40, 0)
        r_lay.setSpacing(10)
        r_lay.addWidget(AvatarCircle("AI", 32, "#6366f1", "#14b8a6"))
        card = QFrame()
        card.setProperty("card", True)
        c_lay = QHBoxLayout(card)
        c_lay.setContentsMargins(14, 10, 14, 10)
        c_lay.addWidget(TypingIndicator())
        r_lay.addWidget(card)
        r_lay.addStretch()
        self.chat_layout.insertWidget(self.chat_layout.count() - 1, row)
        self._typing_row = row
        self._scroll_bottom()

    def _hide_typing(self) -> None:
        if self._typing_row is not None:
            self.chat_layout.removeWidget(self._typing_row)
            self._typing_row.hide()
            self._typing_row.deleteLater()
            self._typing_row = None

    def _on_ai_response(self, response: AIResponse) -> None:
        self._hide_typing()
        self.send_btn.setEnabled(True)
        self.send_btn.setText("Отправить →")
        self.history.append({"role": "assistant", "content": response.text})
        self._append_ai_card(response)

    def _append_user_bubble(self, text: str) -> None:
        row = QWidget()
        r_lay = QHBoxLayout(row)
        r_lay.setContentsMargins(0, 0, 0, 0)
        r_lay.addStretch()

        bubble = QFrame()
        bubble.setProperty("aiBubbleUser", True)
        b_lay = QVBoxLayout(bubble)
        b_lay.setContentsMargins(16, 11, 16, 11)
        lbl = QLabel(text)
        lbl._user_content = True
        lbl.setStyleSheet("color: #ffffff; font-weight: 600; background: transparent;")
        lbl.setWordWrap(True)
        lbl.setMaximumWidth(560)
        b_lay.addWidget(lbl)
        r_lay.addWidget(bubble)

        self.chat_layout.insertWidget(self.chat_layout.count() - 1, row)
        self._scroll_bottom()

    def _append_ai_card(self, response: AIResponse) -> None:
        row = QWidget()
        r_lay = QHBoxLayout(row)
        r_lay.setContentsMargins(0, 0, 40, 0)
        r_lay.setSpacing(10)
        r_lay.setAlignment(Qt.AlignmentFlag.AlignTop)

        r_lay.addWidget(AvatarCircle("AI", 32, "#6366f1", "#14b8a6"), alignment=Qt.AlignmentFlag.AlignTop)

        card = QFrame()
        card.setProperty("card", True)
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(16, 13, 16, 13)
        c_lay.setSpacing(8)

        head = QLabel(response.provider_name)
        head.setProperty("badge", "ai")
        head.setFixedHeight(22)
        c_lay.addWidget(head, alignment=Qt.AlignmentFlag.AlignLeft)

        body = QLabel()
        body.setTextFormat(Qt.TextFormat.MarkdownText)
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body._user_content = True
        body.setText(response.text)
        c_lay.addWidget(body)

        if response.suggested_product_ids:
            sug_row = QGridLayout()
            sug_row.setSpacing(8)
            for index, pid in enumerate(response.suggested_product_ids[:4]):
                prod = self.products_by_id.get(pid)
                if not prod:
                    continue
                btn = QPushButton(f"{prod.name}\n{format_price(prod.min_price)}")
                btn.setIcon(QIcon(render_product_pixmap(prod, 112, 88)))
                btn.setIconSize(QSize(56, 44))
                btn.setStyleSheet("text-align:left; padding:10px;")
                btn.setProperty("chip", True)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.clicked.connect(lambda _=False, p_id=pid: self.open_product.emit(p_id))
                sug_row.addWidget(btn, index // 2, index % 2)
            c_lay.addLayout(sug_row)

        r_lay.addWidget(card, 1)
        self.chat_layout.insertWidget(self.chat_layout.count() - 1, row)
        if self.isVisible():
            fade_in(row, 240)
        self._scroll_bottom()

    def _scroll_bottom(self) -> None:
        sb = self.chat_scroll.verticalScrollBar()
        sb.setValue(sb.maximum())
