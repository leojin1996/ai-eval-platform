import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { api } from "../api";
import { NewRunPage } from "./NewRunPage";

// vi.hoisted: the mock factory is hoisted above imports, so `navigate` must be too.
const { navigate } = vi.hoisted(() => ({ navigate: vi.fn() }));
vi.mock("react-router-dom", async (orig) => ({ ...(await orig() as object), useNavigate: () => navigate }));

beforeEach(() => {
  navigate.mockReset();
  vi.spyOn(api, "listEvalSets").mockResolvedValue([{ id: 1, name: "set-a", case_count: 3 }]);
  vi.spyOn(api, "listTargets").mockResolvedValue([{ id: 2, name: "my-app", base_url: "x", endpoint_path: "/c" }]);
  vi.spyOn(api, "listRepos").mockResolvedValue([]);
  vi.spyOn(api, "listModels").mockResolvedValue({
    default_judge_model: "gpt-5.4-mini",
    default_analysis_model: "gpt-5.5",
    models: ["gpt-5.4-mini", "gpt-5.5", "deepseek/deepseek-chat", "openai/gpt-4.1"],
  });
  vi.spyOn(api, "createRun").mockResolvedValue({ run_id: 9, status: "pending" });
});

it("renders page header and section labels", async () => {
  render(<MemoryRouter><NewRunPage /></MemoryRouter>);
  expect(screen.getByText(/start new evaluation/i)).toBeInTheDocument();
  expect(screen.getByText(/core configuration/i)).toBeInTheDocument();
  await screen.findByText(/judge settings/i);
  expect(screen.getByText(/analyze settings/i)).toBeInTheDocument();
  expect(screen.getByText(/run parameters/i)).toBeInTheDocument();
});

it("defaults models from the server and lets the user pick from the dropdowns", async () => {
  render(<MemoryRouter><NewRunPage /></MemoryRouter>);
  // Wait for selects to populate
  await screen.findByText(/set-a/);

  const judgeSelect = await screen.findByLabelText(/judge model/i) as HTMLSelectElement;
  const judgePromptInput = screen.getByLabelText(/judge prompt/i);
  const analysisSelect = screen.getByLabelText(/analysis model/i) as HTMLSelectElement;
  const analysisPromptInput = screen.getByLabelText(/analysis prompt/i);

  // Defaults come from the server catalog.
  expect(judgeSelect.value).toBe("gpt-5.4-mini");
  expect(analysisSelect.value).toBe("gpt-5.5");

  await userEvent.selectOptions(judgeSelect, "deepseek/deepseek-chat");
  await userEvent.type(judgePromptInput, "Penalize invented policies.");
  await userEvent.selectOptions(analysisSelect, "openai/gpt-4.1");
  await userEvent.type(analysisPromptInput, "Focus on timeout root causes.");

  await userEvent.click(screen.getByRole("button", { name: /launch run/i }));

  const body = (api.createRun as any).mock.calls[0][0];
  expect(body.eval_set_id).toBe(1);
  expect(body.target_config_id).toBe(2);
  expect(body.judge.provider_model).toBe("deepseek/deepseek-chat");
  // API key env var is no longer sent from the client; it's resolved server-side.
  expect(body.judge.api_key_env).toBeUndefined();
  expect(body.judge.instructions).toContain("Penalize invented policies.");
  expect(body.judge.instructions).toMatch(/Write all rationale and overall_rationale in English/i);
  expect(body.analysis_model).toBe("openai/gpt-4.1");
  expect(body.analysis_prompt).toContain("Focus on timeout root causes.");
  expect(body.analysis_locale).toBe("en");
  expect(body.analysis_prompt).toMatch(/Write root_cause/i);
  expect(navigate).toHaveBeenCalledWith("/runs/9");
});

it("shows error when no eval set or target selected", async () => {
  // Override to return empty lists so nothing is auto-selected
  vi.spyOn(api, "listEvalSets").mockResolvedValue([]);
  vi.spyOn(api, "listTargets").mockResolvedValue([]);

  render(<MemoryRouter><NewRunPage /></MemoryRouter>);
  await userEvent.click(screen.getByRole("button", { name: /launch run/i }));

  expect(screen.getByText(/pick an eval set and a target/i)).toBeInTheDocument();
  expect(api.createRun).not.toHaveBeenCalled();
});

it("includes repo_id and auto_analyze in createRun body when repo selected", async () => {
  vi.spyOn(api, "listRepos").mockResolvedValue([
    { id: 5, git_url: "file:///x", clone_status: "ready", name: "myrepo" } as any,
  ]);

  render(<MemoryRouter><NewRunPage /></MemoryRouter>);
  // Wait for selects to populate
  await screen.findByText(/set-a/);

  // Select the repo by value using getByLabelText to scope to the Repo select
  const repoSelect = screen.getByLabelText(/^repo$/i);
  await userEvent.selectOptions(repoSelect, "5");

  // auto-analyze defaults to checked — leave it as-is
  await userEvent.click(screen.getByRole("button", { name: /launch run/i }));

  const body = (api.createRun as any).mock.calls[0][0];
  expect(body.repo_id).toBe(5);
  expect(body.auto_analyze).toBe(true);
});

it("cancel navigates back to runs list", async () => {
  render(<MemoryRouter><NewRunPage /></MemoryRouter>);

  await userEvent.click(screen.getByRole("button", { name: /cancel/i }));

  expect(navigate).toHaveBeenCalledWith("/");
});

it("creates only one run when Launch Run is clicked twice quickly", async () => {
  let resolveCreate: ((value: { run_id: number; status: string }) => void) | undefined;
  vi.spyOn(api, "createRun").mockImplementation(
    () =>
      new Promise((resolve) => {
        resolveCreate = resolve;
      }),
  );

  render(<MemoryRouter><NewRunPage /></MemoryRouter>);
  await screen.findByText(/set-a/);

  const launchButton = screen.getByRole("button", { name: /launch run/i });
  await userEvent.click(launchButton);
  await userEvent.click(launchButton);

  expect(api.createRun).toHaveBeenCalledTimes(1);
  expect(launchButton).toBeDisabled();

  resolveCreate?.({ run_id: 9, status: "pending" });
  await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith("/runs/9"));
});
