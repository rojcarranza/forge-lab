"""Orchestration tests for the teardown order, with every external call stubbed."""

import json

import deprovision
import pytest
from forgelab import ownership
from forgelab.multipass import Node
from forgelab.proc import LabError


@pytest.fixture
def lab(tmp_path, monkeypatch):
    """Stub terraform/multipass and redirect generated files into tmp_path."""
    calls = []

    class FakeTerraform:
        workspace_exists = True
        state = ()

        def init(self):
            calls.append(("init",))

        def workspace_select(self, name):
            calls.append(("select", name))
            return self.workspace_exists

        def destroy(self, *args):
            calls.append(("destroy", *args))

        def workspace_delete(self, name):
            calls.append(("workspace_delete", name))

        def state_vms(self):
            return set(self.state)

        def forget_vms(self, names):
            calls.append(("forget_vms", tuple(sorted(names))))

    class FakeMultipass:
        def __init__(self):
            self.vms = []
            self.undeletable = set()

        def run_out(self, *args):
            assert args == ("multipass", "list", "--format", "json"), args
            return json.dumps(
                {"list": [{"name": n.name, "ipv4": n.ips} for n in self.vms]}
            )

        def run(self, *args, check=True):
            assert args[:3] == ("multipass", "delete", "--purge"), args
            self.vms = [
                n for n in self.vms if n.name != args[3] or n.name in self.undeletable
            ]

    fake_tf, fake_mp = FakeTerraform(), FakeMultipass()
    inv_dir, ssh_dir = tmp_path / "inventory", tmp_path / "ssh_config.d"
    inv_dir.mkdir()
    ssh_dir.mkdir()

    monkeypatch.setattr(deprovision, "terraform", fake_tf)
    monkeypatch.setattr(deprovision.proc, "require_tools", lambda *_: None)
    monkeypatch.setattr(deprovision.proc, "run", fake_mp.run)
    monkeypatch.setattr(deprovision.proc, "run_out", fake_mp.run_out)
    registry_dir = tmp_path / "cluster_registered"
    registry_dir.mkdir()
    monkeypatch.setattr(deprovision.paths, "INV_DIR", inv_dir)
    monkeypatch.setattr(deprovision.sshconf.paths, "SSH_CONF_DIR", ssh_dir)
    monkeypatch.setattr(deprovision.paths, "REGISTRY_DIR", registry_dir)
    monkeypatch.setattr(deprovision.paths, "TF_DIR", tmp_path / "terraform")
    monkeypatch.setattr(deprovision.paths, "FORGELAB_HOME", tmp_path / ".forgelab")

    return type(
        "Lab",
        (),
        {
            "calls": calls,
            "tf": fake_tf,
            "mp": fake_mp,
            "inv_dir": inv_dir,
            "ssh_dir": ssh_dir,
            "registry_dir": registry_dir,
            "tf_dir": tmp_path / "terraform",
        },
    )


def test_rejects_a_bad_cluster_name(lab):
    with pytest.raises(LabError, match=r"cluster_name must match"):
        deprovision.main(["Lab_1"])


def test_requires_a_cluster_name(lab):
    with pytest.raises(LabError, match="usage:"):
        deprovision.main([])


def test_destroys_then_deletes_the_workspace(lab):
    deprovision.main(["lab1"])
    assert lab.calls[0] == ("init",)
    assert lab.calls[1] == ("select", "lab1")
    assert lab.calls[2][0] == "forget_vms"
    assert lab.calls[3][0] == "destroy"
    assert lab.calls[4] == ("workspace_delete", "lab1")


def test_skips_destroy_when_no_workspace_exists(lab, capsys):
    lab.tf.workspace_exists = False
    deprovision.main(["lab1"])
    assert [c[0] for c in lab.calls] == ["init", "select"]
    assert "skipping destroy" in capsys.readouterr().out


def build(lab, cluster, *names):
    """VMs that stand and are recorded, as a provision leaves them."""
    ownership.record(cluster, names)
    lab.mp.vms += [Node(name, []) for name in names]


def standing(lab):
    return [node.name for node in lab.mp.vms]


# The tests down to the next heading hold rule R1 of VISION.md: deprovisioning a
# cluster deletes that cluster's VMs and no other VM.


def test_leaves_a_cluster_whose_name_starts_the_same(lab):
    build(lab, "lab", "lab-management-1", "lab-compute-1")
    build(lab, "lab-2", "lab-2-management-1")
    deprovision.main(["lab"])
    assert standing(lab) == ["lab-2-management-1"]


def test_leaves_deleted_vms_their_owner_can_still_recover(lab):
    """The fake refuses every multipass command but `delete --purge <name>`, so
    a bare `multipass purge` fails here."""
    build(lab, "lab1", "lab1-management-1")
    deprovision.main(["lab1"])
    assert standing(lab) == []


def test_keeps_another_clusters_vm_out_of_the_destroy(lab):
    """A state left behind by a teardown from another checkout still lists it."""
    build(lab, "lab-b", "lab-b-management-1")
    lab.tf.state = ("lab-management-1", "lab-b-management-1")
    deprovision.main(["lab"])
    kinds = [call[0] for call in lab.calls]
    assert ("forget_vms", ("lab-b-management-1",)) in lab.calls
    assert kinds.index("forget_vms") < kinds.index("destroy")


def test_a_vm_that_will_not_go_fails_the_run_and_stays_recorded(lab):
    build(lab, "lab1", "lab1-management-1", "lab1-compute-1")
    lab.mp.undeletable = {"lab1-compute-1"}
    with pytest.raises(LabError, match="could not delete lab1-compute-1"):
        deprovision.main(["lab1"])
    lab.mp.undeletable = set()
    deprovision.main(["lab1"])
    assert standing(lab) == []


def test_vms_from_before_the_record_are_named_and_left(lab):
    build(lab, "lab-2", "lab-2-management-1")
    lab.mp.vms.append(Node("lab-management-1", []))
    with pytest.raises(LabError, match="delete --purge lab-management-1$"):
        deprovision.main(["lab"])
    assert standing(lab) == ["lab-2-management-1", "lab-management-1"]


# --- generated files --------------------------------------------------------


def test_removes_the_generated_inventory_and_ssh_config(lab):
    (lab.inv_dir / "lab1.ini").write_text("[management]\n")
    (lab.ssh_dir / "lab1.conf").write_text("Host lab1-management-1\n")
    deprovision.main(["lab1"])
    assert not (lab.inv_dir / "lab1.ini").exists()
    assert not (lab.ssh_dir / "lab1.conf").exists()


def test_removes_the_cluster_info_file(lab, capsys):
    (lab.registry_dir / "lab1_cluster_info.yml").write_text("cluster: lab1\n")
    (lab.registry_dir / "lab2_cluster_info.yml").write_text("cluster: lab2\n")
    deprovision.main(["lab1"])
    assert not (lab.registry_dir / "lab1_cluster_info.yml").exists()
    assert (lab.registry_dir / "lab2_cluster_info.yml").exists()
    assert "removed cluster info" in capsys.readouterr().out


def test_names_the_registry_it_found_nothing_in(lab, capsys):
    """The registry is elsewhere in CI; a silent no-op hides that."""
    deprovision.main(["lab1"])
    out = capsys.readouterr().out
    assert f"no cluster info to remove at {lab.registry_dir}" in out


def test_tolerates_already_missing_generated_files(lab):
    deprovision.main(["lab1"])


def test_removes_the_credentials_file(lab):
    deprovision.credentials.write("lab1", {"keycloak_admin_password": "hunter22"})
    deprovision.main(["lab1"])
    assert not deprovision.credentials.path("lab1").exists()


def test_destroys_with_the_generated_var_file_when_it_exists(lab):
    generated = lab.tf_dir / ".generated"
    generated.mkdir(parents=True)
    varfile = generated / "lab1.tfvars.json"
    varfile.write_text('{"cluster_name": "lab1", "nodes": {}}\n')
    deprovision.main(["lab1"])
    destroy = next(c for c in lab.calls if c[0] == "destroy")
    assert f"-var-file={varfile}" in destroy


def test_destroys_with_an_empty_nodes_map_when_the_var_file_is_gone(lab):
    """State, not variables, decides what destroy removes — so a teardown never
    needs the cluster's config file, which may have been renamed or deleted."""
    deprovision.main(["lab1"])
    destroy = next(c for c in lab.calls if c[0] == "destroy")
    assert "nodes={}" in destroy


def test_removes_the_generated_var_file(lab):
    generated = lab.tf_dir / ".generated"
    generated.mkdir(parents=True)
    (generated / "lab1.tfvars.json").write_text('{"nodes": {}}\n')
    deprovision.main(["lab1"])
    assert not (generated / "lab1.tfvars.json").exists()
