#!/usr/bin/env python3
"""Tear down a lab cluster: terraform destroy, backend sweep, clean generated files."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared" / "python"))

from forgelab import (
    credentials,
    multipass,
    ownership,
    paths,
    planvars,
    proc,
    registry,
    sshconf,
    terraform,
)

USAGE = "usage: deprovision.py <cluster_name>"


def generated_tfvars(cluster: str) -> Path:
    return paths.TF_DIR / ".generated" / f"{cluster}.tfvars.json"


def destroy_args(cluster: str) -> list:
    """What to hand `terraform destroy` for its required `nodes` variable.

    provision.py leaves its generated var-file behind for exactly this. When it
    is missing — an older cluster, or a checkout that never provisioned this one
    — an empty map is enough: destroy works from state, not from variables.
    Deliberately not read from cluster_configs/, so renaming or deleting a
    config can never strand a running cluster.
    """
    varfile = generated_tfvars(cluster)
    if varfile.is_file():
        return [f"-var-file={varfile}"]
    return ["-var", "nodes={}"]


def sweep(cluster: str) -> set:
    """Delete the VMs the cluster was built with. Returns those still there.

    Not multipass.delete_purge: that ends with a bare `multipass purge`, which
    erases every deleted VM on the host that its owner could still recover.
    """
    owned = ownership.owned(cluster)
    for node in multipass.list_vms():
        if node.name in owned:
            proc.run("multipass", "delete", "--purge", node.name, check=False)
    return owned & {node.name for node in multipass.list_vms()}


def refuse_to_guess(cluster: str):
    """Fail when VMs that nobody recorded could be this cluster's.

    A cluster built before the record existed has none, and its VMs' names do
    not tell them from those of a cluster whose name starts the same.
    """
    listed = {node.name for node in multipass.list_vms(f"{cluster}-")}
    unknown = " ".join(sorted(listed - ownership.owned_by_others(cluster)))
    if unknown:
        proc.die(
            f"no record of the VMs built for '{cluster}', so these were left "
            f"alone: {unknown}. If they are its VMs, delete them with: "
            f"multipass delete --purge {unknown}"
        )


def main(argv):
    cluster = planvars.require_cluster_name(argv[0] if argv else "", USAGE)
    proc.require_tools("terraform", "multipass")

    # 1. Terraform destroy (if workspace exists)
    terraform.init()
    if terraform.workspace_select(cluster):
        # This checkout's state can be older than a teardown from another one,
        # and a VM it lists can be another cluster's by now.
        terraform.forget_vms(
            terraform.state_vms() & ownership.owned_by_others(cluster)
        )
        terraform.destroy(
            *destroy_args(cluster), "-var", f"cluster_name={cluster}", "-input=false"
        )
        terraform.workspace_delete(cluster)
    else:
        print(f"no terraform workspace '{cluster}' — skipping destroy")

    # 2. Backend sweep: whatever the destroy left behind
    recorded = bool(ownership.owned(cluster))
    remaining = sweep(cluster)

    # 3. Remove generated inventory + ssh config + registry entry
    (paths.INV_DIR / f"{cluster}.ini").unlink(missing_ok=True)
    generated_tfvars(cluster).unlink(missing_ok=True)
    sshconf.remove(cluster)
    # Say which registry this cleared: PROV and DEPROV run from separate Bamboo
    # checkouts, so a silent no-op here used to mean the file lived elsewhere.
    info = registry.path(cluster)
    if registry.remove(cluster):
        print(f"==> removed cluster info: {info}")
    else:
        print(f"==> no cluster info to remove at {info}")
    credentials.remove(cluster)

    # 4. The record goes last: while a VM remains, the next run needs it.
    if remaining:
        proc.die(f"could not delete {' '.join(sorted(remaining))}; deprovision again")
    ownership.forget(cluster)
    if not recorded:
        refuse_to_guess(cluster)
    print(f"==> cluster '{cluster}' fully deprovisioned")


if __name__ == "__main__":
    proc.main(main)
