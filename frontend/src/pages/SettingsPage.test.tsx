import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { api } from "../api";
import { SettingsPage } from "./SettingsPage";
import type { AppSettings } from "../types";

const baseSettings: AppSettings = {
  judge_llm_model: "gpt-5.4-mini",
  analyze_llm_model: "gpt-5.5",
  pass_threshold: 3.5,
  judge_api_key_env: "OPENAI_API_KEY",
  llm_api_base: null,
  run_job_timeout: 3600,
  analyze_job_timeout: 3600,
  target_request_timeout: 120,
  analyze_concurrency: 4,
  system: {
    database_url: "sqlite:////data/ai_eval.db",
    redis_url: "redis://redis:6379/0",
    judge_api_key_configured: true,
  },
};

describe("SettingsPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "getSettings").mockResolvedValue({ ...baseSettings });
    vi.spyOn(api, "listModels").mockResolvedValue({
      default_judge_model: "gpt-5.4-mini",
      default_analysis_model: "gpt-5.5",
      models: ["gpt-5.4-mini", "gpt-5.5", "deepseek/deepseek-chat"],
    });
    vi.spyOn(api, "updateSettings").mockImplementation(async (body) => ({
      ...baseSettings,
      ...body,
      llm_api_base: body.llm_api_base !== undefined
        ? (body.llm_api_base || null)
        : baseSettings.llm_api_base,
      system: baseSettings.system,
    }));
  });

  it("renders all four configuration sections", async () => {
    render(<MemoryRouter><SettingsPage /></MemoryRouter>);
    await screen.findByText(/Workspace Settings/i);
    expect(screen.getByText(/^Defaults$/)).toBeInTheDocument();
    expect(screen.getByText(/^API Provider$/)).toBeInTheDocument();
    expect(screen.getByText(/^Job Limits$/)).toBeInTheDocument();
    expect(screen.getByText(/^System$/)).toBeInTheDocument();
  });

  it("populates form from getSettings", async () => {
    render(<MemoryRouter><SettingsPage /></MemoryRouter>);
    const judge = await screen.findByLabelText(/judge model/i) as HTMLSelectElement;
    expect(judge.value).toBe("gpt-5.4-mini");
    expect((screen.getByLabelText(/api key env var/i) as HTMLInputElement).value).toBe("OPENAI_API_KEY");
    expect((screen.getByLabelText(/run job timeout/i) as HTMLInputElement).value).toBe("3600");
  });

  it("Save is disabled until something changes", async () => {
    render(<MemoryRouter><SettingsPage /></MemoryRouter>);
    const save = await screen.findByRole("button", { name: /save changes/i });
    expect(save).toBeDisabled();

    const timeout = screen.getByLabelText(/run job timeout/i) as HTMLInputElement;
    await userEvent.clear(timeout);
    await userEvent.type(timeout, "7200");
    expect(save).toBeEnabled();
  });

  it("sends only the changed fields to updateSettings", async () => {
    render(<MemoryRouter><SettingsPage /></MemoryRouter>);
    await screen.findByLabelText(/judge model/i);

    const timeout = screen.getByLabelText(/run job timeout/i) as HTMLInputElement;
    await userEvent.clear(timeout);
    await userEvent.type(timeout, "7200");

    await userEvent.click(screen.getByRole("button", { name: /save changes/i }));

    await waitFor(() => expect(api.updateSettings).toHaveBeenCalled());
    const body = (api.updateSettings as any).mock.calls[0][0];
    expect(body).toEqual({ run_job_timeout: 7200 });
    expect(await screen.findByText(/settings saved/i)).toBeInTheDocument();
  });

  it("shows API key status from the system block", async () => {
    vi.spyOn(api, "getSettings").mockResolvedValue({
      ...baseSettings,
      system: { ...baseSettings.system, judge_api_key_configured: false },
    });
    render(<MemoryRouter><SettingsPage /></MemoryRouter>);
    expect(await screen.findByText(/not set/i)).toBeInTheDocument();
  });

  it("Reset restores the last-saved values", async () => {
    render(<MemoryRouter><SettingsPage /></MemoryRouter>);
    const timeout = await screen.findByLabelText(/run job timeout/i) as HTMLInputElement;
    await userEvent.clear(timeout);
    await userEvent.type(timeout, "1800");
    expect(timeout.value).toBe("1800");

    await userEvent.click(screen.getByRole("button", { name: /reset/i }));
    expect(timeout.value).toBe("3600");
    expect(screen.getByRole("button", { name: /save changes/i })).toBeDisabled();
  });

  it("persists analyze_concurrency", async () => {
    render(<MemoryRouter><SettingsPage /></MemoryRouter>);
    const concurrency = await screen.findByLabelText(/analyze concurrency/i) as HTMLInputElement;
    expect(concurrency.value).toBe("4");

    await userEvent.clear(concurrency);
    await userEvent.type(concurrency, "8");
    await userEvent.click(screen.getByRole("button", { name: /save changes/i }));

    await waitFor(() => expect(api.updateSettings).toHaveBeenCalled());
    expect((api.updateSettings as any).mock.calls[0][0]).toEqual({ analyze_concurrency: 8 });
  });

  it("surfaces server errors", async () => {
    vi.spyOn(api, "updateSettings").mockRejectedValue(new Error("422 invalid"));
    render(<MemoryRouter><SettingsPage /></MemoryRouter>);
    const timeout = await screen.findByLabelText(/run job timeout/i) as HTMLInputElement;
    await userEvent.clear(timeout);
    await userEvent.type(timeout, "7200");
    await userEvent.click(screen.getByRole("button", { name: /save changes/i }));
    expect(await screen.findByText(/422 invalid/i)).toBeInTheDocument();
  });
});
