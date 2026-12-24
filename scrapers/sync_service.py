"""Сервис фоновой синхронизации цен с сайтов магазинов в PostgreSQL."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from db.database import get_session
from db.models import Price, PriceHistory
from scrapers.price_extractor import ExtractedPrice, fetch_price_from_url
from services.user_service import UserService


@dataclass
class SyncItemLog:
    product_name: str
    store_name: str
    old_price: int
    new_price: int | None
    status: str


@dataclass
class SyncResult:
    checked: int = 0
    updated: int = 0
    unchanged: int = 0
    failed: int = 0
    price_drops: list[str] = field(default_factory=list)
    logs: list[SyncItemLog] = field(default_factory=list)


class PriceSyncService:
    @staticmethod
    def count_linked_offers() -> int:
        """Сколько предложений в PostgreSQL имеют привязанную ссылку product_url."""
        with get_session() as session:
            return (
                session.scalar(
                    select(func.count(Price.id)).where(Price.product_url != "")
                )
                or 0
            )

    @staticmethod
    def test_url(url: str) -> ExtractedPrice:
        """Тестовое извлечение цены с указанного URL без записи в БД."""
        return fetch_price_from_url(url)

    @staticmethod
    def sync_all_linked_prices(
        progress_cb: Callable[[int, int, str], None] | None = None,
    ) -> SyncResult:
        """Проходит по всем офферам с product_url, сверяет цену и обновляет PostgreSQL."""
        result = SyncResult()

        with get_session() as session:
            offers = session.scalars(
                select(Price)
                .where(Price.product_url != "")
                .options(selectinload(Price.product), selectinload(Price.store))
                .order_by(Price.id.asc())
            ).all()

            items = [
                (
                    o.id,
                    o.product_id,
                    o.store_id,
                    o.product.name if o.product else "Товар",
                    o.store.name if o.store else "Магазин",
                    o.price,
                    o.product_url,
                )
                for o in offers
            ]

        total = len(items)
        if total == 0:
            return result

        updated_product_ids: list[int] = []
        for idx, (price_id, prod_id, store_id, prod_name, store_name, old_price, url) in enumerate(items, start=1):
            if progress_cb:
                progress_cb(idx, total, f"Проверка: {prod_name} ({store_name})...")

            extracted = fetch_price_from_url(url)
            result.checked += 1

            with get_session() as session:
                row = session.get(Price, price_id)
                if row is None:
                    continue

                if not extracted.ok or extracted.price is None:
                    row.last_sync_status = f"Ошибка: {extracted.error[:90]}"
                    result.failed += 1
                    result.logs.append(
                        SyncItemLog(
                            product_name=prod_name,
                            store_name=store_name,
                            old_price=old_price,
                            new_price=None,
                            status=extracted.error,
                        )
                    )
                    continue

                new_price = extracted.price
                if row.last_sync_status.startswith("Ошибка:"):
                    updated_product_ids.append(prod_id)
                row.last_sync_status = f"OK ({extracted.source})"

                if new_price != old_price:
                    row.price = new_price
                    session.add(PriceHistory(product_id=prod_id, store_id=store_id, price=new_price))
                    result.updated += 1
                    updated_product_ids.append(prod_id)
                    delta = new_price - old_price
                    sign = "+" if delta > 0 else "−"
                    status_txt = f"Обновлено ({sign}{abs(delta):,} ₸ · {extracted.source})".replace(",", " ")
                    if new_price < old_price:
                        result.price_drops.append(
                            f"{prod_name} ({store_name}): −{abs(delta):,} ₸".replace(",", " ")
                        )
                else:
                    result.unchanged += 1
                    status_txt = f"Актуальна ({extracted.source})"

                result.logs.append(
                    SyncItemLog(
                        product_name=prod_name,
                        store_name=store_name,
                        old_price=old_price,
                        new_price=new_price,
                        status=status_txt,
                    )
                )

        if updated_product_ids:
            UserService.evaluate_price_alerts(updated_product_ids)

        return result
