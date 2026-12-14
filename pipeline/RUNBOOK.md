# RUNBOOK — the HKU ENGG Intranet pipeline

Operating notes for the three jobs: how to run them, how to read a failure, how
to check a site, how to roll back.

The *design* is in [`README.md`](README.md) — the stages, the topology and the
one-time host setup. This file is the day-two document.

> This is the **independent** lab: `.110` (DEV + CI), `.111` (UAT), `.112`
> (PROD). It shares nothing with the `.103` / `.104` / `.105` lab where the live
> site is being tested from outside — not a host, not a database, not a Jenkins
> job, not a registry, not an SSH key. Nothing here can start, stop or
> reconfigure anything in that lab.

---

## 1. The addresses

| What | Where |
|---|---|
| Jenkins | `http://192.168.147.110:8081` |
| image registry | `http://192.168.147.110:8082` |
| scanner | Trivy, Apache-2.0, run in the build — no console, no account |
| DEV site | `http://192.168.147.110:8095` |
| UAT site | `http://192.168.147.111:8095` |
| PROD site | `http://192.168.147.112:8095` |
| databases | **one per host**, on `127.0.0.1:5432` — `engg_intranet_dev`, `engg_intranet_uat`, `engg_intranet` |
| pipeline repo | `https://github.com/MangoTim/hku-calendar.git`, branch `demo` (public — no credential) |
| application repo | the same repository, pinned at the tag `demo-v1.0.1` |

## 2. Running a build

There are **three jobs**, and they are not three pipelines — two of them run
the *same* Jenkinsfile and differ in one parameter.

| Job | Started by | Runs | Deploys |
|---|---|---|---|
| `pipeline-dev` | **a push** to the `demo` branch (pollSCM, every 5 min) | `pipeline/Jenkinsfile` with `DEPLOY_UAT = false` | **DEV only** |
| `pipeline-uat` | **a human** — *Build Now* | the same Jenkinsfile with `DEPLOY_UAT = true` | DEV, then **UAT**, then writes the promotion record |
| `pipeline-prod` | **a human** — *Build with Parameters*, after the UAT test | `pipeline/Jenkinsfile.prod` | **PROD**, after a manual approval |

A push starts the DEV job and **only** the DEV job. The UAT job has no
trigger at all, so the promotion record — the thing production is promoted
from — only ever changes when a human has looked at UAT.

### The DEV job

You do not normally run it. A push to `demo` starts it, and the `pollSCM`
trigger notices within five minutes. It runs the whole CI band — code scan,
build, push to the registry, image scan — and then deploys **DEV** and stops.
**UAT is not touched, and no promotion record is written.**

To run it by hand, open the job **`pipeline-dev`** and press *Build Now*.

The DEV site is `http://192.168.147.110:8095` — the same host the CI runs on.
It is the disposable one: the only database a build can reach is the DEV
database.

**The DEV job's image tag ends in `-dev`** — `v1.1.28102601-dev`. Build
numbers are per job, so `pipeline-dev #1` and `pipeline-uat #1` are both
"1", and without the suffix the two jobs would mint the *same* tag for
*different* bytes and the second push would overwrite the first in the
registry. The tag the promotion record names is the untagged one.

### The UAT job

1. Open Jenkins at `http://192.168.147.110:8081`.
2. Pick the job **`pipeline-uat`**.
3. *Build Now*. The job checks out the `demo` branch of
   `MangoTim/hku-calendar` and clones the application at the pinned ref
   (`APP_REF`, currently the tag `demo-v1.0.1`).

   **No push starts this job.** The `pollSCM` trigger lives in the DEV job's
   definition only.
4. The build runs through the scans, deploys **DEV**, deploys **UAT**, writes
   the promotion record and **ends there**. Nothing was deployed to production.
5. Open the UAT site — `http://192.168.147.111:8095` — and try it. This is
   the human test, and there is no clock on it: it can take an hour or a day.

### The production job

6. When the UAT test passes, open the job **`pipeline-prod`** and press
   **Build with Parameters**.
7. Leave `PROMOTION_ID` at `latest` to promote the most recent UAT run, or
   set it to `uat-<build number>` to promote a specific earlier one. Leave
   `MAX_AGE_HOURS` at `72`.
8. The job loads the record and runs its three checks. If any of them fails,
   it stops and says why — nothing is deployed.
9. The approval message carries the image reference, the registry digest, the
   application commit, the UAT URL with the database it is serving, and the
   UAT build number. Click **Promote to PROD**.
10. After the PROD stage the build is green and the PROD site runs the same
    tag.

Re-running the UAT job overwrites UAT with the new tag and records it as the
newest promotion. PROD keeps running the old one until somebody approves —
that is the whole point of the gate.

**A push never starts the PROD job.** It has no trigger at all.

### Two jobs, one CI band

The DEV job and the UAT job run the same CI band, and they can run it at the
same time — a push starts the DEV job while a human is running the UAT job.
Four things would have collided, and each has its own answer:

| Thing | The answer |
|---|---|
| container names (`hku-trivy-1`) | every container is named `...-${JOB_NAME}-${BUILD_NUMBER}` |
| the verify ports | the UAT job takes 8094 / 55432, the DEV job takes 8096 / 55433 |
| the image tag | the DEV job's tag ends in `-dev` |
| the DEV host | the DEV deploy takes a file lock (`flock`) on `/var/jenkins_home/locks/intranet-dev-deploy.lock` |

The lock is a file, not a Jenkins lock step: there is no `lock` step on this
controller, and both jobs run in the same container on the same volume, so a
file lock is a real lock. A build that cannot take it within 20 minutes fails
with *"another build has been deploying DEV for 20 minutes"*.

### The notification

All three jobs end with an `emailext` step, so the promotion is announced by
mail: `✅ PROD promotion #<n> PASSED` with the image, the digest and the UAT
build it came from, and `❌ PROD promotion #<n> FAILED` with the console link.
The DEV and UAT jobs send `✅ DEV build #<n> PASSED` / `✅ UAT build #<n>
PASSED` — the subject says which one ran, because a DEV-only build never
touches UAT.

The controller on `.110` has **no mail relay of its own**, so the mail account
has to be pointed at a relay that can reach the corporate MX:

| Manage Jenkins → Extended E-mail Notification | |
|---|---|
| SMTP server | `systex.com.hk` |
| SMTP port | `25` |
| credentials | **none** — the MX accepts mail from the lab without authentication |
| SSL / TLS | off |

The **from** address must look like a real address or the MX refuses it with
`501 Bad sender address syntax`; the plugin builds it from the admin address
and the `@systex.com.hk` suffix, so **Manage Jenkins → System → Jenkins
Location → System Admin E-mail address** must be `tim.wong@systex.com.hk`.

`pipeline/ci/install-ci-host.sh` sets all of this — the SMTP relay and the
admin address — on every run, so a controller installed by the script and one
that was set up by hand end up the same. It also sets the **Jenkins Location
URL**, which is what puts `BUILD_URL` in the build's environment; without it a
`pollSCM` build has no `BUILD_URL` at all and dies in its first `sh` step.

## 3. Checking a site

```bash
curl -s http://192.168.147.110:8095/health/ready         # DEV  -> {"status":"ok","db":"ok","database":"engg_intranet_dev"}
curl -s http://192.168.147.111:8095/health/ready         # UAT  -> {"status":"ok","db":"ok","database":"engg_intranet_uat"}
curl -s http://192.168.147.112:8095/health/ready         # PROD -> {"status":"ok","db":"ok","database":"engg_intranet"}
```

The database name in `/health/ready` is the quickest proof that DEV, UAT and
PROD are different environments and not the same data wearing three hats.

`/health/ready` is **anonymous** — it answers 200 with the database name when
the database answers, and 503 with the same name plus the error when it does
not, which is exactly what the deployment gate reads. `/api/db/connection`
also names the database but is an **admin** page: it answers `401` to an
anonymous probe, so it is for the browser and not for a script.

On the hosts themselves:

```bash
ssh dev@192.168.147.110  'systemctl --user status hku-intranet-dev.service; podman images'
ssh uat@192.168.147.111  'systemctl --user status hku-intranet-uat.service; podman images'
ssh prod@192.168.147.112 'systemctl --user status hku-intranet.service;     podman images'
```

The image reference in `podman images` must match the tag the approval
message named.

## 4. Rolling back

PROD runs one image at a time, and the role keeps only the current one, so
rollback is a deploy of the previous tag:

```bash
cd ansible
ansible-playbook -i inventory.ini deploy.yml \
    -e intranet_target=intranet_prod \
    -e intranet_image=192.168.147.110:8082/hku-intranet:v1.1.28102612
```

Add `--check --diff` first to see what would change. The tag must still exist
in the registry on `.110` — if it was pruned, rebuild it by re-running the
pipeline at that commit.

**The PROD job cannot do this for you.** It never builds and never mints a
tag, so it can only promote a tag that already exists — which is exactly
what a rollback needs. Point it at the old tag with `PROMOTION_ID`, or deploy
it by hand as above. Rolling back through the pipeline means going back to
the *UAT* job and re-running it at the old commit, which is slower but
re-gates the old code; the direct deploy above is the quick path.

## 5. What each gate blocks, and what it looks like

### Jobs `pipeline-dev` and `pipeline-uat`

Both run the same file, so both go through the same gates. The DEV job stops
after `Deploy DEV` — `Deploy UAT` and `Record Promotion` are skipped — so
the last two rows below only apply to the UAT job.

| Stage | Fails when | What you see |
|---|---|---|
| `Code Scan (secrets + dependencies)` | a secret is committed, or `bun audit` finds a HIGH/Critical CVE | the Trivy secret table, or the bun audit CVE list |
| `Build Image` | the Containerfile does not build | the podman build log |
| `Push to Registry` | the pushed digest is not the scanned digest | "digest mismatch" |
| `Image Scan` | Trivy finds a HIGH/CRITICAL misconfiguration in the Containerfile, the built image runs as root, Trivy finds a CRITICAL, or the vulnerability report cannot be written | the Trivy config table, the `image user:` line, the Trivy table, or the report error |
| `Deploy & Verify` | the image does not start on the CI host | the container log |
| `Deploy DEV` | the env file is missing, the port does not open, or the readiness endpoint names the wrong database | the Ansible failure, naming the path or the database |
| `Deploy UAT` *(UAT job only)* | the same, on `.111` | the Ansible failure |
| `Record Promotion` *(UAT job only)* | the promotion directory cannot be written | the mkdir/cp failure |

The DEV job's `Deploy DEV` waits for the file lock first. A build that cannot
take it within 20 minutes fails with *"another build has been deploying DEV
for 20 minutes"* — that is a symptom of a stuck build on the other side, not
of this one.

### Job `pipeline-prod`

| Stage | Fails when | What you see |
|---|---|---|
| `Load Promotion Record` | there is no record for that `PROMOTION_ID` | "No UAT promotion has been recorded — run the `pipeline-uat` job first" |
| `Verify Promotion` (digest) | the tag in the registry no longer points at the recorded digest | "the tag no longer points at the recorded digest" |
| `Verify Promotion` (UAT) | UAT is down, or is running a different image | "UAT is no longer running the tested image" |
| `Verify Promotion` (age) | the record is older than `MAX_AGE_HOURS` | "the promotion record is N hours old, and the limit is M" |
| `Manual Approval` | nobody approves within 12 hours | the build aborts; PROD is untouched |
| `Deploy PROD` | the same as UAT, on `.112` | the Ansible failure |

**The root-user gate** is enforced twice, and both checks are Trivy:

1. `trivy config` reads the **Containerfile** and reports **DS0002** — *the
   last USER command should not be `root`* — at HIGH severity.
2. `podman image inspect` reads the **USER of the image that was actually
   built** and pushed. This is the authoritative check: a Containerfile that
   says `USER bun` but was built on a base that runs as root must still be
   caught, and only the built image can tell us that.

That is why the Containerfile ends with `USER bun`. The check is a rule about
the artefact, not about a policy file: there is no console to log into and no
licence to buy. To widen it, change the `--severity` on the `trivy config`
call — the pipeline needs no other change.

**The one thing this pipeline does NOT check: malware.** The Trivy malware
plugin that would have covered it has been withdrawn upstream — its repository
is gone and it is no longer in the Trivy plugin index. Stated plainly rather
than quietly dropped: this is a real reduction in coverage, and if the customer
asks for malware scanning it has to come from somewhere else.

**The Trivy database** is downloaded on the first run (~100 MB) and then
cached in the `trivy-cache` volume. A first build is slow for that reason
only. The *misconfiguration* rules — the checks bundle, which carries DS0002 —
are downloaded separately and cached in the same volume.

**The vulnerability report** — every build writes `vulnerability-report.html`
and archives it with the other artefacts, so it is downloaded from the build
page like any Jenkins artifact. It is one page with five sections: the image's
OS packages, the image's libraries, the image's secrets, the source tree's
secrets and the dependency advisories — the image **and** the code together.
`scripts/build_report.py` renders it from the scan output that is already on
disk, so it costs no extra scan. It is generated *before* the gates, so a
blocked build still leaves one behind to diagnose, and a report that cannot be
written **fails the build** — an unreadable report must never look like a
clean scan. The same rule the two scope scripts follow.

## 6. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| a push built **both** jobs, and UAT was overwritten | the Jenkinsfile still carries a `triggers { pollSCM }` block — it applies to every job that runs the file | the trigger belongs in the *job* definition, not in the Jenkinsfile: `pipeline/ci/jobs/pipeline-dev.xml` carries it, `pipeline-uat.xml` does not. Remove the `triggers` block from the Jenkinsfile and re-apply the job definitions (`install-ci-host.sh` does it) |
| the UAT job deployed DEV and UAT when it should have deployed DEV only | the `DEPLOY_UAT` parameter was not applied to the job | the parameter lives in the job definition (`pipeline/ci/jobs/*.xml`), not in a `parameters` block in the Jenkinsfile — a Declarative `parameters` block is re-applied on every run. Re-apply the job definitions |
| `another build has been deploying DEV for 20 minutes` | the DEV deploy lock is held by a build that died | the lock is released when that shell exits. If the build is still running, wait for it; if it is gone, the lock file is harmless — `flock` releases it when the process ends, and the next build takes it |
| `name already in use` from a `podman run` in a build | a container of that name is still there — from a previous build, or from the other job | the names carry the job name (`hku-trivy-fs-pipeline-dev-12`), so the two jobs cannot collide with each other. A leftover from a *failed* build is removed by the `post` block; if one is stuck, `podman rm -f <name>` on the CI host |
| `address already in use` in *Deploy & Verify* | the verify port is taken — by the other job, or by a leftover container | the UAT job takes 8094/55432 and the DEV job 8096/55433. Check `ss -lntp` on the CI host |
| `ansible-playbook: not found` in the build | the agent image was rebuilt without ansible | the tools are baked into `hku-jenkins-with-podman:latest` — rebuild it with `pipeline/ci/Containerfile.jenkins` |
| `Permission denied (publickey)` in the deploy stage | the SSH key is missing from the agent's volume | `podman cp /etc/hku-ci/ssh/id_intranet_lab_rsa hku-jenkins:/var/jenkins_home/.ssh/` then `chmod 600` |
| `Environment file ... does not exist` | the site has no env file | run `sites/<env>/install.sh` on the host — it creates it. The secrets never travel through Jenkins |
| `is serving database "engg_intranet" but this site is configured for "engg_intranet_uat"` | the env file names the wrong database | fix `DB_NAME` in the site's env file and re-run |
| `unknown flag: --scanners` in a Trivy step | `trivy config` has no `--scanners` flag — it is an `image`/`fs` flag | remove `--scanners misconfig` from the `trivy config` call |
| `BLOCKED: the runtime image runs as root` | the built image's `Config.User` is empty or `root` | add `USER <non-root>` to the runtime stage of the Containerfile, before `CMD` |
| `Cannot connect to the Docker daemon` in a build step | `podman.socket` is not enabled, so the socket bind does not exist | on `.110`: `systemctl enable --now podman.socket`, then restart the controller |
| `short-name resolution enforced but cannot prompt without a TTY` | RHEL 9 ships `short-name-mode = "enforcing"` | on `.110`: set `short-name-mode = "permissive"` in `/etc/containers/registries.conf` — `pipeline/ci/install-ci-host.sh` does this |
| the build hangs at *Manual Approval* | that is what the gate does — but it is the **PROD** job that has the gate | approve or abort it in the Jenkins UI, on `pipeline-prod` |
| `No UAT promotion has been recorded` | the PROD job found no record for that `PROMOTION_ID` | run the `pipeline-uat` job, or check `latest.env` under `/var/jenkins_home/promotions/intranet/` on the controller |
| `the tag no longer points at the recorded digest` | somebody re-pushed that tag after the UAT test | re-run the UAT job, then promote the new record |
| `UAT is no longer running the tested image` | the UAT job was re-run after the human tested it | test UAT again, then promote the newest record |
| `403` from the crumb issuer right after the controller boots | the controller answers `/login` before it can serve authenticated API calls | wait 30 seconds and retry — `install-ci-host.sh` now waits for the crumb issuer, not for `/login` |
| `MissingMethodException: setDenyAnonymousReadAccess()` | the bootstrap used the removed Jenkins API | `FullControlOnceLoggedInAuthorizationStrategy` has `setAllowAnonymousRead(boolean)` — rebuild the agent image and wipe `jenkins_data` |
| `script.sh.copy: 20: BUILD_URL: parameter not set` | the controller has no **Jenkins Location URL**. Jenkins then falls back to the URL of the request that started the build — and a `pollSCM` timer has no request, so `BUILD_URL` is missing from the build's environment snapshot and every `sh` step runs under `set -eux` | set it to `http://192.168.147.110:8081/` (Manage Jenkins → System → Jenkins Location). `install-ci-host.sh` now sets it on every run |
| `SMTP connection error` from the `emailext` step | the Extended Email Publisher is still pointing at `localhost:25` | set the relay to `systex.com.hk:25`, no credentials, no TLS, and the **System Admin E-mail address** to `tim.wong@systex.com.hk` — a bare name is refused by the MX with `501 Bad sender address syntax`. `install-ci-host.sh` now sets both |
| the deploy stage fails with `connection refused` or a timeout, and the registry is healthy | **another machine on the LAN also answers for the CI host's address**, so the site resolves the registry to the wrong machine about half the time | on the site host: `arping -I ens192 -c 3 192.168.147.110` — more than one MAC means a contested address. `hku-ci-host-pin.service` (from `sites/<env>/ci-host-pin.sh`) pins the entry to the machine that actually serves the registry |
| the build sits in *Deploy UAT* for ever | the Ansible SSH channel died half-way and never returned | the pull now has a timeout and a retry, so it fails and moves on. If it hangs again, check the deploy stage's own output — the controller's console is the only place it shows |
| `ssh` to `.110` returns `Connection refused` now and then | the same contested address: the traffic from the corporate side lands on the wrong machine | the site hosts are unaffected (they pin the entry); for a machine outside the lab, retry, or give the CI host an address nothing else claims |

## 7. The container recreated — what to redo

The controller's home is a **named volume** (`jenkins_data`), so the jobs, the
build history, the credentials and the promotion records all survive a
container recreate. So do the registry (`registry_data`) and the Trivy cache
(`trivy-cache`).

What does NOT survive is anything that was copied into the running container
rather than into a volume. In this lab there is only one thing — the SSH key —
and `pipeline/ci/install-ci-host.sh` puts it back:

```bash
podman cp /etc/hku-ci/ssh/id_intranet_lab_rsa hku-jenkins:/var/jenkins_home/.ssh/
```

The `ansible-playbook` binary is **in the image**, not in the container, so it
comes back on its own.

To start completely from scratch — a fresh controller, a new admin password, a
new SSH key:

```bash
systemctl stop hku-jenkins.service
podman rm -f hku-jenkins
podman volume rm -f jenkins_data
rm -f /etc/hku-ci/jenkins.env /etc/hku-ci/admin-token.txt
bash /root/hku-ci/install-ci-host.sh
```

The bootstrap runs on the first boot of a fresh `JENKINS_HOME`, so it will
provision the security realm and the admin account again. The jobs are applied
over the REST API by the same script, so they come back too.

## 8. The databases

Each environment has **its own PostgreSQL server**, on its own host, reached
over the loopback address only:

| | DEV | UAT | PROD |
|---|---|---|---|
| host | `192.168.147.110` | `192.168.147.111` | `192.168.147.112` |
| container | `hku-postgres-dev` | `hku-postgres-uat` | `hku-postgres-prod` |
| unit | `hku-postgres-dev.service` | `hku-postgres-uat.service` | `hku-postgres-prod.service` |
| database | `engg_intranet_dev` | `engg_intranet_uat` | `engg_intranet` |
| role | `engg_dev` | `engg_uat` | `engg_prod` |
| listens at | `127.0.0.1:5432` | `127.0.0.1:5432` | `127.0.0.1:5432` |

There is **no shared data tier** any more: one server, one database, one role
each. The separation is enforced by geography, not by grants — the UAT
container physically cannot reach the PROD database, because there is no route
to it.

The database credentials live in `/home/<user>/hku-intranet/db.env` (mode
0600) on the site host, and the role that owns the database has its own
password there. The application reads its own copy out of `env.list`, which
the site installer derives from `db.env` — so the two files cannot disagree.

Check it from the site host:

```bash
# on .111 — allowed
podman exec hku-postgres-uat /usr/local/bin/psql -U engg_uat -d engg_intranet_uat
# from anywhere on the LAN — unreachable
psql -h 192.168.147.111 -U engg_uat -d engg_intranet_uat      # hangs, then refused
```

The setup is in [`ansible/README.md`](ansible/README.md), under *One-time host
setup — each site host*.

## 9. Where the pieces are

| | |
|---|---|
| the DEV and UAT pipeline | [`Jenkinsfile`](Jenkinsfile) — one file, two jobs, one parameter (`DEPLOY_UAT`) between them |
| the production pipeline | [`Jenkinsfile.prod`](Jenkinsfile.prod) |
| the job definitions | [`ci/jobs/`](ci/jobs/) — `pipeline-dev.xml`, `pipeline-uat.xml`, `pipeline-prod.xml`. The trigger and the `DEPLOY_UAT` parameter live here, not in the Jenkinsfile |
| the CI host installer | [`ci/install-ci-host.sh`](ci/install-ci-host.sh) — the CI host's own README is in [`ci/README.md`](ci/README.md) |
| the site installers | [`../sites/`](../sites) — one bundle per environment, one script per host |
| the promotion records | `/var/jenkins_home/promotions/intranet/` on the controller — `uat-<n>.env` and `latest.env` |
| the deployment | [`ansible/`](ansible/) — [its own README](ansible/README.md) |
| the picture | [`docs/diagrams/pipeline/`](docs/diagrams/pipeline/) |
| the design | [`README.md`](README.md) |
| the app | `https://github.com/MangoTim/hku-calendar.git` (branch `demo`) |
