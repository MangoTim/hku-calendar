<!-- cover-title: HKU ENGG Intranet -->
<!-- cover-subtitle: Setup Cheat Sheet — from nothing to DEV / UAT / PROD -->
<!-- cover-tagline: Step 0 to Step 21. Copy, paste, check. No gaps. -->
<!-- cover-note: This is the **build** sheet — it takes three bare virtual machines to a running intranet on DEV, UAT and PROD. For *running* the lab afterwards, use `COMMAND-SHEET.docx`; for the reasoning behind the design, read `FROM-ZERO.docx`. -->
<!-- cover-meta: Document | SETUP-CHEATSHEET.md (the source of truth) → SETUP-CHEATSHEET.docx -->
<!-- cover-meta: Scope | 3 bare VMs → CI host → DEV → UAT → PROD, in order -->
<!-- cover-meta: Hosts | 192.168.147.110 (DEV + CI) · .111 (UAT) · .112 (PROD) -->
<!-- cover-meta: Repository | https://github.com/MangoTim/hku-calendar — branch `demo` -->
<!-- cover-meta: Runtime | Bun 1.4.5 · oven/bun:1.4-alpine · Podman 5.4.0 + crun · RHEL 9.6 -->
<!-- cover-meta: CI band | Trivy + `bun audit` — no commercial scanner, no licence -->
<!-- cover-meta: Date | 2026-12-07 -->

# SETUP CHEAT SHEET — from nothing to DEV / UAT / PROD

Everything you need, in order, as commands. Work down the page.

**The shape you are building:**

```
  your workstation ──git──▶ github.com/MangoTim/hku-calendar @ demo
                                        │
        ┌───────────────────────────────┼───────────────────────────────┐
        ▼                               ▼                               ▼
  .110 DEV + CI                   .111 UAT                        .112 PROD
  Jenkins :8081                   app :8095                       app :8095
  registry :8082                  db engg_intranet_uat            db engg_intranet
  app :8095                       its own PostgreSQL              its own PostgreSQL
  db engg_intranet_dev
```

**One database per host.** The DEV database is the only one a build can reach.

---

## Step 0 — What you need before you start

Nothing in Step 1 onward works until these are in place.

### 0a. The three virtual machines

| | `.110` | `.111` | `.112` |
|---|---|---|---|
| OS | RHEL 9.x | RHEL 8.x or 9.x | RHEL 8.x or 9.x |
| static IP | `192.168.147.110` | `192.168.147.111` | `192.168.147.112` |
| root login by password | yes (lab only) | yes | yes |
| also runs | Jenkins + registry + the DEV site | the UAT site | the PROD site only |

> **`.112` does not exist yet** (checked 2026-12-07: no ping, no ARP entry, no
> listening port). Create the VM first, then do Steps 11 and 12 on it. Steps 1
> to 10 do not need it.

### 0b. The packages to install

On the **CI host** `.110`:

```bash
dnf install -y podman firewalld curl openssl openssh-clients
```

| package | what it is for |
|---|---|
| `podman` | the registry, the Jenkins agent and every Trivy scan are containers |
| `firewalld` | 8081 and 8082 have to be reachable |
| `curl` | the registry's v2 API is asked for manifest digests |
| `openssl` | the admin password and the SSH key |
| `openssh-clients` | provides `ssh-keygen` — the lab's SSH key |

On **each site host** `.110`, `.111`, `.112`:

```bash
dnf install -y podman python39 policycoreutils-python-utils
```

| package | what it is for |
|---|---|
| `python3` | the inventory pins `ansible_python_interpreter=/usr/bin/python3` — the system interpreter, whatever version the host's OS ships. On **Ubuntu 26.04** that is 3.14 and there is **no `python3.9` package at all**; on RHEL 9 the pin needs the `python39` package |
| `policycoreutils-python-utils` | provides `semanage`. Without it the PostgreSQL container cannot read its own init directory: `can't open '/docker-entrypoint-initdb.d/': Permission denied` |
| `podman` | the site's own PostgreSQL container and the application container |

> These hosts are **not** subscribed to a RHEL repository, so
> `dnf install postgresql-server` cannot work. That is why the database is a
> `postgres:14-alpine` container instead of a native server.

### 0c. The container images — nothing to download by hand

Podman pulls these on first use. All of them come from Docker Hub.

| image | pulled by | when |
|---|---|---|
| `oven/bun:1.4` and `oven/bun:1.4-alpine` | the app build | Step 13 |
| `docker.io/library/postgres:14-alpine` | each site's database | Step 8 / 10 / 12 |
| `docker.io/library/registry:2` | the registry | Step 4 |
| `docker.io/jenkins/jenkins:2.568.3` | the agent image build | Step 4 |
| `docker.io/aquasec/trivy:0.76.1` + `trivy-db:2` | every scan | Step 13 |

### 0d. The workstation

```bash
git --version
ssh -V
```

And a browser, for the Jenkins UI.

### 0e. The network must allow these

| from | to | port | for |
|---|---|---|---|
| your workstation | `.110` | 8081 | the Jenkins UI |
| your workstation | `.110` | 8082 | the registry API |
| your workstation | any site | 8095 / 8095 / 8095 | the site |
| `.111`, `.112` | `.110` | 8082 | pulling the image |
| `.110` (CI) | `.111`, `.112` | 22 | Ansible deploying them |
| `.110` (CI) | `github.com` | 443 | checkout, and the `pollSCM` trigger |

`.110` → `192.168.147.52` (the self-hosted GitLab) **does not work** from this
lab. That is why the SCM is GitHub.

---

## Step 1 — Get the code

**On your workstation.** One clone serves all three environments.

```bash
git clone https://github.com/MangoTim/hku-calendar.git
cd hku-calendar
git checkout demo
```

What is in the clone:

| path | what it is |
|---|---|
| the repo root (`src/`, `server/`, `package.json`, `Containerfile`, `VERSION`) | **the application** |
| `pipeline/` | the machinery that ships it — Jenkinsfile, CI host, Ansible |
| `pipeline/ci/` | the bundle you copy to the CI host (Step 4) |
| `sites/dev`, `sites/uat`, `sites/prod` | the three site bundles (Steps 7–12) |

Check you are on the right branch and the right version:

```bash
git branch --show-current          # demo
cat VERSION                        # 1.1
```

> The application lives in the same repository as the pipeline. That is why
> every job's *Script Path* points **into** `pipeline/`.

**The git is prepared twice — and both halves are needed.**

| who clones | what it clones | from where | when |
|---|---|---|---|
| you, on your workstation | the whole repo at `demo` | GitHub | Step 1 — it gives you the two bundles you `scp` to the hosts |
| the Jenkins controller | the repo at `demo`, as the *pipeline* | GitHub | every build — this is the Jenkinsfile itself |
| the Jenkins controller | the repo at the **tag** `demo-v1.0.1`, as the *application* | GitHub | every build — this is what gets built into the image |

The controller never sees your laptop. **If the branch or the tag is not on
GitHub, there is nothing to build** — that is Step 2, and it has to happen
before the CI host is even installed.

---

## Step 2 — Make sure GitHub has what the pipeline will read

The controller checks out `*/demo` **from GitHub**, not from your laptop. Any
commit that is only local is invisible to it.

```bash
git push github demo
git ls-remote --heads github demo
git ls-remote --tags  github | grep demo-v1.0.1
```

The tag matters as much as the branch. `pipeline/Jenkinsfile` (line 707) pins:

```
APP_REF  = 'demo-v1.0.1'
```

A **branch** is refused by the build (*"BLOCKED: APP_REF is a BRANCH"*) because
a moving branch cannot produce reproducible bytes. If you change the app, cut a
new tag and update `APP_REF` to match.

The image tag comes from the repo-root `VERSION` file:

```
VERSION = 1.1     →     image tag = v1.1.<DDMMYY><NN>
```

---

## Step 3 — CI host `.110`: install the packages

```bash
ssh root@192.168.147.110
dnf install -y podman firewalld curl openssl openssh-clients
```

```bash
for tool in podman firewall-cmd curl openssl ssh-keygen python3; do
    command -v "${tool}" >/dev/null 2>&1 || echo "MISSING: ${tool}"
done
```

All seven must print nothing.

---

## Step 4 — Copy the CI bundle to `.110` and run the installer

**On your workstation:**

```bash
scp -r pipeline/ci root@192.168.147.110:/root/hku-ci
```

The installer needs the **whole directory** — it builds the agent image from
`Containerfile.jenkins` and applies the job definitions from `jobs/`.

**On `.110`:**

```bash
ssh root@192.168.147.110
cd /root/hku-ci
bash install-ci-host.sh
```

It is **idempotent** — run it again and it changes only what it must. The
first run takes several minutes (it pulls the Jenkins base image and ~95
plugins).

| it does | what |
|---|---|
| 1 | sets `short-name-mode = "permissive"` in `/etc/containers/registries.conf` — RHEL 9's `"enforcing"` kills every build with *"short-name resolution enforced but cannot prompt without a TTY"* |
| 2 | `systemctl enable --now podman.socket` — the agent drives the **host's** podman over this socket |
| 3 | creates the volumes `registry_data`, `jenkins_data`, `trivy-cache` |
| 4 | generates the lab's SSH key `/etc/hku-ci/ssh/id_intranet_lab_rsa` (4096-bit RSA) — **only if it is not already there** |
| 5 | builds the agent image `hku-jenkins-with-podman:latest` |
| 6 | writes `hku-registry.service` and `hku-jenkins.service` and starts them |
| 7 | opens 8081 and 8082 in firewalld |
| 8 | writes the Jenkins admin password to `/etc/hku-ci/jenkins.env` (0600) and the API token to `/etc/hku-ci/admin-token.txt` (0600) |
| 9 | waits for the controller, then applies the three job definitions over the REST API |
| 10 | sets the **Jenkins Location URL** `http://192.168.147.110:8081/`, the SMTP relay and the admin mail address |

> Step 10 is not cosmetic. Without the Location URL a `pollSCM` build has no
> `BUILD_URL` in its environment snapshot and the first `sh` step dies with
> `BUILD_URL: parameter not set`.

---

## Step 5 — Verify the CI host

```bash
# the registry
curl -fsS http://192.168.147.110:8082/v2/_catalog

# the controller
curl -fsS -o /dev/null -w '%{http_code}\n' http://192.168.147.110:8081/login

# the three jobs
podman exec hku-jenkins ls /var/jenkins_home/jobs/
#   pipeline-dev   pipeline-prod   pipeline-uat

# the agent can drive the host's podman
podman exec hku-jenkins podman --remote info --format '{{.Host.Security.Rootless}}'
```

The Jenkins account is `admin`. Get the password — it is generated on the
host and never travels through Git, the image or a build:

```bash
ssh root@192.168.147.110 'cat /etc/hku-ci/jenkins.env'
```

---

## Step 6 — Put this lab's key into all three site bundles ⚠️

The `pipeline_ssh.pub` that ships in the repository belongs to the **old**
lab. Replace it with the one Step 4 just generated.

**On your workstation:**

```bash
scp root@192.168.147.110:/etc/hku-ci/ssh/id_intranet_lab_rsa.pub /tmp/lab_key.pub
for e in dev uat prod; do cp /tmp/lab_key.pub sites/$e/pipeline_ssh.pub; done
cat sites/dev/pipeline_ssh.pub
```

**Do this before Step 8.** `install.sh` copies `pipeline_ssh.pub` into
`~/.ssh/authorized_keys`, and a wrong key means every deploy fails with
*Permission denied (publickey)*.

---

## Step 7 — DEV host `.110`: install the packages

```bash
ssh root@192.168.147.110
dnf install -y podman python39 policycoreutils-python-utils
```

---

## Step 8 — Install the DEV site

**On your workstation:**

```bash
scp -r sites/dev root@192.168.147.110:/root/site-dev
```

**On `.110`:**

```bash
ssh root@192.168.147.110
cd /root/site-dev
bash install.sh
```

| it does | what |
|---|---|
| 1 | creates the site user `dev` — the site never runs as root — and `loginctl enable-linger` so the systemd **user** manager survives a reboot |
| 2 | creates the directories: `/home/dev/hku-intranet` (0755), `backups` (0777, **owned by `dev`**), `.ssh` (0700) |
| 3 | installs `pipeline_ssh.pub` into `~/.ssh/authorized_keys` (0600) |
| 4 | opens 8095 in firewalld. **5432 is not opened** — the database binds loopback only |
| 5 | writes `db.env` (0600): the PostgreSQL superuser password, the application role's password, the database name. **Created once**, read back on every later run |
| 6 | writes `env.list` (0600) from the template — the only place the secrets live. The DB password is copied from `db.env`, so the two files cannot disagree |
| 7 | creates `pg-init.d/`, labels it and `backups` as `container_file_t` (`semanage fcontext` + `restorecon`) |
| 8 | writes and starts `hku-postgres-dev.service` — rootful podman, `postgres:14-alpine`, `--network host`, `listen_addresses=127.0.0.1` |
| 9 | creates the role and the database if they are missing, then **proves** the application's own role can log in with the password in `env.list` — the exact login the application makes |

`install.sh` **does not install the application**. That is the pipeline's job,
from the image the pipeline built, scanned and pushed.

---

## Step 9 — Verify the DEV host

```bash
# the database container
podman ps | grep hku-postgres-dev

# the database is up and the superuser can log in
podman exec hku-postgres-dev /usr/local/bin/pg_isready -h 127.0.0.1 -p 5432 -U dbadmin -d postgres

# the secrets exist and are 0600
ls -l /home/dev/hku-intranet/env.list /home/dev/hku-intranet/db.env
```

---

## Step 10 — Install the UAT site on `.111`

Identical to Steps 7–9 with the UAT bundle and the UAT host.

**On your workstation:**

```bash
scp -r sites/uat root@192.168.147.111:/root/site-uat
```

**On `.111`:**

```bash
ssh root@192.168.147.111
dnf install -y podman python39 policycoreutils-python-utils
cd /root/site-uat
bash install.sh
```

Then check it, plus the ARP pin that Step 10 of `install.sh` installs:

```bash
podman ps | grep hku-postgres-uat
podman exec hku-postgres-uat /usr/local/bin/pg_isready -h 127.0.0.1 -p 5432 -U dbadmin -d postgres
systemctl status hku-ci-host-pin.service
ip neigh show 192.168.147.110     # must say PERMANENT
```

> The pin matters because **another machine on this LAN also answers for
> `192.168.147.110`**. Without the pin, roughly half the image pulls land on
> the wrong machine and the deploy fails with a timeout.

---

## Step 11 — Install the PROD site on `.112`

Identical, with the PROD bundle. PROD's container is `hku-intranet` and its
unit is `hku-intranet.service` — no `-prod` suffix.

**On your workstation:**

```bash
scp -r sites/prod root@192.168.147.112:/root/site-prod
```

**On `.112`:**

```bash
ssh root@192.168.147.112
dnf install -y podman python39 policycoreutils-python-utils
cd /root/site-prod
bash install.sh
```

---

## Step 12 — Verify the PROD host

```bash
podman ps | grep hku-postgres-prod
podman exec hku-postgres-prod /usr/local/bin/pg_isready -h 127.0.0.1 -p 5432 -U dbadmin -d postgres
systemctl status hku-ci-host-pin.service
```

---

## Step 13 — Run the DEV job

The DEV job has a **timer**: it polls GitHub every five minutes and builds
when the branch has moved. To force it, open the job and press *Build Now*:

```
http://192.168.147.110:8081/job/pipeline-dev/
```

`pipeline-dev` runs `pipeline/Jenkinsfile` with `DEPLOY_UAT = false`:

| stage | what it does |
|---|---|
| Checkout | this repository, `demo`, from GitHub — public, no credential |
| Fetch App Source | clones the app at the pinned **tag** `demo-v1.0.1` and records the commit |
| Resolve Version | reads `VERSION` → `1.1`, so the tag is `v1.1.<DDMMYY><NN>` |
| Code Scan | `trivy fs --scanners secret` on the source **and** `bun audit` on both lockfiles |
| Build Image | `podman build` of the builder stage and the runtime stage |
| Push to Registry | `podman push`, then **proves the pushed digest is the scanned digest** |
| Image Scan | `trivy config` on the Containerfile (DS002 — must not run as root) + `podman image inspect` on the built image's `User` + `trivy image` on the libraries and the OS packages |
| Deploy & Verify | boots the image once on the CI host against a throwaway database, to prove it starts |
| Deploy DEV | Ansible → `.110:8095`, then checks the database it is connected to |

The DEV job's tag ends in **`-dev`** — `v1.1.<DDMMYY><NN>-dev`. Build numbers
are per job, so without the suffix two jobs could mint the same tag for
different bytes and the second push would overwrite the first.

**The DEV job stops after `Deploy DEV`.** It never reaches UAT and never
writes a promotion record.

> The first build is slow. The Trivy database (~100 MB) and the
> misconfiguration rules are downloaded on the first run and then cached in
> the `trivy-cache` volume. Only the first build pays this.

**Verify:**

```bash
curl -s http://192.168.147.110:8095/health/ready
# {"status":"ok","db":"ok","database":"engg_intranet_dev"}
```

The database name in the answer is the quickest proof that DEV is DEV.

---

## Step 14 — Run the UAT job

**A human starts this one.** It has no trigger at all.

```
http://192.168.147.110:8081/job/pipeline-uat/     →  Build Now
```

Same Jenkinsfile with `DEPLOY_UAT = true`, so it does everything the DEV job
does **and then**:

| stage | what it does |
|---|---|
| Deploy UAT | Ansible → `.111:8095`, then checks the database it is connected to |
| Record Promotion | writes `uat-<build number>.env` and `latest.env` under `/var/jenkins_home/promotions/intranet/` |

The promotion record is a small `KEY=VALUE` file. It is **a file** because the
controller has no `parameterized-trigger` and no `copy-artifact` — but both jobs
run in the same container on the same volume, so a file under `JENKINS_HOME`
does the job. It survives a container recreate, because `JENKINS_HOME` is the
`jenkins_data` volume.

**Verify:**

```bash
curl -s http://192.168.147.111:8095/health/ready
# {"status":"ok","db":"ok","database":"engg_intranet_uat"}

ssh root@192.168.147.110 \
  'podman exec hku-jenkins cat /var/jenkins_home/promotions/intranet/latest.env'
```

The record names the image, the digest, the app commit and the UAT endpoint.
**PROD is promoted from this file and nothing else.**

---

## Step 15 — Test UAT by hand

Open `http://192.168.147.111:8095` and use the site. There is **no clock on
this** — it can take an hour or a day.

Re-running the UAT job later replaces UAT with a new tag and records it as the
newest promotion. PROD keeps running the old one until somebody approves —
that is the whole point of the gate.

---

## Step 16 — Run the PROD job

```
http://192.168.147.110:8081/job/pipeline-prod/   →  Build with Parameters
```

| parameter | default | meaning |
|---|---|---|
| `PROMOTION_ID` | `latest` | `latest` promotes the most recent UAT run; `uat-<n>` promotes a specific earlier one |
| `MAX_AGE_HOURS` | `72` | how old the promotion record may be |

| stage | what it proves | if it fails |
|---|---|---|
| Load Promotion Record | there is a record for that `PROMOTION_ID` | *"No UAT promotion has been recorded — run the `pipeline-uat` job first"* |
| Verify Promotion (digest) | the tag in the registry still points at the recorded bytes | *"the tag no longer points at the recorded digest"* |
| Verify Promotion (UAT) | UAT is still running **that image** — not merely up | *"UAT is no longer running the tested image"* |
| Verify Promotion (age) | the record is not older than `MAX_AGE_HOURS` | *"the promotion record is N hours old, and the limit is M"* |
| Manual Approval | a human decides | the build aborts after 12 hours; PROD is untouched |
| Deploy PROD | Ansible → `.112:8095`, then checks the database | the Ansible failure |

The approval message carries the image reference, the registry digest, the
application commit, the UAT URL with the database it is serving, and the UAT
build number:

```
  image    : 192.168.147.110:8082/hku-intranet:v1.1.30112601
  digest   : sha256:...
  app      : https://github.com/MangoTim/hku-calendar.git @ <commit>
  UAT      : http://192.168.147.111:8095/  (health ok, database engg_intranet_uat)
  UAT build: #14   (recorded 2026-11-30T16:40:12+08:00)
  PROD     : http://192.168.147.112:8095/
```

UAT and PROD run the **same tag**. The approval decides *whether* those exact
bytes reach production, never *which* bytes that is.

**Verify:**

```bash
curl -s http://192.168.147.112:8095/health/ready
# {"status":"ok","db":"ok","database":"engg_intranet"}
```

---

## Step 17 — Check the running image on each site

The image on the host must match the promoted tag.

```bash
ssh dev@192.168.147.110  'systemctl --user status hku-intranet-dev.service; podman images'
ssh uat@192.168.147.111  'systemctl --user status hku-intranet-uat.service; podman images'
ssh prod@192.168.147.112 'systemctl --user status hku-intranet.service;     podman images'
```

> `podman ps` **as root does not show these containers** — they are rootless,
> under the site user. Use
> `su - dev -c "XDG_RUNTIME_DIR=/run/user/$(id -u dev) podman ps"`. The
> `XDG_RUNTIME_DIR` must be set **inside** the `su`; `su -` resets it and you
> get *"Failed to connect to bus: No medium found"*.

---

## Step 18 — The final check

```bash
# the three sites — the database name is the proof they are different
curl -s http://192.168.147.110:8095/health/ready   # engg_intranet_dev
curl -s http://192.168.147.111:8095/health/ready   # engg_intranet_uat
curl -s http://192.168.147.112:8095/health/ready   # engg_intranet

# the CI host
curl -fsS http://192.168.147.110:8082/v2/_catalog
curl -fsS -o /dev/null -w '%{http_code}\n' http://192.168.147.110:8081/login
podman exec hku-jenkins ls /var/jenkins_home/jobs/

# the promotion record
podman exec hku-jenkins cat /var/jenkins_home/promotions/intranet/latest.env

# the database is loopback-only — from the LAN it must not answer
psql -h 192.168.147.111 -U engg_uat -d engg_intranet_uat   # hangs, then refused
```

`/health/ready` is **anonymous** — 200 with the database name when the
database answers, 503 with the same name plus the error when it does not.

---

## Step 19 — The traps that cost you an afternoon

| symptom | cause | fix |
|---|---|---|
| **A push built both jobs and UAT was overwritten** | the Jenkinsfile still carries a `triggers { pollSCM }` block — it applies to every job that runs the file | the trigger belongs in the **job** definition: `pipeline/ci/jobs/pipeline-dev.xml` carries it, `pipeline-uat.xml` does not. Remove the `triggers` block from the Jenkinsfile and re-apply the job definitions |
| **The UAT job deployed UAT when it should have deployed DEV only** | the `DEPLOY_UAT` parameter was not applied to the job | the parameter lives in the job definition (`pipeline/ci/jobs/*.xml`), not in a `parameters` block in the Jenkinsfile — a Declarative `parameters` block is re-applied on **every** run |
| `Permission denied (publickey)` in the deploy stage | the site's `authorized_keys` holds the **old lab's** public key | Step 6, then re-run that site's `install.sh` |
| `script.sh.copy: 20: BUILD_URL: parameter not set` | the controller has no Jenkins Location URL | set it to `http://192.168.147.110:8081/`. `install-ci-host.sh` does it |
| `SMTP connection error` from the `emailext` step | the Extended Email Publisher still points at `localhost:25` | set the relay to `systex.com.hk:25`, no credentials, no TLS, and the System Admin E-mail address to a full address |
| `Cannot connect to the Docker daemon` in a build step | `podman.socket` is not enabled | `systemctl enable --now podman.socket` on `.110`, then restart the controller |
| `short-name resolution enforced but cannot prompt without a TTY` | RHEL 9 ships `short-name-mode = "enforcing"` | set it to `"permissive"` in `/etc/containers/registries.conf` |
| `BLOCKED: the runtime image runs as root` | the built image's `Config.User` is empty or `root` | the Containerfile ends with `USER bun`, before `CMD` |
| `BLOCKED: APP_REF is a BRANCH` | `APP_REF` points at a branch, not a tag | cut a tag and update `APP_REF` in `pipeline/Jenkinsfile` |
| `the ansible interpreter ... is not usable` | the inventory pins an interpreter the host does not have | **Ubuntu**: the pin must be `/usr/bin/python3` (3.14); `python3.9` is not installable. **RHEL 9**: `dnf install -y python39` |
| `ls: can't open '/docker-entrypoint-initdb.d/': Permission denied` | SELinux: a container process runs as `container_t`, which may not read `user_home_t` | install `policycoreutils-python-utils` and re-run `install.sh` |
| `lsetxattr(... /backups: operation not permitted` and the site never starts | the backups directory is root-owned | `install.sh` creates it `0777 -o <site user> -g <site user>` |
| The site answers on the host but `http://192.168.147.<n>:<port>/` returns nothing | `HOST=127.0.0.1` in the env file | `HOST` must be `0.0.0.0` — the server does `app.listen(PORT, process.env.HOST \|\| '0.0.0.0')` |
| The deploy fails with `connection refused` and the registry is healthy | **another machine on the LAN also answers for the CI host's address** | `arping -I ens192 -c 3 192.168.147.110` on the site host — more than one MAC means a contested address. `hku-ci-host-pin.service` pins it |
| `ssh` to `.110` returns `Connection refused` now and then | the same contested address | the site hosts pin the entry and are unaffected; from outside the lab, retry |
| `another build has been deploying DEV for 20 minutes` | the DEV deploy lock is held by a build that died | `flock` releases it when the process exits |
| The build hangs at *Manual Approval* | that is what the gate does | approve or abort it on `pipeline-prod` |
| `No UAT promotion has been recorded` | the PROD job found no record for that `PROMOTION_ID` | run `pipeline-uat` |
| `UAT is no longer running the tested image` | the UAT job was re-run after the human tested it | test UAT again, then promote the newest record |
| `ansible-playbook: not found` in the build | the agent image was rebuilt without ansible | rebuild it from `pipeline/ci/Containerfile.jenkins` |

---

## Step 20 — Two files on each host

Each site has **two** environment files, and this trips people up.

| file | who writes it | what it is |
|---|---|---|
| `env.list` | `sites/<env>/install.sh` from the template | **the source of truth** |
| `hku-intranet-<env>.env` | the Ansible role (`intranet_env_source` → `intranet_env_file`) | the derived file the container's `--env-file` points at |

The role rewrites **`PORT` and `DB_NAME` only** — the role, the password and
the cookie secret are copied, not retyped. **The role skips deriving when the
target already exists**, so a change to `HOST` in `env.list` reaches the
container only if the derived file is **deleted** first. PROD has no derived
file: its `env_file` *is* `env.list`.

---

## Step 21 — Where the detail lives

| | |
|---|---|
| running the lab afterwards | `COMMAND-SHEET.docx` — every command, in order |
| the full build guide with the reasoning | `FROM-ZERO.docx` |
| the day-two document | [`../RUNBOOK.md`](../RUNBOOK.md) — running a build, reading a failure, rolling back |
| the design, and why | [`../README.md`](../README.md) |
| the CI host | [`../ci/README.md`](../ci/README.md) |
| the deployment | [`../ansible/README.md`](../ansible/README.md) |
| the site bundles | [`../../sites/README.md`](../../sites/README.md) |
| the jobs (the trigger and the parameter live here) | [`../ci/jobs/`](../ci/jobs/) |

---

## The whole thing, condensed

```
Step  0   three VMs, the packages, the network
Step  1   git clone → checkout demo
Step  2   git push github demo   +   the demo-v1.0.1 tag must exist
Step  3   dnf install on .110 (CI host)
Step  4   scp pipeline/ci → .110   +   bash install-ci-host.sh
Step  5   verify the registry, the controller, the three jobs
Step  6   copy the CI public key into sites/{dev,uat,prod}/pipeline_ssh.pub
Step  7   dnf install on .110 (site)
Step  8   scp sites/dev → .110   +   bash install.sh
Step  9   verify hku-postgres-dev
Step 10   scp sites/uat → .111   +   bash install.sh   +   verify + the ARP pin
Step 11   scp sites/prod → .112  +   bash install.sh
Step 12   verify hku-postgres-prod
Step 13   pipeline-dev   →   DEV is up on :8095
Step 14   pipeline-uat   →   UAT is up on :8095   +   the promotion record
Step 15   test UAT by hand
Step 16   pipeline-prod  →   approval   →   PROD is up on :8095
Step 17   the running image on each site matches the promoted tag
Step 18   the final check of all three
```
