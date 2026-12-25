"""The size check of `make lint`: no code file over 1,000 lines; listed long files may
shrink but never grow.

Intent source: the owner's ask for a 1,000-line limit per code file in every
project, with files already over it listed and allowed only to shrink.
Each test runs the real entrypoint against a throwaway git clone, the way
`make lint` runs it, and reads its exit status and output.
"""

import subprocess
import sys

import pytest
import size_check

SCRIPT = size_check.__file__


@pytest.fixture
def clone(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


def write_lines(path, count):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"value_{i} = {i}\n" for i in range(count)))


def run_check(root):
    return subprocess.run(
        [sys.executable, SCRIPT, str(root)], capture_output=True, text=True, check=False
    )


def test_a_code_file_may_have_1000_lines_but_not_1001(clone):
    write_lines(clone / "infra" / "ok.py", 1000)
    at_limit = run_check(clone)
    assert at_limit.returncode == 0
    assert at_limit.stdout == "size: 0 files over 1000 lines, 0 problems\n"

    write_lines(clone / "infra" / "big.py", 1001)
    over = run_check(clone)
    assert over.returncode == 1
    assert over.stdout == (
        "fail: infra/big.py has 1001 lines and is not on the list\n"
        "size: 1 files over 1000 lines, 1 problems\n"
    )
    assert over.stderr == "ERROR: split the file; listed files may shrink but never grow\n"


def test_a_listed_file_may_shrink_but_never_grow(clone):
    (clone / ".long-files").write_text("# header\nsrc/Big.java\t1010\n")
    big = clone / "src" / "Big.java"

    write_lines(big, 1010)
    assert run_check(clone).stdout == "size: 1 files over 1000 lines, 0 problems\n"

    write_lines(big, 1011)
    grew = run_check(clone)
    assert grew.returncode == 1
    assert "fail: src/Big.java grew from 1010 to 1011 lines\n" in grew.stdout

    write_lines(big, 1005)
    shrank = run_check(clone)
    assert shrank.returncode == 0
    assert shrank.stdout == (
        "note: src/Big.java shrank from 1010 to 1005 lines; update the list\n"
        "size: 1 files over 1000 lines, 0 problems\n"
    )


def test_a_listed_file_back_under_the_limit_is_flagged_for_removal(clone):
    (clone / ".long-files").write_text("src/Big.java\t1010\n")
    write_lines(clone / "src" / "Big.java", 900)
    result = run_check(clone)
    assert result.returncode == 0
    assert result.stdout == (
        "note: src/Big.java is under the limit or gone; remove it from the list\n"
        "size: 0 files over 1000 lines, 0 problems\n"
    )


def test_documents_bundles_vendored_and_ignored_files_are_not_code(clone):
    (clone / ".gitignore").write_text("generated/\n")
    for rel in (
        "README.md",
        "roles/site.yml",
        "web/app.min.js",
        "node_modules/dep/index.js",
        "generated/inventory.py",
    ):
        write_lines(clone / rel, 2000)
    result = run_check(clone)
    assert result.returncode == 0
    assert result.stdout == "size: 0 files over 1000 lines, 0 problems\n"
