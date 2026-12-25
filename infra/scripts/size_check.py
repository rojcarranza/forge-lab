#!/usr/bin/env python3
"""The 1,000-line size check `make lint` runs: no code file over the limit.

Files already over it are listed in `.long-files` (path, tab, line count) and
may shrink but never grow. Exit 1 names each new or grown file.

Usage: size_check.py [clone]   (default: the clone this script lives in)
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(
    0, str(REPO_ROOT / "bamboo-specs" / "src" / "main" / "java" / "lab" / "shared" / "python")
)

from forgelab import proc

SIZE_LIMIT = 1000
LIST_FILE = ".long-files"

CODE_EXTENSIONS = {
    ".swift", ".go", ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".sh", ".bash", ".nix",
    ".rs", ".kt", ".java", ".c", ".h", ".cc", ".cpp", ".m", ".rb",
}
# Dependency, build and bundle output never counts as project-written code.
SKIPPED_PARTS = {
    "node_modules", "vendor", "dist", "build", "Pods", ".build", "DerivedData", "third_party",
}
SKIPPED_SUFFIXES = (".min.js", ".bundle.js", ".pb.go", ".generated.swift")


def is_code(rel: str) -> bool:
    if any(p in SKIPPED_PARTS for p in Path(rel).parts) or rel.endswith(SKIPPED_SUFFIXES):
        return False
    return Path(rel).suffix in CODE_EXTENSIONS


def code_files(root: Path) -> list[str]:
    """Tracked files plus untracked files that are not ignored, code only."""
    out = proc.run_out(
        "git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"
    )
    names = sorted({n for n in out.split("\0") if n})
    return [n for n in names if (root / n).is_file() and is_code(n)]


def line_count(path: Path) -> int:
    with open(path, "rb") as handle:
        return sum(1 for _ in handle)


def parse_list(text: str) -> dict[str, int]:
    listed = {}
    for line in text.splitlines():
        if line.strip() and not line.startswith("#"):
            path, _, count = line.rpartition("\t")
            if path and count.strip().isdigit():
                listed[path] = int(count)
    return listed


def judge(over: dict[str, int], listed: dict[str, int]) -> tuple[list[str], list[str]]:
    """Return (problems, notes) for the files over the limit against the list."""
    problems, notes = [], []
    for rel, count in sorted(over.items()):
        if rel not in listed:
            problems.append(f"{rel} has {count} lines and is not on the list")
        elif count > listed[rel]:
            problems.append(f"{rel} grew from {listed[rel]} to {count} lines")
        elif count < listed[rel]:
            notes.append(
                f"{rel} shrank from {listed[rel]} to {count} lines; update the list"
            )
    for rel in sorted(listed):
        if rel not in over:
            notes.append(f"{rel} is under the limit or gone; remove it from the list")
    return problems, notes


def check_root(root: Path) -> Path:
    """Paths in the list are relative to the clone's top, so only the top is accepted."""
    root = root.resolve()
    if not root.is_dir():
        proc.die(f"not a folder: {root}")
    top = proc.run_out("git", "-C", root, "rev-parse", "--show-toplevel", check=False).strip()
    if not top or Path(top).resolve() != root:
        proc.die(f"not the top of a git working copy: {root}")
    return root


def main(argv):
    root = check_root(Path(argv[0]) if argv else REPO_ROOT)
    list_path = root / LIST_FILE
    listed = parse_list(list_path.read_text(errors="replace") if list_path.is_file() else "")
    over = {}
    for rel in code_files(root):
        count = line_count(root / rel)
        if count > SIZE_LIMIT:
            over[rel] = count
    problems, notes = judge(over, listed)
    for line in problems:
        print("fail: " + line)
    for line in notes:
        print("note: " + line)
    print(f"size: {len(over)} files over {SIZE_LIMIT} lines, {len(problems)} problems")
    if problems:
        # stderr is unbuffered: flush first so a shared log keeps the fail lines above ERROR.
        sys.stdout.flush()
        proc.die("split the file; listed files may shrink but never grow")


if __name__ == "__main__":
    proc.main(main)
