// camera.ts: which way the network is turned, frame by frame.
//
// Two angles describe it (see project() in network.ts):
//   spin  turning around the vertical axis, like a globe on its stand
//   tilt  leaning towards you, so you see the sphere slightly from above
// When idle, the spin turns steadily and the tilt wobbles gently. When a segment is
// opened, the camera turns the network until that segment's node faces you, front and
// centre, and holds it there; going home, it eases back into the idle motion.

const TAU = Math.PI * 2; // a full circle in radians

/** A node to turn to: the one pointing most nearly in `direction`, marked `label`. */
export interface Focus {
  direction: readonly [number, number, number];
  label: string;
}

/** A pair of rotation angles, in radians. */
export interface Orientation {
  spin: number;
  tilt: number;
}

/** Seconds for one full idle turn, unless the camera is told otherwise. */
export const DEFAULT_TURN_SECONDS = 60;

/** How long turning to a node (or back to idle) takes, in seconds. */
export const TURN_DURATION = 1.6;

/** The idle tilt at time t: slightly from above, wobbling gently. */
export function idleTilt(t: number): number {
  return 0.32 + Math.sin(t * 0.17) * 0.1;
}

/**
 * The orientation that brings a point (a node's x, y, z) to the front centre of the
 * screen. It undoes project()'s two rotations: first spin until the point is straight
 * ahead horizontally (Math.atan2 gives the angle of a direction), then tilt until it's
 * level with the centre.
 */
export function facing(point: { x: number; y: number; z: number }): Orientation {
  const spin = Math.atan2(point.x, point.z);
  const ahead = Math.hypot(point.x, point.z); // how far in front it is after the spin
  return { spin, tilt: Math.atan2(point.y, ahead) };
}

/**
 * How far to spin forward (in the idle direction) to get from angle `from` to angle `to`:
 * always positive, so the network never jerks backwards. Short hops are made into a
 * proper turn (plus one full circle), so opening a segment always *spins*.
 */
export function forwardTurn(from: number, to: number): number {
  // `%` can return negative numbers in JavaScript; adding TAU and taking % again keeps
  // the result in 0..TAU.
  const delta = (((to - from) % TAU) + TAU) % TAU;
  return delta < Math.PI / 2 ? delta + TAU : delta;
}

/** Starts slowly, speeds up, slows down at the end: a natural-looking motion. */
export function easeInOut(p: number): number {
  return p < 0.5 ? 4 * p * p * p : 1 - (-2 * p + 2) ** 3 / 2; // ** = "to the power of"
}

// A turn in progress: where it started, how far it goes, when it started.
interface Turn {
  start: number;
  duration: number;
  fromSpin: number;
  spinBy: number;
  fromTilt: number;
}

export class Camera {
  spin = 0;
  tilt = idleTilt(0);
  private target: Orientation | null = null; // null = idle
  private turn: Turn | null = null; // null = not turning

  constructor(private readonly turnSeconds = DEFAULT_TURN_SECONDS) {}

  /** True while turning to a node or back to idle. */
  get turning(): boolean {
    return this.turn !== null;
  }

  /** True when holding a node at the front (turned and settled). */
  get focused(): boolean {
    return this.target !== null && this.turn === null;
  }

  /**
   * Turn to face `target` (an orientation from facing()), or back to idle with null.
   * `now` is the current time in seconds; `duration` 0 jumps straight there.
   */
  focus(target: Orientation | null, now: number, duration = TURN_DURATION): void {
    this.target = target;
    this.turn = {
      start: now,
      duration,
      fromSpin: this.spin,
      // To a node: spin forward to its angle. Back to idle: don't spin extra; the idle
      // rotation simply resumes.
      spinBy: target ? forwardTurn(this.spin, target.spin) : 0,
      fromTilt: this.tilt,
    };
    if (duration <= 0) this.update(now, 0);
  }

  /** Advance to time `t` (seconds); `dt` is the time since the last update. */
  update(t: number, dt: number): void {
    const goalTilt = this.target ? this.target.tilt : idleTilt(t);
    if (this.turn) {
      const { start, duration, fromSpin, spinBy, fromTilt } = this.turn;
      const p = duration > 0 ? Math.min(1, (t - start) / duration) : 1;
      const e = easeInOut(p);
      this.spin = fromSpin + spinBy * e;
      this.tilt = fromTilt + (goalTilt - fromTilt) * e;
      if (p >= 1) this.turn = null;
      return;
    }
    if (this.target) {
      this.tilt = this.target.tilt; // hold the node in place
      return;
    }
    this.spin += (dt / this.turnSeconds) * TAU; // idle: one full turn every turnSeconds
    this.tilt = goalTilt;
  }
}
