"""Сервис каталога: товары, предложения магазинов, история цен и фильтрация."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
import re
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from config import IMAGES_DIR
from db.database import get_session
from db.models import utcnow, Price, PriceHistory, Product, Review, Store, StoreRating
from db.catalog_data import SPECS
from db.seed import CATEGORY_META
from services.photos import bundled_covers


@dataclass
class StoreDTO:
    id: int
    name: str
    url: str
    avg_rating: float = 0.0
    ratings_count: int = 0


@dataclass
class OfferDTO:
    price_id: int
    store_id: int
    store_name: str
    store_url: str
    price: int
    product_url: str = ""
    last_sync_status: str = ""
    store_rating: float = 0.0
    updated_at: datetime | None = None
    cities: str = ""
    delivery: str = ""
    list_price: int | None = None


@dataclass
class ProductDTO:
    id: int
    name: str
    category_key: str
    category_label: str
    category_color: str
    icon: str
    image_path: str
    description: str
    min_price: int | None
    max_price: int | None
    avg_price: int | None
    savings: int
    best_store_id: int | None
    best_store_name: str | None
    offers_count: int
    avg_rating: float
    reviews_count: int
    offers: list[OfferDTO] = field(default_factory=list)
    specs: dict[str, str] = field(default_factory=dict)

    @property
    def full_image_path(self) -> Path | None:
        if not self.image_path:
            return None
        candidate = Path(self.image_path)
        if candidate.is_file():
            return candidate
        rel = IMAGES_DIR / self.image_path
        return rel if rel.is_file() else None


def format_price(value: int | float | None) -> str:
    if value is None:
        return "—"
    return f"{int(round(value)):,}".replace(",", " ") + " ₸"


def product_specs(product: Product) -> dict[str, str]:
    if product.name in SPECS:
        return {**SPECS[product.name], **{item.label: item.value for item in product.specs}}
    result = {}
    text = f"{product.name} {product.description}"
    for label, pattern in {
        "Частота экрана": r"\b\d{2,3}\s*Гц\b",
        "Камера": r"\b\d+\s*МП\b",
        "Аккумулятор": r"\b\d{4,5}\s*мА[·⋅]?ч\b",
        "Процессор": r"\b(?:A1\d(?: Pro)?|M[1-5](?: Pro| Max)?|Snapdragon \d Gen \d)\b",
        "Диагональ": r'\b\d{1,2}(?:[.,]\d+)?"',
    }.items():
        match = re.search(pattern, text, re.I)
        if match:
            result[label] = match[0]
    result.update({item.label: item.value for item in product.specs})
    return result


def price_summary(current: int | None, history: list[tuple[str, int]]) -> str:
    if not current or len(history) < 2:
        return "Для оценки нужны доступная цена и наблюдения хотя бы за два дня."
    prices = [value for _, value in history]
    average = round(sum(prices) / len(prices))
    delta = average - current
    verdict = "На уровне среднего"
    if delta:
        direction = "ниже" if delta > 0 else "выше"
        verdict = f"Сейчас на {format_price(abs(delta))} {direction} среднего ({abs(delta)/average:.1%})"
    return (f"{verdict}\nСреднее дневных минимумов за {len(prices)} дн. — "
            f"{format_price(average)}. Минимум — {format_price(min(prices))}.")


class CatalogService:
    @staticmethod
    def _get_store_ratings_map(session) -> dict[int, tuple[float, int]]:
        rows = session.execute(
            select(
                StoreRating.store_id,
                func.avg(StoreRating.rating),
                func.count(StoreRating.id),
            ).group_by(StoreRating.store_id)
        ).all()
        return {sid: (round(float(avg or 0), 1), int(cnt)) for sid, avg, cnt in rows}

    @staticmethod
    def _get_product_ratings_map(session) -> dict[int, tuple[float, int]]:
        rows = session.execute(
            select(
                Review.product_id,
                func.avg(Review.rating),
                func.count(Review.id),
            ).group_by(Review.product_id)
        ).all()
        return {pid: (round(float(avg or 0), 1), int(cnt)) for pid, avg, cnt in rows}

    @classmethod
    def _to_product_dto(
        cls,
        product: Product,
        store_ratings: dict[int, tuple[float, int]],
        product_ratings: dict[int, tuple[float, int]],
    ) -> ProductDTO:
        cat_meta = CATEGORY_META.get(product.category_key, CATEGORY_META["other"])
        offers = [
            OfferDTO(
                price_id=p.id,
                store_id=p.store.id,
                store_name=p.store.name,
                store_url=p.store.url,
                price=p.price,
                product_url=p.product_url or "",
                last_sync_status=p.last_sync_status or "",
                store_rating=store_ratings.get(p.store.id, (0.0, 0))[0],
                updated_at=p.updated_at, cities=p.cities, delivery=p.delivery, list_price=p.list_price,
            )
            for p in product.prices
            if p.store is not None and not p.last_sync_status.startswith('Ошибка:')
        ]
        offers.sort(key=lambda o: o.price)

        min_price = offers[0].price if offers else None
        max_price = offers[-1].price if offers else None
        avg_price = round(sum(o.price for o in offers) / len(offers)) if offers else None
        savings = max(0, (max_price - min_price)) if (min_price is not None and max_price is not None) else 0
        avg_rev, cnt_rev = product_ratings.get(product.id, (0.0, 0))

        return ProductDTO(
            id=product.id,
            name=product.name,
            category_key=product.category_key,
            category_label=cat_meta["label"],
            category_color=cat_meta["color"],
            icon=product.icon or cat_meta["icon"],
            image_path=product.image_path or bundled_covers().get(product.name),
            description=product.description or f"{product.name} — сравнение актуальных цен по магазинам.",
            min_price=min_price,
            max_price=max_price,
            avg_price=avg_price,
            savings=savings,
            best_store_id=offers[0].store_id if offers else None,
            best_store_name=offers[0].store_name if offers else None,
            offers_count=len(offers),
            avg_rating=avg_rev,
            reviews_count=cnt_rev,
            offers=offers,
            specs=product_specs(product),
        )

    @classmethod
    def get_all_stores(cls) -> list[StoreDTO]:
        with get_session() as session:
            ratings = cls._get_store_ratings_map(session)
            stores = session.scalars(select(Store).order_by(Store.name.asc())).all()
            return [
                StoreDTO(
                    id=s.id,
                    name=s.name,
                    url=s.url,
                    avg_rating=ratings.get(s.id, (0.0, 0))[0],
                    ratings_count=ratings.get(s.id, (0.0, 0))[1],
                )
                for s in stores
            ]

    @classmethod
    def get_all_products(cls) -> list[ProductDTO]:
        with get_session() as session:
            store_ratings = cls._get_store_ratings_map(session)
            product_ratings = cls._get_product_ratings_map(session)
            products = session.scalars(
                select(Product)
                .options(selectinload(Product.prices).selectinload(Price.store))
                .order_by(Product.name.asc())
            ).all()
            return [cls._to_product_dto(p, store_ratings, product_ratings) for p in products]

    @classmethod
    def get_product_by_id(cls, product_id: int) -> ProductDTO | None:
        with get_session() as session:
            store_ratings = cls._get_store_ratings_map(session)
            product_ratings = cls._get_product_ratings_map(session)
            product = session.scalar(
                select(Product)
                .where(Product.id == product_id)
                .options(selectinload(Product.prices).selectinload(Price.store))
            )
            if not product:
                return None
            return cls._to_product_dto(product, store_ratings, product_ratings)

    @classmethod
    def filter_products(
        cls,
        products: list[ProductDTO],
        query: str = "",
        category_key: str = "all",
        store_ids: set[int] | None = None,
        min_price: int | None = None,
        max_price: int | None = None,
        sort_by: str = "savings",
        city: str = "",
    ) -> list[ProductDTO]:
        from services.shopping import coverage
        q = query.strip().lower()
        result: list[ProductDTO] = []

        for p in products:
            if q and q not in p.name.lower() and q not in p.category_label.lower() and q not in p.description.lower():
                continue
            if category_key and category_key != "all" and p.category_key != category_key:
                continue
            if city or store_ids or min_price is not None or max_price is not None:
                offers = [o for o in p.offers if (not store_ids or o.store_id in store_ids)
                          and (not city or city.casefold() in {c.casefold() for c in coverage(o)[0]})
                          and (min_price is None or o.price >= min_price)
                          and (max_price is None or o.price <= max_price)]
                if not offers:
                    continue
                offers.sort(key=lambda o: o.price)
                best, last = offers[0], offers[-1]
                p = replace(p, offers=offers, min_price=best.price, max_price=last.price,
                            best_store_id=best.store_id, best_store_name=best.store_name,
                            offers_count=len(offers), savings=last.price - best.price,
                            avg_price=round(sum(o.price for o in offers) / len(offers)))
            result.append(p)

        if sort_by == "price_asc":
            result.sort(key=lambda x: (x.min_price if x.min_price is not None else 10**12, x.name))
        elif sort_by == "price_desc":
            result.sort(key=lambda x: (-(x.min_price if x.min_price is not None else -1), x.name))
        elif sort_by == "savings":
            result.sort(key=lambda x: (-x.savings, x.min_price or 10**12))
        elif sort_by == "rating":
            result.sort(key=lambda x: (-x.avg_rating, -x.reviews_count, x.name))
        else:  # name
            result.sort(key=lambda x: x.name.lower())

        return result

    @classmethod
    def get_price_history_daily(cls, product_id: int, days: int = 7, store_id: int | None = None) -> list[tuple[str, int]]:
        """Минимумы наблюдений за выбранный период UTC, без заполнения пропусков."""
        start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=max(1, min(days, 365)) - 1)
        day = func.date(PriceHistory.recorded_at)
        with get_session() as session:
            rows = session.execute(
                select(day, func.min(PriceHistory.price))
                .where(PriceHistory.product_id == product_id, PriceHistory.recorded_at >= start,
                       PriceHistory.store_id == store_id if store_id is not None else True,
                       PriceHistory.recorded_at <= utcnow())
                .group_by(day).order_by(day)
            )
            return [(date.strftime("%d.%m"), low) for date, low in rows]

    @classmethod
    def get_home_stats(cls, products: list[ProductDTO], stores: list[StoreDTO]) -> dict[str, int]:
        priced = [p for p in products if p.min_price is not None]
        biggest_saving = max((p.savings for p in priced), default=0)
        total_offers = sum(p.offers_count for p in products)
        return {
            "products": len(products),
            "stores": len(stores),
            "offers": total_offers,
            "biggest_saving": biggest_saving,
        }
