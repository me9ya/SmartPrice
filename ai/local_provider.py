"""Встроенный локальный умный ассистент (работает сразу без API-ключей на данных PostgreSQL)."""

from __future__ import annotations

import re

from ai.base import AIResponse, BaseAIProvider, DealInsight
from services.catalog_service import ProductDTO, format_price

CATEGORY_SYNONYMS: dict[str, tuple[str, ...]] = {
    "smartphones": ("смартфон", "телефон", "айфон", "iphone", "galaxy", "xiaomi", "pixel", "poco", "oneplus"),
    "laptops": ("ноутбук", "ноут", "макбук", "macbook", "ультрабук", "laptop", "asus", "lenovo", "msi", "razer"),
    "tablets": ("планшет", "айпад", "ipad", "tab", "pad"),
    "tv": ("телевизор", "телик", "тв", "tv", "oled", "qled"),
    "audio": ("наушник", "колонк", "аудио", "airpods", "sony wh", "jbl", "marshall", "buds", "звук"),
    "wearables": ("часы", "watch", "garmin", "смарт-часы", "носим"),
    "gaming": ("игр", "консол", "приставк", "playstation", "ps5", "xbox", "switch", "steam deck", "vr", "quest"),
    "camera": ("камер", "фото", "видео", "дрон", "dji", "gopro", "sony alpha", "nikon", "canon"),
    "monitors": ("монитор", "экран", "дисплей", "odyssey", "ultragear", "ultrasharp"),
    "mice": ("мышь", "мыши", "мышк", "mouse", "тінтуір"),
    "home": ("дом", "пылесос", "робот", "очиститель", "wifi", "wi-fi", "роутер", "roborock"),
}


class LocalSmartProvider(BaseAIProvider):
    """Локальный аналитический ИИ-движок: понимает бюджет, категории, сравнение и тренды цен."""

    name = "Локальный Smart-движок (без API)"

    @staticmethod
    def _extract_budget(text: str) -> tuple[int | None, int | None]:
        low = text.lower().replace("\xa0", " ")
        max_b: int | None = None
        min_b: int | None = None

        # Паттерны вроде "до 300 000", "до 300к", "бюджет 250000"
        m_max = re.search(r"(?:до|дешевле|не дороже|бюджет|максимум)\s*(\d[\d\s]{1,9})\s*(к|k|тыс)?", low)
        if m_max:
            num = int(re.sub(r"\s+", "", m_max.group(1)))
            if m_max.group(2) or num < 2000:
                num *= 1000
            max_b = num

        m_min = re.search(r"(?:от|дороже|минимум)\s*(\d[\d\s]{1,9})\s*(к|k|тыс)?", low)
        if m_min:
            num = int(re.sub(r"\s+", "", m_min.group(1)))
            if m_min.group(2) or num < 2000:
                num *= 1000
            min_b = num

        return min_b, max_b

    @staticmethod
    def _detect_categories(text: str) -> set[str]:
        low = text.lower()
        found: set[str] = set()
        for cat_key, words in CATEGORY_SYNONYMS.items():
            if any(w in low for w in words):
                found.add(cat_key)
        return found

    @staticmethod
    def _find_mentioned_products(text: str, products: list[ProductDTO]) -> list[ProductDTO]:
        low = text.lower()
        scored: list[tuple[int, ProductDTO]] = []
        for p in products:
            p_low = p.name.lower()
            if p_low in low:
                scored.append((100, p))
                continue
            tokens = [t for t in re.findall(r"[a-zа-яё0-9]+", p_low) if len(t) >= 2]
            if not tokens:
                continue
            matched = sum(1 for t in tokens if t in low)
            ratio = matched / len(tokens)
            if matched >= 2 or (len(tokens) == 1 and matched == 1) or ratio >= 0.6:
                scored.append((int(ratio * 80) + matched * 5, p))
        scored.sort(key=lambda x: (-x[0], -len(x[1].name)))
        return [p for _, p in scored[:5]]

    def ask(
        self,
        prompt: str,
        products: list[ProductDTO],
        history: list[dict[str, str]] | None = None,
    ) -> AIResponse:
        text = prompt.strip()
        low = text.lower()
        if not text:
            return AIResponse(
                text="Напишите вопрос — например: «Подбери ноутбук до 400 000», «Где дешевле iPhone 16 Pro?» или «Покажи самые выгодные скидки».",
                provider_name=self.name,
            )

        priced = [p for p in products if p.min_price is not None]
        if not priced:
            return AIResponse(
                text="Каталог пока пуст. Добавьте товары и цены в разделе «Админка».",
                provider_name=self.name,
            )

        mentioned = self._find_mentioned_products(text, priced)
        min_b, max_b = self._extract_budget(text)
        cats = self._detect_categories(text)

        from services.shopping import bundle, similar, tradeoffs, outlook, check_discount
        from services.catalog_service import CatalogService
        from services.user_service import UserService

        def response(message, items):
            return AIResponse(text=message, provider_name=self.name, suggested_product_ids=[p.id for p in items])

        if "комплект" in low or "собери набор" in low:
            if not max_b:
                return response("Укажите общий бюджет, например «Комплект до 500 000 ₸».", [])
            keys = [key for key in CATEGORY_SYNONYMS if key in cats and not (key == "gaming" and "для игр" in low)]
            keys = keys or ["laptops", "mice", "audio"]
            pool = [p for p in priced if not ("наушник" in low and p.category_key == "audio"
                    and "колонка" in p.specs.get("Тип", "").lower())]
            items = bundle(pool, keys, max_b, 1 if "игр" in low else 0)
            if not items:
                return response("В этот бюджет не удалось включить все категории.", [])
            lines = [f"• {p.name} — {format_price(p.min_price)}" for p in items]
            lines.append("Итого " + format_price(sum(p.min_price for p in items)))
            return response("\n".join(lines), items)

        if mentioned:
            p = mentioned[0]
            if any(word in low for word in ("аналог", "похож", "альтернатив", "замену")):
                items = similar(p, priced, "похож" not in low or "дешев" in low)[:3]
                lines = []
                for other in items:
                    diff = [f"{k} — {v} вместо {p.specs[k]}" for k, v in other.specs.items()
                            if k in p.specs and v != p.specs[k]]
                    lines.append(f"• {other.name} — {format_price(other.min_price)}. " + ", ".join(diff[:2]))
                return response("\n".join(lines) or "Подходящих аналогов пока нет.", items)
            if "плюсы" in low or "минусы" in low or "недостатки" in low:
                return response(tradeoffs(p, priced, UserService.get_product_reviews(p.id)), [p])
            if "стоит ли" in low or "подождать" in low or "покупать сейчас" in low:
                return response(outlook(p.min_price, CatalogService.get_price_history_daily(p.id, 30)), [p])
            if "скидк" in low and p.offers:
                store = p.offers[0]
                return response(store.store_name + " · " + check_discount(store,
                    CatalogService.get_price_history_daily(p.id, 30, store.store_id)), [p])

        # 1. Сравнение конкретных товаров
        if any(k in low for k in ("сравни", "или", "лучше", "vs", "против")) and len(mentioned) >= 2:
            a, b = mentioned[0], mentioned[1]
            diff = abs((a.min_price or 0) - (b.min_price or 0))
            cheaper = a if (a.min_price or 0) <= (b.min_price or 0) else b
            lines = [
                f"### Сравнение: {a.name} vs {b.name}\n",
                f"- **{a.name}**: от **{format_price(a.min_price)}** (лучший магазин: {a.best_store_name}, экономия между магазинами: {format_price(a.savings)})",
                f"- **{b.name}**: от **{format_price(b.min_price)}** (лучший магазин: {b.best_store_name}, экономия между магазинами: {format_price(b.savings)})",
                "",
                f"💡 **Вывод:** **{cheaper.name}** выгоднее на **{format_price(diff)}**.",
                "Вы можете нажать «⚖️ Сравнить» на карточках, чтобы увидеть полную таблицу по всем магазинам.",
            ]
            return AIResponse(
                text="\n".join(lines),
                provider_name=self.name,
                suggested_product_ids=[a.id, b.id],
            )

        # 2. Запрос по конкретному товару ("где дешевле ...", "сколько стоит ...")
        if mentioned and not max_b and not any(k in low for k in ("подбери", "посоветуй", "топ", "скидк", "экономи")):
            p = mentioned[0]
            top_offers = p.offers[:4]
            lines = [
                f"### {p.icon} {p.name}",
                f"{p.description}\n",
                f"🏆 **Лучшая цена:** **{format_price(p.min_price)}** в магазине **{p.best_store_name}**",
                f"📊 Средняя цена: {format_price(p.avg_price)} | Максимальная: {format_price(p.max_price)}",
                f"💰 Потенциальная экономия: **{format_price(p.savings)}**\n",
                "**Топ предложений:**",
            ]
            for idx, off in enumerate(top_offers, start=1):
                mark = " ✅" if idx == 1 else ""
                lines.append(f"{idx}. {off.store_name} — **{format_price(off.price)}**{mark}")
            return AIResponse(
                text="\n".join(lines),
                provider_name=self.name,
                suggested_product_ids=[p.id],
            )

        # 3. Топ экономии / скидок
        if any(k in low for k in ("экономи", "скидк", "выгодн", "акци", "сэконом")) and not cats and not max_b:
            top_deals = sorted(priced, key=lambda x: -x.savings)[:5]
            lines = ["### 🔥 Топ-5 товаров с максимальной выгодой между магазинами:\n"]
            for i, p in enumerate(top_deals, 1):
                lines.append(
                    f"{i}. **{p.name}** — от **{format_price(p.min_price)}** ({p.best_store_name}) · экономия до **{format_price(p.savings)}**"
                )
            lines.append("\nНажмите на любой товар ниже, чтобы открыть предложения всех магазинов.")
            return AIResponse(
                text="\n".join(lines),
                provider_name=self.name,
                suggested_product_ids=[p.id for p in top_deals],
            )

        # 4. Подбор по категории и/или бюджету
        candidates = list(priced)
        if cats:
            candidates = [p for p in candidates if p.category_key in cats]
        if min_b is not None:
            candidates = [p for p in candidates if (p.min_price or 0) >= min_b]
        if max_b is not None:
            candidates = [p for p in candidates if (p.min_price or 0) <= max_b]

        if not candidates:
            return AIResponse(
                text=(
                    "По заданным параметрам в базе PostgreSQL пока ничего не найдено.\n"
                    "Попробуйте увеличить бюджет или уточнить категорию (смартфоны, ноутбуки, ТВ, наушники, консоли)."
                ),
                provider_name=self.name,
            )

        if any(k in low for k in ("дешев", "бюджетн", "недорог", "минимальн")):
            candidates.sort(key=lambda x: x.min_price or 10**12)
            header = "### 💰 Самые доступные варианты из каталога:"
        elif any(k in low for k in ("дорог", "флагман", "лучш", "топ", "мощн")):
            candidates.sort(key=lambda x: (-(x.min_price or 0), -x.savings))
            header = "### ⭐ Лучшие варианты по вашему запросу:"
        else:
            candidates.sort(key=lambda x: (-x.savings, x.min_price or 10**12))
            header = "### 🤖 Подборка SmartPrice по вашему запросу:"

        top = candidates[:5]
        filters_info: list[str] = []
        if min_b is not None:
            filters_info.append(f"от {format_price(min_b)}")
        if max_b is not None:
            filters_info.append(f"до {format_price(max_b)}")

        lines = [header]
        if filters_info:
            lines.append(f"_Учтён бюджет: {', '.join(filters_info)}_")
        lines.append("")

        for i, p in enumerate(top, 1):
            lines.append(
                f"{i}. {p.icon} **{p.name}** — от **{format_price(p.min_price)}** в **{p.best_store_name}** "
                f"(разброс цен: {format_price(p.savings)}, магазинов: {p.offers_count})"
            )

        lines.append(
            "\n💡 _Подсказка: в настройках ИИ сверху можно в любой момент подключить OpenAI, Gemini или локальный Ollama для полноценного диалогового LLM._"
        )
        return AIResponse(
            text="\n".join(lines),
            provider_name=self.name,
            suggested_product_ids=[p.id for p in top],
        )

    def analyze_product(
        self,
        product: ProductDTO,
        price_history: list[tuple[str, int]],
    ) -> DealInsight:
        if product.min_price is None or product.avg_price is None or product.avg_price == 0:
            return DealInsight(
                score=50,
                verdict="Недостаточно данных",
                explanation="Добавьте предложения магазинов для расчёта выгоды.",
                trend_label="Нет истории",
            )

        below_avg_pct = ((product.avg_price - product.min_price) / product.avg_price) * 100.0
        trend_label = "Стабильная цена"
        trend_bonus = 0

        if len(price_history) >= 2:
            first_p = price_history[0][1]
            last_p = price_history[-1][1]
            min_hist = min(p for _, p in price_history)
            delta_pct = ((last_p - first_p) / max(first_p, 1)) * 100.0

            if last_p <= min_hist:
                trend_label = "Минимум за 7 дней"
                trend_bonus = 12
            elif delta_pct <= -2.0:
                trend_label = f"Снижение ({delta_pct:.1f}%)"
                trend_bonus = 8
            elif delta_pct >= 2.0:
                trend_label = f"Рост (+{delta_pct:.1f}%)"
                trend_bonus = -6

        score = int(max(35, min(98, round(68 + below_avg_pct * 3.5 + trend_bonus))))

        if score >= 85:
            verdict = "Отличный момент для покупки"
        elif score >= 70:
            verdict = "Хорошая цена"
        else:
            verdict = "Обычная рыночная цена"

        explanation = (
            f"Лучшая цена ({format_price(product.min_price)} в {product.best_store_name}) "
            f"ниже средней по магазинам на {below_avg_pct:.1f}%. "
            f"Выбор минимального оффера экономит {format_price(product.savings)}."
        )
        return DealInsight(
            score=score,
            verdict=verdict,
            explanation=explanation,
            trend_label=trend_label,
        )
