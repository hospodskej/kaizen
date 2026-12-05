/** Deterministic Park-Miller generator: same seed, same network shape on every load. */
export type Random = () => number;

export function createRandom(seed: number): Random {
  let state = Math.floor(Math.abs(seed)) % 2147483647 || 1;
  return () => {
    state = (state * 16807) % 2147483647;
    return state / 2147483647;
  };
}
