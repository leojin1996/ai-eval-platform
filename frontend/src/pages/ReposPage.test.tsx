import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { api } from "../api";
import { ReposPage } from "./ReposPage";
import type { Repo } from "../types";

// A terminal-state repo — no polling triggered
const terminalRepo: Repo = {
  id: 1,
  name: "my-repo",
  git_url: "https://github.com/org/repo.git",
  branch: "main",
  clone_status: "ready",
  commit_sha: "abc1234def5678",
  clone_error: null,
  log_source: null,
};

beforeEach(() => {
  vi.spyOn(api, "listRepos").mockResolvedValue([]);
  vi.spyOn(api, "createRepo").mockResolvedValue({
    id: 1,
    git_url: "https://github.com/org/repo.git",
    branch: "main",
    clone_status: "ready",
    commit_sha: null,
    clone_error: null,
    log_source: null,
  } as Repo);
  vi.spyOn(api, "deleteRepo").mockResolvedValue({ ok: true });
  vi.spyOn(window, "confirm").mockReturnValue(true);
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("ReposPage", () => {
  it("renders page header and Add repo button", async () => {
    render(<ReposPage />);
    expect(screen.getByText("Source Code")).toBeInTheDocument();
    expect(screen.getAllByText("Add Repository").length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: /add repository/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /requires authentication/i })).not.toBeInTheDocument();
  });

  it("creates a repo with branch + log_source", async () => {
    const user = userEvent.setup();
    render(<ReposPage />);

    await user.type(screen.getByLabelText(/^name$/i), "ecosa-repo");
    await user.type(screen.getByLabelText(/git url/i), "https://github.com/org/repo.git");

    const branchInput = screen.getByLabelText(/branch/i);
    await user.clear(branchInput);
    await user.type(branchInput, "develop");

    await user.click(screen.getByRole("button", { name: /add repo/i }));

    await waitFor(() => {
      expect(api.createRepo).toHaveBeenCalledWith(
        expect.objectContaining({
          git_url: "https://github.com/org/repo.git",
          branch: "develop",
          log_source: expect.objectContaining({ type: "none" }),
        })
      );
    });
  });

  it("creates a local project repo with a path (no git url)", async () => {
    const user = userEvent.setup();
    render(<ReposPage />);

    await user.type(screen.getByLabelText(/^name$/i), "ecosa-local");
    await user.selectOptions(screen.getByLabelText(/^source type$/i), "local");
    await user.type(screen.getByLabelText(/project path/i), "/Users/me/Projects/ecosa-ai");

    await user.click(screen.getByRole("button", { name: /add repo/i }));

    await waitFor(() => {
      expect(api.createRepo).toHaveBeenCalledWith(
        expect.objectContaining({
          source_type: "local",
          local_path: "/Users/me/Projects/ecosa-ai",
          log_source: expect.objectContaining({ type: "none" }),
        })
      );
    });
    const body = (api.createRepo as any).mock.calls[0][0];
    expect(body.git_url).toBeUndefined();
  });

  it("toggling source type swaps git url and project path fields", async () => {
    const user = userEvent.setup();
    render(<ReposPage />);

    expect(screen.getByLabelText(/git url/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/project path/i)).not.toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText(/^source type$/i), "local");

    expect(screen.getByLabelText(/project path/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/git url/i)).not.toBeInTheDocument();
  });

  it("renders a Local marker for local-source repos", async () => {
    vi.spyOn(api, "listRepos").mockResolvedValue([
      { ...terminalRepo, id: 7, name: "local-proj", source_type: "local",
        git_url: "/Users/me/Projects/ecosa-ai", branch: null, log_source: { type: "none" } },
    ]);

    render(<ReposPage />);

    const card = (await screen.findByText("local-proj")).closest(".list-card") as HTMLElement;
    expect(within(card).getByText("Local")).toBeInTheDocument();
  });

  it("cancel clears the repository form", async () => {
    const user = userEvent.setup();
    render(<ReposPage />);

    await user.type(screen.getByLabelText(/^name$/i), "draft-repo");
    await user.type(screen.getByLabelText(/git url/i), "https://github.com/org/draft.git");
    await user.click(screen.getByRole("button", { name: /cancel/i }));

    expect(screen.getByLabelText(/^name$/i)).toHaveValue("");
    expect(screen.getByLabelText(/git url/i)).toHaveValue("");
  });

  it("shows clone_status badge for a cloning repo (terminal after 1 poll)", async () => {
    // listRepos returns a cloning repo on first call, then ready on second (stops polling)
    vi.spyOn(api, "listRepos")
      .mockResolvedValueOnce([{ ...terminalRepo, clone_status: "cloning" }])
      .mockResolvedValue([terminalRepo]);

    render(<ReposPage />);
    // The badge with "cloning" should appear from the initial fetch
    expect((await screen.findAllByText(/cloning/i)).length).toBeGreaterThan(0);
  });

  it("renders the configured log source type for each repo", async () => {
    vi.spyOn(api, "listRepos").mockResolvedValue([
      { ...terminalRepo, id: 1, name: "stdout-repo", log_source: { type: "none" } },
      { ...terminalRepo, id: 2, name: "file-repo", log_source: { type: "local_dir", path: "/tmp/logs" } },
      { ...terminalRepo, id: 3, name: "http-repo", log_source: { type: "http", url: "https://logs.example.com" } },
    ]);

    render(<ReposPage />);

    expect(await screen.findByText("stdout-repo")).toBeInTheDocument();
    const fileCard = screen.getByText("file-repo").closest(".list-card") as HTMLElement;
    const httpCard = screen.getByText("http-repo").closest(".list-card") as HTMLElement;
    const stdoutCard = screen.getByText("stdout-repo").closest(".list-card") as HTMLElement;

    expect(within(fileCard).getByText("File logs")).toBeInTheDocument();
    expect(within(httpCard).getByText("HTTP logs")).toBeInTheDocument();
    expect(within(stdoutCard).getByText("stdout")).toBeInTheDocument();
  });

  it("deletes a repo after confirmation", async () => {
    vi.spyOn(api, "listRepos").mockResolvedValue([terminalRepo]);
    const user = userEvent.setup();
    render(<ReposPage />);

    await user.click(await screen.findByRole("button", { name: /delete repository/i }));

    await waitFor(() => {
      expect(api.deleteRepo).toHaveBeenCalledWith(1);
    });
    expect(window.confirm).toHaveBeenCalledWith('Are you sure you want to delete repository "my-repo"?');
  });
});
