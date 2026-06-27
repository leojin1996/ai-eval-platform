import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { api } from "../api";
import { TargetsPage } from "./TargetsPage";

const mockTargets = [
  { id: 1, name: "ecosa-prod", base_url: "https://api.ecosa.com", endpoint_path: "/api/v1/chat", auth_type: "bearer", auth_source: "env", token_env: "ECOSA_TOKEN", token_masked: null },
  { id: 2, name: "ecosa-staging", base_url: "https://staging.ecosa.com", endpoint_path: "/api/v1/chat", auth_type: "bearer", auth_source: "direct", token_env: null, token_masked: "eyJhbG...7d8a" },
];

beforeEach(() => {
  vi.spyOn(api, "listTargets").mockResolvedValue(mockTargets as any);
  vi.spyOn(api, "createTarget").mockResolvedValue({ id: 3 });
  vi.spyOn(api, "updateTarget").mockResolvedValue({ id: 1 });
  vi.spyOn(api, "deleteTarget").mockResolvedValue({ ok: true });
  vi.spyOn(window, "confirm").mockReturnValue(true);
});

it("submits createTarget with a direct bearer token", async () => {
  const { container } = render(<TargetsPage />);

  const nameInput = container.querySelector('input[placeholder="e.g. ecosa-prod"]') as HTMLInputElement;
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
});

it("renders configured targets from listTargets (name + url)", async () => {
  render(<TargetsPage />);
  expect(screen.getByText("Endpoint Configuration")).toBeInTheDocument();
  expect(screen.getByText("Create target")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /save target/i })).toBeInTheDocument();
  expect(await screen.findByText("ecosa-prod")).toBeInTheDocument();
  expect(await screen.findByText("ecosa-staging")).toBeInTheDocument();
  expect(await screen.findByText(/https:\/\/api\.ecosa\.com/)).toBeInTheDocument();
  expect(screen.getByText("ECOSA_TOKEN")).toBeInTheDocument();
  expect(screen.getByText("eyJhbG...7d8a")).toBeInTheDocument();
  expect(screen.queryByText("PROD_API_TOKEN")).not.toBeInTheDocument();
});

it("refreshes the list after a successful create (listTargets called twice)", async () => {
  const { container } = render(<TargetsPage />);

  const nameInput = container.querySelector('input[placeholder="e.g. ecosa-prod"]') as HTMLInputElement;
  const urlInput = container.querySelector('input[placeholder="https://api.example.com"]') as HTMLInputElement;

  await userEvent.type(nameInput, "new-target");
  await userEvent.type(urlInput, "http://localhost:9000");

  await userEvent.click(screen.getByRole("button", { name: /save target/i }));
  await screen.findByText(/created target/i);

  // initial load + refresh after create
  expect(api.listTargets).toHaveBeenCalledTimes(2);
});

it("edits a target and submits a replacement direct token", async () => {
  render(<TargetsPage />);
  const editButtons = await screen.findAllByRole("button", { name: /edit target/i });
  await userEvent.click(editButtons[0]);

  expect(screen.getByText(/editing ecosa-prod/i)).toBeInTheDocument();
  await userEvent.clear(screen.getByLabelText("Name"));
  await userEvent.type(screen.getByLabelText("Name"), "ecosa-prod-updated");
  await userEvent.selectOptions(screen.getByLabelText("Auth mode"), "direct");
  await userEvent.type(screen.getByLabelText("Bearer token"), "NEW_DIRECT_TOKEN");
  await userEvent.click(screen.getByRole("button", { name: /update target/i }));

  const arg = (api.updateTarget as any).mock.calls[0][1];
  expect(api.updateTarget).toHaveBeenCalledWith(1, expect.any(Object));
  expect(arg.name).toBe("ecosa-prod-updated");
  expect(arg.auth.token).toBe("NEW_DIRECT_TOKEN");
  expect(arg.auth.token_env).toBeNull();
});

it("deletes a target after confirmation", async () => {
  render(<TargetsPage />);
  const deleteButtons = await screen.findAllByRole("button", { name: /delete target/i });
  await userEvent.click(deleteButtons[0]);

  expect(window.confirm).toHaveBeenCalledWith('Are you sure you want to delete target "ecosa-prod"?');
  expect(api.deleteTarget).toHaveBeenCalledWith(1);
  expect(api.listTargets).toHaveBeenCalledTimes(2);
});
