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
from concurrent.futures import ThreadPoolExecutor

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


@pytest.fixture(scope="module", autouse=True)
def _git_reads_no_settings_of_the_computer():
    with pytest.MonkeyPatch.context() as patch:
        for name in list(os.environ):
            if name.startswith("GIT_"):
                patch.delenv(name)
        patch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
        patch.setenv("GIT_CONFIG_NOSYSTEM", "1")
        for role in ("AUTHOR", "COMMITTER"):
            patch.setenv(f"GIT_{role}_NAME", "Test")
            patch.setenv(f"GIT_{role}_EMAIL", "test@example.invalid")
        yield


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """The folder every test copies its clone and origin from, since building them starts
    a dozen programs. The clone names its origin by a relative path, so that a copy
    pushes to the origin beside it."""
    folder = tmp_path_factory.mktemp("built")
    root = folder / "clone"
    git(folder, "init", "-q", "--bare", "origin.git")
    git(folder, "init", "-q", "-b", "main", "clone")
    git(root, "remote", "add", "origin", "../origin.git")
    (root / "Makefile").write_text(MAKEFILE)
    commit(root, "broken-on-main")
    git(root, "push", "-q", "origin", "main")
    (root / ".githooks").mkdir()
    shutil.copy(REPO_ROOT / ".githooks" / "pre-push", root / ".githooks" / "pre-push")
    git(root, "config", "core.hooksPath", ".githooks")
    git(root, "switch", "-qc", "fix/topic")
    return folder


@pytest.fixture
def clone(built, tmp_path):
    """A clone with the hook on, whose origin/main already holds a failing commit."""
    shutil.copytree(built, tmp_path, dirs_exist_ok=True)
    return tmp_path / "clone"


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


# (pushed commit, remote ref, name accepted, checks run)
KINDS = [
    ("none", "refs/heads/fix/gone", True, False),
    ("none", "refs/heads/unnamed", True, False),
    ("bad", "refs/heads/tmp/probe", True, False),
    ("on_main", "refs/heads/fix/old", True, False),
    ("good", "refs/heads/fix/good", True, True),
    ("bad", "refs/heads/inf/bad", True, True),
    ("good", "refs/heads/unnamed", False, False),
    ("bad", "refs/tags/v1", False, False),
]


@pytest.mark.parametrize("first", KINDS, ids=lambda kind: f"{kind[0]}-{kind[1]}")
def test_every_push_of_one_or_two_refs_is_checked_or_skipped_as_its_refs_say(
    clone, tmp_path, first
):
    """Bounded check of one rule: a push is refused when any ref in it is badly
    named or its commit fails; every other commit is checked, unless its ref
    deletes, is a tmp/ branch, or its commit is already on origin/main."""
    (clone / "Makefile").write_text(
        'lint:\n\t@git rev-parse HEAD >> "$$CHECKED"\n\t@grep -qx ok verdict\nunit:\n\t@true\n'
    )
    commit(clone, "ok")
    commit(clone, "bad")
    on_main, good, bad = git(clone, "rev-parse", "origin/main", "HEAD~1", "HEAD").stdout.split()
    zero = "0" * 40
    shas = {"none": zero, "on_main": on_main, "good": good, "bad": bad}

    def run_hook(number, refs):
        copy, log = tmp_path / f"copy{number}", tmp_path / f"checked{number}"
        shutil.copytree(clone, copy)
        log.write_text("")
        lines = "".join(f"x {shas[pushed]} {ref} {zero}\n" for pushed, ref, _, _ in refs)
        hook = subprocess.run(
            [str(copy / ".githooks" / "pre-push"), "origin", "url"],
            cwd=copy, input=lines, capture_output=True, text=True, check=False,
            env={**os.environ, "CHECKED": str(log)},
        )
        return refs, lines, hook.returncode, log.read_text().split()

    pushes = [(first,), *((first, second) for second in KINDS)]
    # On a busy computer each program waits its turn for a processor, so pushes run one
    # after another outlast conftest's time limit. Each gets its own copy because git
    # does not support adding and removing worktrees of one clone at the same moment.
    with ThreadPoolExecutor(len(pushes)) as pool:
        results = list(pool.map(run_hook, range(len(pushes)), pushes))
    for refs, lines, returncode, checked_commits in results:
        named = all(ok for _, _, ok, _ in refs)
        due = [shas[pushed] for pushed, _, _, checked in refs if checked] if named else []
        if bad in due:  # the first failing commit ends the run
            due = due[: due.index(bad) + 1]
        assert (returncode == 0) == (named and bad not in due), lines
        assert checked_commits == due, lines
