# The HKU ENGG Intranet CI/CD pipeline — the independent DEV/UAT/PROD lab

The pipeline that takes the intranet application from a commit on GitHub
to a running container on DEV and UAT, and — **after a human has tested
it** — the **same bytes** on production.

It is **two Jenkins jobs**, not one:

```
GitHub ─▶ [ pipeline-uat ] ──▶ registry (192.168.147.110:8082)
           code scan → build → push → image scan → DEV → UAT → record the promotion
           (Trivy,     (podman)  (registry)  (Trivy   .110:8096  .111:8097
            bun audit)                       only)   engg_..._dev engg_..._uat
                                                          │
                                     the human tests UAT   │
                                                          ▼
                              [ pipeline-prod ]  ──▶ PROD
                              load the record → verify → APPROVAL → deploy
                                                             .112:8093
                                                             engg_intranet
```

The split is the point. The UAT job **finishes** and leaves UAT running;
the human test happens *between* the two jobs — an hour later, overnight,
whatever. The PROD job is started by hand, and it promotes the exact bytes
that were tested.

---

## This lab shares nothing with the old one

The `.103 / .104 / .105` lab is still running, and the live site on
`.105` is still being tested from outside through its ngrok tunnel. This
pipeline is **independent** of it:

| | the old lab | this lab |
|---|---|---|
| controller | `.104:8081` | `.110:8081` |
| registry | `.104:8082` | `.110:8082` |
| SCM | the self-hosted GitLab at `.52` | **GitHub** |
| branch | `main` | `demo` |
| hosts | `.103` / `.104` / `.105` | `.110` / `.111` / `.112` |
| databases | one PostgreSQL holding two databases | **one PostgreSQL per host** |
| SSH key | `id_rhai108_rsa` | `id_intranet_lab_rsa` |

Not one of these is shared: not a host, not a database, not a job, not a
credential. Pushing to `demo` cannot start the old lab's job, and nothing
here can reach the live site.

The GitHub choice is **forced by the network**: the GitLab server at
`192.168.147.52` is not reachable from `.110`, `.111` or `.112`, while
`github.com` is. The repository is public, so the clone needs no
credential — which is acceptable because the source contains no secret:
the credentials live on the hosts, in the environment file, and never
travel through Jenkins.

---

## What is in this repository

| | |
|---|---|
| `Jenkinsfile` | the **UAT job** — every stage, in order |
| `Jenkinsfile.prod` | the **PROD job** — load the record, verify it, approve, deploy |
| `ansible/` | what actually puts the image on a site ([its own README](ansible/README.md)) |
| `scripts/` | the scan-gate helpers — `audit_scope.py`, `trivy_scope.py`, `build_report.py` |
| `ci/` | how to turn a bare host into the CI host ([its own README](ci/README.md)) |
| `docs/diagrams/pipeline/` | the design picture and the builder that draws it |
| `RUNBOOK.md` | day-two notes — running a build, reading a failure, rolling back |

**The application is in here too.** This one repository carries BOTH
halves: the React application in the repository root (`src/`, `server/`,
`public/`, the `Containerfile`), and the pipeline that ships it
(`pipeline/`). The `Fetch App Source` stage clones it at a **pinned tag**
into `${WORKSPACE}/app`, so the artefact is exactly the commit that is
named — a moving branch can never sneak into a build.

---

## The lab layout

Three hosts, three databases, three of everything.

| Host | What it is | What runs there |
|---|---|---|
| `192.168.147.110` | **DEV + CI** | the intranet container on `:8096`, its own PostgreSQL, plus Jenkins (`:8081`) and the image registry (`:8082`) |
| `192.168.147.111` | **UAT** | the intranet container on `:8097` and its own PostgreSQL |
| `192.168.147.112` | **PROD** | the intranet container on `:8093` and its own PostgreSQL |

**ONE PostgreSQL per host, not one server with three databases.** Each host
runs its own database container, with its own role and its own password.
The database of one environment is not merely a different *name* on a
shared server — it is a different server, a different process and a
different set of credentials.

**Why CI sits with DEV and not with PROD.** The pipeline builds and pushes
images, which is untrusted work — it runs the application's install scripts
and third-party packages. The database is the asset that has to stay away
from untrusted work; the application host is a much smaller prize, and the
PROD container there runs as a non-root user out of a systemd unit that
the pipeline never touches. CI on the PROD box would mean a compromised
build owns the production host. With one database per host, the CI build
can only ever reach the DEV database — the one whose contents are meant to
be disposable.

**Why the database can follow the application onto its own host:** the
backup is a plain-JSON logical dump, not `pg_dump`'s custom archive
format, so the runtime image needs **no PostgreSQL client at all**. The
application talks to `127.0.0.1` over the host network and never needs to
reach another machine to find its data.

The registry is on the CI host, so UAT and PROD pull the image over the
network — the same path a real promotion takes.

---

## The stages

### Job `pipeline-uat` — build and deploy UAT

| Stage | What it does | Gate |
|---|---|---|
| `Checkout` | this repository, `demo` branch, from GitHub | |
| `Fetch App Source` | clones the repository at the pinned `APP_REF` **tag**, records the commit | |
| `Resolve Version` | reads `app/VERSION` → the `major.minor` of the image tag | |
| `Code Scan (secrets + dependencies)` | `trivy fs --scanners secret .` on the source, and `bun audit --json` — both sorted by `scripts/audit_scope.py` into what ships and what is only a build tool | **hard gate** |
| `Build Image` | `podman build` of the builder stage and the runtime stage | |
| `Push to Registry` | `podman push`, then proves the pushed digest is the scanned digest | |
| `Image Scan` | Trivy only: the Containerfile's own configuration (DS002 — the image must not run as root) and the `USER` of the image that was actually built, then Trivy on the library tree (sorted by `scripts/trivy_scope.py`) and on the OS packages | **hard gate** |
| `Deploy & Verify` | boots the image once on the CI host, against a throwaway database, to prove it starts | |
| `Deploy DEV (Database & Application)` | Ansible → `.110:8096`, then checks the database it is connected to | |
| `Deploy UAT (Database & Application)` | Ansible → `.111:8097`, then checks the database it is connected to | |
| `Record Promotion` | writes what was deployed — image, digest, app commit, UAT endpoint — to a file under `JENKINS_HOME` | |

This job never touches production. A push to `demo` starts it.

### Job `pipeline-prod` — promote what was tested

| Stage | What it does | Gate |
|---|---|---|
| `Checkout` | this repository, `demo` branch, from GitHub | |
| `Load Promotion Record` | reads the record the UAT job wrote; fails if there is none | |
| `Verify Promotion` | the tag still points at the tested bytes · UAT is still running that image · the record is not too old | **hard gate** |
| `Manual Approval` | a human decides whether production gets it | **human gate** |
| `Deploy PROD (Database & Application)` | Ansible → `.112:8093`, then checks the database it is connected to | |

This job has **no `triggers` block**, so a push can never start it. It
never builds and never pushes: the tag comes from the record.

The code scan runs **before** the build on purpose. The runtime image is
multi-stage: it ships `dist/` and `server/node_modules` but NOT the
frontend `node_modules`, so the frontend dependency tree (react, vite,
xlsx, react-router-dom, typescript) is invisible to an image scan — and
`xlsx` is bundled into `dist/assets/xlsx-*.js` as a minified chunk with no
package metadata, so no scanner can map it back to a version either. The
source scan sees the tree that the image does not.

---

## What counts as a finding

Neither `bun audit` nor Trivy can tell a **build tool** from a **delivered
package** on their own:

- `bun audit` reads the lockfile, and the lockfile holds both trees.
- Trivy reports the file it found the package in. `bun install` hoists, so
  `picomatch` sits at `app/node_modules/picomatch/package.json` whether it
  was reached through `vite` or not — the path hides the parent.

So the pipeline decides for itself, from the lockfiles, using the same rule
in both places:

| | SHIPPED — blocks the build | BUILD-ONLY — reported, does not block |
|---|---|---|
| `bun audit` | `scripts/audit_scope.py` | |
| Trivy (image) | `scripts/trivy_scope.py` | |

What each workspace ships is **not** the same:

| | what ships | why |
|---|---|---|
| frontend | its production closure | only the compiled `dist/` bundle is delivered — the frontend `node_modules` are not in the runtime image at all |
| server | its **whole** installed tree | the runtime image copies `server/` straight out of the builder, so `server/node_modules` — devDependencies included — really do reach the customer |

The match is by name **and** version, because the two workspaces can carry
the same package at different versions.

The one finding this currently keeps out of the way is **picomatch 4.0.7**
(`GHSA-fc5q-39xc-vjpf`, HIGH, ReDoS) — the latest release, so there is no
fixed version to install, and it is reached only through `vite`. It is
printed in both reports, every build, with the path that reaches it.

A report that cannot be read is **not** a pass: both scripts exit 2 and the
gate blocks, because "not verified" must never look like "clean". Secrets
are never scoped — a hardcoded credential is a finding wherever it is, so
a secret always blocks.

---

## The scanner: Trivy, and nothing else

The CI band buys **no commercial scanner**. Everything it runs is **Trivy**,
Apache-2.0 (`github.com/aquasecurity/trivy`), executed as a container
inside the build. The `aquasec` in `docker.io/aquasec/trivy` is the Docker
Hub **publisher namespace** for that same open-source project — its
canonical home is `ghcr.io/aquasecurity/trivy` — and `aquasec/trivy-db:2`
is the open vulnerability database. There is no console to log into, no
licence, no account and no credential.

Five checks, all of them hard gates:

| | what it looks at | what it catches |
|---|---|---|
| `trivy fs --scanners secret` | the source tree | a hardcoded credential |
| `bun audit` | the two lockfiles | a dependency advisory |
| `trivy config` | the Containerfile | **DS002** — the last `USER` must not be `root` (HIGH) |
| `podman image inspect` | the image that was **actually built** | the same rule, against the artefact rather than the file |
| `trivy image` | the library tree and the OS packages | a CVE in something that ships |

**The one gap, stated plainly: malware.** The Trivy plugin that would have
covered it has been withdrawn upstream — its repository is gone and it is no
longer in the Trivy plugin index. That is a real reduction in coverage
against the commercial policy it replaces, and it is named here rather than
quietly dropped. If the customer needs malware scanning, it has to come from
somewhere else.

---

## The vulnerability report — one page, image and code

Every build writes **`vulnerability-report.html`** and archives it with the
other artefacts, so it is downloaded from the build page like any Jenkins
artifact. It is the open-source replacement for the console dashboard, and it
covers **more** than the dashboard did: the console showed the image only.

`scripts/build_report.py` renders it out of the scan output that is already
on disk — no second scan, no new data source:

| Section | Where the findings come from |
|---|---|
| 1. Image — OS packages of the runtime base | `trivy-os-report.json` |
| 2. Image — library dependencies | `trivy-report.json` — the builder stage, which still holds the frontend dependency tree |
| 3. Image — secrets in the layers | `trivy-report.json` |
| 4. Code scan — secrets in the source tree | `trivy-secret-report.json` |
| 5. Code scan — dependency advisories | `bun-audit-root.json`, `bun-audit-server.json` |

Every row carries the package, the advisory ID, the severity, the installed
and fixed versions, the **scope** — SHIPPED or BUILD-ONLY, worked out from
the lockfiles by the same rule the gates use — the path that reaches the
package and the links.

**Every severity is listed**, LOW and MEDIUM included — a reader is entitled
to the whole list, and hiding the lower findings would be its own kind of
misleading. The **HIGH and CRITICAL rows are tinted**, because those are the
ones that matter, and every vulnerability table carries a **Gate** column
saying whether the finding stopped the build or was only reported.

Three things are deliberate:

- **Trivy's own HTML template is not enough.** `/contrib/html.tpl` renders one
  Trivy report at a time, and it renders vulnerabilities and
  misconfigurations — but **not secrets**. The `bun audit` findings are not
  Trivy findings at all. So the page is rendered by a script instead.
- **The report is generated before the gates**, so a BLOCKED build still
  leaves a report behind to diagnose.
- **A report that cannot be written fails the build.** An unreadable report
  must never look like a clean scan.

The page says the one gap out loud as well: it does **not** cover malware.

---

## What the approval decides

UAT and PROD run the **same tag** — the one the UAT build pushed and scanned.
The tag never changes between them. So the approval decides **whether** those
exact bytes reach production, never **which** bytes that is.

The message the human sees carries the image reference, the registry digest,
the application commit, the UAT URL with the database it is serving, and the
UAT build number the bytes came from:

```
  image    : 192.168.147.110:8082/hku-intranet:v1.1.30112601
  digest   : sha256:...
  app      : https://github.com/MangoTim/hku-calendar.git @ <commit>
  UAT      : http://192.168.147.111:8097/   (health ok, database engg_intranet_uat)
  UAT build: #14   (recorded 2026-11-30T16:40:12+08:00)
  PROD     : http://192.168.147.112:8093/
```

`input` is **core Jenkins** — no plugin is needed. `submitter` is deliberately
not set, so anybody with the right permission can approve.

---

## The promotion record — how the two jobs talk to each other

The PROD job cannot simply be told "deploy whatever UAT has", because by the
time it runs, UAT may have been redeployed. It is told **which bytes were
tested**, and it checks that they are still the ones on offer.

The UAT job writes that down as a small `KEY=VALUE` file, after its UAT health
and database checks have passed:

```
/var/jenkins_home/promotions/intranet/uat-<UAT build number>.env
/var/jenkins_home/promotions/intranet/latest.env
```

`JENKINS_HOME` lives in the `jenkins_data` volume, so a record survives a
container recreate — the same lifetime as the jobs and the credentials.

A **file** is the carrier because the controller has no `parameterized-trigger`,
no `copy-artifact` and no `job-dsl`: the usual
`build job: 'x', parameters: [...]` is not available. Both jobs run in the
same container on the same volume, so a file under `JENKINS_HOME` does the job.

Before the gate opens, the PROD job checks three things:

| Check | What it proves | What happens if it fails |
|---|---|---|
| the digest | the tag in the registry still points at the recorded bytes | **BLOCKED** — the tag was overwritten after the UAT test |
| the UAT site | UAT is still running **that image**, not merely up | **BLOCKED** — somebody re-ran the UAT job, so the evidence is gone |
| the age | the record is not older than `MAX_AGE_HOURS` (default 72) | **BLOCKED** — re-run the UAT job, or raise the parameter |

The UAT check is the one that is easy to overlook. "UAT is up" is not the same
as "UAT is running what you tested": re-running the UAT job replaces the site
while it still answers. The PROD job asks the running container for its image
reference and compares it with the record.

---

## What separates DEV, UAT and PROD

Not just a database name:

| | DEV | UAT | PROD |
|---|---|---|---|
| host | `192.168.147.110` | `192.168.147.111` | `192.168.147.112` |
| user | `dev` | `uat` | `rhai` |
| container | `hku-intranet-dev` | `hku-intranet-uat` | `hku-intranet` |
| systemd user unit | `hku-intranet-dev.service` | `hku-intranet-uat.service` | `hku-intranet.service` |
| port | 8096 | 8097 | 8093 |
| environment file | `/home/dev/hku-intranet/hku-intranet-dev.env` | `/home/uat/hku-intranet/hku-intranet-uat.env` | `/home/rhai/hku-intranet/hku-intranet.env` |
| database | `engg_intranet_dev` | `engg_intranet_uat` | `engg_intranet` |
| database role | `engg_dev` | `engg_uat` | `engg_prod` |
| database password | its own | its own | its own |
| database server | on `.110` | on `.111` | on `.112` |

The separation is now enforced by **geography as well as by roles**: the
databases are on three different machines, so no credential can reach
another environment's data even if it were copied. Within each host,
`pg_hba.conf` allows each role only from `127.0.0.1/32` and rejects
everything else, and the database binds the loopback address only.

The readiness endpoint reports the database the site is actually connected
to, and the pipeline asserts that value — so "UAT is a separate environment"
is **checked, not assumed**.

---

## One-time setup, before the first build

### On the CI host (`192.168.147.110`)

**One script does all of it:**

```bash
sudo bash pipeline/ci/install-ci-host.sh
```

It brings up the registry (`:8082`), the Jenkins controller (`:8081`), the
agent image, the `trivy-cache` volume, the lab's SSH key, the admin account
and the two jobs. See [`ci/README.md`](ci/README.md).

Nothing is needed for the scanner: the CI band is 100% open source, and the
Trivy image and its database are public.

### On each site host (`.110`, `.111`, `.112`)

**One script per host:**

```bash
sudo bash sites/<environment>/install.sh
```

It creates the site's own non-root user, the directories, the SSH key, the
firewall rule, the site's own environment file and the site's own PostgreSQL
container with its own database and its own role. See
[`sites/README.md`](../sites/README.md).

Each environment file holds that site's **own** database password, plus the
Entra and SSO secrets. It is never a copy of another site's file, and it
never travels through Jenkins.

> `SSO_COOKIE_SECRET` is not optional: the server refuses to start in
> production mode without it.

### The Jenkins jobs

Both are created by `pipeline/ci/install-ci-host.sh` from
`pipeline/ci/jobs/*.xml`, so the controller comes up with them already
there:

| | `pipeline-uat` | `pipeline-prod` |
|---|---|---|
| Definition | *Pipeline script from SCM* | *Pipeline script from SCM* |
| SCM | Git · `https://github.com/MangoTim/hku-calendar.git` | the same |
| Branch | `*/demo` | the same |
| Credentials | **none** — the repository is public | the same |
| Script Path | `pipeline/Jenkinsfile` | `pipeline/Jenkinsfile.prod` |
| Trigger | `pollSCM` — a push starts it | **none** — a human starts it |
| Parameters | none | `PROMOTION_ID` (default `latest`), `MAX_AGE_HOURS` (default `72`) |

The Script Path points **into** `pipeline/` because the repository root is
the application. The `demo` branch is the whole of this lab; `main` still
carries the older Aqua-era pipeline and the `.103/.104/.105` topology.

---

## The trigger

The pipeline does not have to be started from the Jenkins UI. The Jenkinsfile
declares

```groovy
triggers {
    pollSCM('H/5 * * * *')
}
```

`pollSCM` is a **core** Jenkins trigger — nothing to install. Every five
minutes Jenkins asks the job's own SCM whether `demo` has moved, and if it
has, the run starts. No button to press.

Only `pipeline-uat` carries the trigger. `pipeline-prod` has no `triggers`
block at all, so nothing ever starts it from a push — even though both jobs
share the same SCM. Production moves only when a person starts it.

**It polls the PIPELINE repository, not the application repository.** The
trigger derives the repositories it watches from the job's own SCM, so it
only ever watches this one. The application is moved forward by editing
`APP_REF` and letting the next pipeline build pick it up.

### Why not a webhook?

| | |
|---|---|
| no GitLab plugin | there is no `gitlab` plugin on this controller, and installing one needs a GitLab API token — and this lab has no token. |
| the GitHub plugin cannot stand in | `githubPush()` derives the repositories it watches by parsing a GitHub URL out of the job's SCM. A `git@host:path` URL is not one, so it would fire for nothing. |
| no stable public URL | Jenkins is on a private LAN. The only public URL it has is an **ephemeral Cloudflare quick tunnel**, whose hostname changes on every restart — so a hook pointed at it breaks as soon as the tunnel is restarted. |

`pollSCM` has none of those three problems. It costs one HTTPS round trip
every five minutes and it cannot break.

---

## The image tag

The image is tagged with a version, not a build counter:

```
v<major>.<minor>.<DDMMYY><NN>          e.g. v1.1.30112601
```

- `major.minor` comes from the `VERSION` file in the repository root.
- `DDMMYY` is the build date, pinned to Hong Kong time (the agent container
  runs UTC, the host runs America/New_York).
- `NN` is the UAT job's build number, zero padded. It is monotonic, so a tag is
  never reused and always maps back to exactly one **UAT** build.

Full reference: `192.168.147.110:8082/hku-intranet:v1.1.30112601`

**The PROD job never mints a tag.** Build numbers are per job, so
`pipeline-uat #1` and `pipeline-prod #1` on the same day would mint the *same*
tag — `v1.1.<DDMMYY>01` — for *different* bytes, and the second push would
silently overwrite the first in the registry. The PROD job therefore only ever
reads the registry: its tag and its digest come from the promotion record.

---

## Where things live

| | |
|---|---|
| the UAT pipeline | [`Jenkinsfile`](Jenkinsfile) |
| the production pipeline | [`Jenkinsfile.prod`](Jenkinsfile.prod) |
| the deployment | [`ansible/`](ansible/) — [its own README](ansible/README.md) |
| the CI host | [`ci/`](ci/) — [its own README](ci/README.md) |
| the site bundles | [`../sites/`](../sites/) |
| the picture | [`docs/diagrams/pipeline/`](docs/diagrams/pipeline/) |
| day-two notes | [`RUNBOOK.md`](RUNBOOK.md) |

## Running it by hand

### The pipeline

The UAT job starts on a push to `demo`, or by hand from the Jenkins UI
(*Build Now* on `pipeline-uat`). The PROD job is started by hand only
(*Build with Parameters* on `pipeline-prod`) — `PROMOTION_ID` defaults to
`latest`, which promotes the most recent UAT run.

### The deployment

To put an image on a site without running the pipeline at all:

```bash
cd pipeline/ansible
ansible-playbook -i inventory.ini deploy.yml \
    -e intranet_target=intranet_uat \
    -e intranet_image=192.168.147.110:8082/hku-intranet:v1.1.30112601
```

Add `--check --diff` first to see what would change.
