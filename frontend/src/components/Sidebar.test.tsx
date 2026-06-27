import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { Sidebar } from "./Sidebar";

it("renders brand + nav links with active state", () => {
  const { container } = render(<MemoryRouter initialEntries={["/upload"]}><Sidebar /></MemoryRouter>);
  expect(screen.getByText("EvalEngine")).toBeInTheDocument();
  expect(screen.getByText(/AI Performance Platform/i)).toBeInTheDocument();
  for (const n of ["Evaluations", "Monitoring", "Datasets", "Endpoints", "Source Code", "Start Evaluation", "Settings"])
    expect(screen.getByRole("link", { name: new RegExp(n, "i") })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: /support/i })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /upgrade plan/i })).not.toBeInTheDocument();
  expect(screen.queryByText("Admin User")).not.toBeInTheDocument();
  expect(container.querySelector(".avatar")).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: /datasets/i })).toHaveAttribute("aria-current", "page");
});

it("shows the signed-in user below navigation", async () => {
  const onLogout = vi.fn();
  render(
    <MemoryRouter>
      <Sidebar currentUser={{ id: 1, username: "admin", is_admin: true }} onLogout={onLogout} />
    </MemoryRouter>
  );

  expect(screen.getByText("Admin User")).toBeInTheDocument();
  expect(screen.getByText("admin")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /users/i })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: /sign out/i }));
  expect(onLogout).toHaveBeenCalled();
});
