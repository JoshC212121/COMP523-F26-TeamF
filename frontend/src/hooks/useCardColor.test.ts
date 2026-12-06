import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { colorFromPixels } from "./useCardColor";
import { useCardColor } from "./useCardColor";

function paint(
  width: number,
  height: number,
  border: [number, number, number],
  center: [number, number, number],
) {
  const edge = 0.14;
  const data = new Uint8ClampedArray(width * height * 4);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const onEdge =
        x < width * edge ||
        x >= width * (1 - edge) ||
        y < height * edge ||
        y >= height * (1 - edge);
      const [red, green, blue] = onEdge ? border : center;
      const index = (y * width + x) * 4;
      data[index] = red;
      data[index + 1] = green;
      data[index + 2] = blue;
      data[index + 3] = 255;
    }
  }
  return data;
}

class MockImage {
  static instances: MockImage[] = [];
  crossOrigin = "";
  src = "";
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;

  constructor() {
    MockImage.instances.push(this);
  }
}

describe("colorFromPixels", () => {
  it("uses the saturated border instead of the pale center", () => {
    const data = paint(24, 32, [220, 30, 40], [245, 245, 245]);

    expect(colorFromPixels(data, 24, 32)).toBe("#dc1e28");
  });

  it("returns null when the border is empty", () => {
    expect(colorFromPixels(new Uint8ClampedArray(16), 2, 2)).toBeNull();
  });

  it("lifts a near-black border so the frame stays off the page", () => {
    const data = paint(24, 32, [8, 8, 12], [8, 8, 12]);

    expect(colorFromPixels(data, 24, 32)).toBe("#777779");
  });
});

describe("useCardColor", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("reads a color from an image and sets it", async () => {
    MockImage.instances = [];
    vi.stubGlobal("Image", MockImage);

    const originalCreateElement = document.createElement.bind(document);
    vi.spyOn(document, "createElement").mockImplementation(((tagName: string, options?: ElementCreationOptions) => {
      if (tagName !== "canvas") {
        return originalCreateElement(tagName, options);
      }
      return {
        width: 0,
        height: 0,
        getContext: () => ({
          drawImage: vi.fn(),
          getImageData: () => {
            const data = new Uint8ClampedArray(32 * 32 * 4);
            for (let index = 0; index < data.length; index += 4) {
              data[index] = 220;
              data[index + 1] = 30;
              data[index + 2] = 40;
              data[index + 3] = 255;
            }
            return { data };
          },
        }),
      } as unknown as HTMLCanvasElement;
    }) as typeof document.createElement);

    const { result } = renderHook(() => useCardColor("https://example.com/card.jpg"));
    await act(async () => {
      MockImage.instances[0].onload?.();
    });
    await waitFor(() => expect(result.current).toBe("#dc1e28"));
  });

  it("clears the color when the source is empty", async () => {
    vi.stubGlobal("Image", MockImage);
    const { result, rerender } = renderHook(
      ({ src }) => useCardColor(src),
      { initialProps: { src: "https://example.com/broken.jpg" } },
    );

    rerender({ src: "" });
    await waitFor(() => expect(result.current).toBeNull());
  });

  it("returns null when canvas or image loading fails", async () => {
    MockImage.instances = [];
    vi.stubGlobal("Image", MockImage);

    const { result } = renderHook(() => useCardColor("https://example.com/error.jpg"));
    await act(async () => {
      MockImage.instances[0].onerror?.();
    });
    await waitFor(() => expect(result.current).toBeNull());
  });
});
