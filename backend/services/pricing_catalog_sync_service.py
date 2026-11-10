import logging
from dataclasses import dataclass

from ..repositories.pricing_catalog_repository import (
    PricingCatalogRecord,
    PricingCatalogRepository,
)
from .tcgcsv_service import generate_catalog_records

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PricingCatalogSyncResult:
    rows_loaded: int


async def refresh_pricing_catalog(
    repository: PricingCatalogRepository,
) -> PricingCatalogSyncResult:
    logger.info("Starting TCGCSV catalog refresh...")

    # Fetch all live sets, products, and prices from TCGCSV
    raw_records = await generate_catalog_records()

    # Convert raw dictionaries into the database repository format
    records = [
        PricingCatalogRecord(
            id=r["id"],
            console_name=r["console_name"],
            product_name=r["product_name"],
            loose_price=r["loose_price"],
            tcg_id=r["tcg_id"],
            image_url=r["image_url"],
        )
        for r in raw_records
    ]

    # Bulk upsert the records into your local Postgres database
    loaded = await repository.replace_all_rows(records)
    logger.info("Completed TCGCSV catalog refresh with %s rows", loaded)

    return PricingCatalogSyncResult(rows_loaded=loaded)


@dataclass(frozen=True)
class PricingCatalogSyncSettings:
    enabled: bool
    interval_seconds: int
    run_on_startup: bool


def get_pricing_catalog_sync_settings() -> PricingCatalogSyncSettings:
    return PricingCatalogSyncSettings(
        enabled=True,
        interval_seconds=86400,
        run_on_startup=False,
    )
