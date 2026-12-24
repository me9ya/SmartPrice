"""Менеджер ИИ-модуля: фабрика провайдеров и управление конфигурацией."""

from __future__ import annotations

from ai.base import AIResponse, BaseAIProvider, DealInsight
from ai.llm_provider import LLMProvider
from ai.local_provider import LocalSmartProvider
from config import load_config, save_env_values
from services.catalog_service import ProductDTO


class AIManager:
    def __init__(self) -> None:
        self.provider: BaseAIProvider = LocalSmartProvider()
        self.reload()

    def reload(self) -> None:
        cfg = load_config()
        if cfg.ai_provider in ("openai", "gemini", "ollama"):
            self.provider = LLMProvider(
                provider_type=cfg.ai_provider,
                api_key=cfg.ai_api_key,
                model=cfg.ai_model,
                base_url=cfg.ai_base_url,
            )
        else:
            self.provider = LocalSmartProvider()

    def update_settings(
        self,
        provider: str,
        api_key: str = "",
        model: str = "",
        base_url: str = "",
    ) -> None:
        save_env_values(
            {
                "AI_PROVIDER": provider.strip().lower(),
                "AI_API_KEY": api_key.strip(),
                "AI_MODEL": model.strip(),
                "AI_BASE_URL": base_url.strip(),
            }
        )
        self.reload()

    def status_label(self) -> str:
        return self.provider.name

    def ask(
        self,
        prompt: str,
        products: list[ProductDTO],
        history: list[dict[str, str]] | None = None,
    ) -> AIResponse:
        return self.provider.ask(prompt, products, history)

    def analyze_product(
        self,
        product: ProductDTO,
        price_history: list[tuple[str, int]],
    ) -> DealInsight:
        return self.provider.analyze_product(product, price_history)
