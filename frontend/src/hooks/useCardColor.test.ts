import { describe, expect, it } from "vitest";
import { colorFromPixels } from "./useCardColor";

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
