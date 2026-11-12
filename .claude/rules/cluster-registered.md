---
paths:
  - "cluster_registered/**"
  - "bamboo-specs/src/main/java/lab/**"
---

# Cluster registered

- `cluster_registered/` — generated output, tracked, owned by PROV/DEPROV:
  `<cluster>_cluster_info.yml` (IPs, sizing, ssh hints, installed components)
  written by provision after verify passes, deleted by deprovision. The
  pipeline never commits it — you do. Location resolves
  `$FORGELAB_REGISTRY_DIR` → `~/.forgelab/registry_dir` (one line, seeded by
  `agent-run`) → this checkout. Bamboo gives each plan its own throwaway
  checkout, so a repo-relative path strands PROV's file where DEPROV can never
  delete it; the pointer file is read per run, so a long-running agent picks up
  a change without a restart
