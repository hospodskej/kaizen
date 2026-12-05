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
  /** Chance an arriving signal fires onward to a neighbour. */
  cascadeChance: number;
  /** Upper bound on signals in flight, so cascades can't run away. */
  maxSignals: number;
  /** How fast a node's charge fades, per second. */
  chargeDecay: number;
  random: Random;
}

/** Signals travelling through the network, and the charge they leave on arrival. */
export class Activity {
  readonly signals: Signal[] = [];

  constructor(
    private readonly network: Network,
    private readonly options: ActivityOptions,
  ) {}

  /** Start a signal from a random node. */
  spark(now: number): void {
    const from = Math.floor(this.options.random() * this.network.nodes.length);
    this.fire(from, now);
  }

  /** Send a signal from `from` to one of its neighbours. */
  fire(from: number, now: number): void {
    const links = this.network.nodes[from]?.links ?? [];
    if (links.length === 0 || this.signals.length >= this.options.maxSignals) return;
    const to = links[Math.floor(this.options.random() * links.length)];
    if (to !== undefined) this.signals.push({ from, to, born: now });
  }

  /** 0..1 along the link for a signal in flight. */
  progress(signal: Signal, now: number): number {
    return Math.min(1, Math.max(0, (now - signal.born) / this.options.signalSeconds));
  }

  /** Deliver arrived signals (charging nodes, maybe cascading) and fade charges. */
  step(now: number, dt: number, cascade = true): void {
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
