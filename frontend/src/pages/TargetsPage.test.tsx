import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { api } from "../api";
import { TargetsPage } from "./TargetsPage";

const mockTargets = [
  { id: 1, name: "my-app-prod", base_url: "https://api.example.com", endpoint_path: "/api/v1/chat", auth_type: "bearer", auth_source: "env", token_env: "TARGET_BEARER_TOKEN", token_masked: null },
  { id: 2, name: "my-app-staging", base_url: "https://staging.example.com", endpoint_path: "/api/v1/chat", auth_type: "bearer", auth_source: "direct", token_env: null, token_masked: "eyJhbG...7d8a" },
];

const mockTargetDetail = {
  id: 1,
  name: "my-app-prod",
  base_url: "https://api.example.com",
  endpoint_path: "/api/v1/chat",
  auth_type: "bearer",
  auth_source: "env",
  token_env: "TARGET_BEARER_TOKEN",
  token_masked: null,
  method: "POST",
  request_template: { message: "{{turns[-1].content}}", region: "{{metadata.region}}" },
  response_extractor: { answer: "$.answer", extra: { should_escalate: "$.should_escalate" } },
};

beforeEach(() => {
  vi.spyOn(api, "listTargets").mockResolvedValue(mockTargets as any);
  vi.spyOn(api, "getTarget").mockResolvedValue(mockTargetDetail as any);
  vi.spyOn(api, "createTarget").mockResolvedValue({ id: 3 });
  vi.spyOn(api, "updateTarget").mockResolvedValue({ id: 1 });
  vi.spyOn(api, "deleteTarget").mockResolvedValue({ ok: true });
  vi.spyOn(window, "confirm").mockReturnValue(true);
});

it("submits createTarget with a direct bearer token", async () => {
  const { container } = render(<TargetsPage />);

  const nameInput = container.querySelector('input[placeholder="e.g. my-app-prod"]') as HTMLInputElement;
  const urlInput = container.querySelector('input[placeholder="https://api.example.com"]') as HTMLInputElement;
  const authMode = screen.getByLabelText("Auth mode") as HTMLSelectElement;

  await userEvent.type(nameInput, "my-target");
  await userEvent.type(urlInput, "http://localhost:8000");
  await userEvent.selectOptions(authMode, "direct");
  await userEvent.type(screen.getByLabelText("Bearer token"), "MY_TOKEN");

  await userEvent.click(screen.getByRole("button", { name: /save target/i }));

  const arg = (api.createTarget as any).mock.calls[0][0];
  expect(arg.name).toBe("my-target");
  expect(arg.auth.token).toBe("MY_TOKEN");
  expect(arg.auth.token_env).toBeNull();
  expect(arg.request_template.message).toContain("turns[-1].content");
  expect(arg.response_extractor.answer).toBe("$.answer");
});

it("applies AnChenChat preset before save", async () => {
  const { container } = render(<TargetsPage />);

  await userEvent.selectOptions(screen.getByLabelText("Template preset"), "anchenchat-complete");
  await userEvent.type(container.querySelector('input[placeholder="e.g. my-app-prod"]') as HTMLInputElement, "anchen-local");
  await userEvent.click(screen.getByRole("button", { name: /save target/i }));

  const arg = (api.createTarget as any).mock.calls[0][0];
  expect(arg.endpoint_path).toBe("/chat/complete");
  expect(arg.request_template.device_id).toBe("eval-engine");
  expect(arg.response_extractor.answer).toBe("$.text");
});

it("imports target JSON into the form", async () => {
  render(<TargetsPage />);

  const importJson = JSON.stringify({
    name: "imported-target",
    base_url: "http://host.docker.internal:8011",
    endpoint_path: "/chat/complete",
    auth: { type: "none" },
    request_template: {
      device_id: "eval-engine",
      assistant_id: "sales",
      messages: [{ role: "user", content: "{{turns[-1].content}}" }],
    },
    response_extractor: { answer: "$.text" },
  });
  fireEvent.change(screen.getByPlaceholderText("Paste target JSON here…"), { target: { value: importJson } });
  await userEvent.click(screen.getByRole("button", { name: /apply import/i }));

  expect(screen.getByDisplayValue("imported-target")).toBeInTheDocument();
  expect(screen.getByDisplayValue("/chat/complete")).toBeInTheDocument();
});

it("renders configured targets from listTargets (name + url)", async () => {
  render(<TargetsPage />);
  expect(screen.getByText("Endpoint Configuration")).toBeInTheDocument();
  expect(screen.getByText("Create target")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /save target/i })).toBeInTheDocument();
  expect(await screen.findByText("my-app-prod")).toBeInTheDocument();
  expect(await screen.findByText("my-app-staging")).toBeInTheDocument();
  expect(await screen.findByText(/https:\/\/api\.example\.com/)).toBeInTheDocument();
  expect(screen.getByText("TARGET_BEARER_TOKEN")).toBeInTheDocument();
  expect(screen.getByText("eyJhbG...7d8a")).toBeInTheDocument();
  expect(screen.queryByText("PROD_API_TOKEN")).not.toBeInTheDocument();
});

it("refreshes the list after a successful create (listTargets called twice)", async () => {
  const { container } = render(<TargetsPage />);

  const nameInput = container.querySelector('input[placeholder="e.g. my-app-prod"]') as HTMLInputElement;
  const urlInput = container.querySelector('input[placeholder="https://api.example.com"]') as HTMLInputElement;

  await userEvent.type(nameInput, "new-target");
  await userEvent.type(urlInput, "http://localhost:9000");
  await userEvent.selectOptions(screen.getByLabelText("Auth mode"), "none");

  await userEvent.click(screen.getByRole("button", { name: /save target/i }));
  await screen.findByText(/created target/i);

  expect(api.listTargets).toHaveBeenCalledTimes(2);
});

it("edits a target and submits a replacement direct token", async () => {
  render(<TargetsPage />);
  const editButtons = await screen.findAllByRole("button", { name: /edit target/i });
  await userEvent.click(editButtons[0]);

  expect(await screen.findByText(/editing my-app-prod/i)).toBeInTheDocument();
  expect(api.getTarget).toHaveBeenCalledWith(1);
  await userEvent.clear(screen.getByLabelText("Name"));
  await userEvent.type(screen.getByLabelText("Name"), "my-app-prod-updated");
  await userEvent.selectOptions(screen.getByLabelText("Auth mode"), "direct");
  await userEvent.type(screen.getByLabelText("Bearer token"), "NEW_DIRECT_TOKEN");
  await userEvent.click(screen.getByRole("button", { name: /update target/i }));

  const arg = (api.updateTarget as any).mock.calls[0][1];
  expect(api.updateTarget).toHaveBeenCalledWith(1, expect.any(Object));
  expect(arg.name).toBe("my-app-prod-updated");
  expect(arg.auth.token).toBe("NEW_DIRECT_TOKEN");
  expect(arg.auth.token_env).toBeNull();
  expect(arg.request_template.message).toContain("turns[-1].content");
});

it("deletes a target after confirmation", async () => {
  render(<TargetsPage />);
  const deleteButtons = await screen.findAllByRole("button", { name: /delete target/i });
  await userEvent.click(deleteButtons[0]);

  expect(window.confirm).toHaveBeenCalledWith('Are you sure you want to delete target "my-app-prod"?');
  expect(api.deleteTarget).toHaveBeenCalledWith(1);
  expect(api.listTargets).toHaveBeenCalledTimes(2);
});
