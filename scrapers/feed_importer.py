"""Импорт и экспорт прайс-листов (CSV / JSON) из локального файла или по URL фида."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from db.database import get_session
from db.models import utcnow, ProductSpec, Price, PriceHistory, Product, Store
from db.seed import CATEGORY_META, infer_category_key
from scrapers.price_extractor import offer_error, parse_price_value
from services.user_service import UserService


@dataclass
class FeedImportResult:
    processed: int = 0
    updated: int = 0
    created: int = 0
    unchanged: int = 0
    skipped: int = 0
    price_drops: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _pick_field(row: dict[str, str], aliases: tuple[str, ...]) -> str:
    lowered = {str(k).strip().lower(): v for k, v in row.items() if k is not None}
    for alias in aliases:
        if alias in lowered and lowered[alias] is not None:
            return str(lowered[alias]).strip()
    return ""


def _parse_rows_from_text(content: str, is_json: bool) -> list[dict[str, str]]:
    if is_json:
        data = json.loads(content)
        if isinstance(data, dict):
            for key in ("items", "prices", "offers", "data"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
        if not isinstance(data, list):
            raise ValueError("JSON-фид должен содержать список объектов.")
        return [item for item in data if isinstance(item, dict)]

    # CSV (поддержка ; и ,)
    sample = content.partition("\n")[0]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(content), delimiter=delimiter)
    return list(reader)


def import_feed_rows(rows: list[dict[str, str]], source_label: str = "Импорт фида") -> FeedImportResult:
    """Массово обновляет цены в PostgreSQL из списка записей и фиксирует снижение цен."""
    res = FeedImportResult()
    touched_product_ids: set[int] = set()

    with get_session() as session:
        stores_by_lower = {
            s.name.lower(): s for s in session.scalars(select(Store)).all()
        }
        products_by_lower = {
            p.name.lower(): p for p in session.scalars(select(Product)).all()
        }

        for idx, row in enumerate(rows, start=1):
            p_name = _pick_field(row, ("product", "product_name", "товар", "name", "название"))
            s_name = _pick_field(row, ("store", "store_name", "магазин", "shop"))
            raw_price = _pick_field(row, ("price", "цена", "cost", "amount"))
            p_url = _pick_field(row, ("url", "product_url", "ссылка", "link"))

            error = offer_error(_pick_field(row, ("currency", "валюта")),
                                _pick_field(row, ("availability", "наличие")))
            if error:
                product = products_by_lower.get(p_name.lower())
                store = stores_by_lower.get(s_name.lower())
                if product and store:
                    offer = session.scalar(select(Price).where(
                        Price.product_id == product.id, Price.store_id == store.id))
                    if offer:
                        offer.last_sync_status = f"Ошибка: {error}"
                        touched_product_ids.add(product.id)
                res.skipped += 1
                res.errors.append(f"Строка {idx}: {error}")
                continue
            price_val = parse_price_value(raw_price)
            if not p_name or not s_name or price_val is None:
                res.skipped += 1
                res.errors.append(f"Строка {idx}: не хватает товара, магазина или корректной цены.")
                continue

            res.processed += 1

            store = stores_by_lower.get(s_name.lower())
            if store is None:
                store = Store(name=s_name, url="")
                session.add(store)
                session.flush()
                stores_by_lower[s_name.lower()] = store

            product = products_by_lower.get(p_name.lower())
            if product is None:
                cat_key = infer_category_key(p_name)
                meta = CATEGORY_META.get(cat_key, CATEGORY_META["other"])
                product = Product(
                    name=p_name,
                    category_key=cat_key,
                    icon=meta["icon"],
                    description=f"{p_name} — импортировано из прайс-фида.",
                )
                session.add(product)
                session.flush()
                products_by_lower[p_name.lower()] = product

            specs = {spec.label: spec for spec in product.specs}
            for key, value in row.items():
                if not str(key).startswith("spec:") or not value:
                    continue
                label = key[5:].strip()
                val = str(value).strip()
                if not (1 <= len(label) <= 80 and 1 <= len(val) <= 160):
                    continue
                if label in specs:
                    specs[label].value = val
                else:
                    specs[label] = ProductSpec(label=label, value=val)
                    product.specs.append(specs[label])

            existing = session.scalar(
                select(Price).where(Price.product_id == product.id, Price.store_id == store.id)
            )
            cities = _pick_field(row, ("cities", "city", "города", "город"))[:500]
            delivery = _pick_field(row, ("delivery", "доставка"))[:160]
            list_price = parse_price_value(_pick_field(row, ("old_price", "list_price", "старая цена")))
            if existing is None:
                session.add(
                    Price(
                        product_id=product.id,
                        store_id=store.id,
                        price=price_val,
                        product_url=p_url, cities=cities, delivery=delivery, list_price=list_price,
                        last_sync_status=source_label[:120],
                    )
                )
                session.add(PriceHistory(product_id=product.id, store_id=store.id, price=price_val))
                session.flush()
                res.created += 1
                touched_product_ids.add(product.id)
            else:
                columns = {str(key).lower().strip() for key in row}
                if columns.intersection(("cities", "city", "города", "город")):
                    existing.cities = cities
                if columns.intersection(("delivery", "доставка")):
                    existing.delivery = delivery
                if price_val != existing.price or columns.intersection(("old_price", "list_price", "старая цена")):
                    existing.list_price = list_price
                old_price = existing.price
                if p_url:
                    existing.product_url = p_url
                if existing.last_sync_status.startswith("Ошибка:"):
                    touched_product_ids.add(product.id)
                existing.last_sync_status = source_label[:120]
                if old_price != price_val:
                    existing.price = price_val
                    session.add(PriceHistory(product_id=product.id, store_id=store.id, price=price_val))
                    res.updated += 1
                    touched_product_ids.add(product.id)
                    if price_val < old_price:
                        diff = old_price - price_val
                        res.price_drops.append(
                            f"{product.name} ({store.name}): −{diff:,} ₸".replace(",", " ")
                        )
                else:
                    today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
                    observed = session.scalar(select(PriceHistory.id).where(
                        PriceHistory.product_id == product.id, PriceHistory.store_id == store.id,
                        PriceHistory.recorded_at >= today).limit(1))
                    if not observed:
                        session.add(PriceHistory(product_id=product.id, store_id=store.id, price=price_val))
                        session.flush()
                    res.unchanged += 1

    if touched_product_ids:
        UserService.evaluate_price_alerts(list(touched_product_ids))

    return res


def import_feed_file(file_path: str | Path) -> FeedImportResult:
    path = Path(file_path)
    content = path.read_text(encoding="utf-8-sig")
    is_json = path.suffix.lower() == ".json"
    rows = _parse_rows_from_text(content, is_json=is_json)
    return import_feed_rows(rows, source_label=f"Фид: {path.name}")


def import_feed_url(url: str, timeout: float = 15.0) -> FeedImportResult:
    clean = url.strip()
    if not clean.startswith(("http://", "https://")):
        raise ValueError("URL фида должен начинаться с http:// или https://")
    resp = httpx.get(clean, follow_redirects=True, timeout=timeout)
    resp.raise_for_status()
    is_json = clean.lower().endswith(".json") or "json" in resp.headers.get("content-type", "").lower()
    rows = _parse_rows_from_text(resp.text, is_json=is_json)
    return import_feed_rows(rows, source_label="URL-фид")


def export_catalog_csv_template(file_path: str | Path, limit: int = 100) -> int:
    """Экспортирует текущие цены из PostgreSQL в готовый CSV-шаблон для редактирования и импорта."""
    path = Path(file_path)
    with get_session() as session:
        offers = session.scalars(
            select(Price)
            .options(selectinload(Price.product), selectinload(Price.store))
            .order_by(Price.id.asc())
            .limit(limit)
        ).all()

        with path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(["product", "store", "price", "product_url", "cities", "delivery", "old_price"])
            for off in offers:
                if off.product and off.store:
                    writer.writerow([off.product.name, off.store.name, off.price, off.product_url or "",
                                     off.cities, off.delivery, off.list_price or ""])
        return len(offers)
