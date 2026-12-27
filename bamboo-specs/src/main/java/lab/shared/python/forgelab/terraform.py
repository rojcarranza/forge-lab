"""Terraform invocations, always against the shared workspace-per-cluster root."""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

from . import ownership, paths, proc

RETRY_DELAY_SECONDS = 10

_VAR_FILE_FLAG = "-var-file="
_VM_ADDRESS = 'module.vms.multipass_instance.node["{}"]'
_VM_ADDRESS_RE = re.compile(re.escape(_VM_ADDRESS).replace(r"\{\}", "(.+)"))


def _tf(*args, **kwargs):
    return proc.run("terraform", f"-chdir={paths.TF_DIR}", *args, **kwargs)


def init():
    _tf("init", "-input=false", stdout=proc.DEVNULL)


def workspace_select(name: str) -> bool:
    """True when the workspace exists and is now selected."""
    return _tf(
        "workspace", "select", name, check=False, stderr=proc.DEVNULL
    ).returncode == 0


def workspace_select_or_new(name: str):
    if not workspace_select(name):
        _tf("workspace", "new", name)


def workspace_delete(name: str):
    _tf("workspace", "select", "default")
    _tf("workspace", "delete", name, check=False)


def state_vms() -> set:
    """The VM names in the selected workspace's state; empty when it has none."""
    listed = proc.run_out(
        "terraform", f"-chdir={paths.TF_DIR}", "state", "list", check=False
    )
    matches = map(_VM_ADDRESS_RE.fullmatch, listed.splitlines())
    return {match.group(1) for match in matches if match}


def forget_vms(names):
    """Drop VMs from the selected workspace's state without deleting them."""
    for name in sorted(names):
        _tf("state", "rm", _VM_ADDRESS.format(name))


def _record_vms(args):
    for arg in args:
        if arg.startswith(_VAR_FILE_FLAG):
            variables = json.loads(Path(arg[len(_VAR_FILE_FLAG):]).read_text())
            ownership.record(variables["cluster_name"], variables["nodes"])


def apply_retry(*args):
    """Apply, retrying once — the multipass provider has transient failures (R4).

    -parallelism=1 is load-bearing, not tuning: concurrent `multipass launch`
    calls race in multipassd's MAC allocation and every VM of the batch comes up
    with the SAME MAC, so DHCP hands them all one lease. The symptom is three
    nodes sharing an IP and ansible dying with "No route to host". The provider
    exposes no mac attribute, so serializing the launches is the only lever.

    The var-file's VMs are recorded as the cluster's before the first launch, so
    an apply that dies halfway leaves none that deprovision would not find.
    """
    _record_vms(args)
    apply_args = ("apply", "-auto-approve", "-parallelism=1", *args)
    if _tf(*apply_args, check=False).returncode == 0:
        return
    print(
        f"terraform apply failed once — retrying in {RETRY_DELAY_SECONDS}s "
        "(multipass flakiness)",
        file=sys.stderr,
    )
    time.sleep(RETRY_DELAY_SECONDS)
    _tf(*apply_args)


def destroy(*args):
    """Best-effort destroy — the sweep of recorded VMs that follows is the real guarantee."""
    _tf("destroy", "-auto-approve", *args, check=False)
