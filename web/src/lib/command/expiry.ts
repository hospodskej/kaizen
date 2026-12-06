// expiry.ts: output lines disappear on their own after a while, so the screen goes back
// to just the network when you stop typing.

/** How long a line stays on screen, in milliseconds (30 s). `_` is a digit separator. */
export const OUTPUT_LIFETIME_MS = 30_000;

/** Anything that remembers when it was shown (milliseconds, as from Date.now()). */
export interface Timed {
  shownAt: number;
}

/**
 * The lines still young enough to show at time `now`.
 *
 * `<T extends Timed>` makes this *generic*: it works for any kind of line that has a
 * `shownAt`, and gives back the same kind. When nothing has expired it returns the very
 * same array, so the caller can cheaply tell "nothing changed" (`kept === lines`) and skip
 * redrawing.
 */
export function unexpired<T extends Timed>(lines: T[], now: number, lifetime = OUTPUT_LIFETIME_MS): T[] {
  const kept = lines.filter((line) => now - line.shownAt < lifetime);
  return kept.length === lines.length ? lines : kept;
}
