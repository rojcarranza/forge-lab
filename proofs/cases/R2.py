"""Start the shipped provision.py once for each case on stdin and print why it stopped and what it changed.

Each run is a process of its own in a fresh copy of the scripts, with a home folder of its own. Only the
programs it calls are stand-ins, which write down how they were called. Terraform's fails at once, so
a run that gets that far ends there. A case is words split by spaces:

  <cluster>                             the name to provision; no-name for an empty one
  own-config | base-config | no-config  the config named after the cluster, one named base, none
  all-tools | no-<program>              every program is installed, or all but one
  none | <vm> ...                       what multipass lists; <vm>~ is deleted but recoverable
  fails | fails-listing-none | garbled  it fails and prints nothing or an empty list, or prints no list
"""

import json
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAB = "bamboo-specs/src/main/java/lab"
# All a run reads up to the start of Terraform. The Ansible files, most of the lab, come later.
PARTS = ("provisioncluster/scripts", "shared/python", "shared/terraform")
GENERATED = shutil.ignore_patterns("__pycache__", ".terraform*", ".generated", "terraform.tfstate*")
VARS = f"repo/{LAB}/shared/terraform/.generated"
TOOLS = ("terraform", "multipass", "ansible-playbook", "ssh")
LIST = "multipass list --format json"
CONFIG = """cluster:
  type: k8s
cluster_nodes:
  management:
    count: 1
    cpu: 2
    memory: 4G
    disk: 20G
"""
STAND_IN = """#!/bin/sh
echo "${0##*/} $*" >>"$CALLS"
case "${0##*/}" in
  multipass) printf '%s' "$LISTING"; exit "$LIST_EXIT" ;;
  terraform) exit 1 ;;
esac
"""
STOPS = {
    "ERROR: usage: provision.py": "the name is not allowed",
    "ERROR: cluster_name must match": "the name is not allowed",
    "ERROR: no config at": "no config",
    "ERROR: missing tool": "a program is missing",
    "ERROR: command failed (2): multipass list": "multipass gives no list",
    "json.decoder.JSONDecodeError": "multipass gives no list",
    "already exist; deprovision first": "the name has VMs",
}


def listing(words):
    if words == ["fails"]:
        return "", "2"
    if words == ["fails-listing-none"]:
        return '{"list": []}', "2"
    if words == ["garbled"]:
        return "list failed: cannot connect to the multipass socket", "0"
    vms = [] if words == ["none"] else [
        {
            "ipv4": [] if word.endswith("~") else [f"192.168.252.{at}"],
            "name": word.rstrip("~"),
            "release": "Ubuntu 24.04 LTS",
            "state": "Deleted" if word.endswith("~") else "Running",
        }
        for at, word in enumerate(words, 10)
    ]
    return json.dumps({"list": vms}), "0"


def files(folder):
    return {
        str(path.relative_to(folder)): path.read_bytes() if path.is_file() else None
        for path in folder.rglob("*")
    }


def answer(line):
    cluster, config, tools, *vms = line.split(" ")
    cluster = "" if cluster == "no-name" else cluster
    with tempfile.TemporaryDirectory() as temporary:
        bin_dir, world = Path(temporary, "bin"), Path(temporary, "world")
        configs = world / "repo/cluster_configs"
        for folder in (bin_dir, configs, world / "home/tmp"):
            folder.mkdir(parents=True)
        for part in PARTS:
            shutil.copytree(ROOT / LAB / part, world / "repo" / LAB / part, ignore=GENERATED)
        if config != "no-config":
            name = "base" if config == "base-config" else cluster
            (configs / f"{name}_cluster.yaml").write_text(CONFIG)
        for tool in TOOLS:
            if tools != f"no-{tool}":
                (bin_dir / tool).write_text(STAND_IN)
                (bin_dir / tool).chmod(0o755)
        calls = Path(temporary, "calls")
        calls.touch()
        text, code = listing(vms)
        before = files(world)
        ran = subprocess.run(
            [
                sys.executable, world / "repo" / LAB / "provisioncluster/scripts/provision.py",
                cluster, *(["base"] if config == "base-config" else []),
            ],
            env={
                "HOME": str(world / "home"), "TMPDIR": str(world / "home/tmp"), "PATH": str(bin_dir),
                "PYTHONDONTWRITEBYTECODE": "1", "CALLS": str(calls), "LISTING": text, "LIST_EXIT": code,
            },
            cwd=world, capture_output=True, text=True, check=False,
        )
        after = files(world)
        called = [call for call in calls.read_text().splitlines() if call != LIST]

    changed = {path for path in before.keys() | after.keys() if before.get(path, "") != after.get(path, "")}
    did = []
    written = {VARS, f"{VARS}/{cluster}.tfvars.json"}
    if written <= changed:
        did.append("writes the variables file")
        changed -= written
    if called and called[0].startswith("terraform ") and called[0].endswith(" init -input=false"):
        did.append("starts terraform")
        called = called[1:]
    did += sorted(changed) + called
    changes = ", ".join(did) or "changes nothing"

    if ran.returncode == 0:
        return f"ended well: {changes}"
    if "ERROR: command failed (1): terraform" in ran.stderr:
        return f"goes on: {changes}"
    why = next((said for words, said in STOPS.items() if words in ran.stderr), ran.stderr.strip())
    return f"stops, {why}: {changes}".replace("\n", " / ")


with ThreadPoolExecutor(8) as pool:
    for said in pool.map(answer, sys.stdin.read().splitlines()):
        print(said)
