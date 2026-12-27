"""Provision each cluster read from stdin with the shipped code and print the VMs it had built and
the ones it installed on.

Only the edges are stand-ins: the terraform, multipass and ansible-playbook programs, the ssh
probe, and every folder the lab writes to. Terraform's builds what its var-file names, as the real
one does. R4.lean says how a line describes a cluster.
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

REFUSALS = ("multipass does not list VM(s)", "multipass listed no VMs")


def sizing(word, indent):
    name, count = word.split("=")
    keys = (f"count: {count}", "cpu: 2", "memory: 4G", "disk: 20G")
    return [f"{indent}{name}:", *(f"{indent}  {key}" for key in keys)]


def config_text(words):
    lines = ["cluster:", "  type: k8s", "cluster_nodes:"]
    for word in words:
        if word[0] not in "+-":
            lines += sizing(word, "  ")
    lines.append("technologies:")
    for word in words:
        if word[0] in "+-":
            name, _, nodes = word[1:].partition(":")
            lines += [f"  {name}:", f"    enabled: {'true' if word[0] == '+' else 'false'}"]
            if nodes:
                lines.append("    nodes:")
                for node in nodes.split(","):
                    lines += sizing(node, "      ")
    return "\n".join(lines) + "\n"


def answer(line, home):
    import provision
    from forgelab import inventory, paths, proc, reachability

    words, _, absent = line.partition(" without ")
    built = []
    installed = []

    def run(*args, **_):
        if args[0] == "terraform" and "apply" in args:
            varfile = next(a.split("=", 1)[1] for a in args if a.startswith("-var-file="))
            built.extend(json.loads(Path(varfile).read_text())["nodes"])
        if args[0] == "ansible-playbook":
            inv = Path(args[args.index("-i") + 1])
            installed.extend(name for name, _ in inventory.parse_hosts(inv.read_text()))
        return subprocess.CompletedProcess(args, 0)

    def listing(*_, **__):
        return json.dumps({"list": [
            {"name": name, "ipv4": [f"192.168.252.{number}"]}
            for number, name in enumerate(built, 10) if name not in absent.split()
        ]})

    proc.run = run
    proc.run_out = listing
    proc.require_tools = lambda *_: None
    reachability.port_open = lambda *_, **__: True
    paths.CLUSTER_CONFIGS_DIR = paths.TF_DIR = paths.INV_DIR = paths.REGISTRY_DIR = home
    (home / "lab1_cluster.yaml").write_text(config_text(words.split()))

    installs = "installs nothing"
    try:
        with contextlib.redirect_stdout(sys.stderr):
            provision.main(["lab1"])
    except proc.LabError as err:
        if installed or not any(words in str(err) for words in REFUSALS):
            return f"failed after installing on {installed}: {err}"
    if installed:
        installs = f"installs on {' '.join(installed)}"
    return f"builds {' '.join(built)}; {installs}"


def main():
    with tempfile.TemporaryDirectory() as home:
        # Set before forgelab is imported: its paths are worked out from HOME at import.
        os.environ["HOME"] = home
        for line in sys.stdin.read().splitlines():
            print(answer(line, Path(home)))


main()
