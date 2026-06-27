import { describe, it, expect, vi } from "vitest";
import { api } from "./api";
function mockFetch(body: unknown, ok = true) {
  return vi.fn().mockResolvedValue({ ok, status: ok ? 200 : 500, json: async () => body, text: async () => "" });
}
it("createRepo POSTs body to /api/repos", async () => {
  const f = mockFetch({ id: 1, clone_status: "pending" }); vi.stubGlobal("fetch", f);
  const out = await api.createRepo({ name: "my-app", git_url: "file:///x", branch: "main", log_source: { type: "none" } });
  expect(out.clone_status).toBe("pending");
  const [url, init] = f.mock.calls[0]; expect(url).toBe("/api/repos"); expect(init.method).toBe("POST");
});
it("analyzeRun POSTs to /api/runs/:id/analyze", async () => {
  const f = mockFetch({ analysis_status: "pending" }); vi.stubGlobal("fetch", f);
  await api.analyzeRun(7); expect(f.mock.calls[0][0]).toBe("/api/runs/7/analyze");
});
