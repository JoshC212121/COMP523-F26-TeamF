import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { BatchScanPanel } from "./BatchScanPanel";
import { BatchScanResult } from "../../types/app";

const addScanToCollection = vi.hoisted(() => vi.fn());

vi.mock("../../repositories/collectionRepository", () => ({
  getCollectionRepository: () => ({
    addScanToCollection,
  }),
}));

const result: BatchScanResult = {
  processed_at: "2026-11-06T00:00:00Z",
  image_width: 1000,
  image_height: 800,
  warnings: [],
  cards: [
    {
      index: 0,
      box: [10, 20, 200, 300],
      card: { name: "Pikachu", card_number: "58", language: "English" },
      set_name: "Base Set",
      pricing: 3.5,
      image_url: "https://images.example/pikachu.jpg",
      scrydex_id: "base1-58",
    },
    {
      index: 1,
      box: [400, 20, 600, 300],
      card: { name: "Unknown" },
      pricing: 0,
      warning: "This crop could not be identified.",
    },
  ],
};

describe("BatchScanPanel", () => {
  beforeEach(() => {
    addScanToCollection.mockReset();
    addScanToCollection.mockResolvedValue(undefined);
  });

  it("adds the named cards and skips an unidentified crop", async () => {
    const onCollectionAdded = vi.fn();
    render(
      <BatchScanPanel
        authToken="token-123"
        onClose={vi.fn()}
        onCollectionAdded={onCollectionAdded}
        previewUrl="blob:photo"
        result={result}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Add selected (1)" }));

    await waitFor(() => {
      expect(addScanToCollection).toHaveBeenCalledTimes(1);
    });
    expect(addScanToCollection).toHaveBeenCalledWith("token-123", {
      name: "Pikachu",
      set: "Base Set",
      number: "58",
      price: 3.5,
      image: "https://images.example/pikachu.jpg",
      language: "English",
    });
    expect(onCollectionAdded).toHaveBeenCalled();
    expect(screen.getByText("Added 1 card to your collection.")).toBeInTheDocument();
  });
});
