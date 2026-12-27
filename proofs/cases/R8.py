"""Provision each cluster read from stdin with the shipped code and print what it did.

Each cluster is then installed on again from the inventory that run left behind, as `make addons`
does, and has to get the same answer.

Only the edges are stand-ins: the terraform, multipass and ansible-playbook programs, the ssh
probe, and every folder the lab writes to. R8.lean says how a line describes a cluster.
"""

import contextlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAB = ROOT / "bamboo-specs/src/main/java/lab"
sys.path[:0] = [str(LAB / "shared/python"), str(LAB / "provisioncluster/scripts")]

NODES = "count: {count}\n    cpu: 2\n    memory: 4G\n    disk: 20G\n"
CONFIG = (
    "cluster:\n  type: k8s\n\ncluster_nodes:\n"
    "  management:\n    " + NODES.format(count=1) + "  compute:\n    " + NODES
)
REFUSALS = {
    "no address for node(s)": "refused: a node has no address",
    "has no hosts": "refused: no nodes",
    "duplicate node IP(s)": "refused: a shared address",
}


def outcome(stage, installed):
    from forgelab import proc

    installed.clear()
    try:
        with contextlib.redirect_stdout(sys.stderr):
            stage(["lab1"])
    except proc.LabError as err:
        if installed:
            return f"installed on {' '.join(installed)}, then: {err}"
        return next((said for words, said in REFUSALS.items() if words in str(err)), str(err))
    return f"installs on {' '.join(installed)}" if installed else "installed nothing"


def answer(line, home):
    import install
    import provision
    from forgelab import inventory, paths, proc, reachability

    reported = [] if line == "none" else [
        [] if node == "-" else node.split(",") for node in line.split(" ")
    ]
    names = ["lab1-management-1"] + [f"lab1-compute-{n}" for n in range(1, len(reported))]
    listing = json.dumps(
        {"list": [{"name": n, "ipv4": ips} for n, ips in zip(names, reported)]}
    )
    built = False
    installed = []

    def run(*args, **_):
        nonlocal built
        if args[0] == "terraform" and "apply" in args:
            built = True
        if args[0] == "ansible-playbook":
            inv = Path(args[args.index("-i") + 1])
            installed.extend(ip for _, ip in inventory.parse_hosts(inv.read_text()))
        return subprocess.CompletedProcess(args, 0)

    proc.run = run
    proc.run_out = lambda *_, **__: listing if built else '{"list": []}'
    proc.require_tools = lambda *_: None
    reachability.port_open = lambda *_, **__: True
    paths.CLUSTER_CONFIGS_DIR = paths.TF_DIR = paths.INV_DIR = paths.REGISTRY_DIR = home
    config = CONFIG.format(count=max(len(reported) - 1, 0))
    (home / "lab1_cluster.yaml").write_text(config)

    provisioned = outcome(provision.main, installed)
    again = outcome(install.main, installed)
    return provisioned if again == provisioned else f"{provisioned}; make addons: {again}"


def main():
    with tempfile.TemporaryDirectory() as home:
        # Set before forgelab is imported: its paths are worked out from HOME at import.
        os.environ["HOME"] = home
        for line in sys.stdin.read().splitlines():
            print(answer(line, Path(home)))


main()
