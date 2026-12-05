// client.test.ts: tests for the API client. Instead of a real backend, we pass a fake
// fetch function that returns a canned Response, so tests run offline and instantly.
import { describe, expect, it } from "vitest";
import { ApiError, getHealth } from "./client";

function fakeFetch(status: number, body: unknown): typeof fetch {
  return async (input) => {
    expect(String(input)).toBe("/api/v1/health");
    return new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  };
}

describe("getHealth", () => {
  it("returns the typed health object", async () => {
    const health = await getHealth(
      fakeFetch(200, { status: "ok", service: "backend", version: "0.1.0", dependencies: { ml: "ok" } }),
    );
    expect(health.status).toBe("ok");
    expect(health.dependencies["ml"]).toBe("ok");
  });

  it("throws ApiError on an error status", async () => {
    await expect(getHealth(fakeFetch(503, {}))).rejects.toBeInstanceOf(ApiError);
  });
});
