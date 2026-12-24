"""Главное окно desktop-приложения SmartPrice (PySide6 + PostgreSQL + AI)."""

from __future__ import annotations

from PySide6.QtCore import QSize, QEasingCurve, QPropertyAnimation, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ai.manager import AIManager
from config import DEMO_MODE, load_config, save_env_values
from services.auth_service import AuthService, UserDTO
from services.catalog_service import CatalogService, ProductDTO, StoreDTO, format_price
from services.user_service import PriceAlertDTO, UserService
from ui.pages.admin_page import AdminPage
from ui.pages.ai_page import AIPage
from ui.pages.cabinet_page import CabinetPage
from ui.pages.home_page import HomePage
from ui.pages.discovery import Discovery
from services.shopping import Profile, recommend
from ui.pages.catalog_page import CatalogPage
from ui.pages.compare_page import ComparePage
from ui.pages.favorites_page import FavoritesPage
from ui.icons import line_icon
from ui.i18n import language, active
from ui.theme import build_stylesheet, get_palette
from ui.animations import animate_window_open, fade_in, show_toast
from ui.widgets.auth_dialog import AuthDialog
from ui.widgets.brand_widgets import AvatarCircle, BrandLogoWidget, PulsingDot
from ui.widgets.product_dialog import ProductDetailDialog
from ui.widgets.search import ProductSearch

_UNSET = object()


class MainWindow(QMainWindow):
    def __init__(self, initial_user: UserDTO | None | object = _UNSET) -> None:
        super().__init__()
        cfg = load_config()
        self.current_theme: str = cfg.app_theme if cfg.app_theme in ("dark", "light") else "dark"
        self.ai_manager = AIManager()

        self.current_user: UserDTO | None = (
            AuthService.get_demo_user() if initial_user is _UNSET else initial_user  # type: ignore[assignment]
        )
        self.products: list[ProductDTO] = []
        self.stores: list[StoreDTO] = []
        self.guest_profile = self.profile = Profile()
        self.guest_favorites: set[int] = set()
        self.compare_ids: list[int] = []

        self.setWindowTitle("SmartPrice — учебный агрегатор цен" + ("  [Защита]" if DEMO_MODE else ""))
        screen = self.screen().availableGeometry()
        self.resize(min(1380, screen.width()), min(860, screen.height() - 40))
        self.setMinimumSize(1080, 700)

        self._build_ui()
        self._apply_theme(self.current_theme)
        self.reload_all_data()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ── Левый премиальный сайдбар ────────────────────────────────────────
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(214)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(14, 18, 14, 14)
        sb_lay.setSpacing(4)

        # Фирменный логотип
        self.brand_button = QPushButton()
        self.brand_button.setFlat(True)
        self.brand_button.setAccessibleName("SmartPrice — Главная")
        self.brand_button.setToolTip("На главную")
        self.brand_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.brand_button.setFixedHeight(56)
        self.brand_button.setStyleSheet("QPushButton{background:transparent;border:none;padding:0} QPushButton:hover{background:rgba(145,103,245,24)}")
        self.brand_button.clicked.connect(lambda: self.switch_page("home"))
        brand_row = QHBoxLayout(self.brand_button)
        brand_row.setSpacing(11)
        brand_row.setContentsMargins(6, 4, 6, 4)
        brand_row.addWidget(BrandLogoWidget(38))

        brand_text = QVBoxLayout()
        brand_text.setSpacing(1)
        brand_name = QLabel("SmartPrice")
        brand_name.setStyleSheet("font-size: 18px; font-weight: 800;")
        brand_sub = QLabel("Сравнение цен")
        brand_sub.setProperty("muted", True)
        brand_sub.setStyleSheet("font-size: 11px; font-weight: 600;")
        brand_text.addWidget(brand_name)
        brand_text.addWidget(brand_sub)
        brand_row.addLayout(brand_text)
        brand_row.addStretch()
        for child in self.brand_button.findChildren(QWidget):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        sb_lay.addWidget(self.brand_button)

        self.nav_buttons: dict[str, QPushButton] = {}
        nav_groups = [
            (
                "ВИТРИНА",
                [
                    ("home", "Главная"),
                    ("catalog", "Каталог"),
                    ("favorites", "Избранное"),
                    ("compare", "Сравнение цен"),
                ],
            ),
            (
                "ПОМОЩНИК",
                [
                    ("discover", "Мой подбор"),
                    ("ai", "ИИ-помощник"),
                ],
            ),
            (
                "ПРОФИЛЬ",
                [
                    ("cabinet", "Мой кабинет"),
                    ("admin", "Управление"),
                ],
            ),
        ]

        for section_title, items in nav_groups:
            sec_lbl = QLabel(section_title)
            sec_lbl.setProperty("navSection", True)
            sb_lay.addWidget(sec_lbl)
            for key, label in items:
                btn = QPushButton(label)
                btn.setProperty("nav", True)
                btn.setProperty("active", key == "home")
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.clicked.connect(lambda _=False, k=key: self.switch_page(k))
                sb_lay.addWidget(btn)
                self.nav_buttons[key] = btn

        # Плавающий индикатор активного раздела (переезжает при переключении)
        self._current_page = "home"
        self._welcomed = False
        self.nav_indicator = QFrame(sidebar)
        self.nav_indicator.setObjectName("NavIndicator")
        self.nav_indicator.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.nav_indicator.hide()
        self.nav_indicator.lower()
        self._nav_anim = QPropertyAnimation(self.nav_indicator, b"geometry", self)
        self._nav_anim.setDuration(260)
        self._nav_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        sb_lay.addStretch()

        # Индикатор статуса PostgreSQL и AI
        status_box = QFrame()
        status_box.setProperty("card", True)
        st_lay = QVBoxLayout(status_box)
        st_lay.setContentsMargins(12, 10, 12, 10)
        st_lay.setSpacing(5)

        db_row = QHBoxLayout()
        db_row.setSpacing(6)
        db_row.addWidget(PulsingDot("#10b981", 14))
        db_lbl = QLabel("База подключена")
        db_lbl.setStyleSheet("font-size: 11px; font-weight: 700; color: #10b981;")
        db_row.addWidget(db_lbl)
        db_row.addStretch()
        st_lay.addLayout(db_row)

        self.sb_ai_lbl = QLabel(f"{self.ai_manager.status_label()}")
        self.sb_ai_lbl.setProperty("muted", True)
        self.sb_ai_lbl.setWordWrap(True)
        self.sb_ai_lbl.setStyleSheet("font-size: 11px;")
        st_lay.addWidget(self.sb_ai_lbl)
        sb_lay.addWidget(status_box)

        outer.addWidget(sidebar)

        # ── Правая основная область ──────────────────────────────────────────
        right_wrap = QWidget()
        r_lay = QVBoxLayout(right_wrap)
        r_lay.setContentsMargins(0, 0, 0, 0)
        r_lay.setSpacing(0)

        topbar = QFrame()
        topbar.setObjectName("TopBar")
        topbar.setFixedHeight(64)
        tb_lay = QHBoxLayout(topbar)
        tb_lay.setContentsMargins(20, 10, 20, 10)
        tb_lay.setSpacing(12)

        self.quick_search = ProductSearch()
        self.quick_search.setObjectName("GlobalSearch")
        self.quick_search.setPlaceholderText("Поиск товаров и брендов")
        self.quick_search.setClearButtonEnabled(True)
        self.search_icon = self.quick_search.addAction(
            line_icon("search", "#72819a"), QLineEdit.ActionPosition.LeadingPosition
        )
        self.search_icon.triggered.connect(self._on_quick_search)
        self.quick_search.setMinimumWidth(200)
        self.quick_search.returnPressed.connect(self._on_quick_search)
        tb_lay.addWidget(self.quick_search, 1)

        self.compare_pill = QPushButton("⚖ Сравнение · 0")
        self.compare_pill.setProperty("ghost", True)
        self.compare_pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.compare_pill.clicked.connect(lambda: self.switch_page("compare"))
        self.compare_pill.hide()
        tb_lay.addWidget(self.compare_pill)

        self.sync_btn = QPushButton("Обновить")
        self.sync_btn.setProperty("ghost", True)
        self.sync_btn.setToolTip("Синхронизация и импорт актуальных цен")
        self.sync_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sync_btn.clicked.connect(self._on_quick_sync_clicked)
        tb_lay.addWidget(self.sync_btn)

        self.alerts_btn = QPushButton("")
        self.alerts_btn.setProperty("ghost", True)
        self.alerts_btn.setToolTip("Уведомления о снижении цен")
        self.alerts_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.alerts_btn.clicked.connect(self._open_alerts_dialog)
        tb_lay.addWidget(self.alerts_btn)

        self.theme_btn = QPushButton("☀ Светлая")
        self.theme_btn.setProperty("ghost", True)
        self.theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_btn.clicked.connect(self._toggle_theme)
        tb_lay.addWidget(self.theme_btn)
        self.topbar_layout = tb_lay

        # Профиль в топбаре
        self.user_wrap = QFrame()
        self.user_wrap.setProperty("card", True)
        self.user_wrap.setStyleSheet("border-radius: 18px;")
        uw_lay = QHBoxLayout(self.user_wrap)
        uw_lay.setContentsMargins(6, 4, 12, 4)
        uw_lay.setSpacing(8)
        self.top_avatar = AvatarCircle("М", 28)
        uw_lay.addWidget(self.top_avatar)

        self.user_btn = QPushButton("Войти")
        self.user_btn._user_content = True
        self.user_btn.setStyleSheet(
            "background: transparent; border: none; padding: 2px 4px; font-weight: 700; font-size: 12px;"
        )
        self.user_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.user_btn.clicked.connect(self._on_top_user_clicked)
        uw_lay.addWidget(self.user_btn)
        tb_lay.addWidget(self.user_wrap)

        self.auth_btn = QPushButton("Войти")
        self.auth_btn.setProperty("primary", True)
        self.auth_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.auth_btn.clicked.connect(lambda: self.open_auth_dialog("login"))
        tb_lay.addWidget(self.auth_btn)

        r_lay.addWidget(topbar)

        # Стек страниц
        self.stack = QStackedWidget()
        self.home_page = HomePage()
        self.discovery = Discovery()
        self.catalog_page = CatalogPage(self.current_theme, search=self.quick_search)
        self.topbar_layout.addWidget(self.catalog_page.language)
        self.catalog_page.language.setToolTip("Язык / Тіл")
        self.catalog_page.language.toggled.connect(self._language)
        self.catalog_page.language.setChecked(active())
        self.ai_page = AIPage(self.ai_manager)
        self.compare_page = ComparePage()
        self.favorites_page = FavoritesPage()
        self.cabinet_page = CabinetPage()
        self.admin_page = AdminPage(self.current_theme)

        self.page_index = {
            "home": self.stack.addWidget(self.home_page),
            "discover": self.stack.addWidget(self.discovery),
            "catalog": self.stack.addWidget(self.catalog_page),
            "ai": self.stack.addWidget(self.ai_page),
            "compare": self.stack.addWidget(self.compare_page),
            "favorites": self.stack.addWidget(self.favorites_page),
            "cabinet": self.stack.addWidget(self.cabinet_page),
            "admin": self.stack.addWidget(self.admin_page),
        }
        r_lay.addWidget(self.stack, 1)
        outer.addWidget(right_wrap, 1)

        # ── Сигналы страниц ──────────────────────────────────────────────────
        self.discovery.open_product.connect(self.open_product_dialog)
        self.discovery.navigate.connect(self.switch_page)
        self.discovery.read.connect(self._update_badges)
        self.discovery.changed.connect(self._personal_home)
        self.home_page.discover.connect(self.discover)
        self.cabinet_page.go_catalog.connect(lambda: self.switch_page("catalog"))
        self.cabinet_page.savings_requested.connect(lambda: self.discover(6))
        self.home_page.navigate.connect(self.switch_page)
        self.home_page.category_requested.connect(self._open_category)
        self.home_page.open_product.connect(self.open_product_dialog)
        self.home_page.deals_requested.connect(self._open_deals)
        self.catalog_page.open_product.connect(self.open_product_dialog)
        self.catalog_page.toggle_favorite.connect(self.toggle_favorite)
        self.catalog_page.toggle_compare.connect(self.toggle_compare)
        self.catalog_page.search_submitted.connect(self._log_search)
        self.catalog_page.open_ai_requested.connect(lambda: self.switch_page("ai"))

        self.favorites_page.open_product.connect(self.open_product_dialog)
        self.favorites_page.toggle_favorite.connect(self.toggle_favorite)
        self.favorites_page.toggle_compare.connect(self.toggle_compare)
        self.favorites_page.go_catalog.connect(lambda: self.switch_page("catalog"))

        self.compare_page.remove_from_compare.connect(self.toggle_compare)
        self.compare_page.clear_compare.connect(self._clear_compare)
        self.compare_page.ask_ai_compare.connect(self._ask_ai_from_other_page)
        self.compare_page.go_catalog.connect(lambda: self.switch_page("catalog"))

        self.cabinet_page.user_changed.connect(self._on_user_changed)
        self.cabinet_page.cart_changed.connect(self._update_badges)
        self.cabinet_page.alerts_changed.connect(self._update_badges)
        self.cabinet_page.open_product.connect(self.open_product_dialog)
        self.cabinet_page.search_clicked.connect(self._jump_to_search)
        self.cabinet_page.open_auth_requested.connect(self.open_auth_dialog)

        self.admin_page.catalog_updated.connect(self.reload_all_data)
        self.admin_page.sync_completed.connect(self._on_sync_completed)
        self.admin_page.auto_sync_changed.connect(self._configure_auto_sync)
        self.ai_page.open_product.connect(self.open_product_dialog)

        # Таймер фонового автообновления цен
        self.auto_sync_timer = QTimer(self)
        self.auto_sync_timer.timeout.connect(self.admin_page.start_live_sync)

    # ── Тема ─────────────────────────────────────────────────────────────────

    def _language(self, enabled):
        language().switch(enabled)
        self.home_page.hero.update()
        if self._current_page == "discover":
            self.discovery.refresh()

    def _apply_theme(self, theme: str) -> None:
        self.current_theme = theme
        app = QApplication.instance()
        if app:
            app.setProperty("sp_theme", theme)
            app.setStyleSheet(build_stylesheet(theme))
        self._style_nav_indicator()
        pal = get_palette(theme)
        self.theme_btn.setText("")
        self.theme_btn.setToolTip("Светлая тема" if theme == "dark" else "Тёмная тема")
        self.theme_btn.setIcon(line_icon("sun" if theme == "dark" else "moon", pal["text"]))
        self.sync_btn.setIcon(line_icon("refresh", pal["text"]))
        self.alerts_btn.setIcon(line_icon("bell", pal["text"]))
        for key, button in self.nav_buttons.items():
            button.setIconSize(QSize(19, 19))
            button.setIcon(line_icon(key, pal["accent"] if key == self._current_page else pal["muted"]))
        self._move_nav_indicator(self._current_page, False)
        self.catalog_page.set_theme(theme)
        self.admin_page.set_theme(theme)

    def _toggle_theme(self) -> None:
        new_theme = "light" if self.current_theme == "dark" else "dark"
        self._apply_theme(new_theme)
        save_env_values({"APP_THEME": new_theme})

    # ── Навигация и данные ───────────────────────────────────────────────────

    def _can_access_admin(self) -> bool:
        return bool(self.current_user and self.current_user.can_access_admin)

    def _can_sync_prices(self) -> bool:
        return bool(self.current_user and self.current_user.has_permission("prices.sync"))

    def _apply_rbac(self) -> None:
        """Применяет ограничения доступа на основе ролей (RBAC) к навигации и элементам UI."""
        can_admin = self._can_access_admin()
        can_sync = self._can_sync_prices()

        self.nav_buttons["admin"].setVisible(can_admin)
        self.sync_btn.setVisible(can_sync)
        self.admin_page.set_current_user(self.current_user)

        if not can_sync and self.auto_sync_timer.isActive():
            self.auto_sync_timer.stop()

        if not can_admin and self._current_page == "admin":
            self.switch_page("catalog")

    def discover(self, index=0):
        self.switch_page("discover", index)

    def _personal_home(self):
        favorites = self.catalog_page.favorite_ids
        personal = recommend(self.products, self.profile.recent, favorites) if favorites or self.profile.recent else []
        self.home_page.set_data(self.current_user, self.products, personal)

    def switch_page(self, key: str, section=0) -> None:
        if key not in self.page_index:
            return
        if key == "admin" and not self._can_access_admin():
            self._toast("Доступ запрещён: требуются права администратора или модератора", "warning")
            return
        self._current_page = key
        self.stack.setCurrentIndex(self.page_index[key])
        self._move_nav_indicator(key, animate=True)
        for k, btn in self.nav_buttons.items():
            pal = get_palette(self.current_theme)
            btn.setIcon(line_icon(k, pal["accent"] if k == key else pal["muted"]))
            btn.setProperty("active", k == key)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        if key == "discover":
            self.discovery.favorites = self.catalog_page.favorite_ids
            self.discovery.select(section)
        elif key == "home":
            self._personal_home()
        elif key == "cabinet":
            self.cabinet_page.set_context(self.current_user, self.products)
        elif key == "admin":
            self.admin_page._refresh_all_admin_tabs()
        elif key == "ai":
            self.sb_ai_lbl.setText(f"{self.ai_manager.status_label()}")

    def _get_favorite_ids(self) -> set[int]:
        if self.current_user:
            return UserService.get_favorite_ids(self.current_user.id)
        return set(self.guest_favorites)

    def reload_all_data(self) -> None:
        self.products = CatalogService.get_all_products()
        self.quick_search.set_products(self.products)
        self.stores = CatalogService.get_all_stores()
        self._sync_views()

    def _sync_views(self) -> None:
        fav_ids = self._get_favorite_ids()
        prod_map = {p.id: p for p in self.products}
        self.compare_ids = [pid for pid in self.compare_ids if pid in prod_map]

        uid = self.current_user.id if self.current_user else None
        if self.profile.uid != uid:
            self.profile = Profile(uid) if uid else self.guest_profile
        self.discovery.set_data(self.products, self.profile, fav_ids)
        if self._current_page == "discover":
            self.discovery.refresh()
        self.catalog_page.set_data(self.products, self.stores, fav_ids, self.compare_ids)
        self._personal_home()
        self.favorites_page.set_favorites([p for p in self.products if p.id in fav_ids], self.compare_ids)
        self.compare_page.set_products([prod_map[pid] for pid in self.compare_ids])
        self.cabinet_page.set_context(self.current_user, self.products)
        self.admin_page.set_catalog_data(self.products, self.stores)
        self.ai_page.set_products(self.products)
        self._apply_rbac()
        self._update_badges()

    def _selection_badges(self, fav_cnt: int) -> None:
        cmp_cnt = len(self.compare_ids)
        self.nav_buttons["favorites"].setText(f"Избранное · {fav_cnt}" if fav_cnt else "Избранное")
        self.nav_buttons["compare"].setText(f"Сравнение · {cmp_cnt}" if cmp_cnt else "Сравнение цен")

        self.compare_pill.setText(f"Сравнить ({cmp_cnt})")
        self.compare_pill.setVisible(cmp_cnt > 0)

    def _update_badges(self) -> None:
        self._selection_badges(len(self._get_favorite_ids()))
        if self.current_user:
            cart_cnt = sum(i.quantity for i in UserService.get_cart(self.current_user.id))
            unread_alerts = len(UserService.get_unread_triggered_alerts(self.current_user.id))
            self.nav_buttons["cabinet"].setText(
                f"Кабинет · {cart_cnt}" if cart_cnt else "Мой кабинет"
            )
            self.alerts_btn.setText(f" {unread_alerts}" if unread_alerts > 0 else "")
            pal = get_palette(self.current_theme)
            self.alerts_btn.setIcon(
                line_icon("bell", "#f59e0b" if unread_alerts > 0 else pal["text"], filled=unread_alerts > 0)
            )
            self.top_avatar.set_text((self.current_user.name[:1] or "U").upper())
            self.user_btn.setText(self.current_user.name)
            self.user_wrap.show()
            self.auth_btn.hide()
        else:
            self.nav_buttons["cabinet"].setText("Мой кабинет")
            self.alerts_btn.setText("")
            pal = get_palette(self.current_theme)
            self.alerts_btn.setIcon(line_icon("bell", pal["text"], filled=False))
            self.user_wrap.hide()
            self.auth_btn.show()

    # ── Обработчики событий ──────────────────────────────────────────────────

    def _open_deals(self):
        self.switch_page("catalog")
        self.catalog_page._show_top_deals()

    def _open_category(self, key: str) -> None:
        self.catalog_page.open_category(key)
        self.switch_page("catalog")

    def _on_quick_search(self) -> None:
        q = self.quick_search.text().strip()
        self._jump_to_search(q)

    def _jump_to_search(self, query: str) -> None:
        self._log_search(query)
        if query and self.catalog_page.selected_category != "all":
            self.catalog_page.reset_filters()
        self.switch_page("catalog")
        self.catalog_page.set_search_query(query)

    def _log_search(self, query: str) -> None:
        if query:
            UserService.log_search(query, self.current_user.id if self.current_user else None)

    def open_product_dialog(self, product_id: int) -> None:
        prod = CatalogService.get_product_by_id(product_id)
        if not prod:
            QMessageBox.warning(self, "Товар", "Товар не найден в базе данных.")
            return

        if self._current_page == "catalog":
            city = self.catalog_page.facets["Город"].currentData()
            if city:
                offers = CatalogService.filter_products([prod], city=city)
                if offers:
                    prod = offers[0]
        self.profile.visit(prod.id)
        dlg = ProductDetailDialog(
            product=prod, products=self.products, profile=self.profile,
            current_user=self.current_user,
            ai_manager=self.ai_manager,
            theme=self.current_theme,
            parent=self,
        )
        dlg.ask_ai_about_product.connect(self._ask_ai_from_other_page)
        dlg.related.connect(lambda pid: QTimer.singleShot(0, lambda: self.open_product_dialog(pid)))
        dlg.data_changed.connect(self.reload_all_data)
        dlg.cart_changed.connect(self._update_badges)
        dlg.cart_navigation.connect(self._cart_navigation)
        dlg.exec()
        dlg.deleteLater()
        self.discovery.update_lists()
        if self._current_page == "discover":
            self.discovery.refresh()
        elif self._current_page == "home":
            self._personal_home()

    def _cart_navigation(self, destination: str):
        if destination == "login":
            self.open_auth_dialog("login")
        else:
            self.switch_page("cabinet")
            self.cabinet_page.cart_table.setFocus()

    def toggle_favorite(self, product_id: int) -> None:
        if self.current_user:
            now_fav = UserService.toggle_favorite(self.current_user.id, product_id)
        else:
            if product_id in self.guest_favorites:
                self.guest_favorites.remove(product_id)
                now_fav = False
            else:
                self.guest_favorites.add(product_id)
                now_fav = True
        favorites = self.catalog_page.favorite_ids.copy()
        if now_fav:
            favorites.add(product_id)
        else:
            favorites.discard(product_id)
        self.catalog_page.update_selection(favorites, self.compare_ids)
        self.favorites_page.set_favorites([p for p in self.products if p.id in favorites], self.compare_ids)
        self._selection_badges(len(favorites))

    def toggle_compare(self, product_id: int) -> None:
        if product_id in self.compare_ids:
            self.compare_ids.remove(product_id)
        elif len(self.compare_ids) >= 4:
            self._toast("Можно сравнивать до 4 товаров одновременно", "warning")
            return
        else:
            self.compare_ids.append(product_id)
        self._refresh_compare()

    def _clear_compare(self) -> None:
        self.compare_ids.clear()
        self._refresh_compare()

    def _refresh_compare(self) -> None:
        favorites = self.catalog_page.favorite_ids
        self.catalog_page.update_selection(favorites, self.compare_ids)
        self.favorites_page.update_compare(self.compare_ids)
        products = {p.id: p for p in self.products}
        self.compare_page.set_products([products[pid] for pid in self.compare_ids if pid in products])
        self._selection_badges(len(favorites))

    def _on_top_user_clicked(self) -> None:
        if self.current_user:
            self.switch_page("cabinet")
        else:
            self.open_auth_dialog("login")

    def open_auth_dialog(self, initial_tab: str = "login") -> None:
        dlg = AuthDialog(
            theme=self.current_theme,
            initial_tab=initial_tab,
            allow_guest=True,
            parent=self,
        )
        dlg.theme_changed.connect(self._apply_theme)
        if dlg.exec() == AuthDialog.DialogCode.Accepted and dlg.authenticated_user is not None:
            self.current_user = dlg.authenticated_user
            self._sync_views()
            self.switch_page("home")

    def _on_user_changed(self, user: UserDTO | None) -> None:
        self.current_user = user
        self._sync_views()
        if user is None:
            self._toast("Вы вышли из аккаунта", "info")
        else:
            self.switch_page("home")

    # ── Анимации и уведомления ──────────────────────────────────────────────

    def _toast(self, text: str, kind: str = "success") -> None:
        show_toast(self.centralWidget(), text, kind, self.current_theme)

    def _style_nav_indicator(self) -> None:
        pal = get_palette(self.current_theme)
        self.nav_indicator.setStyleSheet(
            f"QFrame#NavIndicator {{ background-color: {pal['accent_soft']}; "
            "border: none; border-radius: 11px; }"
        )

    def _move_nav_indicator(self, key: str, animate: bool = True) -> None:
        btn = self.nav_buttons.get(key)
        if btn is None:
            return
        target = btn.geometry()
        if target.width() <= 1 or target.height() <= 1:
            return
        if not animate or not self.nav_indicator.isVisible():
            self._nav_anim.stop()
            self.nav_indicator.setGeometry(target)
            self.nav_indicator.show()
            self.nav_indicator.lower()
            return
        self._nav_anim.stop()
        self.nav_indicator.show()
        self.nav_indicator.lower()
        self._nav_anim.setStartValue(self.nav_indicator.geometry())
        self._nav_anim.setEndValue(target)
        self._nav_anim.start()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._welcomed:
            animate_window_open(self, 260)
        QTimer.singleShot(0, lambda: self._move_nav_indicator(self._current_page, animate=False))
        self._welcomed = True

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "nav_indicator"):
            self._move_nav_indicator(self._current_page, animate=False)

    def _ask_ai_from_other_page(self, prompt: str) -> None:
        self.switch_page("ai")
        self.ai_page.send_prompt(prompt)

    def _on_quick_sync_clicked(self) -> None:
        if not self._can_sync_prices():
            self._toast("Доступ запрещён: синхронизация доступна только администраторам и модераторам", "warning")
            return
        self.switch_page("admin")
        self.admin_page.tabs.setCurrentIndex(1)

    def _configure_auto_sync(self, enabled: bool, minutes: int) -> None:
        if enabled and not self._can_sync_prices():
            self._toast("Доступ запрещён: автосинхронизация требует прав администратора", "warning")
            return
        if enabled:
            self.auto_sync_timer.start(max(1, minutes) * 60 * 1000)
            self._toast(f"Автообновление цен включено (каждые {minutes} мин)", "info")
        else:
            self.auto_sync_timer.stop()
            self._toast("Автообновление цен выключено", "info")

    def _on_sync_completed(self, result) -> None:
        if self.current_user:
            unread = UserService.get_unread_triggered_alerts(self.current_user.id)
            self._update_badges()
            if unread:
                first = unread[0]
                self._toast(
                    f"🔔 Сработала цель! {first.product_name}: {format_price(first.triggered_price or first.current_min_price)}",
                    "success",
                )
                return
        if result.price_drops:
            self._toast(f"Найдено снижение цены! {result.price_drops[0]}", "success", )
        elif result.updated > 0:
            self._toast(f"Цены обновлены ({result.updated} шт.)", "success")
        else:
            self._toast(f"Проверка завершена ({result.checked} ссылок)", "info")

    def _open_alerts_dialog(self):
        self.discover(5)
