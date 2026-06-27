import pytest
from pathlib import Path
from app.schemas import LogSource
from app.whitebox.tools import RepoTools, LogReader

def test_repo_tools_jailed(tmp_path):
    (tmp_path / "a.py").write_text("hello world\nfoo")
    t = RepoTools(str(tmp_path))
    assert "a.py" in t.list_dir(".")
    assert "hello" in t.read_file("a.py")
    assert "a.py:1" in t.grep("hello") or "hello" in t.grep("hello")
    with pytest.raises(ValueError):
        t.read_file("../../etc/passwd")

def test_log_local_dir_grep(tmp_path):
    (tmp_path / "app.log").write_text("req 7f3a faq hits=0\nother line")
    r = LogReader(LogSource(type="local_dir", path=str(tmp_path)))
    assert "7f3a" in r.grep("7f3a")

def test_log_none_returns_empty():
    assert LogReader(LogSource(type="none")).read() == ""

def test_repo_tools_grep_under_symlinked_root(tmp_path):
    import os
    real = tmp_path / "real"; real.mkdir(); (real / "a.py").write_text("hello world")
    link = tmp_path / "link"; os.symlink(real, link)
    from app.whitebox.tools import RepoTools
    t = RepoTools(str(link))           # non-canonical root
    out = t.grep("hello")              # must NOT raise
    assert "a.py" in out and "hello" in out

def test_log_http_source(monkeypatch):
    """LogReader with type='http' calls httpx.get and returns body text."""
    import app.whitebox.tools as t

    class FakeResp:
        text = "req abc found\nother line"

    monkeypatch.setattr(t.httpx, "get", lambda url, headers, timeout: FakeResp())
    r = LogReader(LogSource(type="http", url="http://logs.example/{request_id}", headers={}))
    assert "abc" in r.grep("abc", {"request_id": "abc"})


def test_grep_skips_binary_files(tmp_path):
    (tmp_path / "a.py").write_text("hello faq world\n")
    (tmp_path / "big.pdf").write_bytes(b"%PDF-" + b"x" * 500_000)
    t = RepoTools(str(tmp_path))
    out = t.grep("faq")
    assert "a.py" in out
    assert "big.pdf" not in out


def test_read_file_rejects_binary(tmp_path):
    (tmp_path / "doc.pdf").write_bytes(b"%PDF-1.4")
    t = RepoTools(str(tmp_path))
    assert "error" in t.read_file("doc.pdf").lower()
    assert "cannot read" in t.read_file("doc.pdf").lower()


def test_grep_skips_git_dir(tmp_path):
    git_dir = tmp_path / ".git" / "objects"
    git_dir.mkdir(parents=True)
    (git_dir / "pack.bin").write_text("secret faq token\n")
    (tmp_path / "main.py").write_text("visible faq line\n")
    t = RepoTools(str(tmp_path))
    out = t.grep("faq")
    assert "main.py" in out
    assert "pack.bin" not in out

