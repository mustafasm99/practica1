import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, api, query } from "./api";

function respond(status: number, body?: unknown) {
  const fetch = vi.fn().mockResolvedValue(new Response(body === undefined ? null : JSON.stringify(body), { status }));
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

afterEach(() => vi.unstubAllGlobals());

describe("api", () => {
  it("sends JSON to /api/v1 with the session cookie and returns the body", async () => {
    const fetch = respond(201, { id: 7 });
    await expect(api("/tickets", { method: "POST", body: { subject: "Printer" } })).resolves.toEqual({ id: 7 });
    expect(fetch).toHaveBeenCalledWith("/api/v1/tickets", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: '{"subject":"Printer"}',
    });
  });

  it("returns nothing for 204", async () => {
    respond(204);
    await expect(api("/auth/sign-out", { method: "POST" })).resolves.toBeUndefined();
  });

  it("turns the API's error body into an ApiError with its code", async () => {
    respond(404, { detail: { code: "ticket_not_found", message: "Ticket not found" } });
    const error = await api("/tickets/9").catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 404, code: "ticket_not_found", message: "Ticket not found" });
  });

  it("maps validation errors to their fields", async () => {
    respond(422, {
      detail: [
        { loc: ["body", "email"], msg: "value is not a valid email address", type: "value_error" },
        { loc: ["body", "company_name"], msg: "Value error, This field is required" },
      ],
    });
    const error = (await api("/auth/sign-up", { method: "POST", body: {} }).catch((e) => e)) as ApiError;
    expect(error.code).toBe("validation_error");
    expect(error.fields).toEqual({ email: "value is not a valid email address", company_name: "This field is required" });
  });

  it("explains a network failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(api("/auth/me")).rejects.toMatchObject({ status: 0, code: "network_error" });
  });

  it("handles a server error without a JSON body", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("Bad Gateway", { status: 502 })));
    await expect(api("/auth/me")).rejects.toMatchObject({ status: 502, code: "http_error" });
  });
});

describe("query", () => {
  it("keeps only values that are set", () => {
    expect(query({ status: "open", priority: "", mine: undefined, assignee_id: null, page: 2, unread: true })).toBe("?status=open&page=2&unread=true");
  });

  it("is empty when nothing is set", () => {
    expect(query({ status: "" })).toBe("");
  });
});
