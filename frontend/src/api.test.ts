import { describe, it, expect, vi, beforeEach } from "vitest";
import { api } from "./api";

function mockFetchOnce(body: unknown, ok = true) {
  return vi.fn().mockResolvedValue({ ok, status: ok ? 200 : 500,
    json: async () => body, text: async () => JSON.stringify(body) });
}

describe("api", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
  });

  it("getRun parses JSON", async () => {
    vi.stubGlobal("fetch", mockFetchOnce({ id: 1, status: "done", summary: {} }));
    const run = await api.getRun(1);
    expect(run.status).toBe("done");
    expect(fetch).toHaveBeenCalledWith("/api/runs/1", expect.objectContaining({ credentials: "same-origin" }));
  });

  it("createRun POSTs JSON body", async () => {
    const f = mockFetchOnce({ run_id: 7, status: "pending" });
    vi.stubGlobal("fetch", f);
    const out = await api.createRun({ eval_set_id: 1, target_config_id: 2, judge: { provider_model: "openai/gpt-4o" } });
    expect(out.run_id).toBe(7);
    const [url, init] = f.mock.calls[0];
    expect(url).toBe("/api/runs");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body).judge.provider_model).toBe("openai/gpt-4o");
  });

  it("uploadEvalSet posts multipart to /api/eval-sets with description", async () => {
    const f = mockFetchOnce({ id: 1, name: "s", case_count: 3 });
    vi.stubGlobal("fetch", f);
    const file = new File(["question\nhi\n"], "e.csv", { type: "text/csv" });
    const out = await api.uploadEvalSet("s", file, "QA benchmark");
    expect(out.case_count).toBe(3);
    const [url, init] = f.mock.calls[0];
    expect(url).toBe("/api/eval-sets");
    expect(init.method).toBe("POST");
    expect(init.body).toBeInstanceOf(FormData);
    expect(init.body.get("description")).toBe("QA benchmark");
  });

  it("createManualEvalSet POSTs manual entries as JSON", async () => {
    const f = mockFetchOnce({ id: 9, name: "manual-set", case_count: 2 });
    vi.stubGlobal("fetch", f);

    const out = await api.createManualEvalSet("manual-set", [
      { input_prompt: "What is your refund policy?", expected_output: "Mention 30 days." },
      { input_prompt: "Do you support SSO?", expected_output: "Confirm SSO support." },
    ]);

    expect(out.case_count).toBe(2);
    const [url, init] = f.mock.calls[0];
    expect(url).toBe("/api/eval-sets/manual");
    expect(init.method).toBe("POST");
    expect((init.headers as Headers).get("content-type")).toBe("application/json");
    expect(JSON.parse(init.body)).toEqual({
      name: "manual-set",
      entries: [
        { input_prompt: "What is your refund policy?", expected_output: "Mention 30 days." },
        { input_prompt: "Do you support SSO?", expected_output: "Confirm SSO support." },
      ],
    });
  });

  it("throws on non-ok response", async () => {
    vi.stubGlobal("fetch", mockFetchOnce({ detail: "bad" }, false));
    await expect(api.getRun(1)).rejects.toThrow();
  });

  it("cancelRun POSTs to cancel endpoint", async () => {
    const f = mockFetchOnce({ run_id: 3, status: "cancelled" });
    vi.stubGlobal("fetch", f);
    const out = await api.cancelRun(3);
    expect(out.status).toBe("cancelled");
    const [url, init] = f.mock.calls[0];
    expect(url).toBe("/api/runs/3/cancel");
    expect(init.method).toBe("POST");
  });

  it("rerunRun POSTs to rerun endpoint", async () => {
    const f = mockFetchOnce({ run_id: 11, status: "pending" });
    vi.stubGlobal("fetch", f);
    const out = await api.rerunRun(10);
    expect(out.run_id).toBe(11);
    const [url] = f.mock.calls[0];
    expect(url).toBe("/api/runs/10/rerun");
  });

  it("login posts username and password with same-origin credentials", async () => {
    const f = mockFetchOnce({ auth_enabled: true, user: { id: 1, username: "admin", is_admin: true } });
    vi.stubGlobal("fetch", f);

    const status = await api.login("admin", "secret-password");

    const [url, init] = f.mock.calls[0];
    expect(status.user?.username).toBe("admin");
    expect(url).toBe("/api/auth/login");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("same-origin");
    expect((init.headers as Headers).get("content-type")).toBe("application/json");
    expect(JSON.parse(init.body)).toEqual({ username: "admin", password: "secret-password" });
  });

  it("emits event on 401", async () => {
    const f = mockFetchOnce({ detail: "Unauthorized" }, false);
    f.mockResolvedValueOnce({ ok: false, status: 401, json: async () => ({ detail: "Unauthorized" }), text: async () => "Unauthorized" });
    vi.stubGlobal("fetch", f);
    const listener = vi.fn();
    window.addEventListener("ai-eval-auth-invalid", listener);

    await expect(api.getRun(1)).rejects.toThrow("401");

    expect(listener).toHaveBeenCalled();
    window.removeEventListener("ai-eval-auth-invalid", listener);
  });

  it("fetches report blobs with same-origin credentials", async () => {
    const blob = new Blob(["{}"], { type: "application/json" });
    const f = vi.fn().mockResolvedValue({ ok: true, status: 200, blob: async () => blob, text: async () => "" });
    vi.stubGlobal("fetch", f);

    await expect(api.getReportBlob(3, "json")).resolves.toBe(blob);

    const [url, init] = f.mock.calls[0];
    expect(url).toBe("/api/runs/3/report?format=json");
    expect(init.credentials).toBe("same-origin");
  });
});
