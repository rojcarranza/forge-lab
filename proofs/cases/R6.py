"""Provision each cluster read from stdin with the shipped code, twice, each time with other passwords,
and print its info file and whether the two files are the same.

The real ansible-playbook runs the real site.yml, on this computer instead of on VMs. Its roles are
copies that keep the tasks which set variables, and so the ones that report what was installed, and
drop the rest. In those copies a setting's value is its own name, so a new version of a technology
changes no answer. The other stand-ins are the terraform and multipass programs, the check that a
cluster is healthy, the ssh probe, and every folder the lab writes to. R6.lean says how a line
describes a cluster.
"""

import contextlib
import json
import multiprocessing
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAB = ROOT / "bamboo-specs/src/main/java/lab"
sys.path[:0] = [str(LAB / "shared/python"), str(LAB / "provisioncluster/scripts")]

SIZE = {"cpu": "2", "memory": "4G", "disk": "20G"}
TECHNOLOGY_NODES = {
    "keycloak": {},
    "hdfs": {"namenode": 1, "datanode": 2},
    "opensearch": {"master": 1},
    "splunk": {"cluster-manager": 1, "indexer": 2, "search-head": 1},
}
ORDER = [
    "kubernetes", "containerd", "flannel", "k9s", "local-path-provisioner", "dcos", *TECHNOLOGY_NODES
]
ON_THIS_COMPUTER = {
    "ansible_connection": "local",
    "ansible_become": False,
    "ansible_python_interpreter": sys.executable,
    # The roles read it, and gathering it from this computer would take most of the time.
    "ansible_architecture": "x86_64",
}


def sizing(counts, indent):
    for name, count in counts.items():
        yield f"{indent}{name}:"
        yield from (f"{indent}  {key}: {value}" for key, value in {"count": count, **SIZE}.items())


def config_text(cluster_type, technologies):
    lines = ["cluster:", f"  type: {cluster_type}", "cluster_nodes:"]
    lines += [*sizing({"management": 1, "compute": 1}, "  "), "technologies:"]
    for name, nodes in TECHNOLOGY_NODES.items():
        lines += [f"  {name}:", f"    enabled: {str(name in technologies).lower()}"]
        if nodes:
            lines += ["    nodes:", *sizing(nodes, "      ")]
    return "\n".join(lines) + "\n"


def copy_playbook(target):
    source = LAB / "shared/ansible"
    shutil.copytree(source / "roles", target / "roles")
    shutil.copy(source / "site.yml", target)
    for tasks in target.glob("roles/*/tasks/*.yml"):
        head, *each = re.split(r"^(?=- )", tasks.read_text(), flags=re.MULTILINE)
        # A task that reads what a dropped one printed cannot run.
        kept = [
            task for task in each
            if re.search(r"set_fact:|(import|include)_tasks:", task) and ".stdout" not in task
        ]
        tasks.write_text(head + "".join(kept))
    for defaults in target.glob("roles/*/defaults/*.yml"):
        # A value made from other variables stays, since one of those could be a password.
        text = re.sub(r"^(\w+): (?!.*\{\{)(?!>).*$", r"\1: \1", defaults.read_text(), flags=re.MULTILINE)
        defaults.write_text(text)


def info_file(cluster_type, technologies, saved, home):
    import provision
    from forgelab import credentials, paths, proc, reachability, registry

    built = []

    def run(*args, **kwargs):
        if args[0] == "terraform" and "apply" in args:
            varfile = next(a.split("=", 1)[1] for a in args if a.startswith("-var-file="))
            built.extend(json.loads(Path(varfile).read_text())["nodes"])
        if args[0] == "ansible-playbook":
            command = [*map(str, args), "-e", json.dumps(ON_THIS_COMPUTER)]
            subprocess.run(command, check=True, stdout=sys.stderr, **kwargs)
        return subprocess.CompletedProcess(args, 0)

    def listing(*_, **__):
        return json.dumps({"list": [
            {"name": name, "ipv4": [f"192.168.252.{number}"]} for number, name in enumerate(built, 10)
        ]})

    proc.run = run
    proc.run_out = listing
    proc.require_tools = lambda *_: None
    reachability.port_open = lambda *_, **__: True
    paths.CLUSTER_CONFIGS_DIR = paths.TF_DIR = paths.INV_DIR = paths.REGISTRY_DIR = home
    paths.SITE_YML = home / "ansible/site.yml"
    (home / "lab1_cluster.yaml").write_text(config_text(cluster_type, technologies))

    with contextlib.redirect_stdout(sys.stderr):
        credentials.remove("lab1")
        if saved != "none":
            credentials.write("lab1", dict(pair.split("=") for pair in saved.split(",")))
        provision.main(["lab1"])
    text = registry.path("lab1").read_text()
    # Which role reports first is up to Ansible, so the components are put in the order of a config.
    before, rest = text.split("components:\n")
    reported, pointer, where = rest.partition("credentials:")
    components = re.split(r"^(?=  - )", reported, flags=re.MULTILINE)[1:]
    components.sort(key=lambda component: ORDER.index(re.findall(r"name: (\S+)", component)[0]))
    text = f"{before}components:\n{''.join(components)}{pointer}{where}"
    return re.sub(r'(provisioned_at: )"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ"', r"\1now", text)


def prepare():
    home = Path(tempfile.mkdtemp(dir=os.environ["R6_HOMES"]))
    # Set before forgelab is imported: its paths are worked out from HOME at import.
    os.environ["HOME"] = tempfile.tempdir = str(home)
    os.environ.pop("FORGELAB_REGISTRY_DIR", None)
    copy_playbook(home / "ansible")


def answer(line):
    cluster_type, technologies, first, second = line.split(" ")
    home = Path(os.environ["HOME"])
    one, other = (
        info_file(cluster_type, technologies.split("+"), saved, home) for saved in (first, second)
    )
    lines = [text for text in one.splitlines() if not text.startswith("#")]
    same = "same with other passwords" if one == other else "differs with other passwords"
    return f"{' | '.join(lines).replace(chr(34), '')} | {same}"


def main():
    # The play's own setting, so a run spends no time looking at this computer.
    os.environ["ANSIBLE_GATHERING"] = "explicit"
    with tempfile.TemporaryDirectory() as homes:
        os.environ["R6_HOMES"] = homes
        # Each worker has folders and stand-ins of its own.
        workers = min(8, os.cpu_count())
        with multiprocessing.get_context("spawn").Pool(workers, prepare) as pool:
            for said in pool.imap(answer, sys.stdin.read().splitlines()):
                print(said)


if __name__ == "__main__":
    main()
