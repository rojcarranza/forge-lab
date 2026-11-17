---
paths:
  - "cluster_configs/**"
  - "bamboo-specs/src/main/java/lab/shared/python/forgelab/clusterconfig.py"
  - "bamboo-specs/src/main/java/lab/shared/python/forgelab/inventory.py"
  - "bamboo-specs/src/main/java/lab/shared/python/forgelab/registry.py"
---

# Cluster configs

- `cluster_configs/` — committed input, one `<name>_cluster.yaml` per cluster:
  its type, its node sizing, and which technologies it runs. Parsed and
  validated by `bamboo-specs/src/main/java/lab/shared/python/forgelab/clusterconfig.py`, which expands it into the Terraform
  `nodes` map, the ansible inventory groups, and the registry's sizing — so
  those three can no longer disagree. Repo-relative, unlike
  `cluster_registered/`: it is committed, so every Bamboo checkout carries it
- Cluster technologies are opt-in per cluster: `technologies.<name>.enabled` in
  `cluster_configs/<cluster>_cluster.yaml`. A disabled technology keeps its
  sizing in the file, unvalidated, and contributes no VMs, no inventory groups
  and no ansible roles - enablement and sizing cannot disagree because they are
  the same block. k9s is not a technology - it ships with the k8s role. Secrets
  live in `~/.forgelab/<cluster>-credentials.yml` (0600), never in
  `cluster_registered/`
- A VM's role is its name: `<cluster>-<role>-<n>`. For `cluster_nodes` the role
  is the key verbatim (`management`, `compute`); for a technology's nodes it is
  `<technology>-<node>` (`hdfs-namenode`, `opensearch-master`), so two
  technologies can each own a `master`. The ansible group is the role with `-`
  replaced by `_`, because ansible warns on dashed group names. Rename a key in
  the config and the VM name, the group and the registry's `role` field all move
  together. hdfs owns two node roles - `namenode` (metadata only, no DataNode)
  and `datanode` - and `clusterconfig` requires exactly one NameNode, since
  non-HA HDFS has exactly one
