"""Универсальный провайдер внешних и локальных LLM (Google Gemini, OpenAI, Ollama)."""

from __future__ import annotations

import httpx

from ai.base import AIResponse, BaseAIProvider, DealInsight
from ai.local_provider import CATEGORY_SYNONYMS, LocalSmartProvider
from services.catalog_service import ProductDTO, format_price

DEFAULT_MODELS: dict[str, str] = {
    "gemini": "gemini-3.5-flash-lite",
    "openai": "gpt-4o-mini",
    "ollama": "llama3.2",
}


class LLMProvider(BaseAIProvider):
    """Подключается к Google Gemini / OpenAI / Ollama с RAG-контекстом каталога из PostgreSQL."""

    def __init__(
        self,
        provider_type: str,
        api_key: str = "",
        model: str = "",
        base_url: str = "",
    ) -> None:
        self.provider_type = provider_type.lower().strip()
        self.api_key = api_key.strip()
        self.model = model.strip() or DEFAULT_MODELS.get(self.provider_type, "")
        self.base_url = base_url.strip().rstrip("/")
        self._fallback = LocalSmartProvider()

        if self.provider_type == "openai":
            self.name = f"OpenAI ({self.model})"
        elif self.provider_type == "gemini":
            self.name = f"Google Gemini ({self.model})"
        elif self.provider_type == "ollama":
            self.name = f"Ollama Local ({self.model})"
        else:
            self.name = f"LLM ({self.provider_type})"

    @staticmethod
    def _build_messages(
        history: list[dict[str, str]] | None,
        user_prompt: str,
        max_turns: int = 12,
    ) -> list[dict[str, str]]:
        """Формирует историю диалога без дублирования последнего сообщения пользователя."""
        recent = [
            {"role": m["role"], "content": str(m["content"])}
            for m in (history or [])[-max_turns:]
            if m.get("role") in ("user", "assistant") and str(m.get("content", "")).strip()
        ]
        if not recent or recent[-1]["role"] != "user" or recent[-1]["content"].strip() != user_prompt.strip():
            recent.append({"role": "user", "content": user_prompt})
        return recent

    @staticmethod
    def _build_catalog_context(
        prompt: str,
        products: list[ProductDTO],
        history: list[dict[str, str]] | None = None,
    ) -> tuple[str, list[ProductDTO]]:
        """Отбирает наиболее релевантные товары (с ценами и характеристиками) для контекста LLM."""
        recent_user = " ".join(
            str(m.get("content", ""))
            for m in (history or [])[-4:]
            if m.get("role") == "user"
        )
        search_text = f"{recent_user} {prompt}".lower()
        words = [w for w in search_text.split() if len(w) >= 3]

        detected_cats = {
            cat_key
            for cat_key, synonyms in CATEGORY_SYNONYMS.items()
            if any(syn in search_text for syn in synonyms)
        }

        scored: list[tuple[int, ProductDTO]] = []
        for p in products:
            if p.min_price is None:
                continue
            specs_text = " ".join(f"{k} {v}" for k, v in p.specs.items())
            haystack = f"{p.name} {p.category_label} {p.description} {specs_text}".lower()
            score = 0
            if p.name.lower() in search_text:
                score += 60
            if detected_cats and p.category_key in detected_cats:
                score += 25
            hits = sum(1 for w in words if w in haystack)
            score += hits * 8
            if p.savings > 0:
                score += 2
            scored.append((score, p))

        scored.sort(key=lambda x: (-x[0], -x[1].savings, x[1].min_price or 10**12))
        selected = [p for _, p in scored[:28]]

        lines = [
            f"Всего товаров в каталоге PostgreSQL: {len(products)}. "
            "Ниже наиболее подходящие товары и актуальные цены (валюта — тенге, ₸):"
        ]
        for p in selected:
            offers_str = ", ".join(
                f"{o.store_name}: {format_price(o.price)}" for o in p.offers[:3]
            )
            specs_str = "; ".join(f"{k}: {v}" for k, v in list(p.specs.items())[:6])
            entry = (
                f"- {p.name} [{p.category_label}] | от {format_price(p.min_price)} "
                f"(макс {format_price(p.max_price)}, экономия {format_price(p.savings)})"
            )
            if offers_str:
                entry += f" | Магазины: {offers_str}"
            if specs_str:
                entry += f" | Характеристики: {specs_str}"
            if p.reviews_count > 0:
                entry += f" | Рейтинг: {p.avg_rating:.1f} ({p.reviews_count})"
            lines.append(entry)
        return "\n".join(lines), selected

    @staticmethod
    def _format_error(exc: Exception) -> str:
        if isinstance(exc, httpx.HTTPStatusError):
            code = exc.response.status_code
            detail = ""
            try:
                body = exc.response.json()
                detail = body.get("error", {}).get("message", "")
            except Exception:
                pass
            if code in (400, 401, 403):
                return f"проверьте API-ключ в «Настройки ИИ» (код {code}{': ' + detail if detail else ''})"
            if code == 404:
                return f"модель не найдена — проверьте название модели в «Настройки ИИ» ({detail or 'код 404'})"
            if code == 429:
                return "превышен лимит запросов API, попробуйте чуть позже (код 429)"
            return f"ошибка API {code}{': ' + detail if detail else ''}"
        return str(exc)

    def _call_openai(self, system_prompt: str, user_prompt: str, history: list[dict[str, str]]) -> str:
        if not self.api_key:
            raise ValueError("не указан API-ключ. Вставьте ключ в «Настройки ИИ».")
        url = (self.base_url or "https://api.openai.com/v1") + "/chat/completions"
        model = self.model or DEFAULT_MODELS["openai"]
        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(self._build_messages(history, user_prompt))

        resp = httpx.post(
            url,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            json={"model": model, "messages": messages, "temperature": 0.5},
            timeout=35.0,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip()

    def _call_gemini(self, system_prompt: str, user_prompt: str, history: list[dict[str, str]]) -> str:
        if not self.api_key:
            raise ValueError("не указан API-ключ Google Gemini. Вставьте ключ в «Настройки ИИ».")
        primary = self.model or DEFAULT_MODELS["gemini"]
        candidates = [primary]
        for fb in ("gemini-3.5-flash-lite", "gemini-flash-lite-latest"):
            if fb not in candidates:
                candidates.append(fb)
        base = self.base_url or "https://generativelanguage.googleapis.com/v1beta"
        contents = [
            {
                "role": "model" if m["role"] == "assistant" else "user",
                "parts": [{"text": m["content"]}],
            }
            for m in self._build_messages(history, user_prompt)
        ]
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.6},
        }
        last_exc: Exception | None = None
        for model in candidates:
            url = f"{base}/models/{model}:generateContent"
            try:
                resp = httpx.post(
                    url,
                    headers={"x-goog-api-key": self.api_key, "Content-Type": "application/json"},
                    json=payload,
                    timeout=35.0,
                )
                resp.raise_for_status()
                data = resp.json()
                parts = data["candidates"][0]["content"].get("parts", [])
                text = "".join(str(part.get("text", "")) for part in parts).strip()
                if not text:
                    raise ValueError("Gemini вернул пустой ответ.")
                return text
            except httpx.HTTPStatusError as exc:
                last_exc = exc
                if exc.response.status_code in (404, 503):
                    continue
                raise
        assert last_exc is not None
        raise last_exc

    def _call_ollama(self, system_prompt: str, user_prompt: str, history: list[dict[str, str]]) -> str:
        url = (self.base_url or "http://localhost:11434") + "/api/chat"
        model = self.model or DEFAULT_MODELS["ollama"]
        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(self._build_messages(history, user_prompt))

        resp = httpx.post(
            url,
            json={"model": model, "messages": messages, "stream": False},
            timeout=45.0,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["message"]["content"].strip()

    def ask(
        self,
        prompt: str,
        products: list[ProductDTO],
        history: list[dict[str, str]] | None = None,
    ) -> AIResponse:
        context_text, selected = self._build_catalog_context(prompt, products, history)
        system_prompt = (
            "Ты — дружелюбный и умный ИИ-консультант приложения SmartPrice (агрегатор цен на технику в Казахстане). "
            "Общайся естественно, понятно и по делу, без канцелярита и шаблонов. "
            "Отвечай на том языке, на котором пишет пользователь (русский или казахский). "
            "Если вопрос касается выбора техники, сравнения моделей или цен — опирайся на реальные товары, характеристики, "
            "цены и магазины из переданного ниже каталога PostgreSQL (не выдумывай цены и магазины). "
            "Если пользователь задаёт общий вопрос о технологиях или просто общается — отвечай свободно и полезно.\n\n"
            + context_text
        )

        try:
            if self.provider_type == "openai":
                answer = self._call_openai(system_prompt, prompt, history or [])
            elif self.provider_type == "gemini":
                answer = self._call_gemini(system_prompt, prompt, history or [])
            elif self.provider_type == "ollama":
                answer = self._call_ollama(system_prompt, prompt, history or [])
            else:
                raise ValueError(f"Неизвестный провайдер: {self.provider_type}")

            ans_low = answer.lower()
            mentioned_ids = [p.id for p in selected if p.name.lower() in ans_low][:4]
            return AIResponse(
                text=answer,
                provider_name=self.name,
                suggested_product_ids=mentioned_ids,
                is_fallback=False,
            )
        except Exception as exc:
            fallback_res = self._fallback.ask(prompt, products, history)
            reason = self._format_error(exc)
            fallback_res.text = (
                f"⚠️ _Не удалось обратиться к {self.name}: {reason}. "
                f"Пока ответ сформирован встроенным движком:_\n\n" + fallback_res.text
            )
            fallback_res.is_fallback = True
            return fallback_res

    def analyze_product(
        self,
        product: ProductDTO,
        price_history: list[tuple[str, int]],
    ) -> DealInsight:
        # Быстрая оценка на карточке всегда мгновенная (без задержки сети)
        return self._fallback.analyze_product(product, price_history)
