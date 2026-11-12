---
paths:
  - "cluster_configs/**"
---

# Cluster configs

- `cluster_configs/` — committed input, one `<name>_cluster.yaml` per cluster:
  its type, its node sizing, and which technologies it runs. Parsed and
  validated by `forgelab/clusterconfig.py`, which expands it into the Terraform
  `nodes` map, the ansible inventory groups, and the registry's sizing — so
  those three can no longer disagree. Repo-relative, unlike
  `cluster_registered/`: it is committed, so every Bamboo checkout carries it
