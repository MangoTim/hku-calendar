<!-- cover-title: HKU ENGG Intranet -->
<!-- cover-subtitle: From Zero to DEV / UAT / PROD -->
<!-- cover-tagline: Build guide for the independent lab — 192.168.147.110 (DEV + CI), .111 (UAT), .112 (PROD) -->
<!-- cover-note: This is the **independent** lab. It shares nothing with the `.103` / `.104` / `.105` lab where the live site is being tested from outside — not a host, not a database, not a Jenkins job, not a registry, not an SSH key. -->
<!-- cover-meta: Document | FROM-ZERO.md (the source of truth) → FROM-ZERO.docx -->
<!-- cover-meta: Scope | Three bare VMs → CI host → DEV → UAT → PROD -->
<!-- cover-meta: Hosts | 192.168.147.110 (DEV + CI) · .111 (UAT) · .112 (PROD) -->
<!-- cover-meta: Repository | https://github.com/MangoTim/hku-calendar — branch `demo` -->
<!-- cover-meta: Runtime | Bun 1.4.5 · oven/bun:1.4-alpine · Podman 5.4.0 + crun · RHEL 9.6 -->
<!-- cover-meta: CI band | Trivy + `bun audit` — no commercial scanner, no licence -->
<!-- cover-meta: Date | 2026-12-07 -->

# FROM ZERO — building the DEV / UAT / PROD lab

The complete, ordered path from **three bare virtual machines** to **a running
intranet on DEV, UAT and PROD**, with the pipeline that moves the same bytes
between them.

This is the **day-one** document. It says what to do, in what order, and how to
know each step worked. For *running* the thing afterwards see
[`../RUNBOOK.md`](../RUNBOOK.md); for *why* it is built this way see
[`../README.md`](../README.md).

> **This is the independent lab: `.110` (DEV + CI), `.111` (UAT), `.112` (PROD).**
> It shares nothing with the `.103` / `.104` / `.105` lab where the live site
> is being tested from outside — not a host, not a database, not a Jenkins job,
> not a registry, not an SSH key. Nothing here can start, stop or reconfigure
> anything in that lab.

---

## 0. The shape you are building

```
   the repository ──(public GitHub, no credential)──▶ the CI host
   MangoTim/hku-calendar @ demo

  ┌─ 192.168.147.110  DEV + CI ────────────────────────────────┐
  │   Jenkins controller   :8081                               │
  │   image registry       :8082   ◀── UAT and PROD pull here │
  │   Trivy cache          (a volume, no port)                │
  │   the DEV site         :8095   db engg_intranet_dev       │
  │   its own PostgreSQL    127.0.0.1:5432   (loopback only)  │
  └───────────────────────────────────────────────────────────┘
                            │
      a push ──▶ pipeline-dev ──▶ DEV only, stops
                            │
      a human ─▶ pipeline-uat ──▶ DEV, then UAT, then writes the promotion record
                            │
      the human tests UAT :8095
                            │
      a human ─▶ pipeline-prod ──▶ verify the record ──▶ APPROVAL ──▶ PROD

  ┌─ 192.168.147.111  UAT ────────────────────────────────────┐
  │   the UAT site      :8095   db engg_intranet_uat           │
  │   its own PostgreSQL  127.0.0.1:5432                      │
  └───────────────────────────────────────────────────────────┘

  ┌─ 192.168.147.112  PROD ───────────────────────────────────┐
  │   the PROD site     :8095   db engg_intranet               │
  │   its own PostgreSQL  127.0.0.1:5432                      │
  │   no CI on this box — never                                │
  └───────────────────────────────────────────────────────────┘
```

| | DEV | UAT | PROD |
|---|---|---|---|
| host | `192.168.147.110` | `192.168.147.111` | `192.168.147.112` |
| site user | `dev` | `uat` | `prod` |
| app port | 8095 | 8095 | 8095 |
| container | `hku-intranet-dev` | `hku-intranet-uat` | `hku-intranet` |
| systemd user unit | `hku-intranet-dev.service` | `hku-intranet-uat.service` | `hku-intranet.service` |
| database | `engg_intranet_dev` | `engg_intranet_uat` | `engg_intranet` |
| database role | `engg_dev` | `engg_uat` | `engg_prod` |
| environment file | `/home/dev/hku-intranet/env.list` | `/home/uat/hku-intranet/env.list` | `/home/prod/hku-intranet/env.list` |
| PostgreSQL container | `hku-postgres-dev` | `hku-postgres-uat` | `hku-postgres-prod` |

**One database per host.** Not one server with three databases. The database of
one environment is a different server, a different process and a different set
of credentials — so no copied credential can reach another environment's data.

**CI sits with DEV, never with PROD.** The pipeline builds and pushes images,
which is untrusted work. With one database per host, a build can only ever
reach the DEV database — the one whose contents are meant to be disposable.

### The runtime, as verified on the live hosts (2026-12-07)

| | |
|---|---|
| language runtime | **Bun 1.4.5** (Node is *not* in the image) |
| entrypoint | `bun run server/src/index.ts` — one process serves `/api/*` **and** the React bundle |
| container base | `oven/bun:1.4-alpine` → Alpine Linux v3.24 |
| container runtime | **Podman 5.4.0** (rootless on the sites, rootful on the CI host) with **crun 1.19.1** |
| host OS | RHEL 9.6 (Plow), kernel 5.14.0-570.12.1.el9_6 |
| frontend | React 19 + Vite 8, built with Bun, served as static files by the same Bun process |

---

## 1. What each host must already have

Nothing below is automated. Do it on the bare VMs **before** you run any script
in this document.

### 1.1 The three VMs

| | `.110` | `.111` | `.112` |
|---|---|---|---|
| OS | RHEL 9.x | RHEL 8.x or 9.x | RHEL 8.x or 9.x |
| static IP | `192.168.147.110` | `192.168.147.111` | `192.168.147.112` |
| hostname | `localhost.localdomain` is fine | same | same |
| `sshd` running | yes | yes | yes |
| root login by password | yes (lab only) | yes | yes |

> **`.112` does not exist yet.** Verified 2026-12-07 from `.111` on the flat
> LAN: 100% packet loss, no ARP entry, nothing listening on 22 / 8095 / 5432 /
> 8081. It has to be **created in the lab** before Phase B can run. `.110` and
> `.111` are already up.

### 1.2 Packages — CI host (`.110`)

`pipeline/ci/install-ci-host.sh` checks for these before it creates anything,
and stops with a clear message if one is missing:

```bash
for tool in podman firewall-cmd curl openssl ssh-keygen python3; do
    command -v "${tool}" >/dev/null 2>&1 || die "${tool} is not installed on this host"
done
```

| package | why |
|---|---|
| `podman` | the registry, the Jenkins agent and every Trivy scan are containers |
| `firewall-cmd` (firewalld) | 8081 and 8082 have to be reachable |
| `curl` | the registry's v2 API is asked for manifest digests |
| `openssl` | the admin password and the SSH key |
| `ssh-keygen` | the lab's SSH key |
| `python3` | the JSON in the token and the job answers is parsed with it |

### 1.3 Packages — each site host (`.110`, `.111`, `.112`)

```bash
dnf install -y python39 policycoreutils-python-utils podman
```

| package | why |
|---|---|
| `python3` | the inventory pins `ansible_python_interpreter=/usr/bin/python3` — the system interpreter, whatever version the host's OS ships. On **Ubuntu 26.04** that is 3.14 and there is **no `python3.9` package at all**: a `/usr/bin/python3.9` pin fails with *"the requested Python interpreter is not usable"*. On RHEL 9 the same pin needs the `python39` package. |
| `policycoreutils-python-utils` | provides `semanage`. Without it `install.sh` cannot label the bind-mounted directories `container_file_t`, and the PostgreSQL container cannot read its own init directory: `ls: can't open '/docker-entrypoint-initdb.d/': Permission denied`. |
| `podman` | the site's own PostgreSQL container and the application container. |

> **These hosts are not subscribed to a RHEL repository.** `dnf install
> postgresql-server` cannot work, which is why the database runs as a
> `postgres:14-alpine` container instead of a native server.

### 1.4 Network egress

The hosts pull from the internet:

| pulled by | from |
|---|---|
| the CI host | `docker.io` (`oven/bun:1.4-alpine`, `jenkins/jenkins`, `postgres:14-alpine`, `registry:2`, `aquasec/trivy`), `ghcr.io`, `github.com` |
| the site hosts | `docker.io` — the application image comes from **your own** registry on `.110:8082`, but `postgres:14-alpine` comes from Docker Hub |

And the LAN must allow:

| from | to | port | for |
|---|---|---|---|
| your workstation | `.110` | 8081 | the Jenkins UI |
| your workstation | `.110` | 8082 | the registry API |
| your workstation | any site | 8095 / 8095 / 8095 | the site |
| `.111`, `.112` | `.110` | 8082 | pulling the image |
| `.110` (CI) | `.111`, `.112` | 22 | Ansible deploying them |
| `.110` (CI) | `github.com` | 443 | checkout, and the `pollSCM` trigger |

**`.110` → `192.168.147.52` (the self-hosted GitLab) does NOT work** from this
lab. That is why the SCM is GitHub.

### 1.5 The repository

```bash
git clone https://github.com/MangoTim/hku-calendar.git
cd hku-calendar
git checkout demo
```

The `demo` branch is the whole of this lab. `main` still carries the older
Aqua-era pipeline and the `.103/.104/.105` topology.

> **The application lives in the same repository as the pipeline.** The repo
> root is the React app; `pipeline/` is the machinery that ships it. That is
> why every job's *Script Path* points **into** `pipeline/`.

---

## 2. The order that matters

These are the dependencies. Doing them out of order is the most common way to
lose an afternoon.

```
  ① push the demo branch to GitHub      ──┐
                                            ├──▶ ③ install-ci-host.sh  (creates the SSH key)
  ② the three VMs exist, packages in ─────┘         │
                                                      │  the key's PUBLIC half
                                                      ▼
                                     ④ copy it into sites/<env>/pipeline_ssh.pub
                                                      │
                                                      ▼
                                     ⑤ sites/<env>/install.sh  on each of the 3 hosts
                                                      │
                                                      ▼
                                     ⑥ pipeline-dev   → DEV is up
                                                      │
                                                      ▼
                                     ⑦ pipeline-uat   → UAT is up + promotion record
                                                      │
                                                      ▼
                                     ⑧ the human tests UAT
                                                      │
                                                      ▼
                                     ⑨ pipeline-prod  → PROD is up
```

**③ before ④** — the key does not exist until `install-ci-host.sh` generates it.
**④ before ⑤** — `install.sh` copies `pipeline_ssh.pub` into
`~/.ssh/authorized_keys`; if the public key is still the old lab's, Ansible
cannot log in and every deploy fails with *Permission denied (publickey)*.

---

## 3. Phase A — the CI host (`.110`)

### A0. Push the branch ⚠️ **do this first**

The controller checks out `*/demo` **from GitHub**, not from your workstation.
Any commit that is only on your laptop is invisible to the pipeline.

At the time of writing the local `demo` branch is **5 commits ahead of
`github/demo`**:

```
b4569de  Add the DEV job so a push deploys DEV and nothing else
b57c638  Leave the database host as a placeholder in the environment template
c098da2  Add the environment template the deployment checklist asks for
33ec430  Fold the controller's own settings into the CI host installer
9e609ee  Make the deployed site answer on the LAN, and the image pull survive a flaky link
```

`b4569de` is the one that matters most: it removes the `triggers` block from the
Jenkinsfile and makes the DEV job deploy **DEV only**. Until it is on GitHub the
controller still runs the old file and a push builds **both** jobs and
overwrites UAT.

```bash
git push github demo
git log --oneline -1 github/demo      # must equal your local demo
```

Also confirm the pinned application ref exists as a **tag** on GitHub — the
build refuses to use a branch:

```bash
git ls-remote --tags origin | grep demo-v1.0.1
```

`APP_REF` is `demo-v1.0.1` in `pipeline/Jenkinsfile` (line 707), and
`VERSION` in the repo root is `1.1`, so the image tag comes out as
`v1.1.<DDMMYY><NN>`.

### A1. Copy the CI bundle onto the host

The installer needs **the whole `pipeline/ci/` directory** on the host, because
it builds the agent image from `Containerfile.jenkins` and applies the job
definitions from `jobs/`.

```bash
scp -r pipeline/ci root@192.168.147.110:/root/hku-ci
ssh root@192.168.147.110 'ls -la /root/hku-ci'
```

### A2. Run the installer

```bash
ssh root@192.168.147.110
cd /root/hku-ci
sudo bash install-ci-host.sh
```

It is **idempotent** — run it again and it changes only what it has to. The
first run takes several minutes (it pulls the Jenkins base image and ~95
plugins).

What it does, in order:

| step | what |
|---|---|
| 0 | checks the six prerequisites from §1.2 and stops if one is missing |
| 1 | sets `short-name-mode = "permissive"` in `/etc/containers/registries.conf` — RHEL 9 ships `"enforcing"`, which kills every build with *"short-name resolution enforced but cannot prompt without a TTY"* |
| 2 | `systemctl enable --now podman.socket` — the agent drives the **host's** podman over this socket; without it the first `podman build` fails |
| 3 | creates the volumes `registry_data`, `jenkins_data`, `trivy-cache` |
| 4 | generates the lab's SSH key `/etc/hku-ci/ssh/id_intranet_lab_rsa` (4096-bit RSA) — **only if it is not already there** |
| 5 | builds the agent image `hku-jenkins-with-podman:latest` from `Containerfile.jenkins` |
| 6 | writes `hku-registry.service` and `hku-jenkins.service` and starts them |
| 7 | opens 8081 and 8082 in firewalld |
| 8 | generates the Jenkins admin password into `/etc/hku-ci/jenkins.env` (0600) and the API token into `/etc/hku-ci/admin-token.txt` (0600) |
| 9 | waits for the controller, then applies the three job definitions over the REST API |
| 10 | sets the **Jenkins Location URL**, the SMTP relay and the admin mail address |

> The Jenkins Location URL is not cosmetic. Without it a `pollSCM` build has no
> `BUILD_URL` in its environment snapshot and the first `sh` step dies with
> `BUILD_URL: parameter not set`. The installer sets it to
> `http://192.168.147.110:8081/`.

### A3. Verify the CI host

```bash
# the registry
curl -fsS http://192.168.147.110:8082/v2/_catalog

# the controller
curl -fsS -o /dev/null -w '%{http_code}\n' http://192.168.147.110:8081/login

# the three jobs
podman exec hku-jenkins ls /var/jenkins_home/jobs/
#   pipeline-dev  pipeline-prod  pipeline-uat

# the agent can drive the host's podman
podman exec hku-jenkins podman --remote info --format '{{.Host.Security.Rootless}}'
```

### A4. Collect the three things the next phase needs

```bash
# the public half of the SSH key — this goes into every site bundle
cat /etc/hku-ci/ssh/id_intranet_lab_rsa.pub

# the Jenkins admin password (this is what you log in with)
sudo cat /etc/hku-ci/jenkins.env
```

The admin account is `admin`. **The password is generated on the host and never
travels through Git, through the image or through a build** — so there is
nothing to copy out of the repository.

> **The bootstrap only runs on a FRESH `JENKINS_HOME`.** If the controller was
> installed by hand, the password in `jenkins.env` will not match the one the
> controller has. To reset it, use the script console
> (*Manage Jenkins → Script Console*):
> ```groovy
> def user = User.getById('admin', true)
> user.getProperty('Details').passwordHash =
>     '#jbcrypt:' + BCrypt.hashpw('<new password>', BCrypt.gensalt(10))
> user.save()
> ```

---

## 4. Phase B — the site hosts (`.110` DEV, `.111` UAT, `.112` PROD)

### B1. Copy each site bundle onto its host

Each bundle is self-contained: `site.conf`, `install.sh`, `env.list.template`,
`pg-init.d/`, `pipeline_ssh.pub` (and `ci-host-pin.sh` on UAT and PROD).

```bash
scp -r sites/dev  root@192.168.147.110:/root/site-dev
scp -r sites/uat  root@192.168.147.111:/root/site-uat
scp -r sites/prod root@192.168.147.112:/root/site-prod
```

### B2. Put **this lab's** public key into each bundle ⚠️

The `pipeline_ssh.pub` that ships in the repository belongs to the **old**
lab. A key that can reach one lab must not be able to reach the other. Replace
it with the one `install-ci-host.sh` just generated:

```bash
for e in dev uat prod; do
  cp /etc/hku-ci/ssh/id_intranet_lab_rsa.pub sites/$e/pipeline_ssh.pub
done
```

Do this **on your workstation** before copying the bundles, or copy the `.pub`
onto each host and overwrite it there — but the file must be right **before**
`install.sh` runs, because that is when it is written into
`~/.ssh/authorized_keys`.

> `install.sh` is idempotent, so re-running it after fixing the key is safe:
> it rewrites `authorized_keys` and keeps the database credentials, which come
> out of the site's own `db.env` and can never change on a re-run.

### B3. Install the site

On **each** host, as root:

```bash
sudo bash install.sh
```

What it does, in order:

| step | what |
|---|---|
| 1 | creates the site's own non-root user (`dev` / `uat` / `prod`) — the site never runs as root — and `loginctl enable-linger` so the systemd **user** manager survives a reboot |
| 2 | creates the directories: `/home/<user>/hku-intranet` (0755), `backups` (0777, **owned by the site user**), `.ssh` (0700) |
| 3 | installs `pipeline_ssh.pub` into `~/.ssh/authorized_keys` (0600) |
| 4 | opens the site's port in firewalld. **5432 is not opened** — the database binds loopback only |
| 5 | writes `db.env` (0600): the PostgreSQL superuser password, the application role's password, the database name. **Created once**, read back on every later run, so the credentials cannot drift from the cluster they initialised |
| 6 | writes `env.list` (0600) from the template — the only place the secrets live. The DB password is copied from `db.env`, so the two files cannot disagree. The Entra values are left empty and hand-edited later; **an existing `env.list` is kept on a re-run** |
| 7 | creates `pg-init.d/`, labels it and `backups` as `container_file_t` (`semanage fcontext` + `restorecon`) |
| 8 | writes and starts `hku-postgres-<env>.service` — rootful podman, `postgres:14-alpine`, `--network host`, `listen_addresses=127.0.0.1` |
| 9 | creates the role and the database if they are missing (the init script only runs on a **first** start), then **proves** the application's own role can log in with the password in `env.list` — the exact login the application makes |
| 10 (UAT, PROD) | installs `ci-host-pin.sh` as `hku-ci-host-pin.service` — see the trap in §9 |

`install.sh` **does not install the application**. That is the pipeline's job,
from the image the pipeline built, scanned and pushed.

### B4. Verify each site host

```bash
# the site user and its database container
id dev && podman ps | grep hku-postgres-dev

# the database is up and the role can log in
podman exec hku-postgres-dev /usr/local/bin/pg_isready -h 127.0.0.1 -p 5432 -U dbadmin -d postgres

# the environment file
sudo ls -l /home/dev/hku-intranet/env.list /home/dev/hku-intranet/db.env
```

On UAT and PROD, check the ARP pin:

```bash
systemctl status hku-ci-host-pin.service
ip neigh show 192.168.147.110     # must be PERMANENT
```

### B5. Edit the Entra / SSO values (optional, do it before UAT)

The local sign-in picker works with the Entra values empty, so this can be
left until later — but do it **before** the UAT test, not after:

```bash
sudo vi /home/uat/hku-intranet/env.list
#   AZURE_TENANT_ID=
#   AZURE_CLIENT_ID=
#   AZURE_CLIENT_SECRET=
#   SSO_REDIRECT_URI=
#   COOKIE_SECURE=true      (only if the site is behind HTTPS)
```

`SSO_COOKIE_SECRET` is **not** optional — the server refuses to start in
production mode without one. `install.sh` generates it if you did not supply
one.

---

## 5. Phase C — the first DEV build

### C1. Start it

Either push to the `demo` branch — the `pollSCM` trigger notices within five
minutes — or open the job and press *Build Now*:

```
http://192.168.147.110:8081/job/pipeline-dev/
```

### C2. What it does

`pipeline-dev` runs `pipeline/Jenkinsfile` with `DEPLOY_UAT = false`:

| stage | gate |
|---|---|
| Checkout | this repository, `demo`, from GitHub — public, no credential |
| Fetch App Source | clones the app at the pinned **tag** `demo-v1.0.1` and records the commit. A branch is refused: *"BLOCKED: APP_REF is a BRANCH"* |
| Resolve Version | reads `app/VERSION` → `1.1`, so the tag is `v1.1.<DDMMYY><NN>` |
| Code Scan | `trivy fs --scanners secret` on the source **and** `bun audit` on both lockfiles, scoped by `scripts/audit_scope.py` |
| Build Image | `podman build` of the builder stage and the runtime stage |
| Push to Registry | `podman push`, then **proves the pushed digest is the scanned digest** |
| Image Scan | `trivy config` on the Containerfile (DS002 — must not run as root) + `podman image inspect` on the built image's `User` + `trivy image` on the libraries and the OS packages |
| Deploy & Verify | boots the image once on the CI host against a throwaway database, to prove it starts |
| Deploy DEV | Ansible → `.110:8095`, then checks the database it is connected to |

The DEV job's tag ends in **`-dev`** — `v1.1.<DDMMYY><NN>-dev`. Build numbers
are per job, so `pipeline-dev #1` and `pipeline-uat #1` are both "1", and
without the suffix the two jobs would mint the same tag for different bytes and
the second push would overwrite the first in the registry.

**The DEV job stops after `Deploy DEV`.** It never reaches UAT and never writes
a promotion record.

### C3. Verify

```bash
curl -s http://192.168.147.110:8095/health/ready
# {"status":"ok","db":"ok","database":"engg_intranet_dev"}
```

The database name in the answer is the quickest proof that DEV is DEV.

On the host:

```bash
ssh dev@192.168.147.110 'systemctl --user status hku-intranet-dev.service; podman images'
```

> `podman ps` **as root does not show these containers** — they are rootless,
> under the site user. Use
> `su - dev -c "XDG_RUNTIME_DIR=/run/user/$(id -u dev) podman ps"`. The
> `XDG_RUNTIME_DIR` must be set **inside** the `su`; `su -` resets it and you
> get *"Failed to connect to bus: No medium found"*.

### C4. The first build is slow — and that is normal

The Trivy database (~100 MB) is downloaded on the first run and then cached in
the `trivy-cache` volume. The *misconfiguration* rules — the bundle that carries
DS002 — are downloaded separately. Only the first build pays this.

---

## 6. Phase D — the first UAT build

### D1. Start it

**A human starts this one.** It has no trigger at all.

```
http://192.168.147.110:8081/job/pipeline-uat/     →  Build Now
```

It runs the same Jenkinsfile with `DEPLOY_UAT = true`, so it does everything the
DEV job does **and then**:

| stage | what |
|---|---|
| Deploy UAT | Ansible → `.111:8095`, then checks the database it is connected to |
| Record Promotion | writes `uat-<build number>.env` and `latest.env` under `/var/jenkins_home/promotions/intranet/` |

The promotion record is a small `KEY=VALUE` file. It is **a file** because the
controller has no `parameterized-trigger`, no `copy-artifact` and no `job-dsl` —
but both jobs run in the same container on the same volume, so a file under
`JENKINS_HOME` does the job. It survives a container recreate, because
`JENKINS_HOME` is the `jenkins_data` volume.

### D2. Verify

```bash
curl -s http://192.168.147.111:8095/health/ready
# {"status":"ok","db":"ok","database":"engg_intranet_uat"}

ssh root@192.168.147.110 'podman exec hku-jenkins cat /var/jenkins_home/promotions/intranet/latest.env'
```

The record names the image, the digest, the app commit and the UAT endpoint.
**PROD is promoted from this file and nothing else.**

---

## 7. Phase E — the human test

Open `http://192.168.147.111:8095` and use the site. There is **no clock on
this** — it can take an hour or a day.

Re-running the UAT job later replaces UAT with a new tag and records it as the
newest promotion. PROD keeps running the old one until somebody approves —
that is the whole point of the gate.

---

## 8. Phase F — the first PROD promotion

### F1. Start it

```
http://192.168.147.110:8081/job/pipeline-prod/   →  Build with Parameters
```

| parameter | default | meaning |
|---|---|---|
| `PROMOTION_ID` | `latest` | `latest` promotes the most recent UAT run; `uat-<n>` promotes a specific earlier one |
| `MAX_AGE_HOURS` | `72` | how old the promotion record may be |

### F2. What it does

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

### F3. Verify

```bash
curl -s http://192.168.147.112:8095/health/ready
# {"status":"ok","db":"ok","database":"engg_intranet"}
```

---

## 9. The traps

The ones that actually bite, with the symptom you will see.

| symptom | cause | fix |
|---|---|---|
| **A push built both jobs and UAT was overwritten** | the Jenkinsfile still carries a `triggers { pollSCM }` block — it applies to every job that runs the file | the trigger belongs in the **job** definition: `pipeline/ci/jobs/pipeline-dev.xml` carries it, `pipeline-uat.xml` does not. Remove the `triggers` block from the Jenkinsfile and re-apply the job definitions (`install-ci-host.sh` does it) |
| **The UAT job deployed UAT when it should have deployed DEV only** | the `DEPLOY_UAT` parameter was not applied to the job | the parameter lives in the job definition (`pipeline/ci/jobs/*.xml`), not in a `parameters` block in the Jenkinsfile — a Declarative `parameters` block is re-applied on **every** run. Re-apply the job definitions |
| `script.sh.copy: 20: BUILD_URL: parameter not set` | the controller has no Jenkins Location URL. A `pollSCM` timer trigger has no HTTP request, so `BUILD_URL` is missing from the build's environment snapshot and every `sh` step runs under `set -eux` | set it to `http://192.168.147.110:8081/` (Manage Jenkins → System → Jenkins Location). `install-ci-host.sh` does it |
| `SMTP connection error` from the `emailext` step | the Extended Email Publisher is still pointing at `localhost:25` | set the relay to `systex.com.hk:25`, **no credentials, no TLS**, and the **System Admin E-mail address** to a full address — the MX refuses a bare name with `501 Bad sender address syntax`. `install-ci-host.sh` does all three |
| `Cannot connect to the Docker daemon` in a build step | `podman.socket` is not enabled, so the socket bind does not exist | `systemctl enable --now podman.socket` on `.110`, then restart the controller |
| `short-name resolution enforced but cannot prompt without a TTY` | RHEL 9 ships `short-name-mode = "enforcing"` | set it to `"permissive"` in `/etc/containers/registries.conf` — `install-ci-host.sh` does this |
| `BLOCKED: the runtime image runs as root` | the built image's `Config.User` is empty or `root` | the Containerfile ends with `USER bun`, before `CMD`. The gate is a rule about the **artefact** — `podman image inspect` — not about the file |
| `Environment file ... does not exist` | the site has no env file | run `sites/<env>/install.sh` on the host. The secrets never travel through Jenkins |
| `is serving database "engg_intranet" but this site is configured for "engg_intranet_uat"` | the env file names the wrong database | fix `DB_NAME` in the site's env file and re-run |
| `Permission denied (publickey)` in the deploy stage | the site's `authorized_keys` holds the **old lab's** public key | copy this lab's `.pub` into `sites/<env>/pipeline_ssh.pub` and re-run that site's `install.sh` |
| `the ansible interpreter ... is not usable` | the inventory pins an interpreter the host does not have | **Ubuntu**: the pin must be `/usr/bin/python3` (3.14); `python3.9` is not installable. **RHEL 9**: `dnf install -y python39` |
| `ls: can't open '/docker-entrypoint-initdb.d/': Permission denied` | SELinux: a container process runs as `container_t`, which may not read `user_home_t` | install `policycoreutils-python-utils` and re-run `install.sh`, which labels the directories `container_file_t` |
| `lsetxattr(... /backups: operation not permitted` and the site never starts | the backups directory is root-owned. The unit mounts it `:z` and podman relabels the source — an unprivileged process may only relabel a file it owns | `install.sh` creates it `0777 -o <site user> -g <site user>`; `chown` it if you created it by hand |
| The site answers on the host but `http://192.168.147.<n>:<port>/` returns nothing | `HOST=127.0.0.1` in the env file | `HOST` must be `0.0.0.0` — the server does `app.listen(PORT, process.env.HOST \|\| '0.0.0.0')` |
| The deploy fails with `connection refused` or a timeout, and the registry is healthy | **another machine on the LAN also answers for the CI host's address**. The kernel keeps whichever ARP reply arrived last, and about half the time that is the wrong machine | `arping -I ens192 -c 3 192.168.147.110` on the site host — more than one MAC means a contested address. `hku-ci-host-pin.service` (from `sites/<env>/ci-host-pin.sh`) pins the entry to the machine that actually serves the registry |
| `ssh` to `.110` returns `Connection refused` now and then | the same contested address — the traffic from the corporate side lands on the wrong machine | the site hosts pin the entry and are unaffected; for a machine outside the lab, retry |
| `another build has been deploying DEV for 20 minutes` | the DEV deploy lock is held by a build that died | `flock` releases it when the process exits; the lock file is harmless |
| `name already in use` from a `podman run` in a build | a container of that name is left over from a failed build | the `post` block removes it; if one is stuck, `podman rm -f <name>` on the CI host |
| The build hangs at *Manual Approval* | that is what the gate does | approve or abort it in the Jenkins UI — on `pipeline-prod` |
| `No UAT promotion has been recorded` | the PROD job found no record for that `PROMOTION_ID` | run `pipeline-uat`, or check `latest.env` under `/var/jenkins_home/promotions/intranet/` |
| `UAT is no longer running the tested image` | the UAT job was re-run after the human tested it | test UAT again, then promote the newest record |
| `ansible-playbook: not found` in the build | the agent image was rebuilt without ansible | the tools are baked into `hku-jenkins-with-podman:latest` — rebuild it from `pipeline/ci/Containerfile.jenkins` |

### Two files, one host — the trap that bites people

Each site has **two** environment files:

| file | who writes it | what it is |
|---|---|---|
| `env.list` | `sites/<env>/install.sh` from the template | **the source of truth** |
| `hku-intranet-<env>.env` | the Ansible role (`intranet_env_source` → `intranet_env_file`) | the derived file the container's `--env-file` points at |

The role rewrites **`PORT` and `DB_NAME` only** — the database role, the
password and the cookie secret are copied, not retyped. **The role skips
deriving when the target already exists**, so a change to `HOST` in `env.list`
reaches the container only if the derived file is **deleted** first (or patched
by hand too). PROD has no derived file: its `env_file` *is* `env.list`.

### The one gap, stated plainly

**Malware scanning is not covered.** The Trivy malware plugin has been
withdrawn upstream — its repository is gone and it is no longer in the Trivy
plugin index. If the customer needs malware scanning it has to come from
somewhere else.

---

## 10. Verification cheat-sheet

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

# on a site host — the running image must match the promoted tag
ssh dev@192.168.147.110  'systemctl --user status hku-intranet-dev.service; podman images'
ssh uat@192.168.147.111  'systemctl --user status hku-intranet-uat.service; podman images'
ssh prod@192.168.147.112 'systemctl --user status hku-intranet.service;     podman images'

# the database is loopback-only — from the LAN it must not answer
psql -h 192.168.147.111 -U engg_uat -d engg_intranet_uat   # hangs, then refused
```

`/health/ready` is **anonymous** — 200 with the database name when the
database answers, 503 with the same name plus the error when it does not.
`/api/db/connection` names the same database but is an **admin** page: it
answers `401` to an anonymous probe, so it is for the browser, not for a script.

---

## 11. Where the detail lives

| | |
|---|---|
| the day-two document | [`../RUNBOOK.md`](../RUNBOOK.md) — running a build, reading a failure, rolling back |
| the design, and why | [`../README.md`](../README.md) — the stages, the topology, the one-time setup |
| the CI host | [`../ci/README.md`](../ci/README.md) |
| the deployment | [`../ansible/README.md`](../ansible/README.md) |
| the site bundles | [`../../sites/README.md`](../../sites/README.md) |
| the picture | [`diagrams/pipeline/Pipeline-Design-UAT-PROD.png`](diagrams/pipeline/Pipeline-Design-UAT-PROD.png) |
| the jobs (the trigger and the parameter live here) | [`../ci/jobs/`](../ci/jobs/) |

---

## 12. Current state, 2026-12-07

| | state | what is left |
|---|---|---|
| `.110` DEV + CI | **up.** Jenkins `:8081`, registry `:8082`, DEV site `:8095`, `hku-postgres-dev`. Both live since 2026-12-02. Image `192.168.147.110:8082/hku-intranet:v1.1.02122601`, runtime Bun 1.4.5 | push the 5 local commits to `github/demo` (§3 A0) |
| `.111` UAT | **up.** UAT site `:8095`, `hku-postgres-uat`, DB `engg_intranet_uat`. Same image and tag | — |
| `.112` PROD | **does not exist.** No ping, no ARP entry, no listening port from `.111` on the flat LAN | **create the VM**, then Phase B for PROD and Phase F |
| the registry on `.110` | tags present: `v1.1.02122601`, `…05`, `…06`, `…07`, `…08` | both live sites still run the **oldest** tag, `v1.1.02122601` |

Two things to be aware of in the live lab:

* **`.110` is ARP-contested.** A NetApp filer at `192.168.145.41` also answers
  for `192.168.147.110`. The fix — `ci-host-pin.sh`, installed on UAT and PROD —
  pins the neighbour entry to the machine that actually serves the registry
  (`00:50:56:a6:a4:9d`), and the entry is `PERMANENT`, so later ARP replies do
  not overwrite it. The DEV host has no `CI_HOST` in its `site.conf`, so it gets
  no pin — it *is* the CI host.
* **A stale pushed script can be re-run silently.** If an `scp` to a lab host
  fails but the `ssh` succeeds, the host runs the **previous** script. Verify
  what landed (compare md5) before trusting the output.
