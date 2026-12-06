from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from ..auth.dependencies import require_roles
from ..auth.jwt_service import AuthTokenPayload
from ..models.scan_result_model import (
    BatchDetectedCardModel,
    BatchScanResultModel,
    ScanResultModel,
)
from ..services.batch_scan_service import identify_cards_from_image, identify_single_crop
from ..services.scan_service import identify_card_from_image

router = APIRouter(tags=["Scan"])

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/heic"}
MAX_BATCH_IMAGE_BYTES = 12_000_000


@router.post(
	"/scan",
	response_model=ScanResultModel,
	summary="Scan a card image and return an appraisal",
	response_description="Normalized card identity details and pricing snapshot.",
)
async def scan_card(
	image: UploadFile = File(...),
	current_user: AuthTokenPayload = Depends(require_roles("collector", "admin")),
) -> ScanResultModel:
	_ = current_user
	image_bytes = await _read_scan_image(image)
	return await identify_card_from_image(image_bytes)


@router.post(
	"/batch",
	response_model=BatchScanResultModel,
	summary="Scan a photo of several cards and return an appraisal for each",
	response_description="Detected cards with identity, Scrydex price, and image.",
)
async def scan_batch(
	image: UploadFile = File(...),
	current_user: AuthTokenPayload = Depends(require_roles("collector", "admin")),
) -> BatchScanResultModel:
	_ = current_user
	image_bytes = await _read_scan_image(image)
	if len(image_bytes) > MAX_BATCH_IMAGE_BYTES:
		raise HTTPException(
			status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
			detail="That photo is too large. Use one under 12 MB.",
		)

	try:
		return await identify_cards_from_image(image_bytes)
	except ValueError as exc:
		raise HTTPException(
			status_code=status.HTTP_400_BAD_REQUEST,
			detail=str(exc),
		) from exc


@router.post(
	"/crop",
	response_model=BatchDetectedCardModel,
	summary="Identify one crop the user dragged out of a photo",
)
async def scan_crop(
	image: UploadFile = File(...),
	current_user: AuthTokenPayload = Depends(require_roles("collector", "admin")),
) -> BatchDetectedCardModel:
	_ = current_user
	image_bytes = await _read_scan_image(image)
	if len(image_bytes) > MAX_BATCH_IMAGE_BYTES:
		raise HTTPException(
			status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
			detail="That photo is too large. Use one under 12 MB.",
		)
	try:
		return await identify_single_crop(image_bytes)
	except ValueError as exc:
		raise HTTPException(
			status_code=status.HTTP_400_BAD_REQUEST,
			detail=str(exc),
		) from exc


async def _read_scan_image(image: UploadFile) -> bytes:
	if image.content_type not in ALLOWED_IMAGE_TYPES:
		raise HTTPException(
			status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
			detail="Only JPEG, PNG, WebP, or HEIC images are supported.",
		)

	image_bytes = await image.read()
	if not image_bytes:
		raise HTTPException(
			status_code=status.HTTP_400_BAD_REQUEST,
			detail="Uploaded image is empty.",
		)
	return image_bytes
