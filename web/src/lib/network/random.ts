// random.ts: a tiny *seeded* random number generator.
//
// Math.random() gives different numbers every page load. A seeded generator gives the
// same sequence for the same seed, so the network has the same shape every time, and
// tests can predict the results.

// `export type` names a type others can import. This one is "a function that takes no
// arguments and returns a number".
export type Random = () => number;

/**
 * Park–Miller "minimal standard" generator: multiply, take the remainder, repeat.
 * Returns a function producing numbers in (0, 1).
 */
export function createRandom(seed: number): Random {
  // `let` declares a variable that can change; `const` one that can't be reassigned.
  // The `|| 1` guards against a seed of 0, which would make every number 0.
  let state = Math.floor(Math.abs(seed)) % 2147483647 || 1;

  // We return an arrow function that "remembers" `state` between calls: a *closure*.
  return () => {
    state = (state * 16807) % 2147483647;
    return state / 2147483647;
  };
}
