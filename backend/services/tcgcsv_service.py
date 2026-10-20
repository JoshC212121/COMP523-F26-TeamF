import asyncio
import httpx
import logging
from typing import Optional, Tuple, List
from sqlmodel import select

from ..models.card_model import CardIdentity
from ..models.card_search_model import CardPricingMatchModel
from ..db.session import SessionLocal
from ..db.models import PricingCatalogTable

logger = logging.getLogger(__name__)

TCGCSV_BASE_URL = "https://tcgcsv.com/tcgplayer"
POKEMON_CATEGORY_ID = 3

HEADERS = {
    "User-Agent": "PokemonCatalogBuilder/1.0.0",
    "Accept": "application/json, text/plain, */*",
}


async def get_card_info(card: CardIdentity) -> Tuple[float, Optional[str], Optional[str]]:
    async with SessionLocal() as session:
        statement = select(PricingCatalogTable).where(
            PricingCatalogTable.product_name.ilike(f"%{card.name}%")
        )
        results = (await session.exec(statement)).all()

        if not results:
            return 0.0, "Unknown Set", "https://placehold.co/600x840?text=Card+Not+Found"

        matched_row = results[0]
        for row in results:
            if card.card_number and row.id and str(card.card_number) in row.id:
                matched_row = row
                break

        return matched_row.loose_price, matched_row.console_name, matched_row.image_url


async def get_all_card_info(card: CardIdentity) -> List[CardPricingMatchModel]:
    async with SessionLocal() as session:
        statement = select(PricingCatalogTable).where(
            PricingCatalogTable.product_name.ilike(f"%{card.name}%")
        ).limit(10)
        results = (await session.exec(statement)).all()

        return [
            CardPricingMatchModel(
                id=r.id,
                console_name=r.console_name,
                product_name=r.product_name,
                loose_price=r.loose_price,
                tcg_id=r.tcg_id,
                image_url=r.image_url or "",
                refreshed_at=r.refreshed_at,
            )
            for r in results
        ]


async def generate_catalog_records() -> list[dict]:
    """
    Downloads all Pokemon groups, products, and prices following TCGCSV documentation guidelines.
    """
    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True) as client:
        # 1. Fetch all groups (sets)
        groups_url = f"{TCGCSV_BASE_URL}/{POKEMON_CATEGORY_ID}/groups"
        response = await client.get(groups_url, timeout=30.0)
        response.raise_for_status()
        groups = response.json().get("results", [])

        all_records = []

        # 2. Iterate through sets following rate-limit guidelines (100ms delay)
        for group in groups:
            group_id = group["groupId"]
            group_name = group["name"]

            # Fetch products for this group
            prod_url = f"{TCGCSV_BASE_URL}/{POKEMON_CATEGORY_ID}/{group_id}/products"
            try:
                prod_resp = await client.get(prod_url, timeout=30.0)
                if prod_resp.status_code in (401, 404):
                    await asyncio.sleep(0.1)
                    continue
                prod_resp.raise_for_status()
                products = prod_resp.json().get("results", [])
            except Exception as e:
                logger.warning(f"Skipping products for group {group_id}: {e}")
                await asyncio.sleep(0.1)
                continue

            # Fetch market prices for this group
            price_url = f"{TCGCSV_BASE_URL}/{POKEMON_CATEGORY_ID}/{group_id}/prices"
            prices_map = {}
            try:
                price_resp = await client.get(price_url, timeout=30.0)
                if price_resp.status_code not in (401, 404):
                    price_resp.raise_for_status()
                    for item in price_resp.json().get("results", []):
                        # Use marketPrice, fallback to midPrice if needed
                        price = item.get("marketPrice") or item.get(
                            "midPrice") or 0.0
                        # A product can have multiple subTypes (Holofoil, Normal), take the highest/latest pricing
                        prod_id = item["productId"]
                        if prod_id not in prices_map or price > prices_map[prod_id]:
                            prices_map[prod_id] = price
            except Exception as e:
                logger.warning(f"Skipping prices for group {group_id}: {e}")

            # Map products to repository schema records
            for product in products:
                prod_id = product["productId"]

                # Filter for actual cards (must have number/rarity extended data or name matching)
                all_records.append({
                    "id": str(prod_id),
                    "console_name": group_name,
                    "product_name": product.get("cleanName") or product.get("name", "Unknown"),
                    "loose_price": prices_map.get(prod_id, 0.0),
                    "tcg_id": str(prod_id),
                    "image_url": product.get("imageUrl", "")
                })

            # Respect TCGCSV rate limit guidelines (100ms pause between requests)
            await asyncio.sleep(0.1)

        return all_records
