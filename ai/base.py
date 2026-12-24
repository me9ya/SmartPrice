"""Базовые интерфейсы ИИ-провайдеров для удобного расширения в будущем."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from services.catalog_service import ProductDTO


@dataclass
class AIResponse:
    text: str
    provider_name: str
    suggested_product_ids: list[int] = field(default_factory=list)
    is_fallback: bool = False


@dataclass
class DealInsight:
    score: int  # 0..100
    verdict: str  # Например: "Отличная цена", "Средняя по рынку", "Лучше подождать"
    explanation: str
    trend_label: str  # "Цена снижается", "Стабильная", "Цена растёт"


class BaseAIProvider(ABC):
    """Абстрактный базовый класс для любого ИИ-провайдера.

    Чтобы добавить новую модель (например, GigaChat, YandexGPT, Claude или свою ML-модель
    прогнозирования цен), достаточно унаследовать этот класс и реализовать методы ниже.
    """

    name: str = "BaseAI"

    @abstractmethod
    def ask(
        self,
        prompt: str,
        products: list[ProductDTO],
        history: list[dict[str, str]] | None = None,
    ) -> AIResponse:
        """Отвечает на вопрос пользователя с учётом актуального каталога из PostgreSQL."""

    @abstractmethod
    def analyze_product(
        self,
        product: ProductDTO,
        price_history: list[tuple[str, int]],
    ) -> DealInsight:
        """Оценивает выгодность покупки товара и динамику цен."""
