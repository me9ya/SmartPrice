"""Локальный подбор по каталогу и расчёты по наблюдаемым ценам."""
import json
import re
from collections import Counter
from statistics import median

from sqlalchemy import select, func

from config import DEMO_MODE
from db.database import get_session
from db.models import ShoppingProfile, Order, OrderItem, PriceHistory, utcnow
from services.catalog_service import format_price

CITIES = ("Алматы", "Астана", "Шымкент", "Караганда", "Кызылорда", "Актобе")
TASKS = ("На каждый день", "Игры", "Учёба и работа", "Фото и видео", "В дорогу")


class Profile:
    def __init__(self, uid=None):
        self.uid = uid
        self.data = {}
        if uid:
            with get_session() as session:
                row = session.get(ShoppingProfile, uid)
                if row:
                    self.data = json.loads(row.settings)
        self.lists = self.data.setdefault("lists", {})
        self.recent = self.data.setdefault("recent", [])

    def save(self):
        if self.uid:
            with get_session() as session:
                session.merge(ShoppingProfile(user_id=self.uid, settings=json.dumps(self.data, ensure_ascii=False)))

    def visit(self, pid):
        self.recent[:] = [pid] + [x for x in self.recent if x != pid][:19]
        self.save()


def brand(p):
    first = p.name.split()[0]
    if first in {"iPhone", "MacBook", "iPad", "AirPods"}:
        return "Apple"
    return {"Xbox": "Microsoft", "PlayStation": "Sony", "Steam": "Valve"}.get(first, first)


def coverage(offer):
    if offer.cities:
        return [c.strip() for c in re.split("[,|;]", offer.cities) if c.strip()], offer.delivery or "Срок не указан"
    if DEMO_MODE and not offer.delivery:
        days = 1 + offer.store_id % 5
        return [city for i, city in enumerate(CITIES) if (offer.store_id + i) % 3], f"Демо · доставка за {days} дн."
    return [], offer.delivery or "Города и сроки не указаны"


def similar(product, products, cheaper=False):
    def score(p):
        shared = sum(p.specs[k] == v for k, v in product.specs.items() if k in p.specs)
        gap = abs(p.min_price - (product.min_price or p.min_price))
        return (-shared, gap, p.name)
    candidates = [p for p in products if p.id != product.id and p.min_price
                  and p.category_key == product.category_key
                  and (not product.specs.get("Тип") or product.specs.get("Тип") == p.specs.get("Тип"))
                  and (not cheaper or p.min_price < (product.min_price or 0))]
    return sorted(candidates, key=score)


def recommend(products, recent, favorites):
    by_id = {p.id: p for p in products}
    interests = [by_id[pid] for pid in list(recent)[:10] + list(favorites) if pid in by_id]
    categories = Counter(p.category_key for p in interests)
    brands = Counter(brand(p) for p in interests)
    def rank(p):
        return (categories[p.category_key] * 3 + brands[brand(p)], p.avg_rating, p.savings)
    return sorted((p for p in products if p.min_price and p.id not in recent and p.id not in favorites),
                  key=rank, reverse=True)


def numeric(text):
    match = re.search(r"\d+(?:[.,]\d+)?", str(text))
    return float(match[0].replace(",", ".")) if match else 0


def suitability(p, task):
    s = p.specs
    score = 0
    reasons = []
    if task == 1:
        if s.get("Назначение") == "Игры":
            score += 3
            reasons.append(s.get("Чувствительность", "Игры"))
        if "RTX" in s.get("Видеокарта", ""):
            score += 4
            reasons.append(s["Видеокарта"])
        score += numeric(s.get("Экран, Гц")) / 60
        if "Экран, Гц" in s:
            reasons.append(s["Экран, Гц"] + " Гц")
    elif task == 2:
        if s.get("Назначение") == "Работа":
            score += 3
            reasons.append("Для работы")
        score += min(32, numeric(s.get("ОЗУ, ГБ"))) / 8
        score += numeric(s.get("Диагональ")) / 10
        if "ОЗУ, ГБ" in s:
            reasons.append(s["ОЗУ, ГБ"] + " ГБ ОЗУ")
    elif task == 3:
        for key in ("Основная камера", "Фото", "Видео"):
            if key in s:
                reasons.append(s[key])
                score += min(numeric(s[key]), 64) / 16
    elif task == 4:
        if "Диагональ" in s:
            score -= numeric(s["Диагональ"])
            reasons.append(s["Диагональ"])
        if "Автономность" in s:
            reasons.append(s["Автономность"])
            score += numeric(s["Автономность"]) * (24 if "дн" in s["Автономность"] else 1)
    if not reasons:
        reasons = list(s.values())[:2]
    return score, " · ".join(reasons)


def choose(products, category, budget, task, priority, manufacturer=""):
    options = [p for p in products if p.category_key == category and p.min_price
               and p.min_price <= budget and (not manufacturer or brand(p) == manufacturer)]
    def rank(p):
        base = suitability(p, task)[0]
        cost = p.min_price / max(budget, 1)
        return ((base - cost, -cost), (-cost, base), (p.avg_rating, base, -cost))[priority]
    return sorted(options, key=rank, reverse=True)


def bundle(products, categories, budget, task):
    groups = [choose(products, key, budget, task, 0) for key in categories]
    if not groups or not all(groups):
        return []
    minimum = [min(p.min_price for p in group) for group in groups]
    if sum(minimum) > budget:
        return []
    result = []
    for i, group in enumerate(groups):
        p = next(p for p in group if p.min_price <= budget - sum(minimum[i+1:]))
        result.append(p)
        budget -= p.min_price
    return result


def check_discount(offer, history):
    prior = [value for day, value in history if day != utcnow().strftime("%d.%m")]
    if len(prior) < 3:
        return "Недостаточно истории магазина. Нужно хотя бы три предыдущих дня."
    typical = median(prior)
    difference = (typical - offer.price) / typical
    message = f"Обычная цена за {len(prior)} дн. · {format_price(typical)}. "
    if offer.list_price and offer.list_price > offer.price:
        announced = 1 - offer.price / offer.list_price
        message += f"Заявлено −{announced:.0%}. "
        if announced - difference > .05:
            message += "Возможное завышение скидки. "
    else:
        message += "Заявленная скидка неизвестна. "
    if difference <= 0:
        return message + "Сейчас не дешевле обычного."
    return message + f"Сейчас ниже медианы на {difference:.1%}."


def outlook(current, history):
    if not current or len(history) < 3:
        return "Для оценки динамики пока мало данных."
    values = [price for _, price in history]
    change = (median(values[-3:]) / median(values[:3]) - 1) if len(values) >= 6 else 0
    trend = "снижение" if change < -.02 else "рост" if change > .02 else "без явного тренда"
    confidence = "средняя" if len(values) >= 14 and max(values) < min(values)*1.2 else "низкая"
    advice = "Цена близка к минимуму, можно рассмотреть покупку." if current <= min(values)*1.03 else "Бывало дешевле. Можно установить цель."
    return f"{advice} Тенденция — {trend}. Уверенность в продолжении тенденции — {confidence} ({len(values)} дн.)."


def savings_stats(uid):
    if not uid:
        return None
    with get_session() as session:
        rows = session.execute(select(OrderItem.order_id, OrderItem.price, OrderItem.quantity,
                                      OrderItem.reference_price).join(Order)
            .where(Order.user_id == uid, Order.created_at >= utcnow().replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0),
                   ~Order.status.ilike("%отмен%"), OrderItem.reference_price.is_not(None))).all()
    if not rows:
        return None
    totals = Counter()
    for oid, price, count, ref in rows:
        totals[oid] += max(0, ref-price)*count
    saved = sum(totals.values())
    return saved, len(totals), max(totals.values()), saved / max(1, sum(ref*q for _, _, q, ref in rows))



def tradeoffs(p, products, reviews):
    good, bad = [], []
    others = similar(p, products)
    for key in ("ОЗУ, ГБ", "Память, ГБ", "Экран, Гц", "Аккумулятор, мАч"):
        if not p.specs.get(key, "").isdigit():
            continue
        values = sorted(int(other.specs[key]) for other in others if other.specs.get(key, "").isdigit())
        if values:
            mid = median(values)
            value = int(p.specs[key])
            if value != mid:
                (good if value > mid else bad).append(f"{key} — {value} против {mid} у аналогов")
    if others and p.min_price:
        typical = median(o.min_price for o in others)
        if p.min_price != typical:
            (good if p.min_price < typical else bad).append("Цена " + ("ниже" if p.min_price < typical else "выше") + " медианы аналогов")
    for bucket, positive in ((good, True), (bad, False)):
        review = next((r for r in reviews if (r.rating >= 4 if positive else r.rating <= 2)), None)
        if review:
            bucket.append("Отзыв покупателя — " + review.text[:180])
    return ("Плюсы   ·   " + " / ".join(good or ["Мало данных для оценки"]) +
                          "\nОграничения   ·   " + " / ".join(bad or ["Нет подтверждённых замечаний"]) +
                          f"\nОтзывов — {len(reviews)}. Аналогов в каталоге — {len(others)}.")


def price_events(products):
    """Последнее изменение минимальной цены по наблюдениям за месяц."""
    from datetime import timedelta
    day = func.date(PriceHistory.recorded_at)
    daily = select(PriceHistory.product_id, day.label("day"), func.min(PriceHistory.price).label("low")).where(
        PriceHistory.recorded_at >= utcnow() - timedelta(days=30),
        PriceHistory.product_id.in_([p.id for p in products])
    ).group_by(PriceHistory.product_id, day).subquery()
    ranked = select(daily, func.row_number().over(
        partition_by=daily.c.product_id, order_by=daily.c.day.desc()).label("rank")).subquery()
    with get_session() as session:
        rows = session.execute(select(ranked).where(ranked.c.rank <= 2).order_by(ranked.c.rank)).all()
    last = {}
    events = []
    by_id = {p.id: p for p in products}
    for pid, date, low, rank in rows:
        if rank == 1:
            last[pid] = date, low
        else:
            latest, current = last[pid]
            if current != low and by_id[pid].min_price == current:
                events.append((latest, by_id[pid], low))
    return sorted(events, key=lambda e: (e[0], abs(e[1].min_price - e[2])), reverse=True)
