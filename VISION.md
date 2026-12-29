# Vision

Status: approved 2026-12-27
Size: small
Joined: 2026-12-27

forge-lab is a personal CI/CD lab, defined in code: Bamboo pipelines, or `make` alone, build, install and tear down named VM clusters on one machine, for DevOps practice.

It is a learning lab, not production infrastructure.
How it is built is in [the design](docs/superpowers/specs/2026-07-23-forge-lab-design.md) and the [README](README.md).

## Done when

The first version's list, as the design records it.

- [ ] `make up` brings up Bamboo on localhost with its agent online.
- [x] Provisioning a `k8s` cluster ends with every Kubernetes node Ready.
- [ ] Provisioning a `dcos` cluster ends with its UI reachable. It needs amd64 hardware.
- [x] Deprovisioning leaves no VM, state or inventory of the cluster behind.
- [ ] A fresh machine gets to a working lab in under an hour from the documents alone.
- [x] The boundary for swapping the VM backend is documented.

## Rules to prove

| Rule | In plain words | Tool | Covers |
|---|---|---|---|
| R1 | Deprovisioning a cluster deletes that cluster's VMs and no other VM. | Lean | `bamboo-specs/src/main/java/lab/deprovisioncluster/scripts/deprovision.py`, `bamboo-specs/src/main/java/lab/shared/python/forgelab/multipass.py`, `bamboo-specs/src/main/java/lab/shared/python/forgelab/planvars.py`, `bamboo-specs/src/main/java/lab/shared/python/forgelab/terraform.py`, `bamboo-specs/src/main/java/lab/shared/python/forgelab/ownership.py` |
| R2 | Provisioning stops before it changes anything when the cluster name already has VMs. | Lean | `bamboo-specs/src/main/java/lab/provisioncluster/scripts/provision.py`, `bamboo-specs/src/main/java/lab/shared/python/forgelab/multipass.py`, `bamboo-specs/src/main/java/lab/shared/python/forgelab/proc.py` |
| R3 | A cluster config with a missing value, an unknown key or a node count its technology forbids is refused, except inside a disabled technology's sizing. | Lean | `bamboo-specs/src/main/java/lab/shared/python/forgelab/clusterconfig.py`, `bamboo-specs/src/main/java/lab/shared/python/forgelab/planvars.py`, `bamboo-specs/src/main/java/lab/shared/python/forgelab/proc.py` |
| R4 | A cluster gets the VMs its config enables and no others, so a disabled technology adds none. | Lean | `bamboo-specs/src/main/java/lab/shared/python/forgelab/clusterconfig.py`, `bamboo-specs/src/main/java/lab/provisioncluster/scripts/provision.py`, `bamboo-specs/src/main/java/lab/shared/terraform/*.tf` |
| R5 | A cluster's info file is written only after the cluster passes verification, and deprovisioning removes it. | TLA+ | `bamboo-specs/src/main/java/lab/provisioncluster/scripts/provision.py`, `bamboo-specs/src/main/java/lab/provisioncluster/scripts/verify.py`, `bamboo-specs/src/main/java/lab/deprovisioncluster/scripts/deprovision.py`, `bamboo-specs/src/main/java/lab/shared/python/forgelab/registry.py`, `bamboo-specs/src/main/java/lab/shared/python/forgelab/paths.py`, `bamboo-specs/src/main/java/lab/shared/python/forgelab/proc.py`, `infra/agent/run_agent.py` |
| R6 | A cluster's info file, which Git tracks, never holds a password or token. | Lean | `bamboo-specs/src/main/java/lab/shared/python/forgelab/registry.py`, `bamboo-specs/src/main/java/lab/shared/python/forgelab/credentials.py`, `bamboo-specs/src/main/java/lab/provisioncluster/scripts/provision.py`, `bamboo-specs/src/main/java/lab/shared/ansible/site.yml`, `bamboo-specs/src/main/java/lab/shared/ansible/roles/*/tasks/main.yml` |
| R7 | A later install on the same cluster keeps every password the cluster already has. | Lean | `bamboo-specs/src/main/java/lab/shared/python/forgelab/credentials.py`, `bamboo-specs/src/main/java/lab/provisioncluster/scripts/install.py` |
| R8 | Provisioning installs nothing when two nodes share an address or a node has none. | Lean | `bamboo-specs/src/main/java/lab/shared/python/forgelab/inventory.py`, `bamboo-specs/src/main/java/lab/shared/python/forgelab/multipass.py`, `bamboo-specs/src/main/java/lab/provisioncluster/scripts/provision.py`, `bamboo-specs/src/main/java/lab/shared/python/forgelab/proc.py` |

Where each rule comes from:

- R1: README "Deprovisioning a cluster", and the design's definition of done, which keeps unrelated VMs.
- R2: README "Provisioning a cluster", and `docs/provision-usage.md`.
- R3: README "Cluster configs", and the cluster config design.
- R4: `docs/provision-usage.md`, "How many VMs to expect".
- R5: README "Cluster info files", and the cluster registry design.
- R6: `.claude/rules/cluster-configs.md`: secrets are never in `cluster_registered/`.
- R7: `docs/provisioning-without-bamboo.md`, which says credentials are generated or reused.
- R8: `docs/provisioning-without-bamboo.md`, which checks the inventory for duplicate or missing addresses.

## Pieces

| Done | # | Piece | Needs | Rules | Check | Done when |
|---|---|---|---|---|---|---|
| [x] | 1 | The code as it was | - | none | `make unit` | it joined |
| [x] | 2 | Fix and prove R1 | 1 | R1 | `sh scripts/proofs.sh R1` | the check passes |
| [x] | 3 | Prove R2 | 1 | R2 | `sh scripts/proofs.sh R2` | the check passes |
| [ ] | 4 | Prove R3 | 1 | R3 | `sh scripts/proofs.sh R3` | the check passes |
| [x] | 5 | Prove R4 | 1 | R4 | `sh scripts/proofs.sh R4` | the check passes |
| [x] | 6 | Prove R5 | 1 | R5 | `sh scripts/proofs.sh R5` | the check passes |
| [x] | 7 | Prove R6 | 1 | R6 | `sh scripts/proofs.sh R6` | the check passes |
| [x] | 8 | Prove R7 | 1 | R7 | `sh scripts/proofs.sh R7` | the check passes |
| [x] | 9 | Fix and prove R8 | 1 | R8 | `sh scripts/proofs.sh R8` | the check passes |
