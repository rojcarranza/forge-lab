"""Which VMs a cluster was built with: ~/.forgelab/vms/<cluster>.txt, one name a line.

A VM's name does not say whose it is. `lab-b-management-1` is cluster `lab`'s
when its config has a role `b-management`, and cluster `lab-b`'s when it has a
role `management`. So terraform.apply_retry writes the names down before it
creates the first VM, and deprovision deletes those and no others.

Under ~/.forgelab rather than in the checkout: Bamboo gives PROV and DEPROV
separate checkouts, and both have to read the same record.
"""

from __future__ import annotations

from pathlib import Path

from . import paths


def _dir() -> Path:
    return paths.FORGELAB_HOME / "vms"


def path(cluster: str) -> Path:
    return _dir() / f"{cluster}.txt"


def _read(record: Path) -> set:
    return set(record.read_text().split()) if record.is_file() else set()


def _write(record: Path, names):
    record.write_text("".join(f"{name}\n" for name in sorted(names)))


def _other_records(cluster: str) -> list:
    return [record for record in _dir().glob("*.txt") if record != path(cluster)]


def owned(cluster: str) -> set:
    """The names the cluster was built with, or an empty set without a record."""
    return _read(path(cluster))


def owned_by_others(cluster: str) -> set:
    return set().union(*map(_read, _other_records(cluster)))


def record(cluster: str, names):
    """Write down the VMs about to be built for the cluster.

    A name belongs to the last cluster built with it. Another cluster can still
    list it when its VMs were deleted by hand, and would delete the new VM.
    """
    names = set(names)
    _dir().mkdir(parents=True, exist_ok=True)
    for other in _other_records(cluster):
        theirs = _read(other)
        if theirs & names:
            _write(other, theirs - names)
    _write(path(cluster), names)


def forget(cluster: str):
    path(cluster).unlink(missing_ok=True)
