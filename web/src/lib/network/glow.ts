// glow.ts: the soft blue glow behind the network, rendered pixel by pixel with dithering.
//
// Why not a normal canvas or CSS gradient: a screen stores each colour channel as a whole
// number from 0 to 255. A dark, subtle glow only spans a handful of those numbers, so a
// normal gradient jumps between a few flat shades and you see rings ("banding").
//
// Dithering fixes that: before rounding each pixel to a whole number, add a little random
// noise (less than half a step). Where the true value is, say, 12.3, about 30% of the
// pixels round up to 13 and 70% stay at 12. Your eye averages neighbouring pixels and sees
// the smooth 12.3 instead of a hard edge.
//
// Like network.ts, this file has no DOM code: it fills a plain array of numbers, so it
// can be tested without a browser.

import type { Random } from "./random";

/** A colour as red, green and blue channels, each 0..255. */
export interface Rgb {
  r: number;
  g: number;
  b: number;
}

/** The glow's look. Changing these changes the picture; no other code needs to change. */
export const GLOW = {
  color: { r: 47, g: 180, b: 255 } as Rgb,
  /** How much of `color` is added at the very centre (0 = none, 1 = full). */
  strength: 0.16,
  /** Size relative to the network's radius: 1.6 = reaches 1.6x past its centre. */
  radius: 1.6,
};

/** Side of the repeating noise tile, in pixels. A power of two, so `x & (TILE - 1)` works. */
const TILE = 64;

/**
 * How bright the glow is at relative distance `x` from its centre: 1 in the middle,
 * fading to exactly 0 at x = 1 and beyond. (1 - x²)² starts and ends flat, so there is no
 * visible edge where the glow stops.
 */
export function glowFalloff(x: number): number {
  if (x >= 1) return 0;
  const k = 1 - x * x;
  return k * k;
}

/**
 * Reads a CSS colour like "rgb(5, 8, 13)" (what the browser reports for a computed colour)
 * into an Rgb. Returns null for anything else.
 */
export function parseRgb(css: string): Rgb | null {
  // A *regular expression*: a pattern for text. \d+ means "one or more digits", and each
  // pair of (parentheses) captures what it matched so we can read it below.
  const match = /^rgba?\(\s*(\d+),\s*(\d+),\s*(\d+)/.exec(css.trim());
  if (!match) return null;
  return { r: Number(match[1]), g: Number(match[2]), b: Number(match[3]) };
}

/**
 * Renders a square, fully opaque image of `size` x `size` pixels: the background colour
 * with the glow added on top, brightest in the middle.
 *
 * Returns raw pixels as a Uint8ClampedArray: 4 numbers per pixel (red, green, blue, alpha),
 * row by row. "Clamped" means values outside 0..255 are clipped instead of wrapping.
 * Opaque, because a see-through glow would be rounded again when the browser blends it,
 * bringing the bands back.
 */
export function renderGlow(
  size: number,
  background: Rgb,
  glow: Rgb,
  strength: number,
  random: Random,
): Uint8ClampedArray<ArrayBuffer> {
  const pixels = new Uint8ClampedArray(size * size * 4);
  const centre = size / 2; // the glow's radius is half the image: it fills the square

  // Noise values in (-0.5, 0.5): computed once for a small tile that repeats across the
  // image (x & 63 is x modulo 64, done with bits). Calling random() for millions of pixels
  // would be slow, and at this tiny strength the repetition is invisible.
  const tile = new Float32Array(TILE * TILE).map(() => random() - 0.5);

  for (let y = 0; y < size; y++) {
    const dy = y + 0.5 - centre; // +0.5: measure from the middle of each pixel
    const tileRow = (y & (TILE - 1)) * TILE;
    for (let x = 0; x < size; x++) {
      const dx = x + 0.5 - centre;
      const i = (y * size + x) * 4;
      pixels[i + 3] = 255; // fully opaque
      // Math.sqrt(dx² + dy²) is the distance (Pythagoras). (Math.hypot does the same but
      // is several times slower, which matters across millions of pixels.)
      const distance = Math.sqrt(dx * dx + dy * dy) / centre;
      if (distance >= 1) {
        // Outside the glow (the square's corners): exactly the background colour.
        pixels[i] = background.r;
        pixels[i + 1] = background.g;
        pixels[i + 2] = background.b;
        continue; // skip to the next pixel
      }
      const amount = glowFalloff(distance) * strength;
      const noise = tile[tileRow + (x & (TILE - 1))] ?? 0;
      // Writing into a Uint8ClampedArray rounds to the nearest whole number by itself.
      // Noise stays under half a step, so where the glow fades to 0 every pixel rounds
      // back to the exact background colour: the image's edges are invisible.
      pixels[i] = background.r + glow.r * amount + noise;
      pixels[i + 1] = background.g + glow.g * amount + noise;
      pixels[i + 2] = background.b + glow.b * amount + noise;
    }
  }
  return pixels;
}
