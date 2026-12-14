<!-- cover-title: HKU ENGG Intranet -->
<!-- cover-subtitle: Command Sheet — .110 / .111 / .112 -->
<!-- cover-tagline: Every command you need, in order. Step 1 to Step 21. -->
<!-- cover-note: Every command on this sheet was run live against **.110** and **.111** on 2026-12-07. The **.112** rows are the same commands with the PROD values swapped in — that host does not exist on this LAN yet, so they are the only ones here that are *not* machine-checked. -->
<!-- cover-meta: Document | COMMAND-SHEET.md (the source of truth) → COMMAND-SHEET.docx -->
<!-- cover-meta: Hosts | 192.168.147.110 (DEV + CI) · .111 (UAT) · .112 (PROD) -->
<!-- cover-meta: Site users | dev on .110 · uat on .111 · prod on .112 -->
<!-- cover-meta: Ports | app 8095 / 8095 / 8095 · Jenkins 8081 · registry 8082 -->
<!-- cover-meta: Runtime | Bun 1.4.5 · oven/bun:1.4-alpine · Podman 5.4.0 + crun · RHEL 9.6 -->
<!-- cover-meta: Date | 2026-12-07 -->

# COMMAND SHEET — the lab at .110 / .111 / .112

Copy a line, paste it, read the answer. That is the whole job.

| Short | Host | Role | App port | Site user | Container | Database (role) |
|-------|------|------|----------|-----------|-----------|------------------|
| `.110` | 192.168.147.110 | DEV + CI | 8095 | `dev` | `hku-intranet-dev` | `engg_intranet_dev` (`engg_dev`) |
| `.111` | 192.168.147.111 | UAT | 8095 | `uat` | `hku-intranet-uat` | `engg_intranet_uat` (`engg_uat`) |
| `.112` | 192.168.147.112 | PROD | 8095 | `prod` | `hku-intranet-prod` | `engg_intranet` (`engg_prod`) |

> **The one thing to remember.** On a site host you must `su -` to the site
> user **and** export `XDG_RUNTIME_DIR`, or `systemctl --user` says
> *"Failed to connect to bus: No medium found"*. Steps 4–5 do this for you.
>
> **The second thing.** The **database** container is rootful, the **app**
> container is rootless. So the app commands run as the site user and the
> database commands run as **root**. Step 12 shows both.

---

## Step 1 — Is the site alive?

From your own machine, no login needed:

```bash
curl -s http://192.168.147.110:8095/health/ready
curl -s http://192.168.147.111:8095/health/ready
curl -s http://192.168.147.112:8095/health/ready
```

A healthy site answers with the database name:

```
{"status":"ok","db":"ok","database":"engg_intranet_uat"}
```

**No answer at all?** The site is not the problem — the firewall or the
container is. Go to Step 8 and Step 13.

---

## Step 2 — Log in to a site host

```bash
ssh root@192.168.147.111
```

`.110` and `.111` accept `root` with a password. `.112` — when it exists —
uses the same `root` account.

> The lab's SSH is occasionally refused for a few seconds at a time. If you
> get *"Connection refused"*, wait five seconds and try again. The app itself
> keeps serving throughout.

---

## Step 3 — Become the site user

```bash
su - uat
```

Use `dev` on `.110`, `uat` on `.111`, `prod` on `.112`. You are now in that
user's home directory (`/home/uat`).

---

## Step 4 — Tell systemd where your session bus is

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u uat)
```

**Do not skip this.** Without it every `systemctl --user` command fails with
*"Failed to connect to bus: No medium found"*. `podman` works either way;
`systemctl --user` does not.

---

## Step 5 — Is the unit running?

```bash
systemctl --user status hku-intranet-uat.service
```

`active (running)` means good. `inactive (dead)` means the container is down —
restart it in Step 9.

---

## Step 6 — Which image is running?

```bash
systemctl --user show hku-intranet-uat.service -p ExecStart
```

One line, and it answers everything (wrapped here for reading):

```
ExecStart=/usr/bin/podman run --rm --name hku-intranet-uat --pull=never --network host \
  --env-file /home/uat/hku-intranet/hku-intranet-uat.env \
  -v /home/uat/hku-intranet/backups:/app/backups:z \
  192.168.147.110:8082/hku-intranet:v1.1.07122609
```

The **last word** is the tag. That is the answer to "what is actually
deployed right now?".

---

## Step 7 — What containers are running?

As the **site user** you see the app:

```bash
podman ps
```

```
CONTAINER ID  IMAGE                                            STATUS                NAMES
588a4b7806ee  192.168.147.110:8082/hku-intranet:v1.1.07122609  Up 2 hours (healthy)  hku-intranet-uat
```

Add `-a` to include stopped containers.

---

## Step 8 — The database container (as root)

The database is **rootful**, so it is invisible to the site user. Step back
out and look again:

```bash
exit
podman ps
```

```
hku-postgres-uat   docker.io/library/postgres:14-alpine   Up 6 days
```

On `.110` as root you also see the CI containers:

```
hku-postgres-dev   docker.io/library/postgres:14-alpine   Up 6 days
hku-jenkins        localhost/hku-jenkins-with-podman:latest   Up 6 days
hku-registry       docker.io/library/registry:2   Up 5 days
```

---

## Step 9 — Restart the app

As the site user:

```bash
systemctl --user restart hku-intranet-uat.service
```

Then watch it come back:

```bash
for i in $(seq 1 20); do sleep 2; curl -s http://127.0.0.1:8095/health/ready && break; done
```

The service is back in about **two seconds**.

---

## Step 10 — Stop the app

```bash
systemctl --user stop hku-intranet-uat.service
```

---

## Step 11 — The container's own view

```bash
podman inspect --format '{{.Config.Image}} | started {{.State.StartedAt}}' hku-intranet-uat
```

Same answer as Step 6, straight from the container runtime, plus when it
started.

---

## Step 12 — The app's log

```bash
podman logs --tail 20 hku-intranet-uat
```

`--tail 100` for more. This is the log you want — **not** `journalctl`, which
does not work on these hosts (Step 16).

---

## Step 13 — Open the database

**As root**, because the database container is rootful:

```bash
podman exec -e PGPASSWORD=$(grep -oP '(?<=^APP_DB_PASSWORD=).*' /home/uat/hku-intranet/db.env) \
  hku-postgres-uat /usr/local/bin/psql -U engg_uat -d engg_intranet_uat
```

You land in a `psql>` prompt. `\q` to leave.

The password lives in `db.env` (mode `0600`) on the host. The roles are
`engg_dev` / `engg_uat` / `engg_prod`; the databases are
`engg_intranet_dev` / `engg_intranet_uat` / `engg_intranet`.

A useful one-liner instead of the interactive prompt:

```bash
podman exec -e PGPASSWORD=$(grep -oP '(?<=^APP_DB_PASSWORD=).*' /home/uat/hku-intranet/db.env) \
  hku-postgres-uat /usr/local/bin/psql -U engg_uat -d engg_intranet_uat \
  -tAc "select count(*) from bookings"
```

---

## Step 14 — The environment the app runs with

As the site user:

```bash
cat /home/uat/hku-intranet/hku-intranet-uat.env
```

That is the file the unit actually loads. `env.list` next to it is its
identical twin — both are mode `0600`.

**Changing either file needs a container *recreate*, not a restart** — the
unit passes the file at `podman run` time, so a restart re-reads the old
values.

---

## Step 15 — The backups

```bash
ls -l /home/uat/hku-intranet/backups/db
```

One JSON dump per day, written by the app into `/app/backups` inside the
container, which is bind-mounted from `backups/`:

```
2026-12-04T18-00-00-067Z.json
2026-12-05T18-00-00-081Z.json
2026-12-06T18-00-00-090Z.json
```

---

## Step 16 — Which ports is this host allowed to serve?

```bash
firewall-cmd --list-ports
```

`.111` serves exactly one port. `.110` serves three, because the CI host
lives on it too:

```
8095/tcp                        # .111 (UAT)
8081/tcp  8082/tcp  8095/tcp    # .110 (Jenkins, registry, DEV app)
```

If you add a port, add it here too or nothing can reach it:

```bash
firewall-cmd --permanent --add-port=8095/tcp && firewall-cmd --reload
```

---

## Step 17 — The image registry

```bash
curl -s http://192.168.147.110:8082/v2/_catalog
curl -s http://192.168.147.110:8082/v2/hku-intranet/tags/list
```

```
{"name":"hku-intranet","tags":[
 "v1.1.02122605","v1.1.02122606","v1.1.02122607",
 "v1.1.02122608","v1.1.02122601","v1.1.07122609"]}
```

A tag looks like `v1.1.07122609` — `v<major>.<minor>.<DDMMYY><NN>`. These are
the tags UAT and PROD can pull.

---

## Step 18 — The Jenkins jobs and the promotion record

```bash
podman exec hku-jenkins ls /var/jenkins_home/jobs/
podman exec hku-jenkins cat /var/jenkins_home/jobs/pipeline-dev/nextBuildNumber
podman exec hku-jenkins cat /var/jenkins_home/promotions/intranet/latest.env
```

`latest.env` is the handover between UAT and PROD — it names the exact image
tag and the build that produced it. `uat-9` means UAT build 9 was promoted.

To see the finished builds:

```bash
podman exec hku-jenkins ls /var/jenkins_home/jobs/pipeline-dev/builds
```

---

## Step 19 — Roll back to the previous image

The unit has `--pull=never`, so the old image must be on the host first.

As the **site user**:

```bash
podman pull 192.168.147.110:8082/hku-intranet:v1.1.02122608
```

Then point the unit at it — this is a one-line edit in
`~/.config/systemd/user/hku-intranet-uat.service`, changing the tag at the
very end of `ExecStart`:

```bash
sed -i 's|hku-intranet:v1.1.07122609|hku-intranet:v1.1.02122608|' \
  ~/.config/systemd/user/hku-intranet-uat.service
systemctl --user daemon-reload
systemctl --user restart hku-intranet-uat.service
```

---

## Step 20 — Three commands that do NOT work on these hosts

| Command | What happens | Do this instead |
|---------|--------------|-----------------|
| `journalctl --user -u hku-intranet-uat.service` | *"No journal files were found"* | `podman logs --tail 20 hku-intranet-uat` (Step 12) |
| `psql -U engg_uat -d engg_intranet_uat` | *"fe_sendauth: no password supplied"* | `podman exec -e PGPASSWORD=...` (Step 13) |
| `systemctl --user status ...` right after `su - uat` | *"Failed to connect to bus: No medium found"* | `export XDG_RUNTIME_DIR=/run/user/$(id -u uat)` first (Step 4) |
| `podman exec hku-postgres-uat ...` as the site user | *"no container with name or ID found"* | run it as **root** (Step 13) |

---

## Step 21 — A quick health check of all three

```bash
for H in 192.168.147.110:8095 192.168.147.111:8095 192.168.147.112:8095; do
  printf "%-22s -> " "$H"
  curl -s -m 4 "http://$H/health/ready" || printf "(no answer)"
  echo
done
```

---

## The whole session, condensed

```bash
ssh root@192.168.147.111
su - uat
export XDG_RUNTIME_DIR=/run/user/$(id -u uat)
systemctl --user status hku-intranet-uat.service
podman logs --tail 20 hku-intranet-uat
curl -s http://127.0.0.1:8095/health/ready
```
