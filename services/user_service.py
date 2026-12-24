"""Сервис пользовательских данных: корзина, избранное, заказы, отзывы, рейтинги и поиски."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import re

from sqlalchemy import delete, select, func
from sqlalchemy.orm import selectinload

from db.database import get_session
from db.models import (
    CartItem,
    Favorite,
    Order,
    OrderItem,
    Price,
    PriceAlert,
    Product,
    Review,
    SearchHistory,
    StoreRating,
    utcnow,
)


@dataclass
class CartItemDTO:
    id: int
    product_id: int
    product_name: str
    product_icon: str
    store_id: int
    store_name: str
    price: int
    quantity: int
    added_at: datetime


@dataclass
class ReviewDTO:
    id: int
    user_id: int
    user_name: str
    rating: int
    text: str
    created_at: datetime


PAYMENT_OPTIONS: list[tuple[str, str, str, str]] = [
    # (key, ui_label, stored_method, payment_status)
    ("card", "💳 Банковская карта (онлайн)", "Банковская карта", "Оплачен"),
    ("kaspi", "📱 Kaspi QR / Перевод", "Kaspi QR", "Оплачен"),
    ("cod", "💵 Оплата при получении", "Наличными / картой курьеру", "Оплата при получении"),
]

DELIVERY_OPTIONS: list[tuple[str, str, str, int]] = [
    # (key, ui_label, stored_type, days_offset)
    ("courier", "🚚 Курьером до двери (3 дня · бесплатно)", "Курьером до двери", 3),
    ("express", "⚡ Экспресс-доставка (завтра · приоритет)", "Экспресс-доставка", 1),
    ("pickup", "🏪 Самовывоз из пункта выдачи (2 дня)", "Самовывоз из пункта выдачи", 2),
]

ORDER_STAGES: tuple[str, ...] = (
    "Подтверждён",
    "Сборка в магазине",
    "В пути",
    "Доставлен",
)

_MONTHS_RU = (
    "",
    "января",
    "февраля",
    "марта",
    "апреля",
    "мая",
    "июня",
    "июля",
    "августа",
    "сентября",
    "октября",
    "ноября",
    "декабря",
)


def format_delivery_date(dt: datetime) -> str:
    return f"{dt.day} {_MONTHS_RU[dt.month]} {dt.year}"


def validate_phone(phone: str) -> tuple[bool, str, str]:
    """Проверяет полный номер телефона (11 цифр, +7/8) и возвращает (ok, formatted, error)."""
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 10 and digits.startswith("7"):
        digits = "7" + digits
    if len(digits) != 11 or digits[0] not in ("7", "8"):
        return False, "", "Введите полный номер телефона из 11 цифр (например: +7 (701) 123-45-67)."
    if digits[1] == "0":
        return False, "", "Укажите корректный код оператора в номере телефона (например: +7 (701) ...)."
    normalized = "7" + digits[1:]
    formatted = f"+7 ({normalized[1:4]}) {normalized[4:7]}-{normalized[7:9]}-{normalized[9:11]}"
    return True, formatted, ""


def validate_address(address: str, delivery_key: str = "courier") -> tuple[bool, str]:
    """Проверяет, что указан осмысленный адрес доставки или пункт выдачи."""
    clean = (address or "").strip()
    has_letters = any(ch.isalpha() for ch in clean)
    if len(clean) < 6 or not has_letters:
        if delivery_key == "pickup":
            return False, "Укажите город и пункт выдачи (минимум 6 символов)."
        return False, "Укажите полный адрес доставки: город, улицу и дом (минимум 6 символов)."
    return True, ""


def detect_card_brand(digits: str) -> str:
    if digits.startswith("4"):
        return "Visa"
    if digits.startswith(("5", "2")):
        return "Mastercard"
    return "Карта"


def validate_card_details(
    card_number: str,
    card_expiry: str,
    card_cvv: str,
    card_holder: str,
) -> tuple[bool, str, str]:
    """Проверяет реквизиты банковской карты и возвращает (ok, masked_label, error)."""
    digits = re.sub(r"\D", "", card_number or "")
    if len(digits) != 16:
        return False, "", "Введите полный 16-значный номер банковской карты."

    exp_clean = (card_expiry or "").strip()
    m = re.fullmatch(r"(\d{2})\s*/\s*(\d{2})", exp_clean)
    if not m:
        return False, "", "Укажите срок действия карты в формате MM/YY (например, 08/28)."
    month = int(m.group(1))
    year = 2000 + int(m.group(2))
    if not (1 <= month <= 12):
        return False, "", "Месяц срока действия карты должен быть от 01 до 12."
    now = utcnow()
    if (year, month) < (now.year, now.month):
        return False, "", "Срок действия банковской карты истёк."

    cvv_digits = re.sub(r"\D", "", card_cvv or "")
    if len(cvv_digits) != 3:
        return False, "", "Введите 3-значный код безопасности CVV/CVC с обратной стороны карты."

    holder = (card_holder or "").strip()
    if len(holder) < 3 or not any(ch.isalpha() for ch in holder):
        return False, "", "Укажите имя и фамилию держателя карты."

    brand = detect_card_brand(digits)
    masked = f"{brand} •••• {digits[-4:]}"
    return True, masked, ""


@dataclass
class OrderDTO:
    id: int
    recipient_name: str
    phone: str
    address: str
    total_amount: int
    status: str
    created_at: datetime
    items_summary: list[str]
    payment_method: str = "Банковская карта"
    payment_status: str = "Оплачен"
    delivery_type: str = "Курьером до двери"
    estimated_delivery_at: datetime | None = None
    tracking_code: str = ""

    @property
    def is_paid(self) -> bool:
        return self.payment_status == "Оплачен"

    @property
    def effective_delivery_at(self) -> datetime:
        return self.estimated_delivery_at or (self.created_at + timedelta(days=3))

    @property
    def delivery_date_label(self) -> str:
        dt = self.effective_delivery_at
        window = "10:00–18:00" if "Самовывоз" not in self.delivery_type else "10:00–21:00"
        return f"{format_delivery_date(dt)} ({window})"

    @property
    def days_remaining_label(self) -> str:
        if self.status == "Доставлен":
            return "Заказ доставлен"
        delta_days = (self.effective_delivery_at.date() - utcnow().date()).days
        if delta_days <= 0:
            return "Ожидается сегодня"
        if delta_days == 1:
            return "Приедет завтра"
        return f"Приедет через {delta_days} дн."

    @property
    def stage_index(self) -> int:
        low = self.status.lower()
        if "достав" in low:
            return 3
        if "пути" in low or "курьер" in low:
            return 2
        if "сбор" in low:
            return 1
        return 0


@dataclass
class PriceAlertDTO:
    id: int
    user_id: int
    product_id: int
    product_name: str
    target_price: int
    current_min_price: int | None
    best_store_name: str
    is_triggered: bool
    triggered_price: int | None
    triggered_store_name: str
    triggered_at: datetime | None
    notified: bool
    created_at: datetime


@dataclass
class OptimizedCartItemDTO:
    cart_item_id: int
    product_id: int
    product_name: str
    quantity: int
    current_store_id: int
    current_store_name: str
    current_price: int
    optimal_store_id: int
    optimal_store_name: str
    optimal_price: int
    saving: int


@dataclass
class SingleStoreOptionDTO:
    store_id: int
    store_name: str
    total_price: int
    covered_count: int
    total_count: int
    missing_products: list[str] = field(default_factory=list)
    diff_vs_current: int = 0
    diff_vs_split: int = 0

    @property
    def is_full_coverage(self) -> bool:
        return self.total_count > 0 and self.covered_count == self.total_count


@dataclass
class CartOptimizationDTO:
    current_total: int = 0
    current_stores_count: int = 0
    split_best_total: int = 0
    split_savings: int = 0
    split_stores_count: int = 0
    split_items: list[OptimizedCartItemDTO] = field(default_factory=list)
    best_single_store: SingleStoreOptionDTO | None = None
    single_store_options: list[SingleStoreOptionDTO] = field(default_factory=list)


class UserService:
    # ── Избранное ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_favorite_ids(user_id: int) -> set[int]:
        with get_session() as session:
            ids = session.scalars(select(Favorite.product_id).where(Favorite.user_id == user_id)).all()
            return set(ids)

    @staticmethod
    def toggle_favorite(user_id: int, product_id: int) -> bool:
        """Возвращает True, если товар теперь в избранном, иначе False."""
        with get_session() as session:
            existing = session.scalar(
                select(Favorite).where(Favorite.user_id == user_id, Favorite.product_id == product_id)
            )
            if existing:
                session.delete(existing)
                return False
            session.add(Favorite(user_id=user_id, product_id=product_id))
            return True

    # ── Корзина ───────────────────────────────────────────────────────────────

    @staticmethod
    def get_cart(user_id: int) -> list[CartItemDTO]:
        with get_session() as session:
            rows = session.scalars(
                select(CartItem)
                .where(CartItem.user_id == user_id)
                .options(selectinload(CartItem.product), selectinload(CartItem.store))
                .order_by(CartItem.added_at.desc())
            ).all()
            return [
                CartItemDTO(
                    id=r.id,
                    product_id=r.product_id,
                    product_name=r.product.name if r.product else "Товар",
                    product_icon=r.product.icon if r.product else "📦",
                    store_id=r.store_id,
                    store_name=r.store.name if r.store else "Магазин",
                    price=r.price,
                    quantity=r.quantity,
                    added_at=r.added_at,
                )
                for r in rows
            ]

    @staticmethod
    def add_to_cart(user_id: int, product_id: int, store_id: int) -> tuple[bool, str]:
        with get_session() as session:
            offer = session.scalar(
                select(Price).where(~Price.last_sync_status.startswith('Ошибка:')).where(Price.product_id == product_id, Price.store_id == store_id)
            )
            if not offer:
                return False, "Предложение магазина не найдено."

            existing = session.scalar(
                select(CartItem).where(
                    CartItem.user_id == user_id,
                    CartItem.product_id == product_id,
                    CartItem.store_id == store_id,
                )
            )
            if existing:
                existing.quantity += 1
                existing.price = offer.price
                return True, "Количество товара в корзине увеличено."

            session.add(
                CartItem(
                    user_id=user_id,
                    product_id=product_id,
                    store_id=store_id,
                    price=offer.price,
                    quantity=1,
                )
            )
            return True, "Товар добавлен в корзину!"

    @staticmethod
    def remove_from_cart(user_id: int, cart_item_id: int) -> None:
        with get_session() as session:
            session.execute(
                delete(CartItem).where(CartItem.id == cart_item_id, CartItem.user_id == user_id)
            )

    @staticmethod
    def clear_cart(user_id: int) -> None:
        with get_session() as session:
            session.execute(delete(CartItem).where(CartItem.user_id == user_id))

    @staticmethod
    def checkout(
        user_id: int,
        recipient_name: str,
        phone: str,
        address: str,
        payment_key: str = "card",
        delivery_key: str = "courier",
        card_number: str = "",
        card_expiry: str = "",
        card_cvv: str = "",
        card_holder: str = "",
    ) -> tuple[OrderDTO | None, str]:
        if len((recipient_name or "").strip()) < 2:
            return None, "Укажите имя и фамилию получателя."

        ok_phone, formatted_phone, phone_err = validate_phone(phone)
        if not ok_phone:
            return None, phone_err

        ok_addr, addr_err = validate_address(address, delivery_key)
        if not ok_addr:
            return None, addr_err

        pay_meta = next((p for p in PAYMENT_OPTIONS if p[0] == payment_key), PAYMENT_OPTIONS[0])
        del_meta = next((d for d in DELIVERY_OPTIONS if d[0] == delivery_key), DELIVERY_OPTIONS[0])
        _, _, pay_method, pay_status = pay_meta
        _, _, del_type, del_days = del_meta

        if payment_key == "card":
            ok_card, masked_card, card_err = validate_card_details(
                card_number, card_expiry, card_cvv, card_holder
            )
            if not ok_card:
                return None, card_err
            pay_method = f"Банковская карта ({masked_card})"

        with get_session() as session:
            items = session.scalars(
                select(CartItem)
                .where(CartItem.user_id == user_id)
                .options(selectinload(CartItem.product), selectinload(CartItem.store))
            ).all()
            if not items:
                return None, "Корзина пуста."

            now = utcnow()
            eta = now + timedelta(days=del_days)
            total = sum(i.price * i.quantity for i in items)
            initial_status = "Сборка в магазине" if pay_status == "Оплачен" else "Подтверждён"
            order = Order(
                user_id=user_id,
                recipient_name=recipient_name.strip(),
                phone=formatted_phone,
                address=address.strip(),
                total_amount=total,
                status=initial_status,
                payment_method=pay_method,
                payment_status=pay_status,
                delivery_type=del_type,
                estimated_delivery_at=eta,
                tracking_code="",
            )
            session.add(order)
            session.flush()
            order.tracking_code = f"SP-{now.year}-{order.id:05d}"

            reference = dict(session.execute(
                select(Price.product_id, func.max(Price.price))
                .where(Price.product_id.in_([item.product_id for item in items]),
                       ~Price.last_sync_status.startswith("Ошибка:"))
                .group_by(Price.product_id).having(func.count(Price.id) >= 2)
            ).all())
            summaries: list[str] = []
            for item in items:
                p_name = item.product.name if item.product else "Товар"
                s_name = item.store.name if item.store else "Магазин"
                session.add(
                    OrderItem(
                        order_id=order.id,
                        reference_price=reference.get(item.product_id),
                        product_name=p_name,
                        store_name=s_name,
                        price=item.price,
                        quantity=item.quantity,
                    )
                )
                summaries.append(f"{p_name} ({s_name}) × {item.quantity}")

            session.execute(delete(CartItem).where(CartItem.user_id == user_id))
            dto = OrderDTO(
                id=order.id,
                recipient_name=order.recipient_name,
                phone=order.phone,
                address=order.address,
                total_amount=order.total_amount,
                status=order.status,
                created_at=order.created_at,
                items_summary=summaries,
                payment_method=order.payment_method,
                payment_status=order.payment_status,
                delivery_type=order.delivery_type,
                estimated_delivery_at=order.estimated_delivery_at,
                tracking_code=order.tracking_code,
            )
            action_word = "оплачен и передан в сборку" if dto.is_paid else "оформлен (оплата при получении)"
            return (
                dto,
                f"Заказ №{order.id} ({order.tracking_code}) {action_word}! Ожидаемая доставка: {dto.delivery_date_label}.",
            )

    @staticmethod
    def get_orders(user_id: int) -> list[OrderDTO]:
        with get_session() as session:
            orders = session.scalars(
                select(Order)
                .where(Order.user_id == user_id)
                .options(selectinload(Order.items))
                .order_by(Order.created_at.desc())
                .limit(20)
            ).all()
            return [
                OrderDTO(
                    id=o.id,
                    recipient_name=o.recipient_name,
                    phone=o.phone,
                    address=o.address,
                    total_amount=o.total_amount,
                    status=o.status,
                    created_at=o.created_at,
                    items_summary=[f"{it.product_name} ({it.store_name}) × {it.quantity}" for it in o.items],
                    payment_method=o.payment_method or "Банковская карта",
                    payment_status=o.payment_status or "Оплачен",
                    delivery_type=o.delivery_type or "Курьером до двери",
                    estimated_delivery_at=o.estimated_delivery_at,
                    tracking_code=o.tracking_code or f"SP-{o.created_at.year}-{o.id:05d}",
                )
                for o in orders
            ]

    @staticmethod
    def advance_order_status(order_id: int, new_status: str) -> tuple[bool, str]:
        if new_status not in ORDER_STAGES:
            return False, "Неизвестный статус заказа."
        with get_session() as session:
            order = session.get(Order, order_id)
            if not order:
                return False, "Заказ не найден."
            order.status = new_status
            if new_status == "Доставлен":
                order.payment_status = "Оплачен"
            return True, f"Статус заказа №{order.id} обновлён: {new_status}."

    # ── История поисков ───────────────────────────────────────────────────────

    @staticmethod
    def log_search(query: str, user_id: int | None = None) -> None:
        q = query.strip()
        if len(q) < 2:
            return
        with get_session() as session:
            session.add(SearchHistory(user_id=user_id, query=q))

    @staticmethod
    def get_search_history(user_id: int, limit: int = 20) -> list[tuple[str, datetime]]:
        with get_session() as session:
            rows = session.scalars(
                select(SearchHistory)
                .where(SearchHistory.user_id == user_id)
                .order_by(SearchHistory.created_at.desc())
                .limit(limit)
            ).all()
            return [(r.query, r.created_at) for r in rows]

    @staticmethod
    def clear_search_history(user_id: int) -> None:
        with get_session() as session:
            session.execute(delete(SearchHistory).where(SearchHistory.user_id == user_id))

    # ── Отзывы и рейтинги магазинов ──────────────────────────────────────────

    @staticmethod
    def get_product_reviews(product_id: int) -> list[ReviewDTO]:
        with get_session() as session:
            rows = session.scalars(
                select(Review)
                .where(Review.product_id == product_id)
                .options(selectinload(Review.user))
                .order_by(Review.created_at.desc())
            ).all()
            return [
                ReviewDTO(
                    id=r.id,
                    user_id=r.user_id,
                    user_name=r.user.name if r.user else "Пользователь",
                    rating=r.rating,
                    text=r.text,
                    created_at=r.created_at,
                )
                for r in rows
            ]

    @staticmethod
    def upsert_review(user_id: int, product_id: int, rating: int, text: str) -> tuple[bool, str]:
        body = text.strip()
        if not body:
            return False, "Напишите текст отзыва."
        if not (1 <= rating <= 5):
            return False, "Оценка должна быть от 1 до 5."

        with get_session() as session:
            existing = session.scalar(
                select(Review).where(Review.product_id == product_id, Review.user_id == user_id)
            )
            if existing:
                existing.rating = rating
                existing.text = body
                return True, "Ваш отзыв обновлён."
            session.add(Review(product_id=product_id, user_id=user_id, rating=rating, text=body))
            return True, "Отзыв добавлен!"

    @staticmethod
    def delete_review(user_id: int, product_id: int) -> None:
        with get_session() as session:
            session.execute(
                delete(Review).where(Review.product_id == product_id, Review.user_id == user_id)
            )

    @staticmethod
    def rate_store(user_id: int, store_id: int, rating: int) -> tuple[bool, str]:
        if not (1 <= rating <= 5):
            return False, "Оценка должна быть от 1 до 5."
        with get_session() as session:
            existing = session.scalar(
                select(StoreRating).where(StoreRating.store_id == store_id, StoreRating.user_id == user_id)
            )
            if existing:
                existing.rating = rating
                return True, "Оценка магазина обновлена!"
            session.add(StoreRating(store_id=store_id, user_id=user_id, rating=rating))
            return True, "Спасибо за оценку магазина!"

    # ── Отслеживание целевой цены (Price Alerts) ─────────────────────────────

    @staticmethod
    def _best_offer_for_product(session, product_id: int) -> tuple[int | None, str]:
        best = session.scalars(
            select(Price).where(~Price.last_sync_status.startswith('Ошибка:'))
            .where(Price.product_id == product_id)
            .options(selectinload(Price.store))
            .order_by(Price.price.asc())
            .limit(1)
        ).first()
        if not best:
            return None, "—"
        return best.price, (best.store.name if best.store else "Магазин")

    @staticmethod
    def _to_alert_dto(alert: PriceAlert, cur_min: int | None, best_store: str) -> PriceAlertDTO:
        return PriceAlertDTO(
            id=alert.id,
            user_id=alert.user_id,
            product_id=alert.product_id,
            product_name=alert.product.name if alert.product else "Товар",
            target_price=alert.target_price,
            current_min_price=cur_min,
            best_store_name=best_store,
            is_triggered=alert.is_triggered,
            triggered_price=alert.triggered_price,
            triggered_store_name=alert.triggered_store_name,
            triggered_at=alert.triggered_at,
            notified=alert.notified,
            created_at=alert.created_at,
        )

    @staticmethod
    def get_price_alerts(user_id: int) -> list[PriceAlertDTO]:
        with get_session() as session:
            alerts = session.scalars(
                select(PriceAlert)
                .where(PriceAlert.user_id == user_id)
                .options(selectinload(PriceAlert.product))
                .order_by(PriceAlert.is_triggered.desc(), PriceAlert.created_at.desc())
            ).all()
            if not alerts:
                return []

            prod_ids = list({a.product_id for a in alerts})
            offers = session.scalars(
                select(Price).where(~Price.last_sync_status.startswith('Ошибка:'))
                .where(Price.product_id.in_(prod_ids))
                .options(selectinload(Price.store))
                .order_by(Price.price.asc())
            ).all()
            best_map: dict[int, tuple[int, str]] = {}
            for off in offers:
                if off.product_id not in best_map:
                    best_map[off.product_id] = (off.price, off.store.name if off.store else "Магазин")

            return [
                UserService._to_alert_dto(
                    a,
                    best_map[a.product_id][0] if a.product_id in best_map else None,
                    best_map[a.product_id][1] if a.product_id in best_map else "—",
                )
                for a in alerts
            ]

    @staticmethod
    def get_product_alert(user_id: int, product_id: int) -> PriceAlertDTO | None:
        with get_session() as session:
            alert = session.scalar(
                select(PriceAlert)
                .where(PriceAlert.user_id == user_id, PriceAlert.product_id == product_id)
                .options(selectinload(PriceAlert.product))
            )
            if not alert:
                return None
            cur_min, best_store = UserService._best_offer_for_product(session, product_id)
            return UserService._to_alert_dto(alert, cur_min, best_store)

    @staticmethod
    def upsert_price_alert(user_id: int, product_id: int, target_price: int) -> tuple[bool, str]:
        if target_price <= 0:
            return False, "Укажите целевую цену больше 0."

        with get_session() as session:
            prod = session.get(Product, product_id)
            if not prod:
                return False, "Товар не найден."

            cur_min, best_store = UserService._best_offer_for_product(session, product_id)
            already_met = cur_min is not None and cur_min <= target_price

            existing = session.scalar(
                select(PriceAlert).where(
                    PriceAlert.user_id == user_id,
                    PriceAlert.product_id == product_id,
                )
            )
            if existing:
                existing.target_price = target_price
                existing.is_triggered = already_met
                existing.triggered_price = cur_min if already_met else None
                existing.triggered_store_name = best_store if already_met else ""
                existing.triggered_at = utcnow() if already_met else None
                existing.notified = False
                if already_met:
                    return True, f"Цель уже достигнута! Сейчас в «{best_store}» цена {cur_min:,} ₸.".replace(",", " ")
                return True, f"Отслеживание обновлено: сообщим, когда цена упадёт до {target_price:,} ₸.".replace(",", " ")

            session.add(
                PriceAlert(
                    user_id=user_id,
                    product_id=product_id,
                    target_price=target_price,
                    is_triggered=already_met,
                    triggered_price=cur_min if already_met else None,
                    triggered_store_name=best_store if already_met else "",
                    triggered_at=utcnow() if already_met else None,
                    notified=False,
                )
            )
            if already_met:
                return True, f"Цель уже достигнута! Сейчас в «{best_store}» цена {cur_min:,} ₸.".replace(",", " ")
            return True, f"Подписка создана! Уведомим, когда цена опустится до {target_price:,} ₸.".replace(",", " ")

    @staticmethod
    def delete_price_alert(user_id: int, alert_id: int) -> None:
        with get_session() as session:
            session.execute(
                delete(PriceAlert).where(PriceAlert.id == alert_id, PriceAlert.user_id == user_id)
            )

    @staticmethod
    def delete_product_alert(user_id: int, product_id: int) -> None:
        with get_session() as session:
            session.execute(
                delete(PriceAlert).where(
                    PriceAlert.user_id == user_id,
                    PriceAlert.product_id == product_id,
                )
            )

    @staticmethod
    def evaluate_price_alerts(product_ids: list[int] | None = None) -> list[PriceAlertDTO]:
        """Проверяет подписки на целевую цену против актуальных цен и возвращает сработавшие."""
        newly_triggered: list[PriceAlertDTO] = []
        with get_session() as session:
            stmt = select(PriceAlert).options(selectinload(PriceAlert.product))
            if product_ids:
                stmt = stmt.where(PriceAlert.product_id.in_(product_ids))
            alerts = session.scalars(stmt).all()
            if not alerts:
                return []

            p_ids = list({a.product_id for a in alerts})
            offers = session.scalars(
                select(Price).where(~Price.last_sync_status.startswith('Ошибка:'))
                .where(Price.product_id.in_(p_ids))
                .options(selectinload(Price.store))
                .order_by(Price.price.asc())
            ).all()
            best_map: dict[int, tuple[int, str]] = {}
            for off in offers:
                if off.product_id not in best_map:
                    best_map[off.product_id] = (off.price, off.store.name if off.store else "Магазин")

            now = utcnow()
            for alert in alerts:
                best = best_map.get(alert.product_id)
                if not best:
                    continue
                cur_min, best_store = best
                if cur_min <= alert.target_price:
                    improved = (
                        not alert.is_triggered
                        or alert.triggered_price is None
                        or cur_min < alert.triggered_price
                    )
                    if improved:
                        alert.is_triggered = True
                        alert.triggered_price = cur_min
                        alert.triggered_store_name = best_store
                        alert.triggered_at = now
                        alert.notified = False
                        newly_triggered.append(UserService._to_alert_dto(alert, cur_min, best_store))

        return newly_triggered

    @staticmethod
    def get_unread_triggered_alerts(user_id: int) -> list[PriceAlertDTO]:
        with get_session() as session:
            alerts = session.scalars(
                select(PriceAlert)
                .where(
                    PriceAlert.user_id == user_id,
                    PriceAlert.is_triggered.is_(True),
                    PriceAlert.notified.is_(False),
                )
                .options(selectinload(PriceAlert.product))
                .order_by(PriceAlert.triggered_at.desc())
            ).all()
            if not alerts:
                return []
            result: list[PriceAlertDTO] = []
            for a in alerts:
                cur_min, best_store = UserService._best_offer_for_product(session, a.product_id)
                result.append(UserService._to_alert_dto(a, cur_min, best_store))
            return result

    @staticmethod
    def mark_alerts_notified(user_id: int, alert_ids: list[int] | None = None) -> None:
        with get_session() as session:
            stmt = select(PriceAlert).where(
                PriceAlert.user_id == user_id,
                PriceAlert.is_triggered.is_(True),
            )
            if alert_ids:
                stmt = stmt.where(PriceAlert.id.in_(alert_ids))
            for alert in session.scalars(stmt).all():
                alert.notified = True

    # ── Оптимизатор корзины (Абсолютный минимум vs Всё в одном магазине) ─────

    @staticmethod
    def optimize_cart(user_id: int) -> CartOptimizationDTO:
        with get_session() as session:
            cart_rows = session.scalars(
                select(CartItem)
                .where(CartItem.user_id == user_id)
                .options(selectinload(CartItem.product), selectinload(CartItem.store))
                .order_by(CartItem.added_at.desc())
            ).all()
            if not cart_rows:
                return CartOptimizationDTO()

            prod_ids = list({r.product_id for r in cart_rows})
            all_offers = session.scalars(
                select(Price).where(~Price.last_sync_status.startswith('Ошибка:'))
                .where(Price.product_id.in_(prod_ids))
                .options(selectinload(Price.store))
                .order_by(Price.price.asc())
            ).all()

            offers_by_product: dict[int, list[Price]] = {}
            store_names: dict[int, str] = {}
            for off in all_offers:
                offers_by_product.setdefault(off.product_id, []).append(off)
                if off.store:
                    store_names[off.store_id] = off.store.name

            # 1. Сценарий «Абсолютный минимум» (каждый товар в самом дешёвом магазине)
            current_total = 0
            split_best_total = 0
            current_store_ids: set[int] = set()
            split_store_ids: set[int] = set()
            split_items: list[OptimizedCartItemDTO] = []

            qty_by_product: dict[int, int] = {}
            name_by_product: dict[int, str] = {}

            for row in cart_rows:
                p_name = row.product.name if row.product else "Товар"
                s_name = row.store.name if row.store else "Магазин"
                name_by_product[row.product_id] = p_name
                qty_by_product[row.product_id] = qty_by_product.get(row.product_id, 0) + row.quantity

                current_total += row.price * row.quantity
                current_store_ids.add(row.store_id)

                p_offers = offers_by_product.get(row.product_id, [])
                if p_offers:
                    best_off = p_offers[0]
                    opt_sid = best_off.store_id
                    opt_sname = best_off.store.name if best_off.store else s_name
                    opt_price = best_off.price
                else:
                    opt_sid = row.store_id
                    opt_sname = s_name
                    opt_price = row.price

                split_best_total += opt_price * row.quantity
                split_store_ids.add(opt_sid)
                saving = max(0, (row.price - opt_price) * row.quantity)

                split_items.append(
                    OptimizedCartItemDTO(
                        cart_item_id=row.id,
                        product_id=row.product_id,
                        product_name=p_name,
                        quantity=row.quantity,
                        current_store_id=row.store_id,
                        current_store_name=s_name,
                        current_price=row.price,
                        optimal_store_id=opt_sid,
                        optimal_store_name=opt_sname,
                        optimal_price=opt_price,
                        saving=saving,
                    )
                )

            # 2. Сценарий «Всё в одном магазине»
            price_by_store_product: dict[int, dict[int, int]] = {}
            for off in all_offers:
                price_by_store_product.setdefault(off.store_id, {})[off.product_id] = off.price

            total_distinct = len(qty_by_product)
            single_options: list[SingleStoreOptionDTO] = []
            for sid, prod_price_map in price_by_store_product.items():
                covered = 0
                missing: list[str] = []
                store_total = 0
                for pid, qty in qty_by_product.items():
                    if pid in prod_price_map:
                        covered += 1
                        store_total += prod_price_map[pid] * qty
                    else:
                        missing.append(name_by_product[pid])

                single_options.append(
                    SingleStoreOptionDTO(
                        store_id=sid,
                        store_name=store_names.get(sid, f"Магазин #{sid}"),
                        total_price=store_total,
                        covered_count=covered,
                        total_count=total_distinct,
                        missing_products=missing,
                        diff_vs_current=store_total - current_total,
                        diff_vs_split=store_total - split_best_total,
                    )
                )

            single_options.sort(
                key=lambda o: (0 if o.is_full_coverage else 1, -o.covered_count, o.total_price)
            )
            best_single = next((o for o in single_options if o.is_full_coverage), None)

            return CartOptimizationDTO(
                current_total=current_total,
                current_stores_count=len(current_store_ids),
                split_best_total=split_best_total,
                split_savings=max(0, current_total - split_best_total),
                split_stores_count=len(split_store_ids),
                split_items=split_items,
                best_single_store=best_single,
                single_store_options=single_options[:3],
            )

    @staticmethod
    def apply_cart_optimization(
        user_id: int,
        mode: str,
        store_id: int | None = None,
    ) -> tuple[bool, str]:
        """Перестраивает корзину по выбранному сценарию ('split' или 'single')."""
        with get_session() as session:
            cart_rows = session.scalars(
                select(CartItem)
                .where(CartItem.user_id == user_id)
                .options(selectinload(CartItem.product), selectinload(CartItem.store))
            ).all()
            if not cart_rows:
                return False, "Корзина пуста."

            qty_by_product: dict[int, int] = {}
            for r in cart_rows:
                qty_by_product[r.product_id] = qty_by_product.get(r.product_id, 0) + r.quantity

            prod_ids = list(qty_by_product.keys())
            all_offers = session.scalars(
                select(Price).where(~Price.last_sync_status.startswith('Ошибка:'))
                .where(Price.product_id.in_(prod_ids))
                .options(selectinload(Price.store))
                .order_by(Price.price.asc())
            ).all()

            new_entries: list[tuple[int, int, int, int]] = []  # (product_id, store_id, price, qty)

            if mode == "split":
                best_by_prod: dict[int, Price] = {}
                for off in all_offers:
                    if off.product_id not in best_by_prod:
                        best_by_prod[off.product_id] = off
                for pid, qty in qty_by_product.items():
                    best = best_by_prod.get(pid)
                    if not best:
                        return False, "Не найдены актуальные предложения для одного из товаров."
                    new_entries.append((pid, best.store_id, best.price, qty))
                msg = "Корзина оптимизирована по минимальным ценам!"

            elif mode == "single":
                if store_id is None:
                    return False, "Не указан магазин для объединения корзины."
                store_offers = {off.product_id: off for off in all_offers if off.store_id == store_id}
                if len(store_offers) < len(qty_by_product):
                    return False, "В выбранном магазине есть не все товары из корзины."
                store_name = next(
                    (off.store.name for off in store_offers.values() if off.store),
                    "выбранный магазин",
                )
                for pid, qty in qty_by_product.items():
                    off = store_offers[pid]
                    new_entries.append((pid, off.store_id, off.price, qty))
                msg = f"Вся корзина перенесена в магазин «{store_name}»!"
            else:
                return False, "Неизвестный режим оптимизации."

            session.execute(delete(CartItem).where(CartItem.user_id == user_id))
            for pid, sid, price, qty in new_entries:
                session.add(
                    CartItem(
                        user_id=user_id,
                        product_id=pid,
                        store_id=sid,
                        price=price,
                        quantity=qty,
                    )
                )
            return True, msg
