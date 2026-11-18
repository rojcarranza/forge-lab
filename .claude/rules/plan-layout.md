---
paths:
  - "bamboo-specs/src/main/java/lab/**"
  - "infra/**"
---

# Plan layout

Plan root is `bamboo-specs/src/main/java/lab/` (`$(LAB)` in the Makefile) —
one directory per Bamboo plan, holding its spec AND the code it runs:

- `lab/<planid>/` — `<Name>Spec.java` + `scripts/` for that plan alone;
  the scripts are the CI-agnostic core, called by both the spec and the Makefile
- `lab/shared/` — used by 2+ plans: `SpecConstants.java`,
  `python/forgelab/` (the lab's one library, stdlib only; `credentials.py` writes
  `~/.forgelab/<cluster>-credentials.yml`, referenced by the registry, never inlined),
  `terraform/` (`modules/multipass/` = swappable VM backend boundary), `ansible/`
- `lab/bamlab/` — `BAMLAB-*`: synthetic plans with fixed outcomes (a parent
  with child plans, a first-attempt-fails child, a slow one, a failing one) for
  trying bam against this Bamboo. One spec class publishes all eight, leaves
  first; every job runs `scripts/lab_step.py`. See its README
- `lab/setlist/` — `SETLIST-*`: real pipelines (CI → IT/PACKAGE, DEPLOY, SMOKE,
  LOAD) for a sample Go service in the public setlist-service repo, which also
  holds the one script every job runs, so this directory holds only the spec
  and a README. One spec class publishes the linked repository, then six plans
- Python and Terraform inside a Maven source root is deliberate — one lookup
  per plan. Maven compiles `.java` and ignores the rest.
- `infra/` may import `forgelab` and nothing else under `lab/`; the dependency
  direction is one-way and no plan reaches into another plan's directory

## Adding a plan

- Plan directory names are lowercase with no dashes (`lab/<planid>/`, a Java package name).
- Spec `lab/<planid>/<Name>Spec.java` + one offline-validation test at
  `src/test/java/lab/<planid>/<Name>SpecTest.java`.
- Nothing to register: the publisher discovers `lab/*/*Spec.java` and derives the class
  from the path; the spec needs a `main()` calling `BambooServer.publish`.
- `ScriptTask` bodies are repo-relative from Bamboo's checkout root:
  `bamboo-specs/src/main/java/lab/<planid>/scripts/<script>.py`.

## Provisioning
- PROV takes two plan variables: `cluster_name` and `cluster_config` (empty
  means the config named after the cluster). Nothing overrides the config -
  it is the single source of truth, validated in `bamboo-specs/src/main/java/lab/shared/python/forgelab/clusterconfig.py`
  and nowhere else
- PROV and DEPROV each open with a `Validate` stage carrying NO `agent.role`
  requirement, so a bad cluster name or config fails in seconds on any agent
  instead of queueing behind the host agent. Entrypoints call `planvars` first
  as well, so `make provision` fails identically
