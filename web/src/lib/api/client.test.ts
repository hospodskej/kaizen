// client.test.ts: tests for the API client. Instead of a real backend, we pass a fake
// fetch function that returns a canned Response, so tests run offline and instantly.
import { describe, expect, it } from "vitest";
import { ApiError, createTask, deleteTask, getHealth, listTasks, sendCommand, updateTask } from "./client";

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

describe("sendCommand", () => {
  it("POSTs the input as JSON and returns the reply", async () => {
    let sent: RequestInit | undefined;
    const fetchImpl: typeof fetch = async (input, init) => {
      expect(String(input)).toBe("/api/v1/commands");
      sent = init;
      return Response.json({ kind: "output", lines: ["hi"] });
    };
    const reply = await sendCommand("help", fetchImpl);
    expect(reply).toEqual({ kind: "output", lines: ["hi"] });
    expect(sent?.method).toBe("POST");
    expect(JSON.parse(String(sent?.body))).toEqual({ input: "help" });
    expect(new Headers(sent?.headers).get("Content-Type")).toBe("application/json");
  });

  it("uses the backend's error message when it sends one", async () => {
    const fetchImpl: typeof fetch = async () =>
      Response.json({ error: "input must not be blank" }, { status: 400 });
    await expect(sendCommand(" ", fetchImpl)).rejects.toThrow("input must not be blank");
  });

  it("still throws ApiError when the error body isn't JSON", async () => {
    const fetchImpl: typeof fetch = async () => new Response("Bad Gateway", { status: 502 });
    const error = await sendCommand("help", fetchImpl).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(502);
  });
});

describe("planner requests", () => {
  /** A fake fetch that records each request and answers with `status` and `body`. */
  function recorder(status: number, body?: unknown) {
    const calls: { url: string; method?: string; body?: unknown }[] = [];
    const fetchImpl: typeof fetch = async (input, init) => {
      calls.push({ url: String(input), method: init?.method, body: init?.body && JSON.parse(String(init.body)) });
      return body === undefined ? new Response(null, { status }) : Response.json(body, { status });
    };
    return { calls, fetchImpl };
  }

  it("lists tasks from the wrapper object", async () => {
    const { fetchImpl } = recorder(200, { tasks: [{ id: "a", title: "x", done: false, createdAt: "" }] });
    expect((await listTasks(fetchImpl)).map((t) => t.title)).toEqual(["x"]);
  });

  it("creates, updates and deletes with the right method and URL", async () => {
    const created = recorder(201, { id: "0123456789abcdef", title: "Run", done: false, createdAt: "" });
    await createTask({ title: "Run" }, created.fetchImpl);
    expect(created.calls[0]).toEqual({ url: "/api/v1/tasks", method: "POST", body: { title: "Run" } });

    const updated = recorder(200, { id: "0123456789abcdef", title: "Run", done: true, createdAt: "" });
    await updateTask("0123456789abcdef", { done: true }, updated.fetchImpl);
    expect(updated.calls[0]).toEqual({ url: "/api/v1/tasks/0123456789abcdef", method: "PATCH", body: { done: true } });

    const deleted = recorder(204);
    await expect(deleteTask("0123456789abcdef", deleted.fetchImpl)).resolves.toBeUndefined();
    expect(deleted.calls[0]?.method).toBe("DELETE");
  });

  it("escapes ids in the URL", async () => {
    const { calls, fetchImpl } = recorder(204);
    await deleteTask("../health", fetchImpl);
    expect(calls[0]?.url).toBe("/api/v1/tasks/..%2Fhealth");
  });
});
