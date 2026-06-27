import subprocess
from pathlib import Path
from app.whitebox.repo_clone import clone_repo

def _make_repo(path: Path) -> str:
    path.mkdir()
    run = lambda *a: subprocess.run(["git", *a], cwd=path, check=True,
                                    capture_output=True, env={"GIT_CONFIG_GLOBAL": "/dev/null",
                                    "GIT_CONFIG_SYSTEM": "/dev/null", "HOME": str(path)})
    run("init", "-b", "main"); (path/"f.txt").write_text("hi")
    run("config", "user.email", "t@t"); run("config", "user.name", "t")
    run("add", "."); run("commit", "-m", "init")
    return str(path)

def test_clone_local_repo(tmp_path):
    src = _make_repo(tmp_path / "src")
    out = clone_repo(f"file://{src}", "main", str(tmp_path / "cache"))
    assert Path(out["local_path"], "f.txt").read_text() == "hi"
    assert len(out["commit_sha"]) >= 7

def test_clone_reuses_existing(tmp_path):
    src = _make_repo(tmp_path / "src")
    a = clone_repo(f"file://{src}", "main", str(tmp_path / "cache"))
    b = clone_repo(f"file://{src}", "main", str(tmp_path / "cache"))
    assert a["local_path"] == b["local_path"]

def test_authed_url_injects_token_for_https():
    from app.whitebox.repo_clone import authed_url
    assert authed_url("https://github.com/x/y.git", "tok").startswith("https://x-access-token:tok@github.com/")
    assert authed_url("file:///x", "tok") == "file:///x"  # non-https untouched


def test_register_local_repo_reads_git_head(tmp_path):
    from app.whitebox.repo_clone import register_local_repo
    src = _make_repo(tmp_path / "proj")
    out = register_local_repo(src)
    assert out["local_path"] == str(Path(src).resolve())
    assert out["commit_sha"] and len(out["commit_sha"]) >= 7


def test_register_local_repo_plain_dir_has_no_sha(tmp_path):
    from app.whitebox.repo_clone import register_local_repo
    d = tmp_path / "plain"; d.mkdir(); (d / "f.txt").write_text("hi")
    out = register_local_repo(str(d))
    assert out["local_path"] == str(d.resolve()) and out["commit_sha"] is None


def test_register_local_repo_missing_raises(tmp_path):
    import pytest
    from app.whitebox.repo_clone import register_local_repo
    with pytest.raises(RuntimeError):
        register_local_repo(str(tmp_path / "does-not-exist"))
