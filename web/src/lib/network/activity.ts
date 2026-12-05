// activity.ts: signals travelling along the network's links.
//
// A signal leaves one node and reaches a neighbour after `signalSeconds`. On arrival the
// target node lights up ("charge") and may fire a new signal onward, so activity ripples
// through the mesh like a chain reaction.

// `import type` imports only types: they are erased from the JavaScript output.
import type { Network } from "./network";
import type { Random } from "./random";

export interface Signal {
  from: number;
  to: number;
  /** Time (seconds) the signal left `from`. */
  born: number;
}

export interface ActivityOptions {
  /** How long a signal takes to cross one link. */
  signalSeconds: number;
  /** Chance (0..1) an arriving signal fires onward to a neighbour. */
  cascadeChance: number;
  /** Upper bound on signals in flight, so cascades can't run away. */
  maxSignals: number;
  /** How fast a node's charge fades, per second. */
  chargeDecay: number;
  /** Source of randomness; tests pass a seeded one to get predictable results. */
  random: Random;
}

/**
 * A `class` bundles data (fields) with the functions that work on it (methods).
 * Create one with `new Activity(network, options)`.
 */
export class Activity {
  // `readonly`: the array itself can't be replaced, but we can add and remove signals.
  readonly signals: Signal[] = [];

  // "Parameter properties": writing `private readonly network` in the constructor's
  // parameter list declares a field and stores the argument in it, in one step.
  constructor(
    private readonly network: Network,
    private readonly options: ActivityOptions,
  ) {}

  /** Start a signal from a random node. */
  spark(now: number): void {
    const from = Math.floor(this.options.random() * this.network.nodes.length);
    this.fire(from, now);
  }

  /** Send a signal from node `from` to one of its neighbours. */
  fire(from: number, now: number): void {
    // `??` (nullish coalescing) uses [] when the left side is null or undefined.
    const links = this.network.nodes[from]?.links ?? [];
    if (links.length === 0 || this.signals.length >= this.options.maxSignals) return;
    const to = links[Math.floor(this.options.random() * links.length)];
    if (to !== undefined) this.signals.push({ from, to, born: now });
  }

  /** How far along its link a signal is, from 0 (just left) to 1 (arrived). */
  progress(signal: Signal, now: number): number {
    return Math.min(1, Math.max(0, (now - signal.born) / this.options.signalSeconds));
  }

  /**
   * Advance time: deliver arrived signals (charging the target, maybe cascading) and fade
   * every node's charge. `dt` is the seconds since the last step. `cascade = true` is a
   * default value used when the caller leaves the argument out.
   */
  step(now: number, dt: number, cascade = true): void {
    // Loop backwards so removing items (splice) doesn't skip the next one.
    for (let k = this.signals.length - 1; k >= 0; k--) {
      const signal = this.signals[k];
      if (!signal || this.progress(signal, now) < 1) continue;
      this.signals.splice(k, 1);
      const target = this.network.nodes[signal.to];
      if (target) target.charge = 1;
      if (cascade && this.options.random() < this.options.cascadeChance) {
        this.fire(signal.to, now);
      }
    }
    const fade = dt * this.options.chargeDecay;
    for (const node of this.network.nodes) node.charge = Math.max(0, node.charge - fade);
  }
}
