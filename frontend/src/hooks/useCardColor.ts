import { useEffect, useState } from "react";

const EDGE = 0.14;

export function colorFromPixels(
  data: Uint8ClampedArray,
  width: number,
  height: number,
): string | null {
  const border: Array<[number, number, number]> = [];
  const vivid: Array<[number, number, number]> = [];

  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const onEdge =
        x < width * EDGE ||
        x >= width * (1 - EDGE) ||
        y < height * EDGE ||
        y >= height * (1 - EDGE);
      if (!onEdge) {
        continue;
      }
      const index = (y * width + x) * 4;
      const alpha = data[index + 3] ?? 0;
      if (alpha < 128) {
        continue;
      }
      const pixel: [number, number, number] = [
        data[index] ?? 0,
        data[index + 1] ?? 0,
        data[index + 2] ?? 0,
      ];
      border.push(pixel);
      if (isVivid(pixel)) {
        vivid.push(pixel);
      }
    }
  }

  const chosen = vivid.length >= 8 ? vivid : border;
  if (chosen.length === 0) {
    return null;
  }
  const total = chosen.reduce(
    (sum, pixel) => [sum[0] + pixel[0], sum[1] + pixel[1], sum[2] + pixel[2]],
    [0, 0, 0],
  );
  const [red, green, blue] = lift(
    Math.round(total[0] / chosen.length),
    Math.round(total[1] / chosen.length),
    Math.round(total[2] / chosen.length),
  );
  return toHex(red, green, blue);
}

export function useCardColor(src: string): string | null {
  const [color, setColor] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setColor(null);
    if (!src) {
      return;
    }

    const image = new Image();
    image.crossOrigin = "anonymous";
    image.onload = () => {
      try {
        const size = 32;
        const canvas = document.createElement("canvas");
        canvas.width = size;
        canvas.height = size;
        const context = canvas.getContext("2d");
        if (!context) {
          return;
        }
        context.drawImage(image, 0, 0, size, size);
        const next = colorFromPixels(
          context.getImageData(0, 0, size, size).data,
          size,
          size,
        );
        if (!cancelled) {
          setColor(next);
        }
      } catch {
        if (!cancelled) {
          setColor(null);
        }
      }
    };
    image.onerror = () => {
      if (!cancelled) {
        setColor(null);
      }
    };
    image.src = src;

    return () => {
      cancelled = true;
    };
  }, [src]);

  return color;
}

function isVivid([red, green, blue]: [number, number, number]) {
  const max = Math.max(red, green, blue) / 255;
  const min = Math.min(red, green, blue) / 255;
  const lightness = (max + min) / 2;
  const saturation = max === min ? 0 : (max - min) / (1 - Math.abs(2 * lightness - 1));
  return saturation >= 0.28 && lightness > 0.12 && lightness < 0.9;
}

function toHex(red: number, green: number, blue: number) {
  return `#${[red, green, blue].map((channel) => channel.toString(16).padStart(2, "0")).join("")}`;
}

function lift(red: number, green: number, blue: number): [number, number, number] {
  if (relativeLuminance(red, green, blue) >= 0.08) {
    return [red, green, blue];
  }
  const mix = 0.45;
  return [
    Math.round(red + (255 - red) * mix),
    Math.round(green + (255 - green) * mix),
    Math.round(blue + (255 - blue) * mix),
  ];
}

function relativeLuminance(red: number, green: number, blue: number) {
  const channels = [red, green, blue].map((channel) => {
    const value = channel / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2];
}
