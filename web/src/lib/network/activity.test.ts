// activity.test.ts: unit tests for activity.ts. A seeded random generator makes every
// run behave the same, so the tests are repeatable.
import { describe, expect, it } from "vitest";
import { Activity, type ActivityOptions } from "./activity";
import { createNetwork } from "./network";
import { createRandom } from "./random";

// Partial<T> makes every field of T optional: callers override only what they care about.
function setup(overrides: Partial<ActivityOptions> = {}) {
  const network = createNetwork({ nodeCount: 40, linksPerNode: 3, seed: 7 });
  const activity = new Activity(network, {
    signalSeconds: 1,
    cascadeChance: 0,
    maxSignals: 10,
    chargeDecay: 2,
    random: createRandom(99),
    ...overrides,
  });
  return { network, activity };
}

describe("Activity", () => {
  it("sends a signal to a neighbour of the source", () => {
    const { network, activity } = setup();
    activity.fire(5, 0);
    const [signal] = activity.signals;
    expect(signal?.from).toBe(5);
    expect(network.nodes[5]?.links).toContain(signal?.to);
  });

  it("charges the target when the signal arrives, then fades", () => {
    const { network, activity } = setup();
    activity.fire(5, 0);
    const to = activity.signals[0]?.to ?? -1;
    activity.step(0.5, 0.5);
    expect(activity.signals).toHaveLength(1);
    expect(activity.progress(activity.signals[0]!, 0.5)).toBeCloseTo(0.5);
    activity.step(1, 0);
    expect(activity.signals).toHaveLength(0);
    expect(network.nodes[to]?.charge).toBe(1);
    activity.step(1.25, 0.25);
    expect(network.nodes[to]?.charge).toBeCloseTo(0.5);
    activity.step(2, 1);
    expect(network.nodes[to]?.charge).toBe(0);
  });

  it("cascades onward when the dice say so", () => {
    const { activity } = setup({ cascadeChance: 1 });
    activity.fire(5, 0);
    const first = activity.signals[0];
    activity.step(1, 0);
    expect(activity.signals).toHaveLength(1);
    expect(activity.signals[0]?.from).toBe(first?.to);
  });

  it("never exceeds the signal cap", () => {
    const { activity } = setup({ maxSignals: 3 });
    for (let i = 0; i < 10; i++) activity.spark(0);
    expect(activity.signals).toHaveLength(3);
  });
});
