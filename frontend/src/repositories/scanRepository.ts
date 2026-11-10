import { API_BASE_URL } from "../constants/api";
import { BatchScanResult } from "../types/app";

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
