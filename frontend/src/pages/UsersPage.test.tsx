import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { api } from "../api";
import { UsersPage } from "./UsersPage";

describe("UsersPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "listUsers").mockResolvedValue([
      { id: 1, username: "admin", is_admin: true, is_active: true, created_at: "2026-06-25T08:00:00" },
    ]);
    vi.spyOn(api, "createUser").mockResolvedValue({
      id: 2,
      username: "analyst",
      is_admin: false,
      is_active: true,
      created_at: "2026-06-25T08:10:00",
    });
    vi.spyOn(api, "updateUser").mockResolvedValue({
      id: 1,
      username: "admin",
      is_admin: true,
      is_active: true,
      created_at: "2026-06-25T08:00:00",
    });
  });

  it("lists users and creates a new user", async () => {
    const user = userEvent.setup();

    render(<UsersPage />);

    expect(await screen.findByText("admin")).toBeInTheDocument();
    await user.type(screen.getByLabelText(/^username$/i), "analyst");
    await user.type(screen.getByLabelText(/^password$/i), "analyst-password");
    await user.click(screen.getByRole("button", { name: /create user/i }));

    expect(api.createUser).toHaveBeenCalledWith({
      username: "analyst",
      password: "analyst-password",
      is_admin: false,
      is_active: true,
    });
    expect(await screen.findByText(/user created/i)).toBeInTheDocument();
  });
});
