from __future__ import annotations
import re, shutil, subprocess
from pathlib import Path
import httpx
from app.schemas import LogSource

MAX_FILE = 256 * 1024; MAX_LINES = 200; MAX_ENTRIES = 500

# Skip binary / asset paths during repo search — the analyzer only needs source.
BINARY_SUFFIXES = frozenset({
    ".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt",
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".svg",
    ".zip", ".gz", ".tar", ".bz2", ".7z", ".rar",
    ".woff", ".woff2", ".ttf", ".eot",
    ".mp3", ".mp4", ".avi", ".mov", ".mkv",
    ".exe", ".dll", ".so", ".dylib",
    ".pack", ".bin",
})


def _jail(root: str, rel: str) -> Path:
    base = Path(root).resolve()
    p = (base / rel).resolve()
    if base != p and base not in p.parents:
        raise ValueError(f"path escapes root: {rel}")
    return p


def _skip_file(p: Path) -> bool:
    if ".git" in p.parts:
        return True
    return p.suffix.lower() in BINARY_SUFFIXES


def _rg_globs() -> list[str]:
    globs = ["!.git/**"]
    for ext in BINARY_SUFFIXES:
        globs.append(f"!**/*{ext}")
    return globs


class RepoTools:
    def __init__(self, root: str): self.root = str(Path(root).resolve())

    def list_dir(self, rel: str = ".") -> list[str]:
        p = _jail(self.root, rel)
        return sorted(x.name + ("/" if x.is_dir() else "") for x in p.iterdir())[:MAX_ENTRIES]

    def read_file(self, rel: str) -> str:
        p = _jail(self.root, rel)
        if _skip_file(p):
            return f"error: cannot read binary or non-source file: {rel}"
        return p.read_text(errors="replace")[:MAX_FILE]

    def grep(self, pattern: str, rel: str = ".") -> str:
        base = _jail(self.root, rel)
        if shutil.which("rg"):
            try:
                return self._grep_ripgrep(pattern, base)
            except subprocess.TimeoutExpired:
                pass
        return self._grep_python(pattern, base)

    def _grep_ripgrep(self, pattern: str, base: Path) -> str:
        root = Path(self.root)
        target = str(base.relative_to(root)) if base != root else "."
        cmd = ["rg", "-n", "--no-heading", "--color", "never", "--max-columns", "200",
               "--max-count", str(MAX_LINES), *(_g for g in _rg_globs() for _g in ("--glob", g)),
               "--", pattern, target]
        proc = subprocess.run(cmd, cwd=self.root, capture_output=True, text=True, timeout=120)
        if proc.returncode not in (0, 1):
            raise RuntimeError(proc.stderr.strip() or f"rg exited {proc.returncode}")
        out = []
        for ln in proc.stdout.splitlines():
            if len(out) >= MAX_LINES:
                break
            parts = ln.split(":", 2)
            if len(parts) < 3:
                continue
            fpath, lineno, content = parts
            out.append(f"{fpath}:{lineno}: {content[:200]}")
        return "\n".join(out)

    def _grep_python(self, pattern: str, base: Path) -> str:
        out = []; rx = re.compile(pattern)
        files = [base] if base.is_file() else [f for f in base.rglob("*") if f.is_file() and not _skip_file(f)]
        for f in files:
            try:
                lines = f.read_text(errors="replace").splitlines()
            except Exception:
                continue
            for i, ln in enumerate(lines, 1):
                if rx.search(ln):
                    out.append(f"{f.relative_to(self.root)}:{i}: {ln[:200]}")
                    if len(out) >= MAX_LINES:
                        return "\n".join(out)
        return "\n".join(out)


class LogReader:
    def __init__(self, source: LogSource): self.s = source
    def _sub(self, s: str, ctx: dict) -> str:
        for k, v in (ctx or {}).items(): s = s.replace("{" + k + "}", str(v))
        return s
    def read(self, query: str | None = None, ctx: dict | None = None) -> str:
        s = self.s
        if s.type == "none": return ""
        if s.type == "local_dir":
            return RepoTools(s.path).grep(query) if query else "".join(
                f.read_text(errors="replace")[:MAX_FILE] for f in Path(s.path).glob("*") if f.is_file())[:MAX_FILE]
        if s.type == "http":
            url = self._sub(s.url, ctx or {})
            return httpx.get(url, headers=s.headers, timeout=30).text[:MAX_FILE]
        return ""
    def grep(self, pattern: str, ctx: dict | None = None) -> str:
        if self.s.type == "local_dir":
            return RepoTools(self.s.path).grep(pattern)
        text = self.read(None, ctx)
        rx = re.compile(pattern)
        lines = [l for l in text.splitlines() if rx.search(l)][:MAX_LINES]
        return "\n".join(lines)

def openai_tool_specs() -> list[dict]:
    def fn(name, desc, props, required):
        return {"type": "function", "function": {"name": name, "description": desc,
                "parameters": {"type": "object", "properties": props, "required": required}}}
    s = {"type": "string"}
    return [
        fn("list_dir", "List files in a repo directory", {"rel": s}, []),
        fn("read_file", "Read a text source file (not PDF/binary)", {"rel": s}, ["rel"]),
        fn("grep", "Search text source files for a regex (skips binary/PDF). Prefer a narrow rel (e.g. agent/) over .", {"pattern": s, "rel": s}, ["pattern"]),
        fn("grep_log", "Search the target's logs for a regex (correlate by request id)", {"pattern": s}, ["pattern"]),
    ]
