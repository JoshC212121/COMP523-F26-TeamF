import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { BatchScanPanel } from "./BatchScanPanel";
import { identifyCrop } from "../../repositories/scanRepository";
import { BatchScanResult } from "../../types/app";

const addScanToCollection = vi.hoisted(() => vi.fn());
const searchScrydex = vi.hoisted(() => vi.fn());

vi.mock("../../repositories/collectionRepository", () => ({
  getCollectionRepository: () => ({
    addScanToCollection,
  }),
}));

vi.mock("../../repositories/scanRepository", () => ({
  identifyCrop: vi.fn(),
  searchScrydex,
}));

vi.mock("../../utils/cropImage", () => ({
  cropImageBlob: vi.fn(async () => new Blob(["crop"])),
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

  it("replaces a misidentified card with a Scrydex search result", async () => {
    searchScrydex.mockResolvedValueOnce([
      {
        id: "sv-16",
        name: "Pidgey",
        set_name: "Paldea Evolved",
        number: "16",
        pricing: 0.2,
        image_url: "https://images.example/pidgey.jpg",
        language: "English",
      },
    ]);

    render(
      <BatchScanPanel
        authToken="token-123"
        onClose={vi.fn()}
        onCollectionAdded={vi.fn()}
        previewUrl="blob:photo"
        result={result}
      />,
    );

    fireEvent.click(screen.getAllByRole("button", { name: "Wrong card?" })[0]);
    fireEvent.change(screen.getByPlaceholderText("Search Scrydex by name"), {
      target: { value: "Pidgey" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));

    fireEvent.click(await screen.findByRole("button", { name: /Pidgey · Paldea Evolved · #16/ }));

    expect(screen.getByText("1. Pidgey")).toBeInTheDocument();
    expect(searchScrydex).toHaveBeenCalledWith("token-123", "Pidgey");
  });

  it("shows each printing with its image and applies the one that is chosen", () => {
    const withPrintings: BatchScanResult = {
      ...result,
      cards: [
        {
          ...result.cards[0],
          matches: [
            {
              id: "base1-58",
              name: "Pikachu",
              number: "58",
              set_name: "Base Set",
              pricing: 3.5,
              image_url: "https://images.example/pikachu.jpg",
              language: "English",
            },
            {
              id: "ja-25",
              name: "Pikachu",
              number: "25",
              set_name: "Pokemon Card 151",
              pricing: 1,
              image_url: "https://images.example/ja.jpg",
              language: "Japanese",
            },
          ],
        },
        result.cards[1],
      ],
    };

    render(
      <BatchScanPanel
        authToken="token-123"
        onClose={vi.fn()}
        onCollectionAdded={vi.fn()}
        previewUrl="blob:photo"
        result={withPrintings}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Alternate printings" }));
    const chooser = screen.getByRole("dialog", { name: "Alternate printings" });
    expect(chooser.querySelector("img[alt='Pikachu, Pokemon Card 151']")).toHaveAttribute(
      "src",
      "https://images.example/ja.jpg",
    );

    fireEvent.click(screen.getByRole("button", { name: /Pokemon Card 151/ }));

    expect(screen.queryByRole("dialog", { name: "Alternate printings" })).not.toBeInTheDocument();
    expect(
      screen.getByText("1. Pikachu").closest(".batch-card")?.querySelector("p"),
    ).toHaveTextContent("Pokemon Card 151 · #25 · Japanese");
  });

  it("draws a new box for a missed card and identifies that crop", async () => {
    HTMLElement.prototype.setPointerCapture = () => undefined;
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({
      x: 0,
      y: 0,
      left: 0,
      top: 0,
      right: 1000,
      bottom: 800,
      width: 1000,
      height: 800,
      toJSON() {
        return {};
      },
    });
    vi.mocked(identifyCrop).mockResolvedValue({
      index: 0,
      box: [0, 0, 10, 10],
      card: { name: "Dhelmise", card_number: "19", language: "English" },
      set_name: "Guardians Rising",
      pricing: 0.42,
      image_url: "https://images.example/dhelmise.jpg",
      scrydex_id: "sm2-19",
    });

    render(
      <BatchScanPanel
        authToken="token-123"
        onClose={vi.fn()}
        onCollectionAdded={vi.fn()}
        previewUrl="blob:photo"
        result={result}
      />,
    );

    const photo = screen.getByRole("img", { name: "Scanned cards" }).parentElement as HTMLElement;
    fireEvent.pointerDown(photo, { clientX: 700, clientY: 100, pointerId: 1 });
    fireEvent.pointerMove(photo, { clientX: 900, clientY: 400, pointerId: 1 });
    fireEvent.pointerUp(photo, { clientX: 900, clientY: 400, pointerId: 1 });

    expect(await screen.findByText("3. Dhelmise")).toBeInTheDocument();
    expect(screen.getByText("3 cards")).toBeInTheDocument();
  });
});
