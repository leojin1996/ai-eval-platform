import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { fireEvent } from "@testing-library/react";
import { api } from "../api";
import { UploadPage } from "./UploadPage";

const mockSets = [
  { id: 1, name: "dataset-alpha", case_count: 42, created_at: "2026-06-01T10:00:00Z" },
  { id: 2, name: "dataset-beta", case_count: 7, created_at: null },
];

beforeEach(() => {
  vi.spyOn(api, "listEvalSets").mockResolvedValue(mockSets);
});

it("requires a dataset name before upload", async () => {
  vi.spyOn(api, "uploadEvalSet").mockResolvedValue({ id: 3, name: "set-a", case_count: 5 });
  const { container } = render(<UploadPage />);

  const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
  const file = new File(["question\nhi\n"], "e.csv", { type: "text/csv" });
  fireEvent.change(fileInput, { target: { files: [file] } });

  await userEvent.click(screen.getByRole("button", { name: /upload dataset/i }));

  expect(await screen.findByText(/enter a dataset name/i)).toBeInTheDocument();
  expect(api.uploadEvalSet).not.toHaveBeenCalled();
});

it("uploads a file and shows imported case count", async () => {
  vi.spyOn(api, "uploadEvalSet").mockResolvedValue({ id: 3, name: "set-a", case_count: 5 });
  const { container } = render(<UploadPage />);

  // Type the dataset name into the visible text input
  const nameInput = container.querySelector('input[type="text"]') as HTMLElement;
  await userEvent.type(nameInput, "set-a");
  await userEvent.type(screen.getByLabelText(/description/i), "QA benchmark");

  // Upload via the hidden file input inside Dropzone
  const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
  const file = new File(["question\nhi\n"], "e.csv", { type: "text/csv" });
  fireEvent.change(fileInput, { target: { files: [file] } });

  // Click the upload button
  await userEvent.click(screen.getByRole("button", { name: /upload dataset/i }));

  // Verify success message and API call
  expect(await screen.findByText(/imported 5 cases/i)).toBeInTheDocument();
  expect(api.uploadEvalSet).toHaveBeenCalledWith("set-a", file, "QA benchmark");
});

it("renders existing datasets from api.listEvalSets", async () => {
  render(<UploadPage />);
  expect(screen.getByText("Add New Dataset")).toBeInTheDocument();
  expect(screen.getByText("Drag & Drop file here")).toBeInTheDocument();
  // Both dataset names should appear
  expect(await screen.findByText("dataset-alpha")).toBeInTheDocument();
  expect(await screen.findByText("dataset-beta")).toBeInTheDocument();
  // Row count and date for first dataset
  expect(await screen.findByText(/42 rows/)).toBeInTheDocument();
});

it("renders dataset metadata with a real relative creation time", async () => {
  vi.spyOn(api, "listEvalSets").mockResolvedValue([
    {
      id: 11,
      name: "fresh-eval.csv",
      case_count: 12,
      created_at: new Date(Date.now() - 2 * 60 * 60 * 1000).toISOString(),
    },
  ]);

  render(<UploadPage />);

  expect(await screen.findByText("fresh-eval.csv")).toBeInTheDocument();
  expect(screen.getByText(/Updated 2h ago · CSV/)).toBeInTheDocument();
  expect(screen.queryByText(/Updated recently/)).not.toBeInTheDocument();
});

it("refreshes the list after a successful upload", async () => {
  vi.spyOn(api, "uploadEvalSet").mockResolvedValue({ id: 3, name: "new-set", case_count: 10 });
  const { container } = render(<UploadPage />);

  const nameInput = container.querySelector('input[type="text"]') as HTMLElement;
  await userEvent.type(nameInput, "new-set");

  const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
  const file = new File(["q\na\n"], "data.csv", { type: "text/csv" });
  fireEvent.change(fileInput, { target: { files: [file] } });

  await userEvent.click(screen.getByRole("button", { name: /upload dataset/i }));
  await screen.findByText(/imported 10 cases/i);

  // listEvalSets should have been called at least twice: initial load + after upload
  expect(api.listEvalSets).toHaveBeenCalledTimes(2);
});

it("Manual Entry tab can be clicked and shows placeholder text", async () => {
  vi.spyOn(api, "createManualEvalSet").mockResolvedValue({ id: 4, name: "manual-set", case_count: 2 });
  render(<UploadPage />);

  // Upload File tab is active by default — Upload Dataset button should be visible
  expect(screen.getByRole("button", { name: /upload dataset/i })).toBeInTheDocument();

  // Click Manual Entry tab
  await userEvent.click(screen.getByRole("tab", { name: /manual entry/i }));

  // Manual form should appear with two editable rows by default
  expect(screen.getByPlaceholderText(/e.g., manual-eval-set/i)).toBeInTheDocument();
  expect(screen.getAllByLabelText(/input prompt/i)).toHaveLength(2);
  expect(screen.getAllByLabelText(/expected output \/ criteria/i)).toHaveLength(2);

  await userEvent.click(screen.getByRole("button", { name: /add row/i }));
  expect(screen.getAllByLabelText(/input prompt/i)).toHaveLength(3);

  await userEvent.type(screen.getByPlaceholderText(/e.g., manual-eval-set/i), "manual-set");
  const prompts = screen.getAllByLabelText(/input prompt/i);
  const expected = screen.getAllByLabelText(/expected output \/ criteria/i);
  await userEvent.type(prompts[0], "What is your refund policy?");
  await userEvent.type(expected[0], "Mention refunds within 30 days.");
  await userEvent.type(prompts[1], "Do you support SSO?");
  await userEvent.type(expected[1], "Confirm SSO support.");

  await userEvent.click(screen.getByRole("button", { name: /save dataset/i }));

  expect(await screen.findByText(/saved 2 manual cases/i)).toBeInTheDocument();
  expect(api.createManualEvalSet).toHaveBeenCalledWith("manual-set", [
    { input_prompt: "What is your refund policy?", expected_output: "Mention refunds within 30 days." },
    { input_prompt: "Do you support SSO?", expected_output: "Confirm SSO support." },
  ]);

  // Upload form should no longer be visible
  expect(screen.queryByRole("button", { name: /upload dataset/i })).not.toBeInTheDocument();

  // Total chip should show dataset count from rail
  expect(await screen.findByText(/2 total/i)).toBeInTheDocument();

  // Description field should be present (on Upload tab by default, but let's verify it's rendered when we switch back)
  await userEvent.click(screen.getByRole("tab", { name: /upload file/i }));
  expect(screen.getByLabelText(/description/i)).toBeInTheDocument();
});
