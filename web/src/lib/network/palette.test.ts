// palette.test.ts: unit tests for palette.ts, run with `npm test`.
import { describe, expect, it } from "vitest";
import { FALLBACK_PALETTE, readPalette } from "./palette";

/** A stand-in for getComputedStyle(): answers from a plain object. */
function styles(values: Record<string, string>) {
  return { getPropertyValue: (name: string) => values[name] ?? "" };
}

describe("readPalette", () => {
  it("reads the theme's colours", () => {
    const palette = readPalette(
      styles({
        "--kaizen-edge": " 1, 2, 3", // browsers keep the space after the colon
        "--kaizen-node": "4,5,6",
        "--kaizen-glow": "7, 8, 9",
        "--kaizen-hot": "10, 11, 12",
      }),
    );
    expect(palette).toEqual({ edge: "1, 2, 3", node: "4,5,6", glow: "7, 8, 9", hot: "10, 11, 12" });
  });

  it("falls back for missing or malformed values, so the network still draws", () => {
    const palette = readPalette(styles({ "--kaizen-edge": "orange", "--kaizen-node": "1, 2" }));
    expect(palette).toEqual(FALLBACK_PALETTE);
  });
});
