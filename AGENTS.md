# forge-lab

Personal CI/CD lab: Bamboo on Rancher Desktop K8s + pipelines that provision
Multipass VM clusters (k8s or dcos). Design: docs/superpowers/specs/2026-07-23-forge-lab-design.md.
For how to actually use a provisioned cluster's technologies (Keycloak, HDFS,
OpenSearch/Dashboards) and k9s day-to-day, see docs/using-cluster-addons.md.
For running the Provision plan itself — plan variable values, expected VM
counts per config, and the per-technology health checks — see
docs/provision-usage.md.

## Run and test

- Run the quick check before every push: `make quick` (size limit, Python tests, terraform format; seconds)
- Gate: tests a change reaches run as `baseline tests`, lint as `baseline lint .`; the gate needs the baseline program (`baseline doctor`)
- `make unit` runs unit tests (5 seconds a test); `make nightly` runs the full suite, Python and Maven, for main
- No Python test needs a network, a VM or a running service, so none carries a nightly label

## Commands

- `make bootstrap` — one-shot first-run: namespace, secrets, Postgres + Bamboo,
  and Bamboo's UNATTENDED setup (no wizard). Skips the manual license/admin
  steps and starts the remote-agent JMS broker automatically. Login `admin`, password `admin`
- `make up` / `make down` — CI stack (Bamboo + Postgres) on namespace `ci`
  (`up` needs the secrets from `make bamboo-secrets`; `down` keeps PVCs)
- `make reset` — DESTRUCTIVE: wipe Bamboo PVCs + DB and reinstall; unattended
  setup re-runs on the fresh DB (re-licensed, broker up — no wizard). Use when
  boot fails with "Shared configuration ... does not exist" (stale DB vs empty
  shared-home)
- `make bamboo-secrets` — create/refresh the unattended-setup secrets: license
  (24h timebomb, runtime-only, never committed), sysadmin `admin` (password `admin`), and the
  40-hex agent security token (created once, shared server<->agent)
- `make ui` — port-forward Bamboo to http://localhost:8085
- `make bamboo` — the one command for a local plan run, replacing `make up`
  + `make ui` + `make agent-run` in three terminals: it runs `up`, waits for
  the rollout, forwards 8085/54663 in the background, installs the agent if
  its jar is missing, then runs the agent in the foreground. Ctrl-C stops the
  agent and takes the forward down with it, so no orphan holds 8085. A
  port-forward already running elsewhere is reused; a half-open pair (one of
  the two ports taken) is an error naming the port rather than a later
  "address already in use"
- `make bamboo-restart` — the fix for "license has expired ... read-only mode".
  The timebomb re-arms on server start, so a pod restart buys another 24h;
  PVCs and DB are untouched. `make relicense` does NOT help here: Atlassian
  rarely rotates the published key, and re-entering the string already in
  `bamboo.cfg.xml` fails with "The license key you entered was invalid."
- `make license` / `make relicense` — fetch the 24h timebomb key to clipboard
  (only needed for manual wizard / a genuinely rotated key; `bootstrap` handles
  it via secret)
- `make agent-install` / `make agent-run` — host-local Bamboo agent. Token is
  auto-read from the `bamboo-agent-token` secret; approve the agent once in
  Administration > Agents. Unattended setup already started the broker (54663).
  `agent-run` seeds capability `agent.role=host`; the Provision/Deprovision
  plans *require* it so they never schedule on the containerized k8s agent
  (`agent.role=ci`), which has no terraform/multipass. It also points the
  cluster registry at `<this clone>/cluster_registered`, via both
  `FORGELAB_REGISTRY_DIR` and `~/.forgelab/registry_dir`
- `make provision CLUSTER=lab1 [CONFIG=lab1]`
  / `make deprovision CLUSTER=lab1` — provision also writes
  `~/.forgelab/ssh_config.d/<cluster>.conf` (included from `~/.ssh/config`) so
  `ssh lab1-management-1` / `ssh <node-ip>` work as `ubuntu` with the lab key;
  deprovision removes it. `CONFIG=` picks which
  `cluster_configs/<name>_cluster.yaml` to build from; empty means the config
  named after the cluster. There is no fallback — a missing config is an error
  naming the path. Provision also writes
  `cluster_registered/<cluster>_cluster_info.yml` (tracked, uncommitted) as its
  last step; deprovision deletes it
- `make addons CLUSTER=lab1 [CONFIG=lab1]` — re-run the install stage only,
  against an existing cluster's inventory. Use it to iterate on an ansible role
  without a full rebuild
- `make lint` - `baseline lint .`: size check, secret scan, terraform fmt/validate,
  ansible-lint, ruff (pinned, run through `uvx`), Checkstyle (pinned in
  `bamboo-specs/pom.xml`, rules in `bamboo-specs/checkstyle.xml`), mvn test; pytest
  (pinned with its Python, run through `uvx`) runs from `make quick`, `make unit`,
  `make nightly` and `baseline tests`, so it needs no install of its own.
  A code file over 1,000 lines fails unless `.baseline-long-files` lists it; a
  listed file may shrink but never grow
  Lint findings that existed when baseline was added are listed in
  `.baseline-lint-known`; only new ones fail
- `make hooks-install` - one-time per clone: `git config core.hooksPath .githooks`,
  so every push runs baseline's push hook (branch names, and a passed gate run
  before origin)
- `make specs-publish` — publish every plan now. Needs `make ui` running and
  a Bamboo PAT in `~/.forgelab/bamboo_pat` (chmod 600); `FORGELAB_BAMBOO_PAT`
  overrides it for one run.
  The `.credentials` file in `bamboo-specs/` is generated from it, never
  hand-maintained

## Adding a plan

Full contract in `bamboo-specs/src/main/java/lab/README.md`; `.claude/rules/plan-layout.md` loads its summary when you edit `bamboo-specs/src/main/java/lab/`.

## Conventions

- Scripts are Python 3, standard library only (the host agent has no venv).
  Entrypoint filenames use underscores so tests can import them; wrap
  `main(argv)` in `proc.main`; parsing/rendering stays pure, shelling out goes
  through `proc.run`
- Never commit: license keys, generated inventories, tfstate
- Multipass units: "4G"/"20G", not Gi
- Terraform applies run `-parallelism=1` (`terraform.apply_retry`): concurrent
  `multipass launch` races give every VM in the batch the same MAC, hence one
  shared DHCP lease. Do not drop the flag
- Plans are published two ways and both call
  `bamboo-specs/src/main/java/lab/specspublish/scripts/publish_specs.py`:
  `make specs-publish` by hand,
  and the FORGE-SPECS plan polling `main` every 3 minutes. There is no list of
  spec classes anywhere — the publisher globs `lab/*/*Spec.java`, so adding a
  plan directory is the whole registration step
- Push in two steps.
  First run the gate as a check, with
  `git push -o no-mistakes.skip=pr,document,ci,test,intent,review,push no-mistakes <branch>`
  or, as an agent, `no-mistakes axi run --skip pr,document,ci,test,intent,review,push --intent-file <file>`.
  Once that run passes, push the same commit with `git push origin <branch>`; the push hook
  refuses `origin` unless the gate's newest run for the branch passed at that commit.
  Without the skip list the gate runs its agent steps, and its test step can stop at an
  approval question nobody answers.
  The `.no-mistakes.yaml` gate runs `baseline lint .` and `baseline tests` on whichever computer
  does the work, using pytest and ruff (`uvx`), terraform, ansible-lint and mvn/java (SETUP.md).
  Run `/code-review` only on PRs that did not go through no-mistakes
<!-- baseline:start v2 - kept current by baseline -->
## Working rules
- Find or create the issue first. Name the branch `<type>/<short-topic>`.
- Run the quick check, then push once through the gate: no-mistakes.
- Secrets live in Infisical. Never commit one or put one on a command line.
- No code file over 1,000 lines.
- Keep the README and documents current in the same pull request.
- Read VISION.md before judging what is worth building, once it exists.
- Write and fix tests by the test rules in `~/.baseline/rules/test-rules.md`.
<!-- baseline:end -->
