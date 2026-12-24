"""Комплексный тест-проверка: PostgreSQL, сервисы, ИИ-модуль и PySide6 UI (offscreen)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLineEdit

from ai.manager import AIManager
from config import load_config
from db.database import check_connection, init_db
from db.seed import seed_database
from scrapers.feed_importer import export_catalog_csv_template, import_feed_rows
from scrapers.price_extractor import extract_price_from_html
from services.analytics_service import AnalyticsService
from services.auth_service import AuthService, check_password_security
from services.catalog_service import CatalogService
from services.user_service import UserService
from ui.main_window import MainWindow
from ui.pages.cabinet_page import CheckoutDialog, OrderConfirmationDialog
from ui.widgets.auth_dialog import AuthDialog
from ui.widgets.product_dialog import ProductDetailDialog


def run_all_checks() -> None:
    from tempfile import TemporaryDirectory
    from uuid import uuid4
    import config
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url
    from db.database import get_engine

    url = make_url(load_config().database_url)
    name = "smartprice_test_" + uuid4().hex
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    original = config.ENV_PATH
    with TemporaryDirectory() as tmp, admin.connect() as conn:
        config.ENV_PATH = Path(tmp) / ".env"
        config.save_env_values({"DATABASE_URL": url.set(database=name).render_as_string(hide_password=False),
                                "AI_PROVIDER": "local", "APP_THEME": "dark"})
        conn.execute(text(f'CREATE DATABASE "{name}"'))
        try:
            _check()
        finally:
            get_engine().dispose()
            config.ENV_PATH = original
            conn.execute(text(f'DROP DATABASE "{name}"'))


def _check() -> None:
    cfg = load_config()
    print("[1/5] Временная PostgreSQL")
    init_db(cfg.database_url)
    ok, msg = check_connection(cfg.database_url)
    assert ok, f"PostgreSQL недоступен: {msg}"
    print(f"      OK -> {msg}")

    print("[2/5] Заполнение стартового каталога...")
    seeded = seed_database(force=False)
    print(f"      Seed result: {seeded}")

    products = CatalogService.get_all_products()
    stores = CatalogService.get_all_stores()
    assert len(products) >= 50, f"Ожидалось >= 50 товаров, получено {len(products)}"
    assert len(stores) >= 8, f"Ожидалось >= 8 магазинов, получено {len(stores)}"
    print(f"      OK -> товаров: {len(products)}, магазинов: {len(stores)}")

    print("[3/5] Проверка сервисов (фильтрация, авторизация, корзина, аналитика)...")
    laptops = CatalogService.filter_products(products, category_key="laptops", max_price=600_000)
    assert len(laptops) >= 2, "Фильтр ноутбуков до 600 000 не вернул результатов"

    demo, login_msg = AuthService.login("demo@smartprice.kz", "demo123")
    assert demo is not None, f"Демо-вход не сработал: {login_msg}"
    assert demo.role == "user" and not demo.can_access_admin

    admin, admin_msg = AuthService.login("admin@smartprice.kz", "Admin2026!")
    assert admin is not None, f"Вход администратора не сработал: {admin_msg}"
    assert admin.is_admin and admin.can_access_admin

    # Проверка RBAC на уровне сервисов (гость, покупатель, модератор, администратор)
    ok_guest, _ = AnalyticsService.add_product("RBAC Запрет Гость", actor=None)
    assert not ok_guest, "Гость не должен иметь право добавлять товары"
    ok_user, _ = AnalyticsService.add_product("RBAC Запрет Покупатель", actor=demo)
    assert not ok_user, "Обычный пользователь не должен иметь право добавлять товары"
    users_denied, _ = AuthService.get_all_users(demo)
    assert not users_denied, "Обычный пользователь не должен видеть список пользователей"
    ok_self_role, _ = AuthService.update_user_role(admin, admin.id, "user")
    assert not ok_self_role, "Администратор не должен иметь возможность снять роль с себя"

    # Проверка повышения demo -> moderator -> возврат в user
    ok_promo, _ = AuthService.update_user_role(admin, demo.id, "moderator")
    assert ok_promo
    demo_mod, _ = AuthService.login("demo@smartprice.kz", "demo123")
    assert demo_mod is not None and demo_mod.can_access_admin and not demo_mod.has_permission("users.manage")
    ok_demote, _ = AuthService.update_user_role(admin, demo.id, "user")
    assert ok_demote
    demo, _ = AuthService.login("demo@smartprice.kz", "demo123")
    assert demo is not None and demo.role == "user"
    print("      OK -> RBAC (роли user / moderator / admin и защита сервисов) работают корректно")

    # Проверка стандартов безопасности пароля
    assert not check_password_security("Ab1!").is_valid, "Короткий пароль (<8) не должен проходить"
    assert not check_password_security("lowercase1!").is_valid, "Пароль без заглавной не должен проходить"
    assert not check_password_security("UPPERCASE1!").is_valid, "Пароль без строчной не должен проходить"
    assert not check_password_security("NoDigits!!").is_valid, "Пароль без цифр не должен проходить"
    assert not check_password_security("NoSpecial12").is_valid, "Пароль без спецсимвола не должен проходить"
    assert check_password_security("SmartPrice2026!").is_valid, "Надёжный пароль должен проходить"
    assert check_password_security("Пароль2026!").is_valid, "Кириллический надёжный пароль должен проходить"
    weak_user, weak_err = AuthService.register("Тест", "weak@test.kz", "1234567")
    assert weak_user is None and "8" in weak_err, f"Слабый пароль не был отклонён: {weak_err}"

    sample_prod = products[0]
    hist = CatalogService.get_price_history_daily(sample_prod.id)
    assert len(hist) >= 2, "История цен не сформирована"

    analytics = AnalyticsService.get_dashboard_analytics(actor=admin)
    assert analytics["kpi"]["products"] == len(products)
    print(f"      OK -> демо-пользователь: {demo.name}, история цен: {len(hist)} точек")

    # Проверка парсера цен (JSON-LD, Meta/OG, HTML, антибот) и импорта прайс-фида
    html_jsonld = '<script type="application/ld+json">{"@type":"Product","offers":{"@type":"Offer","price":"579 990"}}</script>'
    ex1 = extract_price_from_html(html_jsonld)
    assert ex1.ok and ex1.price == 579990 and ex1.source == "JSON-LD"

    html_og = '<meta property="product:price:amount" content="449000.00">'
    ex2 = extract_price_from_html(html_og)
    assert ex2.ok and ex2.price == 449000 and ex2.source == "Meta/OG"

    ex3 = extract_price_from_html("<div>Спеццена: 129 990 ₸</div>")
    assert ex3.ok and ex3.price == 129990

    ex_bot = extract_price_from_html('<div class="cf-turnstile">Verify you are human</div>')
    assert not ex_bot.ok

    # Проверка импорта фида с фиксацией снижения цены (и возврат исходной цены)
    if sample_prod.offers:
        first_off = sample_prod.offers[0]
        orig_price = first_off.price
        imp_res = import_feed_rows(
            [{"product": sample_prod.name, "store": first_off.store_name, "price": str(max(1000, orig_price - 5000))}],
            source_label="Тест фида",
        )
        assert imp_res.updated == 1 and len(imp_res.price_drops) == 1
        # Восстанавливаем исходную цену
        import_feed_rows(
            [{"product": sample_prod.name, "store": first_off.store_name, "price": str(orig_price)}],
            source_label="Восстановление",
        )
    print("      OK -> парсер JSON-LD/OG/HTML и импорт прайс-фидов работают корректно")

    # Проверка Price Alerts (подписка, автосрабатывание при снижении цены, прочтение, удаление)
    if sample_prod.offers and sample_prod.min_price:
        first_off = sample_prod.offers[0]
        orig_price = first_off.price
        target = max(1000, orig_price - 10_000)
        ok_al, _ = UserService.upsert_price_alert(demo.id, sample_prod.id, target)
        assert ok_al
        al_before = UserService.get_product_alert(demo.id, sample_prod.id)
        assert al_before is not None and not al_before.is_triggered

        # Имитируем снижение цены ниже целевой через импорт фида
        import_feed_rows(
            [{"product": sample_prod.name, "store": first_off.store_name, "price": str(max(1000, target - 5000))}],
            source_label="Тест алерта",
        )
        al_after = UserService.get_product_alert(demo.id, sample_prod.id)
        assert al_after is not None and al_after.is_triggered and not al_after.notified
        unread = UserService.get_unread_triggered_alerts(demo.id)
        assert any(a.product_id == sample_prod.id for a in unread)
        UserService.mark_alerts_notified(demo.id, [al_after.id])
        assert not any(a.product_id == sample_prod.id for a in UserService.get_unread_triggered_alerts(demo.id))

        # Уборка: удаляем тестовый алерт и возвращаем цену
        UserService.delete_product_alert(demo.id, sample_prod.id)
        import_feed_rows(
            [{"product": sample_prod.name, "store": first_off.store_name, "price": str(orig_price)}],
            source_label="Восстановление",
        )
    print("      OK -> Price Alerts (создание, срабатывание, уведомления) работают корректно")

    # Проверка Оптимизатора корзины (сценарии split и single-store)
    multi_offer_prods = [p for p in products if len(p.offers) >= 2][:2]
    if len(multi_offer_prods) == 2:
        UserService.clear_cart(demo.id)
        # Добавляем по самой дорогой цене каждого товара, чтобы гарантированно была экономия
        for p in multi_offer_prods:
            expensive_off = p.offers[-1]
            UserService.add_to_cart(demo.id, p.id, expensive_off.store_id)
        opt = UserService.optimize_cart(demo.id)
        assert opt.current_total >= opt.split_best_total
        assert opt.split_savings == opt.current_total - opt.split_best_total
        ok_split, _ = UserService.apply_cart_optimization(demo.id, mode="split")
        assert ok_split
        opt_after_split = UserService.optimize_cart(demo.id)
        assert opt_after_split.split_savings == 0
        if opt_after_split.best_single_store is not None:
            ok_single, _ = UserService.apply_cart_optimization(
                demo.id, mode="single", store_id=opt_after_split.best_single_store.store_id
            )
            assert ok_single
            assert len({i.store_id for i in UserService.get_cart(demo.id)}) == 1
        UserService.clear_cart(demo.id)
    print("      OK -> Оптимизатор корзины (split и single-store) работает корректно")

    # Проверка оформления заказа: валидация телефона, адреса, карты, трек-номер, дата доставки
    if sample_prod.offers:
        UserService.clear_cart(demo.id)
        UserService.add_to_cart(demo.id, sample_prod.id, sample_prod.offers[0].store_id)

        # Короткий телефон должен быть отклонён
        bad_phone_ord, bad_phone_msg = UserService.checkout(
            demo.id, "Медет Тест", "12345", "г. Алматы, ул. Абая 10", payment_key="kaspi"
        )
        assert bad_phone_ord is None and "11" in bad_phone_msg

        # Оплата картой без заполнения карты должна быть отклонена
        bad_card_ord, bad_card_msg = UserService.checkout(
            demo.id, "Медет Тест", "+7 (701) 111-22-33", "г. Алматы, ул. Абая 10", payment_key="card"
        )
        assert bad_card_ord is None and "16" in bad_card_msg

        # Успешная оплата банковской картой (с маскированием номера)
        test_order, chk_msg = UserService.checkout(
            demo.id,
            "Медет Тест",
            "+7 (701) 111-22-33",
            "г. Алматы, ул. Абая 10",
            payment_key="card",
            delivery_key="express",
            card_number="4242 4242 4242 4242",
            card_expiry="12/29",
            card_cvv="123",
            card_holder="MEDET TEST",
        )
        assert test_order is not None, f"Оформление заказа не сработало: {chk_msg}"
        from services.shopping import savings_stats
        assert savings_stats(demo.id) is not None
        assert test_order.is_paid and test_order.payment_status == "Оплачен"
        assert "Visa •••• 4242" in test_order.payment_method
        assert test_order.phone == "+7 (701) 111-22-33"
        assert test_order.tracking_code.startswith("SP-")
        assert test_order.estimated_delivery_at is not None
        assert test_order.stage_index == 1  # Сборка в магазине
        ok_adv, _ = UserService.advance_order_status(test_order.id, "В пути")
        assert ok_adv
        fetched_orders = UserService.get_orders(demo.id)
        updated_ord = next((o for o in fetched_orders if o.id == test_order.id), None)
        assert updated_ord is not None and updated_ord.status == "В пути" and updated_ord.stage_index == 2
        # Удаляем тестовый заказ, чтобы не засорять демо-аккаунт
        from sqlalchemy import delete as sql_delete
        from db.database import get_session
        from db.models import Order
        with get_session() as s:
            s.execute(sql_delete(Order).where(Order.id == test_order.id))
    print("      OK -> Оформление заказа (телефон, карта, адрес, трек-номер, этапы) работает корректно")

    print("[4/5] Проверка ИИ-модуля (локальный Smart-движок)...")
    ai = AIManager()
    resp_budget = ai.ask("Подбери ноутбук до 400 000", products)
    assert resp_budget.suggested_product_ids, "ИИ не предложил товары по бюджету"
    resp_cmp = ai.ask("Сравни iPhone 16 Pro и Samsung Galaxy S25", products)
    assert len(resp_cmp.suggested_product_ids) == 2, "ИИ не сравнил два товара"
    insight = ai.analyze_product(sample_prod, hist)
    assert 0 <= insight.score <= 100
    print(f"      OK -> {ai.status_label()}, оценка сделки {sample_prod.name}: {insight.score}/100 ({insight.verdict})")

    print("[5/5] Проверка PySide6 GUI (MainWindow + RBAC + все страницы + ProductDetailDialog)...")
    app = QApplication.instance() or QApplication([])

    # Проверка RBAC в GUI для обычного пользователя (demo) и гостя
    win_user = MainWindow(initial_user=demo)
    assert win_user.nav_buttons["admin"].isHidden(), "Вкладка админки должна быть скрыта для обычного пользователя"
    assert win_user.sync_btn.isHidden(), "Кнопка синхронизации должна быть скрыта для обычного пользователя"
    win_user.switch_page("admin")
    assert win_user._current_page == "home", "Переход на админку должен быть заблокирован для user"
    win_user.close()

    # Проверка полного доступа для администратора
    win = MainWindow(initial_user=admin)
    assert not win.nav_buttons["admin"].isHidden(), "Вкладка админки должна быть видна администратору"
    assert not win.sync_btn.isHidden(), "Кнопка синхронизации должна быть видна администратору"
    assert win.stack.currentWidget() is win.home_page
    win.home_page.hero.catalog.click()
    assert win._current_page == "catalog"
    win.brand_button.click()
    assert win._current_page == "home"
    win.home_page.hero.assistant.click()
    assert win._current_page == "ai"
    win.nav_buttons["home"].click()
    assert win._current_page == "home"
    for page_key in ("catalog", "ai", "compare", "favorites", "cabinet", "admin"):
        win.switch_page(page_key)
        app.processEvents()
    assert win._current_page == "admin"
    assert win.admin_page.tabs.isTabVisible(3), "Вкладка «Пользователи и роли» должна быть видна админу"
    win.admin_page.tabs.setCurrentIndex(1)  # Вкладка синхронизации цен
    app.processEvents()
    win.admin_page.tabs.setCurrentIndex(3)  # Вкладка «Пользователи и роли»
    app.processEvents()

    # Проверка переключения темы
    win._toggle_theme()
    app.processEvents()
    win._toggle_theme()
    app.processEvents()

    # Проверка AuthDialog и кнопки просмотра пароля
    auth_dlg = AuthDialog(theme="dark", initial_tab="register", allow_guest=True)
    assert auth_dlg.reg_password.line_edit.echoMode() == QLineEdit.EchoMode.Password
    auth_dlg.reg_password.eye_btn.click()
    assert auth_dlg.reg_password.line_edit.echoMode() == QLineEdit.EchoMode.Normal
    auth_dlg.reg_password.eye_btn.click()
    assert auth_dlg.reg_password.line_edit.echoMode() == QLineEdit.EchoMode.Password
    auth_dlg.reg_password.setText("SmartPrice2026!")
    auth_dlg.reg_confirm.setText("SmartPrice2026!")
    assert auth_dlg.strength_bar.value() == 100
    auth_dlg.close()

    # Проверка диалогов оформления заказа и чека доставки
    chk_dlg = CheckoutDialog(demo.name, 250_000, items_count=2)
    # Поля телефона, карты и срока должны открываться полностью пустыми (без inputMask-символов)
    assert chk_dlg.phone_edit.text() == ""
    assert chk_dlg.card_number_edit.text() == ""
    assert chk_dlg.card_expiry_edit.text() == ""
    assert chk_dlg.card_cvv_edit.text() == ""
    # Проверка живого автоформатирования
    chk_dlg._format_phone_input("87011234567")
    assert chk_dlg.phone_edit.text() == "+7 (701) 123-45-67"
    chk_dlg._format_card_number_input("4242424242424242")
    assert chk_dlg.card_number_edit.text() == "4242 4242 4242 4242"
    assert chk_dlg.card_brand_lbl.text() == "Visa"
    chk_dlg._format_expiry_input("1229")
    assert chk_dlg.card_expiry_edit.text() == "12/29"
    # До ввода адреса дата доставки не показывается
    assert "Ожидаемое прибытие" not in chk_dlg.eta_lbl.text()
    assert not chk_dlg.card_box.isHidden(), "Поля карты должны быть видны при оплате картой"
    # После ввода адреса дата доставки рассчитывается и отображается
    chk_dlg.address_edit.setText("г. Алматы, ул. Абая, д. 10")
    assert "Ожидаемое прибытие" in chk_dlg.eta_lbl.text()
    # При переключении на Kaspi поля карты скрываются
    chk_dlg.payment_combo.setCurrentIndex(1)
    assert chk_dlg.card_box.isHidden(), "Поля карты должны скрываться при выборе Kaspi QR"
    chk_dlg.close()

    from services.user_service import OrderDTO
    from db.models import utcnow
    sample_order = OrderDTO(
        id=999,
        recipient_name=demo.name,
        phone="+7 700 000 00 00",
        address="г. Алматы, ул. Абая 10",
        total_amount=250_000,
        status="Сборка в магазине",
        created_at=utcnow(),
        items_summary=[f"{sample_prod.name} (Sulpak) × 1"],
        payment_method="Kaspi QR",
        payment_status="Оплачен",
        delivery_type="Экспресс-доставка",
        tracking_code="SP-2026-00999",
    )
    rec_dlg = OrderConfirmationDialog(sample_order, just_created=True)
    rec_dlg.show()
    app.processEvents()
    rec_dlg.close()

    # Проверка диалога карточки товара
    dlg = ProductDetailDialog(sample_prod, demo, ai, theme="dark")
    dlg.show()
    app.processEvents()
    dlg.close()

    results = []
    for account in (demo, None):
        detail = ProductDetailDialog(sample_prod, account, ai, theme="dark")
        detail.cart_navigation.connect(results.append)
        detail.show()
        detail._add_to_cart(sample_prod.offers[0].store_id)
        assert detail.cart_notice.isVisible() and not detail.cart_notice.isWindow()
        results.append(detail.cart_action.text())
        detail.cart_action.click()
        detail.close()
    assert results == ["В корзину  →", "cabinet", "Войти", "login"], results

    # Проверка сравнения и избранного
    first_card = win.catalog_page.cards_grid.itemAt(0).widget()
    win.toggle_favorite(products[0].id)
    assert first_card is win.catalog_page.cards_grid.itemAt(0).widget()
    win.toggle_compare(products[0].id)
    win.toggle_compare(products[1].id)
    win.switch_page("compare")
    app.processEvents()
    win.toggle_favorite(products[0].id)  # вернуть исходное состояние

    from scrapers.feed_importer import import_feed_file
    from services.report import export_report
    import config
    from zipfile import ZipFile
    assert import_feed_file(ROOT / "demo/01_start.csv").created == 4
    phones = CatalogService.filter_products(CatalogService.get_all_products(), query="Смартфон Demo")
    assert len(phones) == 2 and phones[0].specs["ОЗУ, ГБ"] == "8"
    second = phones[0].offers[1]
    assert not CatalogService.filter_products([phones[0]], store_ids={second.store_id}, max_price=150000)
    selected = CatalogService.filter_products([phones[0]], store_ids={second.store_id})[0]
    assert selected.min_price == 154990 and selected.offers_count == 1 and selected.savings == 0
    assert phones[0].min_price == 149990
    page = win.catalog_page
    win.home_page.shortcuts["laptops"].click()
    assert page.selected_category == "laptops" and win.stack.currentWidget() is page
    win.quick_search.setText("pixel")
    assert win.quick_search.completer() is None
    assert not win.quick_search.hint.isWindow() and "от " in win.quick_search.hint.text()
    page.reset_filters()
    page.hero_banner.best.click()
    assert page.cards_grid.count() == 10
    page.filters_btn.click()
    assert not page.filter_panel.isHidden() and page.hero_banner.isHidden()
    page.filters_btn.click()
    page.reset_filters()
    assert not page.hero_banner.isHidden()
    page.set_search_query("Смартфон Demo")
    assert page.hero_banner.isHidden()
    page.reset_filters()
    page.open_category("smartphones")
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QWidget as _QWidget
    stray_windows = []

    class _WindowWatcher(QObject):
        def eventFilter(self, obj, ev):
            if ev.type() == QEvent.Type.Show and isinstance(obj, _QWidget) and obj.isWindow() and obj is not win:
                stray_windows.append(type(obj).__name__)
            return False

    watcher = _WindowWatcher()
    app.installEventFilter(watcher)
    try:
        for cat_key in ("tablets", "laptops", "smartphones", "all"):
            page._select_category(cat_key)
            app.processEvents()
    finally:
        app.removeEventFilter(watcher)
    assert not stray_windows, f"При переключении категорий появились лишние окна: {stray_windows}"
    page.open_category("smartphones")
    maker = page.facets["Бренд"]
    maker.setCurrentIndex(maker.findData("Apple"))
    assert page.cards_grid.count() > 0
    assert all(page.cards_grid.itemAt(i).widget().product.name.startswith("iPhone")
               for i in range(page.cards_grid.count()))
    page.compact.click()
    page.cards_grid.itemAt(0).widget().preview.click()
    assert not page.preview_panel.isHidden()
    page.reset_filters()
    page.compact.click()
    win.catalog_page.language.click()
    assert win.nav_buttons["home"].text() == "Басты бет"
    assert "Барлығы" in win.catalog_page.cat_buttons["all"].text()
    win.catalog_page.language.click()
    assert win.nav_buttons["home"].text() == "Главная"
    from services.shopping import Profile, bundle, similar, check_discount, recommend
    from services.photos import photos
    from ai.local_provider import LocalSmartProvider
    profile = Profile(demo.id)
    profile.visit(phones[0].id)
    profile.visit(phones[0].id)
    profile.lists["Подарки"] = [phones[0].id]
    profile.save()
    assert Profile(demo.id).recent == [phones[0].id]
    assert Profile(demo.id).lists["Подарки"] == [phones[0].id]
    assert not Profile(admin.id).lists
    assert not Profile().recent
    assert photos("iPhone 16 Pro")
    assert similar(phones[1], phones, True) == [phones[0]]
    assert recommend(phones, [phones[0].id], set()) == [phones[1]]
    keys = ["laptops", "mice", "audio"]
    items = bundle(products, keys, 500000, 0)
    assert len(items) == 3 and sum(item.min_price for item in items) <= 500000
    assert not bundle(products, keys, 1, 0)
    result = LocalSmartProvider().ask("Собери комплект из ноутбука, мыши и наушников до 500 000", products)
    assert len(result.suggested_product_ids) == 3
    for index in range(7):
        win.discover(index)
        app.processEvents()
    win.discover(0)
    for _ in range(4):
        win.discovery.next.click()
    assert win.discovery.results.count() == 3
    win.discover(1)
    assert win.discovery.results.count() == 3
    win.discover(4)
    win.discovery.name.setText("Подарки")
    win.discovery.create_list()
    win.discovery.add_item()
    assert win.discovery.results.count() == 1
    win.discovery.remove_item()
    assert not win.discovery.results.count()
    win.discovery.delete_list()
    import_feed_rows([dict(product="Модель для проверки", store="Тестовый магазин", price="90000",
                           cities="Алматы, Астана", delivery="2 дня", old_price="150000")])
    city_items = CatalogService.filter_products(CatalogService.get_all_products(), city="Алматы")
    assert len(city_items) == 1 and city_items[0].offers[0].delivery == "2 дня"
    assert not CatalogService.filter_products(city_items, city="Шымкент")
    assert "завышение" in check_discount(city_items[0].offers[0], [("день", 90000)]*3)
    win.compare_page.set_products(phones)
    assert win.compare_page.table.rowCount() >= 14
    win.compare_page.only_differences.click()
    assert win.compare_page.table.isRowHidden(0)
    assert not win.compare_page.table.isRowHidden(1)
    win.compare_page.only_differences.click()
    assert not win.compare_page.table.isRowHidden(0)
    assert UserService.upsert_price_alert(demo.id, phones[0].id, 140000)[0]
    assert import_feed_file(ROOT / "demo/02_sale.csv").updated == 1
    assert UserService.get_product_alert(demo.id, phones[0].id).is_triggered
    assert import_feed_file(ROOT / "demo/03_technodom.csv").created == 5
    import_feed_rows([{"product": phones[0].name, "store": "Demo Market",
                       "price": "129990", "availability": "OutOfStock"}])
    assert CatalogService.get_product_by_id(phones[0].id).min_price == 154990
    import_feed_file(ROOT / "demo/02_sale.csv")
    assert CatalogService.get_product_by_id(phones[0].id).min_price == 129990
    report = config.ENV_PATH.with_suffix(".xlsx")
    export_report(report, admin)
    with ZipFile(report) as archive:
        assert archive.testzip() is None and "xl/worksheets/sheet4.xml" in archive.namelist()
    win.close()
    print("      OK -> Все страницы и диалоги PySide6 отработали без ошибок!")
    print("\n✅ ВСЕ ПРОВЕРКИ УСПЕШНО ПРОЙДЕНЫ!")


if __name__ == "__main__":
    run_all_checks()
