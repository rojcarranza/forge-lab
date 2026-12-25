"""The push hook: what a `git push` accepts, and that it runs the checks on
the commit being pushed.

Intent source: the owner's choice that the project's own push hook runs its
quick checks, keeps the origin-only and branch-name rules with tmp/ allowed, and
skips deletions, tmp/ branches and commits already on origin's default branch.
Each test pushes from a throwaway clone to a bare repository. Its Makefile
stands in for the project's `lint` and `unit` targets: both pass when the
committed file `verdict` says ok.
"""

import os
import shutil
import subprocess

import pytest
from conftest import REPO_ROOT

MAKEFILE = "lint:\n\t@grep -qx ok verdict\nunit:\n\t@true\n"


def git(root, *args, check=True):
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, check=check
    )


def commit(root, verdict):
    (root / "verdict").write_text(verdict + "\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", verdict)


@pytest.fixture
def clone(tmp_path, monkeypatch):
    """A clone with the hook on, whose origin/main already holds a failing commit."""
    for name in list(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "test@example.invalid")
    origin, root = tmp_path / "origin.git", tmp_path / "clone"
    git(tmp_path, "init", "-q", "--bare", str(origin))
    git(tmp_path, "init", "-q", "-b", "main", str(root))
    git(root, "remote", "add", "origin", str(origin))
    (root / "Makefile").write_text(MAKEFILE)
    commit(root, "broken-on-main")
    git(root, "push", "-q", "origin", "main")
    (root / ".githooks").mkdir()
    shutil.copy(REPO_ROOT / ".githooks" / "pre-push", root / ".githooks" / "pre-push")
    git(root, "config", "core.hooksPath", ".githooks")
    git(root, "switch", "-qc", "fix/topic")
    return root


def push(root, *args):
    return git(root, "push", *args, check=False)


def test_the_checks_read_the_pushed_commit_not_the_working_copy(clone):
    commit(clone, "bad")
    (clone / "verdict").write_text("ok\n")
    refused = push(clone, "origin", "fix/topic")
    assert refused.returncode != 0
    assert "pre-push: the checks failed on " in refused.stderr

    commit(clone, "ok")
    (clone / "verdict").write_text("bad\n")
    assert push(clone, "origin", "fix/topic").returncode == 0
    assert len(git(clone, "worktree", "list").stdout.splitlines()) == 1


def test_only_origin_and_type_topic_branches_are_accepted(clone):
    commit(clone, "ok")
    git(clone, "remote", "add", "fork", git(clone, "remote", "get-url", "origin").stdout.strip())
    other_remote = push(clone, "fork", "fix/topic")
    assert other_remote.returncode != 0
    assert "pre-push: push to 'fork' refused: push to origin." in other_remote.stderr

    bad_name = push(clone, "origin", "fix/topic:topic")
    assert bad_name.returncode != 0
    assert "branch 'refs/heads/topic' must be named <type>/<topic>" in bad_name.stderr


def test_tmp_branches_deletions_and_commits_on_main_run_no_checks(clone):
    assert push(clone, "origin", "fix/topic").returncode == 0  # the failing commit on main
    commit(clone, "bad")
    assert push(clone, "origin", "fix/topic:tmp/probe").returncode == 0
    assert push(clone, "origin", ":tmp/probe").returncode == 0
    assert push(clone, "origin", "fix/topic").returncode != 0


def test_the_checks_get_a_blocking_stderr_even_when_git_was_handed_a_non_blocking_one(clone):
    # ssh, which git starts before the hook, leaves stderr non-blocking, and
    # ansible-lint refuses to start on such a stream.
    (clone / "Makefile").write_text(
        "lint:\n\t@python3 -c 'import os, sys; sys.exit(not os.get_blocking(2))'\nunit:\n\t@true\n"
    )
    commit(clone, "ok")
    reader, writer = os.pipe()
    os.set_blocking(writer, False)
    pushed = subprocess.run(
        ["git", "-C", str(clone), "push", "-q", "origin", "fix/topic"], stderr=writer, check=False
    )
    os.close(writer)
    with os.fdopen(reader) as stderr:
        assert pushed.returncode == 0, stderr.read()
