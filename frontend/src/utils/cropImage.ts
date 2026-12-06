export async function cropImageBlob(
  src: string,
  box: number[],
  imageWidth: number,
  imageHeight: number,
): Promise<Blob> {
  const image = new Image();
  image.src = src;
  await image.decode();

  const [x1 = 0, y1 = 0, x2 = 0, y2 = 0] = box;
  const scaleX = image.naturalWidth / imageWidth;
  const scaleY = image.naturalHeight / imageHeight;
  const left = x1 * scaleX;
  const top = y1 * scaleY;
  const width = Math.max(1, (x2 - x1) * scaleX);
  const height = Math.max(1, (y2 - y1) * scaleY);
  const padX = width * 0.06;
  const padY = height * 0.06;
  const cropLeft = Math.max(0, left - padX);
  const cropTop = Math.max(0, top - padY);
  const cropRight = Math.min(image.naturalWidth, left + width + padX);
  const cropBottom = Math.min(image.naturalHeight, top + height + padY);
  const cropWidth = Math.max(1, cropRight - cropLeft);
  const cropHeight = Math.max(1, cropBottom - cropTop);

  const canvas = document.createElement("canvas");
  canvas.width = Math.round(cropWidth);
  canvas.height = Math.round(cropHeight);
  const context = canvas.getContext("2d");
  if (!context) {
    throw new Error("Could not crop that card.");
  }
  context.drawImage(
    image,
    cropLeft,
    cropTop,
    cropWidth,
    cropHeight,
    0,
    0,
    canvas.width,
    canvas.height,
  );

  const blob = await new Promise<Blob | null>((resolve) => {
    canvas.toBlob(resolve, "image/jpeg", 0.92);
  });
  if (!blob) {
    throw new Error("Could not crop that card.");
  }
  return blob;
}
