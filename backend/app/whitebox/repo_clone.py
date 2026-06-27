from __future__ import annotations
import hashlib, os, subprocess
from urllib.parse import urlsplit, urlunsplit
from pathlib import Path

def _key(git_url: str, branch: str) -> str:
    return hashlib.sha1(f"{git_url}@{branch}".encode()).hexdigest()[:16]

def _head_sha(path: str) -> str:
    return subprocess.run(["git", "-C", path, "rev-parse", "HEAD"],
                          check=True, capture_output=True, text=True).stdout.strip()

def authed_url(git_url: str, token: str | None) -> str:
    # Inject token into an https URL for the clone ARG ONLY (never persisted to repos.git_url).
    # GIT_ASKPASS/GIT_USERNAME/GIT_PASSWORD are NOT git mechanisms — don't use them.
    if not token or not git_url.startswith("https://"):
        return git_url
    p = urlsplit(git_url)
    host = p.hostname + (f":{p.port}" if p.port else "")
    return urlunsplit((p.scheme, f"x-access-token:{token}@{host}", p.path, p.query, p.fragment))

def register_local_repo(path: str) -> dict:
    """Validate a local project directory (mounted into the container) and read
    its git HEAD if it happens to be a git checkout. No cloning happens."""
    p = Path(path).expanduser()
    if not p.exists():
        raise RuntimeError(f"local path not found inside the container: {path}. "
                           "Make sure it is mounted (see LOCAL_PROJECTS_HOST_PATH).")
    if not p.is_dir():
        raise RuntimeError(f"local path is not a directory: {path}")
    p = p.resolve()
    commit_sha = None
    if (p / ".git").exists():
        try:
            commit_sha = _head_sha(str(p))
        except Exception:
            commit_sha = None
    return {"local_path": str(p), "commit_sha": commit_sha}


def clone_repo(git_url: str, branch: str, dest_root: str, token_env: str | None = None) -> dict:
    dest = Path(dest_root) / _key(git_url, branch)
    if (dest / ".git").exists():
        return {"local_path": str(dest), "commit_sha": _head_sha(str(dest))}
    dest.parent.mkdir(parents=True, exist_ok=True)
    token = os.environ.get(token_env) if token_env else None
    url = authed_url(git_url, token)
    env = dict(os.environ); env["GIT_TERMINAL_PROMPT"] = "0"  # fail fast, never hang on a credential prompt
    try:
        subprocess.run(["git", "-c", "http.sslVerify=false", "clone",
                        "--depth", "1", "--branch", branch, url, str(dest)],
                       check=True, capture_output=True, text=True, env=env)
    except subprocess.CalledProcessError as e:
        msg = (e.stderr or "")
        if token:
            msg = msg.replace(token, "***")  # never leak the token into clone_error
        raise RuntimeError(f"clone failed: {msg[:300]}")
    return {"local_path": str(dest), "commit_sha": _head_sha(str(dest))}
