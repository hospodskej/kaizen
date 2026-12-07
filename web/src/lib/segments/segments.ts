// segments.ts: the parts of Kaizen you can open from the command line ("segments").
//
// Each segment owns one node of the network: when you open it, the network turns that
// node to the front and the segment's panels pop out of it. Adding a segment means adding
// an entry here (plus its panels and a command).

import type { Focus } from "../network/camera";

// The segments' ids, as a *union of string literals*: SegmentId can only be one of these
// exact strings, and TypeScript checks every use. Add new segments' ids here, e.g.
//   export type SegmentId = "notes" | "health";
//
// There are none right now: the planner was the first, and was set aside (commit 76fc657
// is the last one with it). `never` is the empty union, "no value at all", so until a
// segment exists, the code that opens one type-checks but can never run.
export type SegmentId = never;

export interface Segment extends Focus {
  id: SegmentId;
  /** One line for `help`. */
  description: string;
  /** What the command line says when it opens. */
  greeting: string;
}

/**
 * Every segment. `direction` picks the segment's node (see nodeToward in network.ts):
 * segments should point different ways so their nodes are spread around the sphere.
 */
export const SEGMENTS: Record<SegmentId, Segment> = {
  // An entry looks like this (direction: see above; label: shown next to the node):
  //   notes: {
  //     id: "notes",
  //     label: "NOTES",
  //     direction: [0.75, -0.15, 0.6],
  //     description: "open your notes",
  //     greeting: "notes open. Type home to close them.",
  //   },
};

/**
 * Whether `name` is a segment's id. The return type `name is SegmentId` is a *type
 * predicate*: after `if (isSegmentId(x))`, TypeScript treats x as a SegmentId.
 */
export function isSegmentId(name: string): name is SegmentId {
  return Object.hasOwn(SEGMENTS, name);
}
