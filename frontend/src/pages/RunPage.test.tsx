import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { api } from "../api";
import { RunPage } from "./RunPage";

const navigate = vi.fn();

vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual<typeof import("react-router-dom")>("react-router-dom");
  return { ...actual, useNavigate: () => navigate };
});

beforeEach(() => {
  vi.restoreAllMocks();
  navigate.mockReset();
  vi.spyOn(api, "getRun").mockResolvedValue({
    id: 9,
    status: "done",
    judge_provider: "openai",
    judge_model: "gpt-4o",
    judge_prompt_version: "v1",
    target_name: "production-api",
    eval_set_name: "qa-benchmark-v2",
    repo_name: "eval-agent-core",
    repo_branch: "main",
    analysis_status: "done",
    analysis_summary: {
      summary: "Retrieval missed the FAQ doc",
      fixes: [{ file: "rag.py", line: 42, title: "widen top_k" }],
      analyzed: 1,
    },
    summary: {
      pass_rate: 0.5,
      passed: 1,
      judged: 2,
      errors: 0,
      dimension_avg: { relevance: 4 },
      latency_p95_ms: 120,
    },
  });
  vi.spyOn(api, "getRunCases").mockResolvedValue([
    {
      external_id: "1",
      answer: "ok",
      latency_ms: 100,
      overall_score: 5,
      passed: true,
      scores: [],
      failure_record: {},
    },
    {
      external_id: "2",
      answer: "bad",
      latency_ms: 140,
      overall_score: 2,
      passed: false,
      scores: [],
      failure_record: {},
      diagnosis: {
        root_cause: "Wrong vectorstore",
        evidence: [{ kind: "code", ref: "a.py:1" }],
        suggested_fix: "use region store",
        confidence: 0.8,
      },
    },
  ]);
  vi.spyOn(api, "analyzeRun").mockResolvedValue({ run_id: 9, analysis_status: "pending" });
  vi.spyOn(api, "listRepos").mockResolvedValue([
    { id: 1, name: "eval-agent-core", git_url: "file:///repo", branch: "main", clone_status: "ready" },
    { id: 2, name: "pending-repo", git_url: "file:///pending", branch: "main", clone_status: "pending" },
  ]);
  vi.spyOn(api, "listModels").mockResolvedValue({
    default_judge_model: "gpt-5.4-mini",
    default_analysis_model: "gpt-5.5",
    models: ["gpt-5.5", "gpt-5.4-mini"],
  });
  vi.spyOn(api, "cancelRun").mockResolvedValue({ run_id: 9, status: "cancelled" });
  vi.spyOn(api, "rerunRun").mockResolvedValue({ run_id: 11, status: "pending" });
});

it("shows target, dataset, and repo metadata returned by the API", async () => {
  renderPage();

  expect(await screen.findByText(/target:/i)).toBeInTheDocument();
  expect(screen.getByText("production-api")).toBeInTheDocument();
  expect(screen.getByText("qa-benchmark-v2")).toBeInTheDocument();
  expect(screen.getByText("eval-agent-core@main")).toBeInTheDocument();
});

it("downloads reports through the authenticated api client", async () => {
  const blob = new Blob(["report"], { type: "application/json" });
  const getReportBlob = vi.spyOn(api, "getReportBlob").mockResolvedValue(blob);
  const createObjectURL = vi.fn(() => "blob:report");
  const revokeObjectURL = vi.fn();
  Object.defineProperty(URL, "createObjectURL", { configurable: true, value: createObjectURL });
  Object.defineProperty(URL, "revokeObjectURL", { configurable: true, value: revokeObjectURL });
  const anchorClick = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

  renderPage();

  await screen.findByText(/download report/i);
  await userEvent.click(screen.getByRole("button", { name: "JSON" }));

  expect(getReportBlob).toHaveBeenCalledWith(9, "json");
  expect(createObjectURL).toHaveBeenCalledWith(blob);
  expect(anchorClick).toHaveBeenCalled();
});

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/runs/9"]}>
      <Routes>
        <Route path="/runs/:id" element={<RunPage />} />
      </Routes>
    </MemoryRouter>
  );
}

it("shows evaluation progress while the run is still active", async () => {
  vi.spyOn(api, "getRun").mockResolvedValue({
    id: 9,
    status: "running",
    judge_provider: "openai",
    judge_model: "gpt-4o",
    judge_prompt_version: "v1",
    summary: {
      total: 10,
      completed: 3,
      progress_pct: 30,
      judged: 3,
      passed: 2,
      errors: 0,
      pass_rate: 0.667,
      last_completed_id: "case-3",
    },
  });
  vi.spyOn(api, "getRunCases").mockResolvedValue([
    {
      external_id: "case-1",
      answer: "ok",
      latency_ms: 100,
      overall_score: 5,
      passed: true,
      scores: [],
      failure_record: {},
    },
    {
      external_id: "case-2",
      answer: "ok",
      latency_ms: 110,
      overall_score: 4,
      passed: true,
      scores: [],
      failure_record: {},
    },
    {
      external_id: "case-3",
      answer: "bad",
      latency_ms: 120,
      overall_score: 2,
      passed: false,
      scores: [],
      failure_record: {},
    },
  ]);

  renderPage();

  expect(await screen.findByText(/evaluation progress/i)).toBeInTheDocument();
  expect(screen.getByText(/10 cases completed/i)).toBeInTheDocument();
  expect(screen.getByText(/30%/)).toBeInTheDocument();
  expect(screen.getByText(/latest:/i)).toBeInTheDocument();
  expect(screen.getByText(/completed cases \(3 \/ 10\)/i)).toBeInTheDocument();
});

it("shows the run summary and per-case rows", async () => {
  renderPage();

  // (a) pass-rate %
  expect(await screen.findByText(/50%/)).toBeInTheDocument();

  // (b) single-turn note
  expect(await screen.findByText(/single-turn/i)).toBeInTheDocument();

  // (c) judge model as a mono element
  expect(await screen.findByText("openai/gpt-4o")).toBeInTheDocument();

  // (d) root-cause summary text
  expect(await screen.findByText(/Retrieval missed the FAQ doc/)).toBeInTheDocument();

  // (e) expand case "2" to reveal diagnosis — click its toggle button
  const toggle = await screen.findByRole("button", { name: /case #2/i });
  await userEvent.click(toggle);

  expect(await screen.findByText(/Wrong vectorstore/)).toBeInTheDocument();
  expect(await screen.findByText(/a\.py:1/)).toBeInTheDocument();
});

it("shows the golden answer next to the target model answer when the case has one", async () => {
  vi.mocked(api.getRunCases).mockResolvedValue([
    {
      external_id: "FAQ-1",
      question: "Is shipping free?",
      answer: "Yes, we offer free shipping.",
      golden_answer: "Yes, shipping is free for orders over $50.",
      latency_ms: 120,
      overall_score: 4.5,
      passed: true,
      scores: [],
      failure_record: {},
    },
  ]);

  renderPage();
  const toggle = await screen.findByRole("button", { name: /case #FAQ-1/i });
  await userEvent.click(toggle);

  expect(await screen.findByText(/expected \(golden\) answer/i)).toBeInTheDocument();
  expect(screen.getByText("Yes, shipping is free for orders over $50.")).toHaveClass("case-answer-text");
  expect(screen.getByText("Yes, we offer free shipping.")).toHaveClass("case-answer-text");
});

it("renders golden answer metadata separately from the main expected answer", async () => {
  vi.mocked(api.getRunCases).mockResolvedValue([
    {
      external_id: "FAQ-0001-P1",
      question: "What should I do?",
      answer: "Place two separate orders.",
      golden_answer: "Place two separate orders.\n\nAnswer source: FAQ.xlsx#Sheet1!A2:B2\nOriginal FAQ question: What if I want my mattress first?",
      latency_ms: 120,
      overall_score: 5,
      passed: true,
      scores: [],
      failure_record: {},
    },
  ]);

  renderPage();
  await userEvent.click(await screen.findByRole("button", { name: /case #FAQ-0001-P1/i }));

  expect(screen.getAllByText("Place two separate orders.", { selector: "p.case-answer-text" })).toHaveLength(2);
  expect(screen.getByText("Answer source: FAQ.xlsx#Sheet1!A2:B2")).toHaveClass("case-answer-meta");
  expect(screen.getByText("Original FAQ question: What if I want my mattress first?")).toHaveClass("case-answer-meta");
});

it("renders an error-shaped diagnosis without crashing the expander", async () => {
  vi.spyOn(api, "getRunCases").mockResolvedValue([
    {
      external_id: "2",
      answer: "bad",
      latency_ms: 140,
      overall_score: 2,
      passed: false,
      scores: [],
      failure_record: {},
      // orchestrator stores this shape when diagnosis raises — no root_cause/evidence
      diagnosis: { error: "ValueError: agent did not produce a final diagnosis" } as never,
    },
  ]);
  renderPage();
  const toggle = await screen.findByRole("button", { name: /case #2/i });
  await userEvent.click(toggle);
  expect(await screen.findByText(/Diagnosis failed:/i)).toBeInTheDocument();
});

it("opens an Analyze Run dialog and late-binds a ready repo", async () => {
  vi.spyOn(api, "getRun").mockResolvedValue({
    id: 9,
    status: "done",
    judge_provider: "openai",
    judge_model: "gpt-4o",
    judge_prompt_version: "v1",
    target_name: "production-api",
    eval_set_name: "qa-benchmark-v2",
    repo_name: null,
    repo_branch: null,
    analysis_status: "failed",
    analysis_summary: { error: "repo not ready" } as never,
    summary: {
      pass_rate: 0.5,
      passed: 1,
      judged: 2,
      errors: 0,
    },
  });

  renderPage();

  await userEvent.click(await screen.findByRole("button", { name: /analyze run/i }));
  expect(await screen.findByRole("heading", { name: /analyze run/i })).toBeInTheDocument();
  expect(screen.getAllByText(/repo not ready/i).length).toBeGreaterThan(0);

  await userEvent.selectOptions(screen.getByLabelText(/^repo$/i), "1");
  const prompt = screen.getByLabelText(/analysis prompt/i);
  await userEvent.type(prompt, "Focus on FAQ retrieval.");
  await userEvent.click(screen.getByRole("button", { name: /start analysis/i }));

  expect(api.analyzeRun).toHaveBeenCalledWith(9, {
    analysis_locale: "en",
    repo_id: 1,
    analysis_prompt: expect.stringMatching(/Write root_cause.*Focus on FAQ retrieval\./s),
    force: false,
  });
});

it("shows Cancel Run for a running eval and calls the cancel API", async () => {
  vi.mocked(api.getRun).mockResolvedValue({
    id: 9,
    status: "running",
    cancel_requested: false,
    judge_provider: "openai",
    judge_model: "gpt-4o",
    judge_prompt_version: "v1",
    target_name: "production-api",
    eval_set_name: "qa-benchmark-v2",
    summary: { total: 10, completed: 3, progress_pct: 30 },
  });

  renderPage();
  await userEvent.click(await screen.findByRole("button", { name: /cancel run/i }));
  expect(api.cancelRun).toHaveBeenCalledWith(9);
});

it("shows cancelling state after cancel is requested", async () => {
  vi.mocked(api.getRun).mockResolvedValue({
    id: 9,
    status: "running",
    cancel_requested: true,
    judge_provider: "openai",
    judge_model: "gpt-4o",
    judge_prompt_version: "v1",
    target_name: "production-api",
    eval_set_name: "qa-benchmark-v2",
    summary: { total: 546, completed: 455, progress_pct: 83.3 },
  });

  renderPage();
  expect(await screen.findByText(/cancelling\.\.\./i)).toBeInTheDocument();
  expect(screen.getByText(/cancellation requested/i)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /cancel run/i })).not.toBeInTheDocument();
});

it("shows Rerun for a failed eval and navigates to the new run", async () => {
  vi.mocked(api.getRun).mockResolvedValue({
    id: 9,
    status: "failed",
    judge_provider: "openai",
    judge_model: "gpt-4o",
    judge_prompt_version: "v1",
    target_name: "production-api",
    eval_set_name: "qa-benchmark-v2",
    summary: { error: "worker died", total: 10, completed: 3 },
  });

  renderPage();
  await userEvent.click(await screen.findByRole("button", { name: /^rerun$/i }));
  expect(api.rerunRun).toHaveBeenCalledWith(9);
  expect(navigate).toHaveBeenCalledWith("/runs/11");
});
