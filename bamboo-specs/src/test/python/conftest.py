"""Put the lab's Python trees on sys.path the same way the entrypoints do."""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
LAB = REPO_ROOT / "bamboo-specs" / "src" / "main" / "java" / "lab"

for path in (
    LAB / "shared" / "python",
    LAB / "provisioncluster" / "scripts",
    LAB / "deprovisioncluster" / "scripts",
    LAB / "specspublish" / "scripts",
    LAB / "bamlab" / "scripts",
    REPO_ROOT / "infra" / "scripts",
    REPO_ROOT / "infra" / "agent",
    REPO_ROOT / "infra" / "githooks",
):
    sys.path.insert(0, str(path))

import signal  # noqa: E402

import pytest  # noqa: E402

UNIT_TIME_LIMIT_SECONDS = 5  # same number as unit_time_limit in .baseline/profile.json


@pytest.fixture(autouse=True)
def _unit_time_limit():
    """Fail a test that runs past the limit: a unit test stays in memory, and a
    test waiting on a program or the network is an integration test."""
    def stop(signum, frame):
        # pytest.fail is not an OSError, so the code under test cannot swallow it
        pytest.fail(f"unit test ran over {UNIT_TIME_LIMIT_SECONDS}s", pytrace=False)

    previous = signal.signal(signal.SIGALRM, stop)
    signal.alarm(UNIT_TIME_LIMIT_SECONDS)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


@pytest.fixture
def configs_dir(tmp_path, monkeypatch):
    """An empty stand-in for cluster_configs/, for anything that resolves a
    cluster's config file."""
    from forgelab import paths

    monkeypatch.setattr(paths, "CLUSTER_CONFIGS_DIR", tmp_path)
    return tmp_path
