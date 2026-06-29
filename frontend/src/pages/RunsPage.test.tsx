import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { api } from "../api";
import { RunsPage } from "./RunsPage";
import { afterEach, vi } from "vitest";

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

function isoDaysAgo(daysAgo: number, hour = 10): string {
  const date = new Date();
  date.setHours(0, 0, 0, 0);
  date.setDate(date.getDate() - daysAgo);
  date.setHours(hour, 0, 0, 0);
  return date.toISOString();
}

function localTimestamp(year: number, month: number, day: number, hour: number, minute: number): string {
  return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}T${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}:00`;
}

function localDaysAgo(daysAgo: number, hour = 10): string {
  const date = new Date();
  date.setHours(0, 0, 0, 0);
  date.setDate(date.getDate() - daysAgo);
  return localTimestamp(date.getFullYear(), date.getMonth() + 1, date.getDate(), hour, 0);
}

it("shows metric cards and run rows", async () => {
  vi.spyOn(api, "listRuns").mockResolvedValue([
    { id: 1, status: "done", judge_provider_model: "openai/gpt-4o", pass_rate: 0.9, started_at: "t" },
    { id: 2, status: "running", judge_provider_model: "openai/gpt-4o", pass_rate: null, started_at: "t" },
  ] as any);
  render(<MemoryRouter><RunsPage /></MemoryRouter>);
  expect((await screen.findAllByText("openai/gpt-4o")).length).toBeGreaterThan(0);
  expect(screen.getByText("Recent Evaluations")).toBeInTheDocument();
  expect(screen.getByText("Total Runs")).toBeInTheDocument();
  expect(screen.getByText(/active runs/i)).toBeInTheDocument();
});

it("computes metric values and compares trends against yesterday", async () => {
  vi.spyOn(api, "listRuns").mockResolvedValue([
    { id: 1, status: "done", judge_provider_model: "deepseek/deepseek-chat", pass_rate: 0.9, started_at: localDaysAgo(0, 9) },
    { id: 2, status: "running", judge_provider_model: "deepseek/deepseek-chat", pass_rate: null, started_at: localDaysAgo(0, 10) },
    { id: 3, status: "pending", judge_provider_model: "deepseek/deepseek-chat", pass_rate: null, started_at: localDaysAgo(0, 11) },
    { id: 4, status: "done", judge_provider_model: "deepseek/deepseek-chat", pass_rate: 0.8, started_at: localDaysAgo(1, 9) },
    { id: 5, status: "done", judge_provider_model: "deepseek/deepseek-chat", pass_rate: 0.8, started_at: localDaysAgo(1, 10) },
    { id: 6, status: "done", judge_provider_model: "deepseek/deepseek-chat", pass_rate: 0.2, started_at: localDaysAgo(2, 10) },
  ]);

  render(<MemoryRouter><RunsPage /></MemoryRouter>);

  const totalCard = (await screen.findByText("Total Runs")).closest(".metric") as HTMLElement;
  const passRateCard = screen.getByText("Avg Pass Rate").closest(".metric") as HTMLElement;
  const activeCard = screen.getByText("Active Runs").closest(".metric") as HTMLElement;

  expect(within(totalCard).getByText("6")).toBeInTheDocument();
  expect(within(passRateCard).getByText("68%")).toBeInTheDocument();
  expect(within(activeCard).getByText("2")).toBeInTheDocument();
  expect(within(activeCard).getByText("processing")).toBeInTheDocument();
  expect(screen.getByText("+50%")).toBeInTheDocument();
  expect(screen.getByText("+10%")).toBeInTheDocument();
  expect(screen.queryByText("+12%")).not.toBeInTheDocument();
  expect(screen.queryByText("-2.1%")).not.toBeInTheDocument();
});

it("does not render the version badge or topbar search controls", async () => {
  vi.spyOn(api, "listRuns").mockResolvedValue([]);
  render(<MemoryRouter><RunsPage /></MemoryRouter>);
  expect(await screen.findByText("Evaluation Runs")).toBeInTheDocument();
  expect(screen.queryByText("v2.4.1")).not.toBeInTheDocument();
  expect(screen.queryByLabelText(/search runs/i)).not.toBeInTheDocument();
  expect(screen.queryByText("1,432")).not.toBeInTheDocument();
  expect(screen.queryByText("+12%")).not.toBeInTheDocument();
  expect(screen.queryByText("-2.1%")).not.toBeInTheDocument();
});

it("renders a Filter button", async () => {
  vi.spyOn(api, "listRuns").mockResolvedValue([]);
  render(<MemoryRouter><RunsPage /></MemoryRouter>);
  expect(await screen.findByRole("button", { name: /filter/i })).toBeInTheDocument();
});

it("renders columns and download icon buttons in the panel header", async () => {
  vi.spyOn(api, "listRuns").mockResolvedValue([]);
  render(<MemoryRouter><RunsPage /></MemoryRouter>);
  expect(await screen.findByRole("button", { name: "Columns" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Download" })).toBeInTheDocument();
});

it("renders real run ids, dataset names, and timestamps from the API", async () => {
  vi.spyOn(api, "listRuns").mockResolvedValue([
    {
      id: 101,
      status: "done",
      target_name: "production-api",
      eval_set_name: "qa-benchmark-v2",
      judge_provider_model: "openai/gpt-4o",
      pass_rate: 0.88,
      started_at: localTimestamp(2026, 6, 23, 9, 15),
    },
  ]);

  render(<MemoryRouter><RunsPage /></MemoryRouter>);

  const headers = (await screen.findAllByRole("columnheader")).map((header) => header.textContent);
  // Leading "" is the compare-checkbox column.
  expect(headers).toEqual(["", "Run ID", "Dataset", "Judge", "Status", "Pass Rate", "Timestamp", "Actions"]);
  expect(await screen.findByText("RUN-101")).toBeInTheDocument();
  expect(screen.queryByText("Target Model")).not.toBeInTheDocument();
  expect(screen.queryByText("production-api")).not.toBeInTheDocument();
  expect(screen.getByText("qa-benchmark-v2")).toBeInTheDocument();
  expect(screen.getByText("2026-06-23 09:15")).toBeInTheDocument();
  expect(screen.queryByText("RUN-8992")).not.toBeInTheDocument();
  expect(screen.queryByText("llama-3-70b-instruct")).not.toBeInTheDocument();
});

it("filters run history by status", async () => {
  vi.spyOn(api, "listRuns").mockResolvedValue([
    { id: 1, status: "done", target_name: "prod", eval_set_name: "set-a", judge_provider_model: "openai/gpt-4o", pass_rate: 0.9, started_at: isoDaysAgo(0, 9) },
    { id: 2, status: "running", target_name: "stage", eval_set_name: "set-b", judge_provider_model: "openai/gpt-4o", pass_rate: null, started_at: isoDaysAgo(0, 10) },
  ]);

  render(<MemoryRouter><RunsPage /></MemoryRouter>);
  await screen.findByText("RUN-1");

  await userEvent.click(screen.getByRole("button", { name: /filter/i }));
  await userEvent.selectOptions(screen.getByLabelText(/status/i), "running");

  expect(screen.queryByText("RUN-1")).not.toBeInTheDocument();
  expect(screen.getByText("RUN-2")).toBeInTheDocument();
});

it("toggles visible columns", async () => {
  vi.spyOn(api, "listRuns").mockResolvedValue([
    { id: 1, status: "done", target_name: "prod", eval_set_name: "set-a", judge_provider_model: "openai/gpt-4o", pass_rate: 0.9, started_at: isoDaysAgo(0, 9) },
  ]);

  render(<MemoryRouter><RunsPage /></MemoryRouter>);
  await screen.findByText("set-a");

  await userEvent.click(screen.getByRole("button", { name: "Columns" }));
  await userEvent.click(screen.getByRole("checkbox", { name: "Dataset" }));

  expect(screen.queryByText("set-a")).not.toBeInTheDocument();
  expect(screen.getByText("openai/gpt-4o")).toBeInTheDocument();
});

it("paginates run history", async () => {
  vi.spyOn(api, "listRuns").mockResolvedValue(
    Array.from({ length: 11 }, (_, index) => ({
      id: index + 1,
      status: "done",
      target_name: `target-${index + 1}`,
      eval_set_name: `set-${index + 1}`,
      judge_provider_model: "openai/gpt-4o",
      pass_rate: 0.9,
      started_at: isoDaysAgo(0, 9),
    }))
  );

  render(<MemoryRouter><RunsPage /></MemoryRouter>);

  expect(await screen.findByText("RUN-1")).toBeInTheDocument();
  expect(screen.queryByText("RUN-11")).not.toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: "Next page" }));

  expect(screen.getByText("RUN-11")).toBeInTheDocument();
  expect(screen.queryByText("RUN-1")).not.toBeInTheDocument();
});

it("downloads the filtered run history as CSV", async () => {
  const createObjectURL = vi.fn((_: Blob) => "blob:runs");
  const revokeObjectURL = vi.fn();
  Object.defineProperty(URL, "createObjectURL", { configurable: true, value: createObjectURL });
  Object.defineProperty(URL, "revokeObjectURL", { configurable: true, value: revokeObjectURL });
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

  vi.spyOn(api, "listRuns").mockResolvedValue([
    { id: 1, status: "done", target_name: "prod", eval_set_name: "set-a", judge_provider_model: "openai/gpt-4o", pass_rate: 0.9, started_at: localTimestamp(2026, 6, 23, 9, 15) },
  ]);

  render(<MemoryRouter><RunsPage /></MemoryRouter>);
  await screen.findByText("RUN-1");

  await userEvent.click(screen.getByRole("button", { name: "Download" }));

  expect(createObjectURL).toHaveBeenCalledTimes(1);
  const blob = createObjectURL.mock.calls[0][0];
  const csv = await new Promise<string>((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.readAsText(blob);
  });
  expect(csv).toContain("RUN-1,set-a,openai/gpt-4o,done,90%,2026-06-23 09:15");
  expect(revokeObjectURL).toHaveBeenCalledWith("blob:runs");
});

it("row actions open Analyze Run dialog and submit repo binding", async () => {
  vi.spyOn(api, "listRuns").mockResolvedValue([
    { id: 1, status: "done", target_name: "prod", eval_set_name: "set-a", judge_provider_model: "openai/gpt-4o", pass_rate: 0.9, started_at: isoDaysAgo(0, 9) },
  ]);
  vi.spyOn(api, "listRepos").mockResolvedValue([
    { id: 5, name: "eval-agent-core", git_url: "file:///repo", branch: "main", clone_status: "ready" },
    { id: 6, name: "not-ready", git_url: "file:///pending", branch: "main", clone_status: "pending" },
  ]);
  vi.spyOn(api, "listModels").mockResolvedValue({
    default_judge_model: "gpt-5.4-mini",
    default_analysis_model: "gpt-5.5",
    models: ["gpt-5.5", "gpt-5.4-mini"],
  });
  vi.spyOn(api, "analyzeRun").mockResolvedValue({ run_id: 1, analysis_status: "pending" });

  render(<MemoryRouter><RunsPage /></MemoryRouter>);
  await screen.findByText("RUN-1");

  await userEvent.click(screen.getByRole("button", { name: "Row actions for RUN-1" }));
  await userEvent.click(screen.getByRole("button", { name: "Analyze run" }));

  expect(await screen.findByRole("heading", { name: /analyze run/i })).toBeInTheDocument();
  await userEvent.selectOptions(screen.getByLabelText(/^repo$/i), "5");
  await userEvent.type(screen.getByLabelText(/analysis prompt/i), "Focus on FAQ retrieval.");
  await userEvent.click(screen.getByRole("button", { name: /start analysis/i }));

  expect(api.analyzeRun).toHaveBeenCalledWith(1, {
    analysis_locale: "en",
    repo_id: 5,
    analysis_prompt: expect.stringMatching(/Write root_cause.*Focus on FAQ retrieval\./s),
    force: false,
  });
});

it("row actions can cancel a running run", async () => {
  vi.spyOn(api, "listRuns").mockResolvedValue([
    { id: 1, status: "running", target_name: "prod", eval_set_name: "set-a", judge_provider_model: "openai/gpt-4o", pass_rate: null, started_at: isoDaysAgo(0, 9) },
  ]);
  vi.spyOn(api, "cancelRun").mockResolvedValue({ run_id: 1, status: "cancelled" });

  render(<MemoryRouter><RunsPage /></MemoryRouter>);
  await screen.findByText("RUN-1");
  await userEvent.click(screen.getByRole("button", { name: "Row actions for RUN-1" }));
  await userEvent.click(screen.getByRole("button", { name: "Cancel run" }));

  expect(api.cancelRun).toHaveBeenCalledWith(1);
});

it("row actions can rerun a failed run", async () => {
  vi.spyOn(api, "listRuns").mockResolvedValue([
    { id: 1, status: "failed", target_name: "prod", eval_set_name: "set-a", judge_provider_model: "openai/gpt-4o", pass_rate: 0.4, started_at: isoDaysAgo(0, 9) },
  ]);
  vi.spyOn(api, "rerunRun").mockResolvedValue({ run_id: 2, status: "pending" });

  render(<MemoryRouter><RunsPage /></MemoryRouter>);
  await screen.findByText("RUN-1");
  await userEvent.click(screen.getByRole("button", { name: "Row actions for RUN-1" }));
  await userEvent.click(screen.getByRole("button", { name: "Rerun" }));

  expect(api.rerunRun).toHaveBeenCalledWith(1);
});

it("row actions can delete a completed run after confirmation", async () => {
  vi.spyOn(api, "listRuns").mockResolvedValue([
    { id: 6, status: "done", target_name: "prod", eval_set_name: "set-a", judge_provider_model: "openai/gpt-4o", pass_rate: 0.9, started_at: isoDaysAgo(0, 9) },
  ]);
  vi.spyOn(api, "deleteRun").mockResolvedValue({ ok: true });
  vi.spyOn(window, "confirm").mockReturnValue(true);

  render(<MemoryRouter><RunsPage /></MemoryRouter>);
  await screen.findByText("RUN-6");
  await userEvent.click(screen.getByRole("button", { name: "Row actions for RUN-6" }));
  await userEvent.click(screen.getByRole("button", { name: "Delete" }));

  expect(window.confirm).toHaveBeenCalledWith("Are you sure you want to delete RUN-6?");
  expect(api.deleteRun).toHaveBeenCalledWith(6);
  expect(await screen.findByText("RUN-6 deleted.")).toBeInTheDocument();
});
