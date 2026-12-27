"""Run the installs of each case read from stdin with the shipped code and print what each did.

Only the edges are stand-ins: the ansible-playbook program, the ssh probe, every folder the lab
writes to, and a file size limit for the disk that has no room. R7.lean says how a line describes a case. Passwords are random, so one that was not there
before is printed as new and the number of the install that made it.
"""

import contextlib
import errno
import json
import os
import re
import resource
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAB = ROOT / "bamboo-specs/src/main/java/lab"
sys.path[:0] = [str(LAB / "shared/python"), str(LAB / "provisioncluster/scripts")]

CONFIG = (ROOT / "cluster_configs/lab1_cluster.yaml").read_text()
STORED = re.compile(r'^(\w+): "(.*)"$', re.MULTILINE)


def config_with(technologies):
    head, blocks = CONFIG.split("\ntechnologies:\n")
    parts = re.split(r"^  (\w+):\n", blocks, flags=re.MULTILINE)
    for at in range(1, len(parts), 2):
        enabled = str(parts[at] in technologies).lower()
        parts[at + 1] = re.sub(
            r"^    enabled: \w+", f"    enabled: {enabled}", parts[at + 1], flags=re.MULTILINE
        )
        parts[at] = f"  {parts[at]}:\n"
    return f"{head}\ntechnologies:\n{''.join(parts)}"


def with_no_room(save):
    """Cut the save off in the middle of the file, as a full disk does."""

    def limited(*args):
        soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
        resource.setrlimit(resource.RLIMIT_FSIZE, (100, hard))
        try:
            return save(*args)
        finally:
            resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))

    return limited


def answer(line, home):
    import install
    from forgelab import credentials, paths, proc, reachability

    has, *runs = line.split(" ")
    given = []

    def run(*args, **_):
        varsfile = Path(next(str(arg)[1:] for arg in args if str(arg).startswith("@")))
        given.append(json.loads(varsfile.read_text()))

    proc.run = run
    reachability.port_open = lambda *_, **__: True
    paths.CLUSTER_CONFIGS_DIR = paths.INV_DIR = paths.TF_DIR = home
    (home / ".generated").mkdir(exist_ok=True)
    (home / ".generated/lab1.tfvars.json").write_text(
        json.dumps({"nodes": {"lab1-management-1": {}, "lab1-compute-1": {}}})
    )

    names = {}
    save = credentials.write
    stored = credentials.path("lab1")
    stored.unlink(missing_ok=True)
    if has != "none":
        before = dict(pair.split("=") for pair in has.split(","))
        names = {password: password for password in before.values()}
        with contextlib.redirect_stdout(sys.stderr):
            credentials.write("lab1", before)

    def say(passwords, number):
        for password in passwords.values():
            names.setdefault(password, f"new{number}")
        pairs = [f"{key}={names[passwords[key]]}" for key in sorted(passwords)]
        return ",".join(pairs) or "none"

    said = []
    for number, text in enumerate(runs, 1):
        technologies = text.lstrip("!~").split("+")
        (home / "lab1_cluster.yaml").write_text(config_with(technologies))
        second = "" if text.startswith("!") else "192.168.252.11"
        (home / "lab1.ini").write_text(
            "[management]\nlab1-management-1 ansible_host=192.168.252.10\n\n"
            f"[compute]\nlab1-compute-1 ansible_host={second}\n"
        )
        given.clear()
        credentials.write = with_no_room(save) if text.startswith("~") else save
        try:
            with contextlib.redirect_stdout(sys.stderr):
                install.main(["lab1"])
        except proc.LabError as err:
            gives = "refused" if "no address for node(s)" in str(err) and not given else str(err)
        except OSError as err:
            full = err.errno == errno.EFBIG and not given
            gives = "cannot save" if full else str(err)
        else:
            inputs = ("cluster_type", "addons", "component_report")
            passwords = {key: v for key, v in given[0].items() if key not in inputs}
            gives = f"gives {say(passwords, number)}"
        # Read as the guides tell a person to, not with the code under check.
        keeps = dict(STORED.findall(stored.read_text())) if stored.exists() else {}
        credentials.write = save
        said.append(f"{gives}; keeps {say(keeps, number)}")
    return " | ".join(said)


def main():
    with tempfile.TemporaryDirectory() as home:
        # Set before forgelab is imported: its paths are worked out from HOME at import.
        os.environ["HOME"] = home
        for line in sys.stdin.read().splitlines():
            print(answer(line, Path(home)))


main()
