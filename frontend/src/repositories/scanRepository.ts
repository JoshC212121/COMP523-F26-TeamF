import { API_BASE_URL } from "../constants/api";
import { BatchCardOption, BatchDetectedCard, BatchScanResult } from "../types/app";

export async function scanBatch(
  authToken: string,
  image: File,
): Promise<BatchScanResult> {
  const formData = new FormData();
  formData.append("image", image);

  const response = await fetch(`${API_BASE_URL}/api/scan/batch`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${authToken}`,
    },
    body: formData,
  });

  if (!response.ok) {
    let message = `Scan failed with status ${response.status}`;
    try {
      const payload = (await response.json()) as { detail?: string };
      if (typeof payload.detail === "string" && payload.detail) {
        message = payload.detail;
      }
    } catch {
      // Keep the status-based fallback when the body is not JSON.
    }
    throw new Error(message);
  }

  return (await response.json()) as BatchScanResult;
}

export async function identifyCrop(
  authToken: string,
  image: Blob,
): Promise<BatchDetectedCard> {
  const formData = new FormData();
  formData.append("image", image, "crop.jpg");

  const response = await fetch(`${API_BASE_URL}/api/scan/crop`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${authToken}`,
    },
    body: formData,
  });

  if (!response.ok) {
    throw new Error(await errorMessage(response, "Could not identify that crop."));
  }

  return (await response.json()) as BatchDetectedCard;
}

export async function searchScrydex(
  authToken: string,
  query: string,
): Promise<BatchCardOption[]> {
  const response = await fetch(
    `${API_BASE_URL}/api/search/scrydex?query=${encodeURIComponent(query)}`,
    {
      headers: {
        Authorization: `Bearer ${authToken}`,
      },
    },
  );

  if (!response.ok) {
    throw new Error(await errorMessage(response, "Scrydex search failed."));
  }

  const payload = (await response.json()) as { results: BatchCardOption[] };
  return payload.results;
}

async function errorMessage(response: Response, fallback: string) {
  try {
    const payload = (await response.json()) as { detail?: string };
    if (typeof payload.detail === "string" && payload.detail) {
      return payload.detail;
    }
  } catch {
    // Keep the fallback when the body is not JSON.
  }
  return fallback;
}
