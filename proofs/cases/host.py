"""A stand-in host to run the shipped provision.py and deprovision.py against.

It answers the commands they shell out to (terraform, multipass, ansible-playbook,
verify.py) from memory, and gives each checkout its own Terraform folder, as
Bamboo does. Everything else is the shipped code.
"""

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

LAB = Path(__file__).resolve().parents[2] / "bamboo-specs/src/main/java/lab"
sys.path[:0] = [
    str(LAB / "shared/python"),
    str(LAB / "provisioncluster/scripts"),
    str(LAB / "deprovisioncluster/scripts"),
    str(LAB.parents[4] / "infra/agent"),
]

import deprovision
import provision
import run_agent  # noqa: F401 - R5.py takes it and registry from here, where sys.path is set
from forgelab import paths, proc, reachability, registry, terraform  # noqa: F401

NODE = "    count: 1\n    cpu: 1\n    memory: 1G\n    disk: 5G\n"


class Host:
    def __init__(self, home: Path):
        self.home = home
        self.vms = {}  # name -> True while running, False when deleted but recoverable
        self.states = {}  # (checkout, workspace) -> VM names
        self.budget = 0  # how many more VMs terraform manages to launch
        self.verify_passes = True
        self.on_verify = lambda: None

    # --- the host's commands ------------------------------------------------

    def run(self, *args, check=True, **_):
        code, _ = self._command([str(arg) for arg in args])
        if code and check:
            raise subprocess.CalledProcessError(code, args)
        return subprocess.CompletedProcess(args, code)

    def run_out(self, *args, check=True, **_):
        code, out = self._command([str(arg) for arg in args])
        if code and check:
            raise subprocess.CalledProcessError(code, args)
        return out

    def _command(self, argv):
        if argv[0] == "terraform":
            return self._terraform(argv[2:])
        if argv[0] == "multipass":
            return self._multipass(argv[1:])
        if argv[0] == "ansible-playbook":
            return 0, ""
        if argv[1].endswith("/verify.py"):
            self.on_verify()
            return (0 if self.verify_passes else 1), ""
        raise AssertionError(f"the stand-in host has no command {argv}")

    def _multipass(self, argv):
        if argv[0] == "list":
            vms = [
                {"name": name, "ipv4": [f"10.0.0.{at}"] if running else []}
                for at, (name, running) in enumerate(self.vms.items(), 1)
            ]
            return 0, json.dumps({"list": vms})
        if argv[:2] == ["delete", "--purge"]:
            return (0, "") if self.vms.pop(argv[2], None) is not None else (2, "")
        if argv == ["purge"]:
            self.vms = {name: True for name, running in self.vms.items() if running}
            return 0, ""
        raise AssertionError(f"the stand-in multipass has no command {argv}")

    def _terraform(self, argv):
        key = (self.checkout, self.workspace)
        if argv[0] == "init":
            return 0, ""
        if argv[:2] == ["workspace", "select"]:
            if argv[2] != "default" and (self.checkout, argv[2]) not in self.states:
                return 1, ""
            self.workspace = argv[2]
            return 0, ""
        if argv[:2] == ["workspace", "new"]:
            self.workspace = argv[2]
            self.states[self.checkout, argv[2]] = set()
            return 0, ""
        if argv[:2] == ["workspace", "delete"]:
            if self.states[self.checkout, argv[2]]:
                return 1, ""
            del self.states[self.checkout, argv[2]]
            return 0, ""
        if argv[:2] == ["state", "list"]:
            nodes = [f'module.vms.multipass_instance.node["{n}"]' for n in self.states[key]]
            return 0, "\n".join(["local_file.cloud_init", *nodes, ""])
        if argv[:2] == ["state", "rm"]:
            self.states[key].remove(re.search(r'\["(.+)"\]$', argv[2]).group(1))
            return 0, ""
        if argv[0] == "destroy":
            for name in self.states[key]:
                self.vms.pop(name, None)
            self.states[key] = set()
            return 0, ""
        if argv[0] == "apply":
            varfile = next(a for a in argv if a.startswith("-var-file=")).split("=", 1)[1]
            wanted = sorted(json.loads(Path(varfile).read_text())["nodes"])
            self.states[key] &= set(self.vms)
            for name in wanted:
                if name not in self.vms and self.budget:
                    self.budget -= 1
                    self.vms[name] = True
                    self.states[key].add(name)
            return (0 if self.states[key] == set(wanted) else 1), ""
        raise AssertionError(f"the stand-in terraform has no command {argv}")

    # --- the shipped scripts ------------------------------------------------

    def _shipped(self, main, checkout, argv):
        """Run a script from a checkout. Returns whether it ended without an error."""
        self.checkout, self.workspace = checkout, "default"
        folder = self.home / f"checkout-{checkout}"
        (folder / "configs").mkdir(parents=True, exist_ok=True)
        paths.TF_DIR = folder / "terraform"
        paths.INV_DIR = folder / "inventory"
        paths.CLUSTER_CONFIGS_DIR = folder / "configs"
        paths.REPO_ROOT = folder
        paths.FORGELAB_HOME = self.home / ".forgelab"
        paths.SSH_CONF_DIR = paths.FORGELAB_HOME / "ssh_config.d"
        paths.REGISTRY_POINTER = paths.FORGELAB_HOME / "registry_dir"
        os.environ["HOME"] = str(self.home)
        os.environ.pop("FORGELAB_REGISTRY_DIR", None)
        paths.REGISTRY_DIR = paths.registry_dir()
        proc.run, proc.run_out = self.run, self.run_out
        proc.require_tools = lambda *_: None
        reachability.wait_for_ssh = lambda *_: None
        terraform.time.sleep = lambda _: None
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                main(argv)
            except (proc.LabError, subprocess.CalledProcessError):
                return False
        return True

    def provision(self, checkout, cluster, roles=("management",), made=99):
        self.budget = made
        config = self.home / f"checkout-{checkout}" / "configs" / f"{cluster}_cluster.yaml"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(
            "cluster:\n  type: k8s\ncluster_nodes:\n"
            + "".join(f"  {role}:\n{NODE}" for role in roles)
        )
        return self._shipped(provision.main, checkout, [cluster])

    def deprovision(self, checkout, cluster):
        return self._shipped(deprovision.main, checkout, [cluster])


@contextlib.contextmanager
def fresh_host():
    with tempfile.TemporaryDirectory() as home:
        tempfile.tempdir = home
        try:
            yield Host(Path(home))
        finally:
            tempfile.tempdir = None
