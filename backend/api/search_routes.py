from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from ..auth.dependencies import require_roles
from ..auth.jwt_service import AuthTokenPayload
from ..models.card_model import CardIdentity
from ..models.card_search_model import (
    CardPricingMatchModel,
    CardPricingMatchResponseModel,
)
from backend.db.session import SessionLocal
from backend.repositories.pricing_catalog_repository import PostgresPricingCatalogRepository
from sqlmodel import select
from backend.db.models import PricingCatalogTable
from backend.models.scan_result_model import BatchCardOptionModel
from backend.services.scrydex_service import ScrydexAuthError, search_named_cards

router = APIRouter(tags=["Search"])


@router.get(
    "/cards",
    response_model=CardPricingMatchResponseModel,
    summary="Search pricing catalog matches for a card query",
)
async def search_cards_endpoint(
    query: str = Query(..., min_length=2),
    current_user: AuthTokenPayload = Depends(require_roles("na", "collector", "admin")),
) -> CardPricingMatchResponseModel:
    """Return pricing catalog matches for the provided query from the local TCGCSV cache."""
    _ = current_user
    
    async with SessionLocal() as session:
        statement = (
            select(PricingCatalogTable)
            .where(PricingCatalogTable.product_name.ilike(f"%{query}%"))
            .limit(50)
        )
        db_matches = (await session.exec(statement)).all()

    results = [
        CardPricingMatchModel(
            id=match.id,
            console_name=match.console_name,
            product_name=match.product_name,
            loose_price=match.loose_price,
            tcg_id=match.tcg_id,
            image_url=match.image_url,
            refreshed_at=match.refreshed_at,
        )
        for match in db_matches
    ]
    return CardPricingMatchResponseModel(results=results)


@router.post(
    "/card-info",
    response_model=CardPricingMatchResponseModel,
    summary="Get all pricing catalog matches for a specific card",
)
async def search_card_info_endpoint(
    card: CardIdentity,
    current_user: AuthTokenPayload = Depends(require_roles("na", "collector", "admin")),
) -> CardPricingMatchResponseModel:
    """Return all full pricing-catalog matches for the provided card identity."""
    _ = current_user
    
    async with SessionLocal() as session:
        statement = (
            select(PricingCatalogTable)
            .where(PricingCatalogTable.product_name.ilike(f"%{card.name}%"))
            .limit(50)
        )
        db_matches = (await session.exec(statement)).all()

    results = [
        CardPricingMatchModel(
            id=match.id,
            console_name=match.console_name,
            product_name=match.product_name,
            loose_price=match.loose_price,
            tcg_id=match.tcg_id,
            image_url=match.image_url,
            refreshed_at=match.refreshed_at,
        )
        for match in db_matches
    ]
    return CardPricingMatchResponseModel(results=results)


class ScrydexSearchResponse(BaseModel):
    results: list[BatchCardOptionModel]


@router.get(
    "/scrydex",
    response_model=ScrydexSearchResponse,
    summary="Search Scrydex by card name",
)
async def search_scrydex_endpoint(
    query: str = Query(..., min_length=2),
    current_user: AuthTokenPayload = Depends(require_roles("collector", "admin")),
) -> ScrydexSearchResponse:
    """Let a user look up the card Oak Report got wrong."""

    _ = current_user
    try:
        matches = await search_named_cards(query)
    except ScrydexAuthError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Scrydex rejected the API key or team id.",
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return ScrydexSearchResponse(
        results=[BatchCardOptionModel(**match) for match in matches]
    )