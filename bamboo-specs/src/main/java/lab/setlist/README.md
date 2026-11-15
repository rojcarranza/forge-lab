# setlist/ — SETLIST, a sample service with real pipelines

A small Go web service for worship teams (songs, keys, setlists) and the six
Bamboo plans a real team would have around it. Their job is to give
[bam](https://github.com/r0jjames/bam-cli) genuine builds to demonstrate
against: parent and child plans, a test that fails now and then, a red feature
branch, a parameterised deploy, a plan that runs three minutes. Unlike
`BAMLAB-*`, nothing here is synthetic: CI compiles and tests the service,
deploy rolls it out to Kubernetes, smoke calls it.

This directory holds only the spec. The service, its Dockerfile and the one
script every job runs (`ci/setlist_step.py`) live in the public repository
[setlist-service](https://github.com/rojcarranza/setlist-service), the same
split as `AGENT-BUILD` and `bamboo-agent`. The spec publishes that repository
as a Bamboo linked repository first, so a branch plan's child plans build the
same branch.

## Plans

| Plan | Does | Try with bam |
| --- | --- | --- |
| `SETLIST-CI` | gofmt, vet, 36 unit tests on `main` and every `feat/*` branch (polls every 2 min); on success triggers IT and PACKAGE | `watch`, `build tree`, `status` |
| `SETLIST-IT` | end-to-end tests; the first attempt of every 4th build fails on `TestShareSetlist_NotifyTimeout`, a restart passes | `build tree --rerun-failed`, `build rerun`, `plan stats` |
| `SETLIST-PACKAGE` | versioned linux binary, tarball artifact | `build tree` (runs as CI's child), `build show` |
| `SETLIST-LOAD` | ~3 min under load; fails on errors or p95 over 250 ms | `build cancel`, `queue` while it holds the host agent |
| `SETLIST-DEPLOY` | variables `environment` (dev), `version`, `region` (eu), `replicas` (2), `db_password` (masked); builds the image and rolls it out to namespace `setlist-<environment>` | `run` with `--var`, `preset add --plan SETLIST-DEPLOY` |
| `SETLIST-SMOKE` | checks `/health` (and the deployed version) and `/api/setlists`; variables `environment`, `version` | `run`, sets |

```
SETLIST-CI
├── SETLIST-IT         (flaky by design)
└── SETLIST-PACKAGE
```

A release is a bam set: `ci` → `deploy staging` → `smoke staging` →
`deploy prod` for each region.

The red branch is `feat/capo-transpose` in setlist-service: it counts capo
frets from the nut, so G up 5 gives B, not C. CI on that branch fails in three
packages and never triggers IT or PACKAGE. Fix it with a one-line change to
`capoShift` in `transpose/transpose.go`.

Every plan lets any signed-in user view it, view its configuration (variables,
tasks) and build it (the spec publishes those three plan permissions), so a
non-admin demo user such as `jdoe` can run, stop and inspect them. Branch plans
inherit them from their parent plan. There is no per-user grant. Checked with
a `jdoe` token: `GET /plan/SETLIST-DEPLOY?expand=variableContext` lists the five
variables, and a queued `SETLIST-LOAD` build was stopped with
`DELETE /queue/SETLIST-LOAD-LOAD-<n>` (the job key).

A branch plan appears when Bamboo's branch detection (every 5 minutes) sees a
new `feat/*` branch. To get one at once, create it by hand:
`PUT /rest/api/latest/plan/SETLIST-CI/branch/capo-transpose?vcsBranch=feat/capo-transpose`
(the branch plan is `SETLIST-CI0`; do the same for `SETLIST-IT` and
`SETLIST-PACKAGE`).

Every job requires `agent.role=host`: they need `go`, `docker` and `kubectl`
on the agent, and the IT marker below lives in the agent's home.

## bam config

`default_server` is the alias you gave this Bamboo in `bam server add`.

```yaml
version: 1
default_server: lab
projects: [SETLIST]
children:
  SETLIST-CI: [SETLIST-IT, SETLIST-PACKAGE]
targets:
  ci:
    plan: SETLIST-CI
  deploy:
    plan: SETLIST-DEPLOY
    required: [version]
    options:
      environment: [dev, staging, prod]
      region: [eu, us]
  smoke:
    plan: SETLIST-SMOKE
  load:
    plan: SETLIST-LOAD
sets:
  release:
    stages:
      - [ci]
      - [deploy]
      - [smoke]
```

The exact release set, with its staging and prod stages and the eu/us matrix,
is for the demo recording to settle; field reference is bam's
`docs/configuration.md`.

## The IT marker

`ci/setlist_step.py integration` remembers a failed first attempt in
`~/.setlist-demo/attempts/<build result key>` on the agent, so a restart of the
same build passes. Builds 4, 8, 12 ... of `SETLIST-IT` fail first. A marker
older than 24 hours no longer counts. Clear markers with:

```bash
rm -rf ~/.setlist-demo/attempts
```

## Running the lab on a Linux computer (kind)

`make bamboo` assumes Rancher Desktop. Where Bamboo runs in a kind cluster
instead (docker container `<name>-control-plane`):

```bash
docker exec <name>-control-plane cat /etc/kubernetes/admin.conf > ~/.forgelab/kubeconfig-lab
# point `server:` at https://127.0.0.1:<the port docker publishes for 6443>
export KUBECONFIG=~/.forgelab/kubeconfig-lab
kubectl -n ci port-forward pod/bamboo-0 8085:8085 54663:54663 &
AGENT_HOME=~/.forgelab/bamboo-agent-home-lab infra/agent/install_agent.py
# seed `agent.role=host` in $AGENT_HOME/bin/bamboo-capabilities.properties, then run the agent
# with KUBECONFIG exported so deploy and smoke reach the cluster
```

`setlist_step.py deploy` detects a kind node (a docker container named like a
cluster node) and loads the freshly built image into it; on Rancher Desktop
the image store is shared and nothing is loaded. Approve the agent once in
Administration > Agents (Agent authentication tab), and publish with a personal access token for an admin
(`~/.forgelab/bamboo_pat`).

Publish the plans with
`mvn -q compile exec:java -Dexec.mainClass=lab.setlist.SetlistSpec` from
`bamboo-specs/`, or let `make specs-publish` do it. The setlist-service
repository must be public: Bamboo checks it out without credentials.

Plans allow one concurrent build in this Bamboo licence, so a running
`SETLIST-LOAD` (about three minutes) makes every other build wait in the queue.
