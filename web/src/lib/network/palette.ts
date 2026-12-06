// palette.ts: the network's colours, read from the theme (src/theme.css).
//
// The canvas can't use CSS directly: it draws with colour strings built in TypeScript.
// So the component reads the theme's CSS variables once at startup and passes them here.
// That keeps theme.css the single place where colours are defined.

/** The network's colours as "r, g, b" triplets, ready for `rgba(${triplet}, alpha)`. */
export interface Palette {
  edge: string;
  node: string;
  glow: string;
  hot: string;
}

/**
 * Used when a theme variable is missing or malformed (e.g. theme.css failed to load), so
 * the network still draws. Matches theme.css.
 */
export const FALLBACK_PALETTE: Palette = {
  edge: "255, 179, 71",
  node: "255, 222, 170",
  glow: "255, 122, 26",
  hot: "255, 244, 225",
};

// Three numbers of 1-3 digits separated by commas, with optional spaces: "255, 179, 71".
const TRIPLET = /^\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}$/;

/**
 * Reads the palette from the page's styles. `styles` is what getComputedStyle() returns;
 * the parameter only asks for the one method used, so tests can pass a plain object.
 */
export function readPalette(styles: { getPropertyValue(name: string): string }): Palette {
  // For each key of Palette (edge, node...), read --kaizen-<key>. `keyof Palette` is the
  // type "one of Palette's key names"; `as` tells TypeScript that Object.keys (which it
  // types as plain strings) returns exactly those here.
  const palette = { ...FALLBACK_PALETTE };
  for (const key of Object.keys(palette) as (keyof Palette)[]) {
    const value = styles.getPropertyValue(`--kaizen-${key}`).trim();
    if (TRIPLET.test(value)) palette[key] = value;
  }
  return palette;
}
