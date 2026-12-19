"""Thin git helpers. Files are read from commit objects (`git show <sha>:<path>`), never from the
working tree, so the pipeline's view of the repo is exactly the recorded commit."""

from __future__ import annotations

import subprocess
from pathlib import Path


class GitError(RuntimeError):
    pass


def git(repo: Path, *args: str, check: bool = True) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and proc.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed ({proc.returncode}): {proc.stderr.strip()}")
    return proc.stdout


def rev_parse(repo: Path, ref: str) -> str:
    return git(repo, "rev-parse", f"{ref}^{{commit}}").strip()


def head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD").strip()


def is_clean(repo: Path) -> bool:
    return git(repo, "status", "--porcelain").strip() == ""


def list_files(repo: Path, commit: str, prefix: str = "") -> list[str]:
    args = ["ls-tree", "-r", "--name-only", commit]
    if prefix:
        args += ["--", prefix]
    return sorted(line for line in git(repo, *args).splitlines() if line)


def show(repo: Path, commit: str, path: str) -> str:
    return git(repo, "show", f"{commit}:{path}")


def has_commit(repo: Path, sha: str) -> bool:
    proc = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "-e", f"{sha}^{{commit}}"], capture_output=True
    )
    return proc.returncode == 0


def fetch_branch(repo: Path, url: str, branch: str) -> str:
    """Fetch `branch` from `url` into the clone's object store (does not touch HEAD or the
    working tree) and return the fetched commit sha."""
    git(repo, "fetch", "--quiet", "--no-tags", url, branch)
    return git(repo, "rev-parse", "FETCH_HEAD").strip()
