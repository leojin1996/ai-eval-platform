import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { api } from "./api";
import { App } from "./App";

const monitoringPayload = {
  range_days: 7,
  group_by: "target",
  summary: {
    run_count: 2,
    case_count: 3,
    active_runs: 1,
    error_count: 1,
    error_rate: 1 / 3,
    avg_pass_rate: 0.5,
    avg_score: 3.25,
    latency_p95_ms: 320,
    target_prompt_tokens: 18,
    target_completion_tokens: 7,
    target_tokens_total: 25,
    input_tokens_total: 18,
    output_tokens_total: 7,
    llm_call_count: 3,
    tools_called_total: 3,
  },
  series: [
    {
      bucket: "2026-06-24",
      run_count: 2,
      case_count: 3,
      active_runs: 1,
      error_count: 1,
      error_rate: 1 / 3,
      avg_pass_rate: 0.5,
      avg_score: 3.25,
      latency_p95_ms: 320,
      target_prompt_tokens: 18,
      target_completion_tokens: 7,
      target_tokens_total: 25,
      input_tokens_total: 18,
      output_tokens_total: 7,
      llm_call_count: 3,
      tools_called_total: 3,
    },
  ],
  groups: [
    {
      key: "1",
      label: "production-api",
      run_count: 2,
      case_count: 3,
      error_rate: 1 / 3,
      avg_pass_rate: 0.5,
      latency_p95_ms: 320,
      target_tokens_total: 25,
      llm_call_count: 3,
      tools_called_total: 3,
    },
  ],
};

describe("App", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.history.pushState({}, "", "/");
    vi.spyOn(api, "me").mockResolvedValue({ auth_enabled: true, user: { id: 1, username: "admin", is_admin: true } });
    vi.spyOn(api, "listRuns").mockResolvedValue([]);
    vi.spyOn(api, "getMonitoring").mockResolvedValue(monitoringPayload);
  });

  it("shows a login page until username and password succeed", async () => {
    vi.spyOn(api, "me").mockResolvedValue({ auth_enabled: true, user: null });
    vi.spyOn(api, "login").mockResolvedValue({ auth_enabled: true, user: { id: 1, username: "admin", is_admin: true } });
    const user = userEvent.setup();

    render(<App />);

    expect(await screen.findByRole("heading", { name: /sign in/i })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /monitoring/i })).not.toBeInTheDocument();

    await user.type(screen.getByLabelText(/username/i), "admin");
    await user.type(screen.getByLabelText(/password/i), "secret-password");
    await user.click(screen.getByRole("button", { name: /continue/i }));

    expect(api.login).toHaveBeenCalledWith("admin", "secret-password");
    expect(await screen.findByRole("link", { name: /monitoring/i })).toBeInTheDocument();
  });

  it("enters the app when the backend has auth disabled", async () => {
    vi.spyOn(api, "me").mockResolvedValue({ auth_enabled: false, user: null });

    render(<App />);

    expect(await screen.findByRole("link", { name: /monitoring/i })).toBeInTheDocument();
  });

  it("renders nav links", async () => {
    render(<App />);
    expect(await screen.findByRole("link", { name: /monitoring/i })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: /datasets/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /endpoints/i })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /start evaluation/i }).length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: /users/i })).toBeInTheDocument();
  });

  it("hides Users navigation for non-admins", async () => {
    vi.spyOn(api, "me").mockResolvedValue({ auth_enabled: true, user: { id: 2, username: "analyst", is_admin: false } });

    render(<App />);

    expect(await screen.findByRole("link", { name: /monitoring/i })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /users/i })).not.toBeInTheDocument();
  });

  it("renders the datasets page from the /datasets route", async () => {
    window.history.pushState({}, "", "/datasets");
    vi.spyOn(api, "listEvalSets").mockResolvedValue([]);

    render(<App />);

    expect(await screen.findByText("Add New Dataset")).toBeInTheDocument();
  });

  it("renders monitoring metrics from the /monitoring route", async () => {
    window.history.pushState({}, "", "/monitoring");

    render(<App />);

    expect(await screen.findByText("Monitoring")).toBeInTheDocument();
    expect(screen.getByText("production-api")).toBeInTheDocument();
    expect(screen.getAllByText("LLM Calls").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Input Tokens").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Output Tokens").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Tools Called").length).toBeGreaterThan(0);
    expect(screen.getAllByText("25").length).toBeGreaterThan(0);
    expect(screen.getAllByText("18").length).toBeGreaterThan(0);
    expect(screen.getAllByText("7").length).toBeGreaterThan(0);
    expect(screen.getAllByText("3").length).toBeGreaterThan(0);
    expect(screen.getAllByText("320 ms").length).toBeGreaterThan(0);
    expect(screen.getAllByText("50%").length).toBeGreaterThan(0);
  });
});
