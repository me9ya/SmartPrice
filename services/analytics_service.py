"""Сервис администрирования каталога и аналитики PostgreSQL."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, desc, func, select

from db.database import get_session
from db.models import (
    CartItem,
    Order,
    Price,
    PriceHistory,
    Product,
    Review,
    SearchHistory,
    Store,
    StoreRating,
    User,
    utcnow,
)
from db.seed import CATEGORY_META, infer_category_key
from services.auth_service import AuthService, UserDTO
from services.user_service import UserService

_UNSET_ACTOR = object()


class AnalyticsService:
    # ── Админ CRUD ────────────────────────────────────────────────────────────

    @staticmethod
    def add_product(
        name: str,
        category_key: str = "",
        icon: str = "",
        description: str = "",
        image_path: str = "",
        actor: UserDTO | None | object = _UNSET_ACTOR,
    ) -> tuple[bool, str]:
        if actor is not _UNSET_ACTOR:
            ok, err = AuthService.require_permission(actor, "catalog.write")  # type: ignore[arg-type]
            if not ok:
                return False, err

        clean_name = name.strip()
        if not clean_name:
            return False, "Введите название товара."

        cat = category_key if category_key in CATEGORY_META else infer_category_key(clean_name)
        meta = CATEGORY_META[cat]
        final_icon = icon.strip() or meta["icon"]

        with get_session() as session:
            exists = session.scalar(select(Product).where(func.lower(Product.name) == clean_name.lower()))
            if exists:
                return False, "Товар с таким названием уже существует."

            session.add(
                Product(
                    name=clean_name,
                    category_key=cat,
                    icon=final_icon,
                    description=description.strip(),
                    image_path=image_path.strip(),
                )
            )
            return True, f"Товар «{clean_name}» добавлен."

    @staticmethod
    def delete_product(
        product_id: int,
        actor: UserDTO | None | object = _UNSET_ACTOR,
    ) -> tuple[bool, str]:
        if actor is not _UNSET_ACTOR:
            ok, err = AuthService.require_permission(actor, "catalog.write")  # type: ignore[arg-type]
            if not ok:
                return False, err

        with get_session() as session:
            prod = session.get(Product, product_id)
            if not prod:
                return False, "Товар не найден."
            name = prod.name
            session.execute(delete(Product).where(Product.id == product_id))
            return True, f"Товар «{name}» удалён."

    @staticmethod
    def add_store(
        name: str,
        url: str = "",
        actor: UserDTO | None | object = _UNSET_ACTOR,
    ) -> tuple[bool, str]:
        if actor is not _UNSET_ACTOR:
            ok, err = AuthService.require_permission(actor, "catalog.write")  # type: ignore[arg-type]
            if not ok:
                return False, err

        clean_name = name.strip()
        if not clean_name:
            return False, "Введите название магазина."

        with get_session() as session:
            exists = session.scalar(select(Store).where(func.lower(Store.name) == clean_name.lower()))
            if exists:
                return False, "Такой магазин уже есть."
            session.add(Store(name=clean_name, url=url.strip()))
            return True, f"Магазин «{clean_name}» добавлен."

    @staticmethod
    def upsert_price(
        product_id: int,
        store_id: int,
        price: int,
        product_url: str = "",
        sync_status: str = "Вручную",
        actor: UserDTO | None | object = _UNSET_ACTOR,
    ) -> tuple[bool, str]:
        if actor is not _UNSET_ACTOR:
            ok, err = AuthService.require_permission(actor, "catalog.write")  # type: ignore[arg-type]
            if not ok:
                return False, err

        if price <= 0:
            return False, "Цена должна быть больше 0."

        clean_url = product_url.strip()
        with get_session() as session:
            existing = session.scalar(
                select(Price).where(Price.product_id == product_id, Price.store_id == store_id)
            )
            if existing:
                existing.price = price
                if clean_url:
                    existing.product_url = clean_url
                existing.last_sync_status = sync_status
                msg = "Цена обновлена и записана в историю."
            else:
                session.add(
                    Price(
                        product_id=product_id,
                        store_id=store_id,
                        price=price,
                        product_url=clean_url,
                        last_sync_status=sync_status,
                    )
                )
                msg = "Новое предложение добавлено."

            session.add(PriceHistory(product_id=product_id, store_id=store_id, price=price))

        UserService.evaluate_price_alerts([product_id])
        return True, msg

    # ── Аналитика ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_dashboard_analytics(actor: UserDTO | None | object = _UNSET_ACTOR) -> dict:
        if actor is not _UNSET_ACTOR:
            ok, err = AuthService.require_permission(actor, "analytics.view")  # type: ignore[arg-type]
            if not ok:
                raise PermissionError(err)

        now = utcnow()
        days_7 = [(now - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(6, -1, -1)]
        week_ago = now - timedelta(days=7)

        with get_session() as session:
            total_products = session.scalar(select(func.count(Product.id))) or 0
            total_stores = session.scalar(select(func.count(Store.id))) or 0
            total_prices = session.scalar(select(func.count(Price.id))) or 0
            total_users = session.scalar(select(func.count(User.id))) or 0
            total_searches = session.scalar(select(func.count(SearchHistory.id))) or 0
            total_cart = session.scalar(select(func.count(CartItem.id))) or 0
            total_orders = session.scalar(select(func.count(Order.id))) or 0
            total_reviews = session.scalar(select(func.count(Review.id))) or 0
            avg_review = round(float(session.scalar(select(func.avg(Review.rating))) or 0.0), 1)

            # Топ поисков
            top_searches_rows = session.execute(
                select(SearchHistory.query, func.count(SearchHistory.id).label("cnt"))
                .group_by(SearchHistory.query)
                .order_by(desc("cnt"))
                .limit(8)
            ).all()

            # Поиски по дням за 7 дней
            recent_searches = session.scalars(
                select(SearchHistory.created_at).where(SearchHistory.created_at >= week_ago)
            ).all()
            search_day_map = {d: 0 for d in days_7}
            for dt in recent_searches:
                k = dt.strftime("%Y-%m-%d")
                if k in search_day_map:
                    search_day_map[k] += 1

            # Товары по категориям
            cat_rows = session.execute(
                select(Product.category_key, func.count(Product.id).label("cnt"))
                .group_by(Product.category_key)
                .order_by(desc("cnt"))
            ).all()
            categories_chart = [
                (CATEGORY_META.get(cat, CATEGORY_META["other"])["label"], int(cnt))
                for cat, cnt in cat_rows
            ]

            # Рейтинг магазинов
            store_rating_rows = session.execute(
                select(
                    Store.name,
                    func.avg(StoreRating.rating).label("avg_r"),
                    func.count(StoreRating.id).label("cnt"),
                )
                .join(StoreRating, Store.id == StoreRating.store_id)
                .group_by(Store.id, Store.name)
                .order_by(desc("avg_r"))
            ).all()

            # Топ товаров в корзинах
            top_cart_rows = session.execute(
                select(Product.name, func.sum(CartItem.quantity).label("qty"))
                .join(CartItem, Product.id == CartItem.product_id)
                .group_by(Product.id, Product.name)
                .order_by(desc("qty"))
                .limit(8)
            ).all()

            return {
                "kpi": {
                    "products": total_products,
                    "stores": total_stores,
                    "prices": total_prices,
                    "users": total_users,
                    "searches": total_searches,
                    "cart": total_cart,
                    "orders": total_orders,
                    "reviews": total_reviews,
                    "avg_review": avg_review,
                },
                "searches_7d": [(d[5:], search_day_map[d]) for d in days_7],
                "categories_chart": categories_chart[:8],
                "top_searches": [(q, int(c)) for q, c in top_searches_rows],
                "store_ratings": [(name, round(float(avg_r), 1), int(cnt)) for name, avg_r, cnt in store_rating_rows],
                "top_cart": [(name, int(qty)) for name, qty in top_cart_rows],
            }
