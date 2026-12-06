// camera.test.ts: unit tests for camera.ts, run with `npm test`.
import { describe, expect, it } from "vitest";
import { Camera, easeInOut, facing, forwardTurn, idleTilt } from "./camera";
import { createNetwork, project } from "./network";

const TAU = Math.PI * 2;

describe("facing", () => {
  it("brings a node to the front centre of the screen", () => {
    const network = createNetwork({ nodeCount: 60, linksPerNode: 3, seed: 5 });
    const view = { width: 800, height: 800, radius: 300 };
    for (const index of [0, 17, 42]) {
      const node = network.nodes[index]!; // `!`: we know this index exists
      const frame = project(network, facing(node), 0, view);
      // At t = 0 the network doesn't bob, so "front centre" is exactly the frame centre.
      expect(node.screen.x).toBeCloseTo(frame.cx, 6);
      expect(node.screen.y).toBeCloseTo(frame.cy, 6);
      // And it's on the near side (depth > 0.5 = in front of the middle).
      expect(node.screen.depth).toBeGreaterThan(0.5);
    }
  });
});

describe("forwardTurn", () => {
  it("always turns forward", () => {
    expect(forwardTurn(1, 3)).toBeCloseTo(2);
    expect(forwardTurn(3, 1)).toBeCloseTo(TAU - 2); // the long way round, not backwards
  });

  it("makes short hops a full extra turn, so opening always spins", () => {
    expect(forwardTurn(1, 1.2)).toBeCloseTo(0.2 + TAU);
    expect(forwardTurn(5, 5)).toBeCloseTo(TAU);
  });
});

describe("easeInOut", () => {
  it("goes from 0 to 1 smoothly", () => {
    expect(easeInOut(0)).toBe(0);
    expect(easeInOut(0.5)).toBeCloseTo(0.5);
    expect(easeInOut(1)).toBe(1);
    expect(easeInOut(0.1)).toBeLessThan(0.1); // slow start
  });
});

describe("Camera", () => {
  it("spins steadily when idle", () => {
    const camera = new Camera(60);
    camera.update(1, 15); // 15 seconds of a 60-second turn
    expect(camera.spin).toBeCloseTo(TAU / 4);
    expect(camera.tilt).toBeCloseTo(idleTilt(1));
  });

  it("turns to a target, then holds it", () => {
    const camera = new Camera(60);
    const target = { spin: 2, tilt: -0.2 };
    camera.focus(target, 10, 1.6);
    expect(camera.turning).toBe(true);

    camera.update(10.8, 0.8); // halfway through the turn
    expect(camera.focused).toBe(false);

    // Done. (Just past the end, like a real frame: in floating point 11.6 - 10 is
    // 1.5999999999999996, a hair short of the 1.6 s turn.)
    camera.update(11.65, 0.85);
    expect(camera.focused).toBe(true);
    // Same direction as the target (the spin may include whole extra turns).
    expect(Math.cos(camera.spin - target.spin)).toBeCloseTo(1);
    expect(camera.tilt).toBeCloseTo(-0.2);

    camera.update(20, 8.4); // time passes: it stays put
    expect(Math.cos(camera.spin - target.spin)).toBeCloseTo(1);
  });

  it("eases back to idle, then spins again", () => {
    const camera = new Camera(60);
    camera.focus({ spin: 2, tilt: -0.2 }, 0, 0); // duration 0: jump straight there
    const held = camera.spin;
    camera.focus(null, 5, 1);
    camera.update(6, 1);
    expect(camera.focused).toBe(false);
    expect(camera.turning).toBe(false);
    expect(camera.spin).toBeCloseTo(held); // no extra spin going home
    expect(camera.tilt).toBeCloseTo(idleTilt(6));
    camera.update(7, 1);
    expect(camera.spin).toBeGreaterThan(held); // the idle turn resumed
  });
});
