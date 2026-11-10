"""Response models for scan and appraisal workflows."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field

from .card_model import CardIdentity
from .card_search_model import CardPricingMatchModel


class ScanResultModel(BaseModel):
    """Complete appraisal payload for the scan workflow."""

    processed_at: datetime
    card: CardIdentity
    pricing: float = Field(ge=0.0)
    image_url: Optional[str] = "https://images.pokemontcg.io/sv03/203.png"
    set_name: Optional[str] = None
    matches: list[CardPricingMatchModel] | None = None


class BatchCardOptionModel(BaseModel):
    """One Scrydex printing the user can pick when several match a crop."""

    id: str
    name: str
    number: Optional[str] = None
    set_name: str
    pricing: float = Field(ge=0.0, default=0.0)
    image_url: str = ""
    language: Optional[str] = None


class BatchDetectedCardModel(BaseModel):
    """One card found in a multi-card photo."""

    index: int
    box: list[float]
    card: CardIdentity
    set_name: Optional[str] = None
    pricing: float = Field(ge=0.0, default=0.0)
    image_url: Optional[str] = None
    scrydex_id: Optional[str] = None
    warning: Optional[str] = None
    matches: list[BatchCardOptionModel] | None = None


class BatchScanResultModel(BaseModel):
    """Appraisal payload for every card found in one photo."""

    processed_at: datetime
    image_width: int
    image_height: int
    cards: list[BatchDetectedCardModel]
    warnings: list[str] = Field(default_factory=list)
