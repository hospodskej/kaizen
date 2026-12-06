// pop.ts: the animation of a segment's panels popping out of its node (and back in).
//
// A Svelte *transition* is a function Svelte calls when an element appears (`in:`) or
// disappears (`out:`). It returns a `css` function of t (0 → 1 while appearing, 1 → 0
// while leaving); Svelte turns that into a browser animation.

import { cubicOut } from "svelte/easing";
import type { TransitionConfig } from "svelte/transition";

export interface PopOptions {
  /** Where the node is on the page (viewport coordinates); null pops in place. */
  origin: { x: number; y: number } | null;
  delay?: number; // milliseconds
  duration?: number; // milliseconds
}

/**
 * The CSS at progress t (0 = still at the node, tiny and invisible; 1 = in place). The
 * panel starts shifted by (dx, dy), back onto the node, and shrunk to 8%; both undo
 * smoothly as t grows.
 */
export function popStyle(t: number, dx: number, dy: number): string {
  const u = 1 - t; // how much of the journey is left
  const scale = 0.08 + 0.92 * t;
  const opacity = Math.min(1, t * 1.6); // fully visible a bit before arriving
  return `transform: translate(${(dx * u).toFixed(1)}px, ${(dy * u).toFixed(1)}px) scale(${scale.toFixed(3)}); opacity: ${opacity.toFixed(3)}`;
}

/** Use as `in:popFrom={{ origin }}` and `out:popFrom={{ origin }}` on a panel. */
export function popFrom(node: Element, { origin, delay = 0, duration = 520 }: PopOptions): TransitionConfig {
  // How far the node is from the panel's centre: the panel starts (and ends) there.
  const box = node.getBoundingClientRect();
  const dx = origin ? origin.x - (box.left + box.width / 2) : 0;
  const dy = origin ? origin.y - (box.top + box.height / 2) : 0;
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  return {
    delay: reduce ? 0 : delay,
    duration: reduce ? 0 : duration,
    easing: cubicOut, // fast at first, settling gently
    css: (t) => popStyle(t, dx, dy),
  };
}
