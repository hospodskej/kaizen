// glow.test.ts: unit tests for glow.ts, run with `npm test`.
import { describe, expect, it } from "vitest";
import { glowFalloff, parseRgb, renderGlow } from "./glow";
import { createRandom } from "./random";

const background = { r: 5, g: 8, b: 13 };
const blue = { r: 47, g: 180, b: 255 };

/** Reads pixel (x, y) of a square image as [r, g, b, a]. */
function pixel(pixels: Uint8ClampedArray, size: number, x: number, y: number): number[] {
  const i = (y * size + x) * 4;
  return Array.from(pixels.slice(i, i + 4));
}

describe("glowFalloff", () => {
  it("is 1 at the centre, 0 at the edge and beyond, and only ever decreases", () => {
    expect(glowFalloff(0)).toBe(1);
    expect(glowFalloff(1)).toBe(0);
    expect(glowFalloff(2)).toBe(0);
    let previous = Infinity;
    for (let x = 0; x <= 1; x += 0.05) {
      expect(glowFalloff(x)).toBeLessThanOrEqual(previous);
      previous = glowFalloff(x);
    }
  });
});

describe("parseRgb", () => {
  it("reads the colours browsers report", () => {
    expect(parseRgb("rgb(5, 8, 13)")).toEqual(background);
    expect(parseRgb("rgba(5, 8, 13, 0.5)")).toEqual(background);
  });

  it("returns null for anything else", () => {
    expect(parseRgb("#05080d")).toBeNull();
    expect(parseRgb("")).toBeNull();
  });
});

describe("renderGlow", () => {
  const size = 200;
  const pixels = renderGlow(size, background, blue, 0.16, createRandom(1));

  it("is fully opaque", () => {
    for (let i = 3; i < pixels.length; i += 4) expect(pixels[i]).toBe(255);
  });

  it("is exactly the background colour at its edges, so it blends in seamlessly", () => {
    for (let i = 0; i < size; i++) {
      expect(pixel(pixels, size, i, 0)).toEqual([5, 8, 13, 255]); // top row
      expect(pixel(pixels, size, 0, i)).toEqual([5, 8, 13, 255]); // left column
    }
  });

  it("adds the full strength of the glow in the middle", () => {
    const [r = 0, g = 0, b = 0] = pixel(pixels, size, 100, 100);
    // Dithering may round either way, so each channel is within 1 of the exact value.
    expect(Math.abs(r - (5 + 47 * 0.16))).toBeLessThanOrEqual(1);
    expect(Math.abs(g - (8 + 180 * 0.16))).toBeLessThanOrEqual(1);
    expect(Math.abs(b - (13 + 255 * 0.16))).toBeLessThanOrEqual(1);
  });

  it("dithers: pixels at the same distance mix two neighbouring shades", () => {
    // The pixels along the ring at distance 60 from the centre share one exact (fractional)
    // value. Plain rounding would give them all the same shade; dithering mixes two.
    const blues = new Set<number>();
    for (let a = 0; a < 360; a += 3) {
      const rad = (a * Math.PI) / 180;
      const x = Math.floor(100 + 60 * Math.cos(rad));
      const y = Math.floor(100 + 60 * Math.sin(rad));
      blues.add(pixel(pixels, size, x, y)[2] ?? 0);
    }
    expect(blues.size).toBeGreaterThan(1);
  });
});
