"""Админ-панель: управление товарами/магазинами/ценами, аналитика и настройка PostgreSQL."""

from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from config import APP_DIR, DEMO_MODE, IMAGES_DIR, load_config, save_env_values
from db.database import check_connection, init_db
from db.seed import CATEGORY_META, seed_database
from scrapers.feed_importer import export_catalog_csv_template, import_feed_file, import_feed_url
from scrapers.sync_service import PriceSyncService, SyncResult
from services.analytics_service import AnalyticsService
from services.auth_service import ROLE_LABELS, VALID_ROLES, AuthService, UserDTO
from services.catalog_service import ProductDTO, StoreDTO, format_price
from ui.widgets.charts import BarChartWidget, LineChartWidget


class _SyncWorker(QObject):
    progress = Signal(int, int, str)
    finished = Signal(object)  # SyncResult

    def run(self) -> None:
        res = PriceSyncService.sync_all_linked_prices(
            progress_cb=lambda cur, tot, msg: self.progress.emit(cur, tot, msg)
        )
        self.finished.emit(res)


class AdminPage(QWidget):
    catalog_updated = Signal()
    sync_completed = Signal(object)  # SyncResult
    auto_sync_changed = Signal(bool, int)  # enabled, minutes

    def __init__(self, theme: str = "dark", parent=None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.current_user: UserDTO | None = None
        self.products: list[ProductDTO] = []
        self.stores: list[StoreDTO] = []
        self._sync_thread: QThread | None = None
        self._sync_worker: _SyncWorker | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        head = QHBoxLayout()
        title = QLabel("⚙ Админ-панель и Аналитика")
        title.setProperty("h1", True)
        head.addWidget(title)

        self.role_badge = QLabel("🛡 Нет доступа")
        self.role_badge.setProperty("badge", "ai")
        head.addWidget(self.role_badge)

        head.addStretch()
        refresh_btn = QPushButton("↻ Обновить данные")
        refresh_btn.clicked.connect(self._refresh_all_admin_tabs)
        head.addWidget(refresh_btn)
        root.addLayout(head)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_manage_tab(), "Управление каталогом")
        self.tabs.addTab(self._build_sync_tab(), "↻ Синхронизация цен")
        self.tabs.addTab(self._build_analytics_tab(), "Аналитика")
        self.tabs.addTab(self._build_users_tab(), "👥 Пользователи и роли")
        self.tabs.addTab(self._build_db_tab(), "PostgreSQL")
        self._tab_permissions: list[tuple[int, str]] = [
            (0, "catalog.write"),
            (1, "prices.sync"),
            (2, "analytics.view"),
            (3, "users.manage"),
            (4, "db.manage"),
        ]
        root.addWidget(self.tabs, 1)

    def _build_users_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(10)

        info_card = QFrame()
        info_card.setProperty("insightBox", True)
        i_lay = QVBoxLayout(info_card)
        i_lay.setContentsMargins(14, 10, 14, 10)
        i_lay.setSpacing(4)
        i_title = QLabel("🛡 Управление доступом на основе ролей (RBAC)")
        i_title.setStyleSheet("font-weight: 800; font-size: 13px;")
        i_desc = QLabel(
            "• <b>Покупатель (user)</b> — витрина, сравнение, избранное, корзина, заказы и уведомления о ценах.<br>"
            "• <b>Модератор (moderator)</b> — редактирование каталога, цен и запуск синхронизации.<br>"
            "• <b>Администратор (admin)</b> — полный доступ: аналитика, управление ролями и настройка PostgreSQL."
        )
        i_desc.setProperty("muted", True)
        i_desc.setWordWrap(True)
        i_lay.addWidget(i_title)
        i_lay.addWidget(i_desc)
        lay.addWidget(info_card)

        self.users_table = QTableWidget(0, 5)
        self.users_table.setHorizontalHeaderLabels(["ID", "Пользователь", "Email", "Регистрация", "Роль (RBAC)"])
        self.users_table.verticalHeader().setVisible(False)
        self.users_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.users_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.users_table.setAlternatingRowColors(True)
        uh = self.users_table.horizontalHeader()
        uh.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        uh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        uh.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        uh.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        uh.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.users_table.setColumnWidth(0, 52)
        self.users_table.setColumnWidth(4, 260)
        lay.addWidget(self.users_table, 1)
        return tab

    def set_current_user(self, user: UserDTO | None) -> None:
        self.current_user = user
        if user and user.can_access_admin:
            self.role_badge.setText(f"🛡 Роль: {user.role_label}")
        else:
            self.role_badge.setText("🛡 Нет доступа")

        first_visible: int | None = None
        for idx, perm in self._tab_permissions:
            allowed = bool(user and user.has_permission(perm))
            self.tabs.setTabVisible(idx, allowed)
            if allowed and first_visible is None:
                first_visible = idx

        if first_visible is not None and not self.tabs.isTabVisible(self.tabs.currentIndex()):
            self.tabs.setCurrentIndex(first_visible)

        self._refresh_all_admin_tabs()

    def _refresh_all_admin_tabs(self) -> None:
        self.refresh_analytics()
        self.refresh_users()

    def refresh_users(self) -> None:
        if not self.current_user or not self.current_user.has_permission("users.manage"):
            self.users_table.setRowCount(0)
            return

        users, err = AuthService.get_all_users(self.current_user)
        if err:
            self.users_table.setRowCount(0)
            return

        self.users_table.setRowCount(len(users))
        for row, u in enumerate(users):
            self.users_table.setRowHeight(row, 48)
            self.users_table.setItem(row, 0, QTableWidgetItem(str(u.id)))
            is_self = self.current_user.id == u.id
            name_txt = f"{u.name} (вы)" if is_self else u.name
            self.users_table.setItem(row, 1, QTableWidgetItem(name_txt))
            self.users_table.setItem(row, 2, QTableWidgetItem(u.email))
            self.users_table.setItem(row, 3, QTableWidgetItem(u.created_at.strftime("%d.%m.%Y")))

            cell = QWidget()
            c_lay = QHBoxLayout(cell)
            c_lay.setContentsMargins(6, 4, 6, 4)
            c_lay.setSpacing(6)

            role_combo = QComboBox()
            for r_key in VALID_ROLES:
                role_combo.addItem(ROLE_LABELS[r_key], r_key)
            idx = role_combo.findData(u.role)
            if idx >= 0:
                role_combo.setCurrentIndex(idx)
            role_combo.setEnabled(not is_self)
            c_lay.addWidget(role_combo, 1)

            save_btn = QPushButton("Сохранить")
            save_btn.setProperty("primary", not is_self)
            save_btn.setFixedHeight(30)
            save_btn.setStyleSheet("padding: 3px 10px; font-size: 11px;")
            save_btn.setEnabled(not is_self)
            save_btn.clicked.connect(
                lambda _=False, uid=u.id, cb=role_combo: self._change_user_role(uid, str(cb.currentData()))
            )
            c_lay.addWidget(save_btn)
            self.users_table.setCellWidget(row, 4, cell)

    def _change_user_role(self, target_user_id: int, new_role: str) -> None:
        ok, msg = AuthService.update_user_role(self.current_user, target_user_id, new_role)
        if ok:
            QMessageBox.information(self, "Роли пользователей (RBAC)", msg)
            self.refresh_users()
        else:
            QMessageBox.warning(self, "Доступ / Ошибка", msg)
            self.refresh_users()

    def _build_manage_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setSpacing(14)

        top_row = QHBoxLayout()
        top_row.setSpacing(14)

        # Форма добавления товара
        prod_card = QFrame()
        prod_card.setProperty("card", True)
        p_lay = QVBoxLayout(prod_card)
        p_lay.setContentsMargins(16, 14, 16, 14)
        p_title = QLabel("Добавить товар")
        p_title.setProperty("h2", True)
        p_lay.addWidget(p_title)

        p_form = QFormLayout()
        self.prod_name = QLineEdit()
        self.prod_name.setPlaceholderText("Например: iPhone 17 Pro")
        self.prod_cat = QComboBox()
        for key, meta in CATEGORY_META.items():
            self.prod_cat.addItem(f"{meta['icon']} {meta['label']}", key)
        self.prod_desc = QLineEdit()
        self.prod_desc.setPlaceholderText("Краткое описание товара")

        img_row = QHBoxLayout()
        self.prod_img = QLineEdit()
        self.prod_img.setPlaceholderText("Файл изображения (необязательно)")
        img_btn = QPushButton("Выбрать...")
        img_btn.clicked.connect(self._pick_image)
        img_row.addWidget(self.prod_img, 1)
        img_row.addWidget(img_btn)

        p_form.addRow("Название:", self.prod_name)
        p_form.addRow("Категория:", self.prod_cat)
        p_form.addRow("Описание:", self.prod_desc)
        p_form.addRow("Фото:", img_row)
        p_lay.addLayout(p_form)

        add_prod_btn = QPushButton("Добавить товар")
        add_prod_btn.setProperty("primary", True)
        add_prod_btn.clicked.connect(self._add_product)
        p_lay.addWidget(add_prod_btn)
        top_row.addWidget(prod_card, 1)

        # Форма добавления магазина
        store_card = QFrame()
        store_card.setProperty("card", True)
        s_lay = QVBoxLayout(store_card)
        s_lay.setContentsMargins(16, 14, 16, 14)
        s_title = QLabel("Добавить магазин")
        s_title.setProperty("h2", True)
        s_lay.addWidget(s_title)

        s_form = QFormLayout()
        self.store_name = QLineEdit()
        self.store_name.setPlaceholderText("Например: Белый Ветер")
        self.store_url = QLineEdit()
        self.store_url.setPlaceholderText("https://shop.kz")
        s_form.addRow("Название:", self.store_name)
        s_form.addRow("Сайт URL:", self.store_url)
        s_lay.addLayout(s_form)
        s_lay.addStretch()

        add_store_btn = QPushButton("Добавить магазин")
        add_store_btn.setProperty("primary", True)
        add_store_btn.clicked.connect(self._add_store)
        s_lay.addWidget(add_store_btn)
        top_row.addWidget(store_card, 1)

        lay.addLayout(top_row)

        # Форма обновления цены
        price_card = QFrame()
        price_card.setProperty("card", True)
        pr_lay = QVBoxLayout(price_card)
        pr_lay.setContentsMargins(16, 14, 16, 14)
        pr_title = QLabel("Добавить или обновить цену (автоматически пишется в price_history)")
        pr_title.setProperty("h2", True)
        pr_lay.addWidget(pr_title)

        pr_row = QHBoxLayout()
        self.price_prod_combo = QComboBox()
        self.price_store_combo = QComboBox()
        self.price_spin = QSpinBox()
        self.price_spin.setRange(500, 10_000_000)
        self.price_spin.setSingleStep(5000)
        self.price_spin.setValue(250000)
        self.price_spin.setSuffix(" ₸")

        save_price_btn = QPushButton("Сохранить цену")
        save_price_btn.setProperty("primary", True)
        save_price_btn.clicked.connect(self._save_price)

        pr_row.addWidget(self.price_prod_combo, 2)
        pr_row.addWidget(self.price_store_combo, 1)
        pr_row.addWidget(self.price_spin, 1)
        pr_row.addWidget(save_price_btn)
        pr_lay.addLayout(pr_row)

        url_row = QHBoxLayout()
        self.price_url_edit = QLineEdit()
        self.price_url_edit.setPlaceholderText("Прямая ссылка на товар в магазине (для автообновления цен, необязательно)")
        test_url_btn = QPushButton("Проверить цену по ссылке")
        test_url_btn.setProperty("ghost", True)
        test_url_btn.clicked.connect(self._test_price_url)
        url_row.addWidget(self.price_url_edit, 1)
        url_row.addWidget(test_url_btn)
        pr_lay.addLayout(url_row)
        lay.addWidget(price_card)

        # Удаление товара / Дозаполнение демо
        util_card = QFrame()
        util_card.setProperty("card", True)
        u_lay = QHBoxLayout(util_card)
        u_lay.setContentsMargins(16, 12, 16, 12)
        u_lay.addWidget(QLabel("Удалить товар:"))
        self.del_prod_combo = QComboBox()
        u_lay.addWidget(self.del_prod_combo, 1)
        del_btn = QPushButton("Удалить")
        del_btn.setProperty("danger", True)
        del_btn.clicked.connect(self._delete_product)
        u_lay.addWidget(del_btn)

        seed_btn = QPushButton("Дозаполнить стартовые данные")
        seed_btn.clicked.connect(self._reseed)
        u_lay.addWidget(seed_btn)
        lay.addWidget(util_card)

        lay.addStretch()
        scroll.setWidget(host)
        return scroll

    def _build_sync_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setSpacing(14)

        # Карточка 1: Живой парсинг по ссылкам product_url
        live_card = QFrame()
        live_card.setProperty("card", True)
        l_lay = QVBoxLayout(live_card)
        l_lay.setContentsMargins(18, 16, 18, 16)
        l_lay.setSpacing(10)

        h1 = QLabel("Синхронизация цен с сайтов магазинов (JSON-LD / OpenGraph / HTML)")
        h1.setProperty("h2", True)
        l_lay.addWidget(h1)

        self.linked_count_lbl = QLabel("Привязано ссылок на товары: 0")
        self.linked_count_lbl.setProperty("muted", True)
        l_lay.addWidget(self.linked_count_lbl)

        ctrl_row = QHBoxLayout()
        ctrl_row.setSpacing(12)
        self.sync_now_btn = QPushButton("↻ Обновить цены с сайтов сейчас")
        self.sync_now_btn.setProperty("primary", True)
        self.sync_now_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sync_now_btn.clicked.connect(self.start_live_sync)
        ctrl_row.addWidget(self.sync_now_btn)

        self.auto_sync_cb = QCheckBox("Автообновление по таймеру:")
        self.auto_sync_cb.stateChanged.connect(self._emit_auto_sync)
        ctrl_row.addWidget(self.auto_sync_cb)

        self.auto_sync_combo = QComboBox()
        self.auto_sync_combo.addItem("Каждые 15 мин", 15)
        self.auto_sync_combo.addItem("Каждые 30 мин", 30)
        self.auto_sync_combo.addItem("Каждый час", 60)
        self.auto_sync_combo.setCurrentIndex(1)
        self.auto_sync_combo.currentIndexChanged.connect(self._emit_auto_sync)
        ctrl_row.addWidget(self.auto_sync_combo)
        ctrl_row.addStretch()
        l_lay.addLayout(ctrl_row)

        self.sync_progress = QProgressBar()
        self.sync_progress.setRange(0, 100)
        self.sync_progress.setValue(0)
        self.sync_progress.setFixedHeight(8)
        self.sync_progress.setTextVisible(False)
        self.sync_progress.hide()
        l_lay.addWidget(self.sync_progress)

        self.sync_status_lbl = QLabel(
            "Подсказка: укажите прямые ссылки на товары во вкладке «Управление каталогом» или загрузите CSV/JSON прайс-лист ниже."
        )
        self.sync_status_lbl.setProperty("muted", True)
        self.sync_status_lbl.setWordWrap(True)
        l_lay.addWidget(self.sync_status_lbl)
        lay.addWidget(live_card)

        # Карточка 2: Массовый импорт прайс-фидов (CSV / JSON / URL)
        feed_card = QFrame()
        feed_card.setProperty("card", True)
        f_lay = QVBoxLayout(feed_card)
        f_lay.setContentsMargins(18, 16, 18, 16)
        f_lay.setSpacing(10)

        h2 = QLabel("Массовое обновление через прайс-лист (CSV / JSON фид)")
        h2.setProperty("h2", True)
        f_lay.addWidget(h2)

        f_hint = QLabel(
            "Обязательные поля — product, store, price. "
            "Дополнительно — product_url, cities (через запятую), delivery (срок), old_price (до скидки)."
        )
        f_hint.setProperty("muted", True)
        f_hint.setWordWrap(True)
        f_lay.addWidget(f_hint)

        file_row = QHBoxLayout()
        import_file_btn = QPushButton("Импорт из файла (CSV / JSON)")
        import_file_btn.setProperty("primary", True)
        import_file_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        import_file_btn.clicked.connect(self._import_feed_file)
        file_row.addWidget(import_file_btn)

        export_tpl_btn = QPushButton("Экспорт шаблона (.csv)")
        export_tpl_btn.setProperty("ghost", True)
        export_tpl_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        export_tpl_btn.clicked.connect(self._export_csv_template)
        file_row.addWidget(export_tpl_btn)
        report = QPushButton("Отчёт Excel")
        report.clicked.connect(self._export_report)
        file_row.addWidget(report)
        file_row.addStretch()
        f_lay.addLayout(file_row)

        url_feed_row = QHBoxLayout()
        self.feed_url_edit = QLineEdit()
        self.feed_url_edit.setPlaceholderText("URL прайс-фида (например: https://example.kz/prices.json или .csv)")
        import_url_btn = QPushButton("Загрузить по URL")
        import_url_btn.clicked.connect(self._import_feed_url)
        url_feed_row.addWidget(self.feed_url_edit, 1)
        url_feed_row.addWidget(import_url_btn)
        f_lay.addLayout(url_feed_row)
        lay.addWidget(feed_card)

        # Журнал последних синхронизаций
        log_card = QFrame()
        log_card.setProperty("card", True)
        lg_lay = QVBoxLayout(log_card)
        lg_lay.setContentsMargins(16, 14, 16, 14)
        lg_lay.setSpacing(8)
        lh = QLabel("Журнал синхронизации")
        lh.setProperty("h2", True)
        lg_lay.addWidget(lh)

        self.sync_log_tbl = self._make_small_table(["Товар", "Магазин", "Было", "Стало", "Статус"])
        self.sync_log_tbl.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        lg_lay.addWidget(self.sync_log_tbl)
        lay.addWidget(log_card, 1)

        scroll.setWidget(host)
        return scroll

    def _build_analytics_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setSpacing(14)

        # KPI строка
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self.kpi_labels: dict[str, QLabel] = {}
        kpi_specs = [
            ("users", "Пользователи"),
            ("searches", "Поиски"),
            ("orders", "Заказы"),
            ("cart", "В корзинах"),
            ("reviews", "Отзывы"),
            ("avg_review", "Сред. рейтинг"),
        ]
        for key, caption in kpi_specs:
            card = QFrame()
            card.setProperty("card", True)
            c_lay = QVBoxLayout(card)
            c_lay.setContentsMargins(12, 10, 12, 10)
            c_lbl = QLabel(caption)
            c_lbl.setProperty("muted", True)
            c_lbl.setStyleSheet("font-size: 11px;")
            val_lbl = QLabel("0")
            val_lbl.setStyleSheet("font-size: 20px; font-weight: 800;")
            c_lay.addWidget(c_lbl)
            c_lay.addWidget(val_lbl)
            kpi_row.addWidget(card, 1)
            self.kpi_labels[key] = val_lbl
        lay.addLayout(kpi_row)

        # Графики
        charts_row = QHBoxLayout()
        charts_row.setSpacing(14)
        self.search_chart = LineChartWidget("Поисковые запросы за 7 дней", "", self.theme)
        self.cat_chart = BarChartWidget("Товары по категориям", "", self.theme)
        charts_row.addWidget(self.search_chart, 1)
        charts_row.addWidget(self.cat_chart, 1)
        lay.addLayout(charts_row)

        # Таблицы
        tables_row = QHBoxLayout()
        tables_row.setSpacing(14)
        self.top_searches_tbl = self._make_small_table(["Запрос", "Поисков"])
        self.store_ratings_tbl = self._make_small_table(["Магазин", "Рейтинг", "Оценок"])
        self.top_cart_tbl = self._make_small_table(["Товар", "В корзинах"])
        tables_row.addWidget(self.top_searches_tbl, 1)
        tables_row.addWidget(self.store_ratings_tbl, 1)
        tables_row.addWidget(self.top_cart_tbl, 1)
        lay.addLayout(tables_row)

        scroll.setWidget(host)
        return scroll

    def _build_db_tab(self) -> QWidget:
        wrap = QWidget()
        lay = QVBoxLayout(wrap)
        lay.setSpacing(12)

        card = QFrame()
        card.setProperty("card", True)
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(18, 16, 18, 16)
        c_lay.setSpacing(10)

        h = QLabel("Подключение к базе данных PostgreSQL")
        h.setProperty("h2", True)
        c_lay.addWidget(h)

        hint = QLabel(
            "Приложение работает напрямую с PostgreSQL через SQLAlchemy 2.0 + psycopg2. "
            "Формат строки: postgresql+psycopg2://USER:PASSWORD@HOST:PORT/DB_NAME"
        )
        hint.setProperty("muted", True)
        hint.setWordWrap(True)
        c_lay.addWidget(hint)

        cfg = load_config()
        self.db_url_edit = QLineEdit(cfg.database_url)
        self.db_url_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.db_url_edit.setReadOnly(DEMO_MODE)
        c_lay.addWidget(self.db_url_edit)

        self.db_status_lbl = QLabel("")
        c_lay.addWidget(self.db_status_lbl)

        btn_row = QHBoxLayout()
        test_btn = QPushButton("Проверить подключение")
        test_btn.clicked.connect(self._test_db)
        btn_row.addWidget(test_btn)

        save_btn = QPushButton("Сохранить в .env и переподключить")
        save_btn.setProperty("primary", True)
        save_btn.clicked.connect(self._save_db)
        btn_row.addWidget(save_btn)
        btn_row.addStretch()
        c_lay.addLayout(btn_row)

        lay.addWidget(card)
        lay.addStretch()
        return wrap

    @staticmethod
    def _make_small_table(headers: list[str]) -> QTableWidget:
        tbl = QTableWidget(0, len(headers))
        tbl.setHorizontalHeaderLabels(headers)
        tbl.verticalHeader().setVisible(False)
        tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        tbl.setMinimumHeight(210)
        for i in range(len(headers)):
            mode = QHeaderView.ResizeMode.Stretch if i == 0 else QHeaderView.ResizeMode.ResizeToContents
            tbl.horizontalHeader().setSectionResizeMode(i, mode)
        return tbl

    def set_theme(self, theme: str) -> None:
        self.theme = theme
        self.search_chart.set_theme(theme)
        self.cat_chart.set_theme(theme)

    def set_catalog_data(self, products: list[ProductDTO], stores: list[StoreDTO]) -> None:
        self.products = products
        self.stores = stores

        self.price_prod_combo.clear()
        self.del_prod_combo.clear()
        for p in products:
            self.price_prod_combo.addItem(f"{p.icon} {p.name}", p.id)
            self.del_prod_combo.addItem(f"{p.icon} {p.name}", p.id)

        self.price_store_combo.clear()
        for s in stores:
            self.price_store_combo.addItem(s.name, s.id)

        linked = PriceSyncService.count_linked_offers()
        self.linked_count_lbl.setText(f"Привязано прямых ссылок на товары: {linked}")
        self.refresh_analytics()

    def refresh_analytics(self) -> None:
        if not self.current_user or not self.current_user.has_permission("analytics.view"):
            return
        data = AnalyticsService.get_dashboard_analytics(actor=self.current_user)
        kpi = data["kpi"]
        for key, lbl in self.kpi_labels.items():
            val = kpi.get(key, 0)
            lbl.setText(f"{val} ★" if key == "avg_review" else str(val))

        self.search_chart.set_data(data["searches_7d"])
        self.cat_chart.set_data(data["categories_chart"])

        self._fill_table(self.top_searches_tbl, data["top_searches"])
        self._fill_table(
            self.store_ratings_tbl,
            [(n, f"★ {r}", str(c)) for n, r, c in data["store_ratings"]],
        )
        self._fill_table(self.top_cart_tbl, data["top_cart"])

    @staticmethod
    def _fill_table(tbl: QTableWidget, rows: list[tuple]) -> None:
        tbl.setRowCount(len(rows))
        for r_idx, row in enumerate(rows):
            for c_idx, val in enumerate(row):
                tbl.setItem(r_idx, c_idx, QTableWidgetItem(str(val)))

    def _pick_image(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Выберите изображение товара", "", "Images (*.png *.jpg *.jpeg *.webp)"
        )
        if not file_path:
            return
        src = Path(file_path)
        IMAGES_DIR.mkdir(parents=True, exist_ok=True)
        dst = IMAGES_DIR / src.name
        if src.resolve() != dst.resolve():
            shutil.copy2(src, dst)
        self.prod_img.setText(dst.name)

    def _add_product(self) -> None:
        ok, msg = AnalyticsService.add_product(
            name=self.prod_name.text(),
            category_key=self.prod_cat.currentData(),
            description=self.prod_desc.text(),
            image_path=self.prod_img.text(),
            actor=self.current_user,
        )
        if ok:
            self.prod_name.clear()
            self.prod_desc.clear()
            self.prod_img.clear()
            QMessageBox.information(self, "Каталог", msg)
            self.catalog_updated.emit()
        else:
            QMessageBox.warning(self, "Ошибка", msg)

    def _add_store(self) -> None:
        ok, msg = AnalyticsService.add_store(
            self.store_name.text(),
            self.store_url.text(),
            actor=self.current_user,
        )
        if ok:
            self.store_name.clear()
            self.store_url.clear()
            QMessageBox.information(self, "Магазины", msg)
            self.catalog_updated.emit()
        else:
            QMessageBox.warning(self, "Ошибка", msg)

    def _save_price(self) -> None:
        pid = self.price_prod_combo.currentData()
        sid = self.price_store_combo.currentData()
        if pid is None or sid is None:
            return
        ok, msg = AnalyticsService.upsert_price(
            int(pid),
            int(sid),
            self.price_spin.value(),
            product_url=self.price_url_edit.text().strip(),
            actor=self.current_user,
        )
        if ok:
            self.price_url_edit.clear()
            QMessageBox.information(self, "Цены", msg)
            self.catalog_updated.emit()
        else:
            QMessageBox.warning(self, "Ошибка", msg)

    def _test_price_url(self) -> None:
        url = self.price_url_edit.text().strip()
        if not url:
            QMessageBox.information(self, "Проверка ссылки", "Вставьте ссылку на страницу товара в магазине.")
            return
        res = PriceSyncService.test_url(url)
        if res.ok and res.price is not None:
            self.price_spin.setValue(res.price)
            QMessageBox.information(
                self,
                "Цена найдена!",
                f"Найдена актуальная цена: {format_price(res.price)}\nИсточник: {res.source}\n\n"
                "Значение подставлено в поле цены — нажмите «Сохранить цену».",
            )
        else:
            QMessageBox.warning(self, "Не удалось получить цену", res.error)

    def _emit_auto_sync(self) -> None:
        enabled = self.auto_sync_cb.isChecked()
        minutes = int(self.auto_sync_combo.currentData() or 30)
        self.auto_sync_changed.emit(enabled, minutes)

    def start_live_sync(self) -> None:
        ok, err = AuthService.require_permission(self.current_user, "prices.sync")
        if not ok:
            QMessageBox.warning(self, "Доступ запрещён", err)
            return
        if self._sync_thread is not None and self._sync_thread.isRunning():
            return
        linked = PriceSyncService.count_linked_offers()
        if linked == 0:
            self.sync_status_lbl.setText(
                "Пока нет товаров с привязанной ссылкой product_url. Добавьте ссылку во вкладке «Управление каталогом» или импортируйте CSV/JSON."
            )
            return

        self.sync_now_btn.setEnabled(False)
        self.sync_now_btn.setText("Синхронизация...")
        self.sync_progress.setValue(0)
        self.sync_progress.show()

        self._sync_thread = QThread(self)
        self._sync_worker = _SyncWorker()
        self._sync_worker.moveToThread(self._sync_thread)
        self._sync_thread.started.connect(self._sync_worker.run)
        self._sync_worker.progress.connect(self._on_sync_progress)
        self._sync_worker.finished.connect(self._on_sync_finished)
        self._sync_worker.finished.connect(self._sync_thread.quit)
        self._sync_thread.finished.connect(self._sync_thread.deleteLater)
        self._sync_thread.start()

    def _on_sync_progress(self, cur: int, tot: int, msg: str) -> None:
        self.sync_progress.setValue(int((cur / max(1, tot)) * 100))
        self.sync_status_lbl.setText(f"[{cur}/{tot}] {msg}")

    def _on_sync_finished(self, result: SyncResult) -> None:
        self._sync_thread = None
        self._sync_worker = None
        self.sync_now_btn.setEnabled(True)
        self.sync_now_btn.setText("↻ Обновить цены с сайтов сейчас")
        self.sync_progress.setValue(100)

        self.sync_status_lbl.setText(
            f"Готово: проверено {result.checked} · обновлено {result.updated} · без изменений {result.unchanged} · ошибок {result.failed}"
        )

        rows = [
            (
                log.product_name,
                log.store_name,
                format_price(log.old_price),
                format_price(log.new_price) if log.new_price is not None else "—",
                log.status,
            )
            for log in result.logs
        ]
        self._fill_table(self.sync_log_tbl, rows)

        if result.checked:
            self.catalog_updated.emit()
        self.sync_completed.emit(result)

    def _import_feed_file(self) -> None:
        ok, err = AuthService.require_permission(self.current_user, "prices.sync")
        if not ok:
            QMessageBox.warning(self, "Доступ запрещён", err)
            return
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Выберите прайс-лист (CSV или JSON)", str(APP_DIR / "demo"), "Price Feeds (*.csv *.json)"
        )
        if not file_path:
            return
        try:
            res = import_feed_file(file_path)
            drops = ("\n\nСнижение цен:\n• " + "\n• ".join(res.price_drops[:5])) if res.price_drops else ""
            QMessageBox.information(
                self,
                "Импорт прайс-листа завершён",
                f"Обработано строк: {res.processed}\n"
                f"Обновлено цен: {res.updated}\n"
                f"Добавлено новых офферов: {res.created}\n"
                f"Без изменений: {res.unchanged}\n"
                f"Пропущено: {res.skipped}{drops}",
            )
            self.catalog_updated.emit()
            self.sync_completed.emit(SyncResult(checked=res.processed, updated=res.updated, price_drops=res.price_drops))
        except Exception as exc:
            QMessageBox.warning(self, "Ошибка импорта", str(exc))

    def _import_feed_url(self) -> None:
        ok, err = AuthService.require_permission(self.current_user, "prices.sync")
        if not ok:
            QMessageBox.warning(self, "Доступ запрещён", err)
            return
        url = self.feed_url_edit.text().strip()
        if not url:
            QMessageBox.information(self, "URL прайс-фида", "Введите ссылку на CSV или JSON файл прайс-листа.")
            return
        try:
            res = import_feed_url(url)
            QMessageBox.information(
                self,
                "URL-фид загружен",
                f"Обработано: {res.processed} · обновлено: {res.updated} · добавлено: {res.created}",
            )
            self.catalog_updated.emit()
        except Exception as exc:
            QMessageBox.warning(self, "Ошибка загрузки фида", str(exc))

    def _export_report(self) -> None:
        from services.report import export_report
        path, _ = QFileDialog.getSaveFileName(self, "Отчёт", "SmartPrice.xlsx", "Excel (*.xlsx)")
        if not path:
            return
        try:
            export_report(path, self.current_user)
        except Exception as exc:
            QMessageBox.warning(self, "Ошибка экспорта", str(exc))
            return
        QMessageBox.information(self, "Отчёт готов", path)

    def _export_csv_template(self) -> None:
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить шаблон прайс-листа", "smartprice_feed.csv", "CSV Files (*.csv)"
        )
        if not file_path:
            return
        count = export_catalog_csv_template(file_path)
        QMessageBox.information(
            self,
            "Шаблон сохранён",
            f"Экспортировано {count} позиций в файл:\n{file_path}\n\n"
            "Отредактируйте цены или добавьте ссылки product_url в Excel/блокноте и загрузите обратно кнопкой «Импорт из файла».",
        )

    def _delete_product(self) -> None:
        pid = self.del_prod_combo.currentData()
        if pid is None:
            return
        reply = QMessageBox.question(self, "Удаление", "Удалить выбранный товар и все его цены?")
        if reply != QMessageBox.StandardButton.Yes:
            return
        ok, msg = AnalyticsService.delete_product(int(pid), actor=self.current_user)
        if ok:
            QMessageBox.information(self, "Удалено", msg)
            self.catalog_updated.emit()
        else:
            QMessageBox.warning(self, "Ошибка", msg)

    def _reseed(self) -> None:
        ok, err = AuthService.require_permission(self.current_user, "db.manage")
        if not ok:
            QMessageBox.warning(self, "Доступ запрещён", err)
            return
        res = seed_database(force=True)
        QMessageBox.information(
            self,
            "Заполнение БД",
            f"Добавлено магазинов: {res['stores']}, товаров: {res['products']}, цен: {res['prices']}.",
        )
        self.catalog_updated.emit()

    def _test_db(self) -> None:
        ok, msg = check_connection(self.db_url_edit.text().strip())
        self.db_status_lbl.setText(("✅ " if ok else "❌ ") + msg)

    def _save_db(self) -> None:
        if DEMO_MODE:
            QMessageBox.information(self, "Защита", "В этом режиме используется отдельная база smartprice_defense.")
            return
        ok, err = AuthService.require_permission(self.current_user, "db.manage")
        if not ok:
            QMessageBox.warning(self, "Доступ запрещён", err)
            return
        new_url = self.db_url_edit.text().strip()
        try:
            init_db(new_url)
            seed_database(force=False)
            save_env_values({"DATABASE_URL": new_url})
            self.db_status_lbl.setText("✅ Подключение сохранено и активировано!")
            self.catalog_updated.emit()
        except Exception as exc:
            self.db_status_lbl.setText(f"❌ Ошибка: {exc}")
