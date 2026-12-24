"""Универсальный извлекатель цены со страниц интернет-магазинов (JSON-LD, OpenGraph, Microdata, HTML)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

import httpx

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
}

JSON_LD_RE = re.compile(
    r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)
META_PRICE_PATTERNS = [
    re.compile(
        r'<meta[^>]+(?:property|name)=["\'](?:product:price:amount|og:price:amount)["\'][^>]+content=["\']([^"\']+)["\']',
        re.IGNORECASE,
    ),
    re.compile(
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:product:price:amount|og:price:amount)["\']',
        re.IGNORECASE,
    ),
    re.compile(
        r'itemprop=["\']price["\'][^>]*content=["\']([^"\']+)["\']',
        re.IGNORECASE,
    ),
    re.compile(
        r'content=["\']([^"\']+)["\'][^>]*itemprop=["\']price["\']',
        re.IGNORECASE,
    ),
]
VISIBLE_PRICE_RE = re.compile(
    r'(\d{1,3}(?:[\s\u00a0]\d{3})+|\d{4,8})\s*(?:₸|тг\.?|KZT|тенге)',
    re.IGNORECASE,
)


@dataclass
class ExtractedPrice:
    ok: bool
    price: int | None
    source: str
    error: str = ""


def parse_price_value(raw: Any) -> int | None:
    """Преобразует строку/число вроде '579 990.00 ₸' в целое число тенге."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return round(raw) if 100 <= raw <= 50_000_000 else None
    match = re.fullmatch(
        r"\s*(\d{1,3}(?:[.,\s]\d{3})+|\d{1,8})(?:[.,](\d{1,2}))?\s*(?:₸|тг\.?|тенге|KZT)?\s*",
        str(raw), re.I,
    )
    if not match:
        return None
    digits = re.sub(r"\D", "", match[1])
    if len(digits) > 8:
        return None
    return parse_price_value(float(digits + "." + (match[2] or "0")))


def offer_error(currency: str, availability: str) -> str:
    if currency.strip().upper() not in ("", "KZT", "₸", "ТГ", "ТЕНГЕ"):
        return "Валюта отличается от KZT"
    state = availability.rstrip("/").split("/")[-1].casefold().replace(" ", "")
    if state in {"outofstock", "soldout", "discontinued", "preorder", "нетвналичии", "false", "0"}:
        return "Нет в наличии"
    return ""


def _walk_json_ld(node: Any) -> int | None:
    """Рекурсивно ищет цену товара в JSON-LD (Schema.org Product / Offer / AggregateOffer)."""
    if isinstance(node, list):
        for item in node:
            found = _walk_json_ld(item)
            if found is not None:
                return found
        return None

    if not isinstance(node, dict):
        return None

    error = offer_error(str(node.get("priceCurrency", "")), str(node.get("availability", "")))
    if error:
        raise ValueError(error)
    node_type = str(node.get("@type", "")).lower()
    if any(t in node_type for t in ("offer", "product", "pricespecification")):
        for key in ("lowPrice", "price"):
            if key in node:
                parsed = parse_price_value(node[key])
                if parsed is not None:
                    return parsed
        if "offers" in node:
            found = _walk_json_ld(node["offers"])
            if found is not None:
                return found
        if "priceSpecification" in node:
            found = _walk_json_ld(node["priceSpecification"])
            if found is not None:
                return found

    for key in ("@graph", "mainEntity", "offers", "itemListElement"):
        if key in node:
            found = _walk_json_ld(node[key])
            if found is not None:
                return found
    return None


def extract_price_from_html(html: str) -> ExtractedPrice:
    """Извлекает актуальную цену из HTML-кода страницы (JSON-LD → Meta/OpenGraph → текст)."""
    low = html.lower()
    if any(marker in low for marker in ("cf-turnstile", "g-recaptcha", "h-captcha", "verify you are human")):
        return ExtractedPrice(
            ok=False,
            price=None,
            source="",
            error="Сайт защищён капчей / антиботом (используйте импорт прайс-фида CSV/JSON).",
        )

    # 1. JSON-LD (наиболее точный стандарт большинства магазинов)
    for match in JSON_LD_RE.finditer(html):
        raw_json = match.group(1).strip()
        if not raw_json:
            continue
        try:
            data = json.loads(raw_json)
        except Exception:
            continue
        try:
            price = _walk_json_ld(data)
        except ValueError as exc:
            return ExtractedPrice(False, None, "", str(exc))
        if price is not None:
            return ExtractedPrice(ok=True, price=price, source="JSON-LD")

    # 2. OpenGraph / Schema.org meta-теги
    for tag in re.findall(r"<(?:meta|link)\b[^>]+>", html, re.I):
        attrs = dict(re.findall(r"""([\w:-]+)=["']([^"']*)["']""", tag.lower()))
        key = attrs.get("itemprop") or attrs.get("property") or attrs.get("name", "")
        value = attrs.get("content") or attrs.get("href", "")
        error = offer_error(value if key.endswith("currency") else "",
                            value if key.endswith("availability") else "")
        if error:
            return ExtractedPrice(False, None, "", error)
    for pattern in META_PRICE_PATTERNS:
        m = pattern.search(html)
        if m:
            price = parse_price_value(m.group(1))
            if price is not None:
                return ExtractedPrice(ok=True, price=price, source="Meta/OG")

    # 3. Резервный поиск цены в тенге в тексте страницы
    m_vis = VISIBLE_PRICE_RE.search(html)
    if m_vis:
        price = parse_price_value(m_vis.group(1))
        if price is not None:
            return ExtractedPrice(ok=True, price=price, source="HTML-текст")

    return ExtractedPrice(
        ok=False,
        price=None,
        source="",
        error="Цена на странице не найдена (возможно, сайт рендерит цену через JS).",
    )


def fetch_price_from_url(url: str, timeout: float = 12.0) -> ExtractedPrice:
    """Загружает страницу товара по URL и извлекает актуальную цену."""
    clean = url.strip()
    if not clean.startswith(("http://", "https://")):
        return ExtractedPrice(ok=False, price=None, source="", error="Некорректная ссылка (нужен http:// или https://).")

    try:
        with httpx.Client(headers=DEFAULT_HEADERS, follow_redirects=True, timeout=timeout) as client:
            resp = client.get(clean)
    except httpx.TimeoutException:
        return ExtractedPrice(ok=False, price=None, source="", error="Превышено время ожидания ответа сайта.")
    except Exception as exc:
        return ExtractedPrice(ok=False, price=None, source="", error=f"Сетевая ошибка: {exc}")

    if resp.status_code in (403, 429, 503):
        return ExtractedPrice(
            ok=False,
            price=None,
            source="",
            error=f"Сайт ограничил авто-запрос (HTTP {resp.status_code}). Используйте прайс-фид CSV/JSON.",
        )
    if resp.status_code >= 400:
        return ExtractedPrice(ok=False, price=None, source="", error=f"Ошибка сайта: HTTP {resp.status_code}.")

    return extract_price_from_html(resp.text)
