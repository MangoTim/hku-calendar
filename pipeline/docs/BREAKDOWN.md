<!-- cover-title: HKU Ubuntu Intranet — Milestone Breakdown -->
<!-- cover-subtitle: 14 December 2026 — the first-boot packages, the repository patches, the image test and the Gitea server -->
<!-- cover-meta: Hosts | {DEV_HOST} / {UAT_HOST} / {PROD_HOST} -->
<!-- cover-meta: Version | 1.1  ·  14 December 2026 -->
<!-- cover-meta: Source control | Gitea on {DEV_HOST}:{GITEA_PORT} — the four seeded repositories -->
<!-- cover-meta: CI band | Jenkins 8081 · image registry 8082 · Gitea 8083 -->

<!-- center -->
**Statement of Confidentiality**

Rainbow Tech Information (HK) Ltd. is hereinafter referred to as Rainbow Tech.

The University of Hong Kong is hereinafter referred to as HKU.

This document is confidential to HKU and Rainbow Tech. Both organizations will hold this document in strict confidence. These limitations are commercial in nature and are not in any way intended to restrict continuing business discussions between HKU and Rainbow Tech.

The information contained in this document may prejudice HKU if abused. Rainbow Tech strongly advises HKU to apply internal classification to this document.

**Document Amendment History**

| Version | Amendment Date | Description | Author |
|---|---|---|---|
| 1.0 | 11 December 2026 | Initial. Breaks the 14 December milestone into the commands to run and the elements that must be in place first. | Rainbow Tech |
| 1.1 | 14 December 2026 | Adds the Gitea server on the CI host — the installer, the repository seed, and the source control the on-site build reads instead of github.com. | Rainbow Tech |

# 1. System-Wide Information

## 1.1 Purpose

This document breaks the **14 December 2026** milestone into the individual commands that have to be run, and the elements that must already be in place before they are run. It is the rehearsal for the on-site build: the same commands, in the same order, with the same checks afterwards.

The three Ubuntu hosts are the rehearsal. On site we run the same recipe again; only the inputs change.

## 1.2 What this milestone proves

| it proves | it does not prove |
|---|---|
| every host has the packages the pipeline's scripts assume | that the pipeline builds, scans and deploys an image |
| the container runtime works on Ubuntu 26.04 — it pulls an image and runs it rootless | that the application container serves traffic |
| the three repositories no longer assume RHEL 9 | that Ansible can reach the hosts |

The pipeline itself is the **16 December** milestone. This document stops at the platform.

## 1.3 Who does what

| activity | in the lab | on site |
|---|---|---|
| provide the three VMs, the network, the accounts | Rainbow Tech | HKU |
| install the packages on the three hosts | Rainbow Tech | Rainbow Tech |
| run the image test on the CI host | Rainbow Tech | Rainbow Tech |
| merge the four repository patches | Rainbow Tech | already merged |
| install and seed the Gitea server | Rainbow Tech | Rainbow Tech |
| build, scan and deploy the application | the pipeline | the pipeline |

Rainbow Tech never asks HKU to install podman, never asks HKU to run an installer, and never asks HKU to write a pipeline file. HKU provides an environment and three decisions; we provide the pipeline.

The Gitea server is on our side of the line for the same reason. It is the source control the delivered pipeline reads, and a source control that the customer has to install, seed and keep alive is a source control that will be down on the day of the demo.

# 2. Operation Environment

## 2.1 The three hosts

| environment | host | user | role | site port |
|---|---|---|---|---|
| DEV + CI | {DEV_HOST} | {DEV_USER} | builds, scans and pushes the image; also serves the DEV site | 8095 |
| UAT | {UAT_HOST} | {UAT_USER} | serves the UAT site | 8095 |
| PROD | {PROD_HOST} | {PROD_USER} | serves the PROD site | 8095 |

The lab values are `192.168.147.110`, `192.168.147.111` and `192.168.147.112`, with the users `dev`, `uat` and `prod`. Replace every `{...}` placeholder with HKU's own values before running the commands.

The CI band listens on three ports of the CI host, and only the CI host:

| port | what | who reads it |
|---|---|---|
| 8081 | Jenkins | the developers, and the browser |
| 8082 | the image registry | the pipeline, and the site hosts when they pull |
| 8083 | the Gitea server | the pipeline, when it checks the source out |

`{GITEA_HOST}` is the CI host and `{GITEA_PORT}` is 8083. The site hosts do not need 8083: they pull *images* from the registry, and only the CI host reads the *source*.

The CI host is deliberately the same machine as the DEV site. Building and pushing images is untrusted work, so it must not sit on the host that holds production data.

## 2.2 The elements that must exist before the commands run

| # | element | where | how it is checked | why it matters |
|---|---|---|---|---|
| 1 | three VMs with static addresses | all three | `ping`, then `ssh {USER}@{HOST}` | the site user, the inventory and the registry all name them |
| 2 | installer user with sudo, root locked | each | `ssh {USER}@{HOST}` | it is the Ansible user and the account the site container runs as |
| 3 | network — subnet, gateway, DNS | each | `ip -br addr`, `ip route`, `resolvectl dns` | without a route `apt` hangs; without DNS nothing resolves |
| 4 | **no IPv6 default route** | each | `ip -6 route` | a default IPv6 route with nothing behind it is what makes `apt` hang |
| 5 | DNS resolves a public name | each | `getent ahostsv4 archive.ubuntu.com` | every image pull goes through it |
| 6 | subordinate id ranges | each | `grep -E '^(dev|uat|prod):' /etc/subuid /etc/subgid` | rootless podman cannot map a uid without them |
| 7 | console access to all three VMs | all three | — | the SSH host key is read on the console, and the installer is driven from it |
| 8 | outbound HTTPS to a registry | each | `curl -4 -I https://registry-1.docker.io/v2/` | the base images and the Trivy database come over 443 |

Element 8 returns **401** when it works. That is the correct answer for an unauthenticated request — a connection error or a timeout means the port is blocked.

## 2.3 The package inventory

| package | CI host | site hosts | note |
|---|---|---|---|
| `firewalld` | yes | yes | **Ubuntu does not ship it.** Every installer opens ports with `firewall-cmd` |
| `ufw` | disable | disable | it is enabled by default and refuses the pipeline ports |
| `podman` | yes | yes | 5.7.0 on Ubuntu 26.04 |
| `uidmap` | yes | yes | arrives with podman as a *Recommends* — never use `--no-install-recommends` |
| `python3` | yes | yes | already present, 3.14 |
| `curl`, `openssl`, `ssh-keygen` | yes | no | the CI installer refuses to continue if any is missing |
| `git` | yes | no | the Gitea installer and the repository seed both refuse to continue without it |
| `iputils-arping` | no | only if the CI address is contested | used only by the ARP pin |

`rsync` is **not** needed on the site hosts. The pipeline copies files with Ansible's `copy` module.

# 3. Milestone Breakdown — 14 December 2026

## 3.1 Step 1 — Disable ufw and install firewalld

**Run on: all three hosts.**

Ubuntu ships ufw enabled and no firewalld. Every installer in the pipeline opens ports with `firewall-cmd`, so without firewalld the ports are never opened — and with ufw still active they are actively refused. The site then comes up listening on the host but cannot be reached from the LAN.

```
sudo systemctl disable --now ufw || true
sudo apt-get update
sudo apt-get install -y firewalld
sudo systemctl enable --now firewalld
```

Expected: `systemctl is-active ufw` answers `inactive`, and `firewall-cmd --state` answers `running`.

## 3.2 Step 2 — Install the container runtime

**Run on: all three hosts.**

```
sudo apt-get install -y podman uidmap
sudo systemctl enable --now podman.socket
```

`uidmap` provides `newuidmap` and `newgidmap`. Without them rootless podman refuses to start the site's containers with *"cannot set up uid mapping"*.

> **Never add `--no-install-recommends`** to that line. It silently drops `uidmap`, because on Ubuntu 26.04 it is a *Recommends* and not a hard dependency.

Expected: `podman --version` answers `5.7.0`, and `command -v newuidmap` prints a path.

## 3.3 Step 3 — Install the supporting tools

**Run on: the CI host only.**

```
sudo apt-get install -y curl openssl ssh-keygen python3 git
```

The CI installer *checks* for `podman`, `firewall-cmd`, `curl`, `openssl`, `ssh-keygen` and `python3`, and refuses to continue if one is missing. It never installs them — this step is where they come from.

## 3.4 Step 4 — Confirm the rootless id ranges

**Run on: each host, with that host's own user.**

```
grep -E '^(dev|uat|prod):' /etc/subuid /etc/subgid
```

If the command answers nothing for the user of that host, create the range — 65 536 ids, the standard size:

```
sudo usermod --add-subuids 100000-165535 --add-subgids 100000-165535 {SITE_USER}
grep -E '^(dev|uat|prod):' /etc/subuid /etc/subgid
```

RHEL's `useradd` allocates these ranges automatically. **Ubuntu's does not** — it creates a same-named group and nothing else. A host built from scratch needs this step.

## 3.5 Step 5 — Enable user linger

**Run on: each host, with that host's own user.**

```
sudo loginctl enable-linger {SITE_USER}
```

The site containers run under a systemd *user* unit. Without linger the unit stops when the last session closes, and the rootless container fails with *"Failed to create cgroup"*.

## 3.6 Step 6 — Verify the host

**Run on: each host.**

```
echo "-- versions --"
podman --version
firewall-cmd --state
python3 --version
echo "-- ufw must be inactive --"
systemctl is-active ufw
echo "-- uidmap must exist --"
command -v newuidmap newgidmap
echo "-- podman socket --"
systemctl is-active podman.socket
echo "-- ranges --"
grep -E '^(dev|uat|prod):' /etc/subuid /etc/subgid
```

| the line | expected answer | if it is wrong |
|---|---|---|
| `podman --version` | `podman version 5.7.0` | the package did not install — check `apt` output |
| `firewall-cmd --state` | `running` | Step 1 did not run, or the service did not start |
| `python3 --version` | `Python 3.14.4` | wrong host, or a minimal image |
| `systemctl is-active ufw` | `inactive` | Step 1 did not run — **this is the one that makes the site unreachable** |
| `command -v newuidmap` | `/usr/bin/newuidmap` | `uidmap` was dropped by `--no-install-recommends` |
| `systemctl is-active podman.socket` | `active` | the socket did not start |
| the ranges | `{USER}:100000:65536` on both files | Step 4 did not run |

## 3.7 Step 7 — Configure the container registry search list

**Run on: the CI host.**

`oven/bun:1.4` is a *short name*, and Ubuntu 26.04 refuses it:

```
Error: short-name "oven/bun:1.4" did not resolve to an alias and no
unqualified-search-registries are defined in "/etc/containers/registries.conf"
```

This is not a test artefact — the application Containerfile says `FROM oven/bun:${BUN_VERSION}`, so the build fails the same way. Remove any existing active lines first, because the file is TOML and a duplicate key is a parse error:

```
sudo sed -i -E '/^[[:space:]]*(short-name-mode|unqualified-search-registries)[[:space:]]*=/d' \
    /etc/containers/registries.conf
sudo tee -a /etc/containers/registries.conf > /dev/null <<'EOF'
unqualified-search-registries = ["docker.io"]
short-name-mode = "permissive"
EOF
```

The CI installer writes the `short-name-mode` half of this, but not the search list. That is gap 4 in section 3.9.

## 3.8 Step 8 — The image test on the CI host

**Run on: the CI host.**

A pull is the only honest test of a container platform — it exercises DNS, TLS, the image store, the overlay filesystem and cgroups in one go. These are the images the pipeline itself pulls:

```
podman pull oven/bun:1.4
podman pull oven/bun:1.4-alpine
podman pull docker.io/library/registry:2
podman pull docker.io/jenkins/jenkins:2.568.3
podman pull docker.io/aquasec/trivy:0.76.1
podman pull docker.io/aquasec/trivy-db:2
```

Then prove that the runtime is intact rootless, as the site user:

```
sudo -iu {DEV_USER} podman run --rm docker.io/library/alpine:3.20 echo "rootless OK"
sudo -iu {DEV_USER} podman run --rm oven/bun:1.4-alpine bun --version
```

Expected: `rootless OK`, then `1.4.x`.

The site hosts never pull bun. They pull one image — their own database:

```
podman pull docker.io/library/postgres:14-alpine
```

Three failures are possible in the rootless test, and they mean different things:

| what you see | what it means | the fix |
|---|---|---|
| *"cannot set up uid mapping"* | `uidmap` is missing, or `/etc/subuid` is empty | install `uidmap`; check the ranges (Step 4) |
| *"operation not permitted"*, userns | the AppArmor profile for podman is not loaded | `sudo apt-get install -y apparmor && sudo apparmor_parser -r /etc/apparmor.d/podman` |
| *"Failed to create cgroup"* | systemd user delegation is not there | `sudo loginctl enable-linger {SITE_USER}` (Step 5), then `sudo -iu {SITE_USER} systemctl --user status` |

## 3.9 Step 9 — The five repository patches

**Owner: Rainbow Tech.** These are the changes the three repositories needed, because they were written against RHEL 9. **All five are applied and pushed** (2026-12-14) — the table is kept as the record of what changed and why.

| # | what | file | the change | state |
|---|---|---|---|---|
| 1 | the Python the inventory pins | `ansible/inventory.ini` | `ansible_python_interpreter=/usr/bin/python3.9` → `/usr/bin/python3` — Ubuntu has no python3.9 package, it is 3.14 as `/usr/bin/python3` | applied |
| 2 | the firewall branch | `sites/{env}/install.sh` | the branch that logs *"firewalld is not running — no port was opened"* is now a **hard error**, not a log line | applied |
| 3 | the rootless id ranges | `sites/{env}/install.sh` | the subordinate ranges are ensured with `usermod --add-subuids --add-subgids` when `/etc/subuid` has no entry — and the installer **stops** if they are still missing afterwards | applied |
| 4 | the short-name registry list | `ci/install-ci-host.sh` | `unqualified-search-registries = ["docker.io"]` is written alongside `short-name-mode = "permissive"` — both at the top of the file, and every active occurrence is removed first, because the file is TOML and a duplicate key is a parse error | applied |
| 5 | ufw cannot coexist with firewalld | `sites/{env}/install.sh` | the installer now **stops** when ufw is active: ufw's deny-incoming policy rejects the port firewalld just opened, and the site listens but answers nothing | applied |

Each of the three repositories — `pipeline-dev`, `pipeline-uat` and `pipeline-prod` — carries its own copy, so it is the same five edits three times. They are pushed to **both** the `github` and the `gitea` remote in each: GitHub is the source the three Jenkins jobs read, Gitea is the source the on-site Ubuntu build reads.

Two more changes went in with them, because the on-site run needs them:

| # | what | file | the change |
|---|---|---|---|
| 6 | one port for all three sites | `ansible/inventory.ini`, `sites/{env}/site.conf`, `Jenkinsfile`, `Jenkinsfile.prod`, `Containerfile` | every site is served on **8095**, so the demo audience types one URL and only the host part changes. The DEV job's *verify* container moves off 8095 to **8096**, because it boots on the CI host — which is also the DEV host |
| 7 | the PROD deploy user | `ansible/inventory.ini`, `sites/prod/site.conf` | `rhai` → `prod`, the installer user on the Ubuntu VM. The three lab users are `dev`, `uat` and `prod` |

Two things are already handled and need no change:

| | |
|---|---|
| SELinux → AppArmor | the installer detects the missing `semanage`, warns and skips the labelling; the `:z` mount option becomes a no-op |
| the short image names | the installer already writes `short-name-mode`; only the search list was missing |

## 3.10 Step 10 — The Gitea server and the repository seed

**Owner: Rainbow Tech. Run on: the CI host.**

The pipeline has to check the application out from somewhere, and it cannot be github.com. On the customer's network the build must not depend on an external SaaS being reachable, and the source of an intranet must sit inside the intranet's own infrastructure. So the source control is a **Gitea server on the CI host**, on port **8083**, beside Jenkins on 8081 and the registry on 8082.

It is a single container and one volume, which is the smallest thing that can be a git server. It is the **community** edition: the Enterprise edition refuses SQLite, wants a MySQL or PostgreSQL provisioned first, and asks for a licence for its own features. None of that is needed for a handful of repositories.

**The source arrives as a bundle we carry on site.** On our machine, `ci/make-repo-bundles.sh` writes one bundle per repository and a manifest, and checksums them. On the CI host, `ci/seed-repos.sh` turns each bundle into **one squashed root commit** and pushes it, with the tag `v1.0-handover` that marks the state that was tested. A bundle is a single file that carries the whole history, so the seed works with **no route to the internet** — which is the point.

```
cd pipeline-dev/ci
sudo bash install-gitea.sh
sudo bash seed-repos.sh
```

The order matters, and it is the order above: `install-gitea.sh` creates the server, the administrator, the service account and the token, and `seed-repos.sh` needs all three.

What ends up on the server:

| repository | what it holds |
|---|---|
| `kgadmin/webapp-t` | the application |
| `devt/webapp-dev` | the DEV tier — the CI band, the DEV site, the intranet application |
| `devt/webapp-uat` | the UAT tier — the UAT site and the promotion record it writes |
| `devt/webapp-prod` | the PROD tier — the PROD site and the promotion job |

Each carries **one squashed commit**, tagged `v1.0-handover`. The squash is the *seed*, not the policy: after the tag the repositories carry normal history, so HKU's first push is a fast-forward and they can contribute back. Under a permanent squash convention their push would be refused for unrelated histories and they would never be able to.

The service account `hku-ci` holds a token, and the token is the **only** thing the pipeline needs to read the source. It lands in `/etc/hku-ci/gitea-token.txt`, mode 0600, and enters Jenkins as a credential called `gitea-scm` — it never appears in a job definition, in a build log or in the promotion record.

The three scripts live in `pipeline-dev/ci/` — the repository that owns the CI host tooling — and `apply-job.sh` in the other two repositories reads the server address that the installer writes, so all three tiers read the same server with the same account.

## 3.11 Acceptance criteria

The milestone is met when every line below is true.

| # | criterion | how it is proven |
|---|---|---|
| 1 | ufw is inactive and firewalld is running on all three hosts | section 3.6 |
| 2 | podman 5.7.0 and `newuidmap` are present on all three hosts | section 3.6 |
| 3 | the subordinate ranges exist for every site user | section 3.6 |
| 4 | all six images pull on the CI host | section 3.8 |
| 5 | the rootless container runs and prints `rootless OK` | section 3.8 |
| 6 | the five repository patches are merged and pushed | section 3.9 |
| 7 | all three sites answer on 8095 | `curl -s http://192.168.147.11{0,1,2}:8095/health/ready` |
| 8 | the Gitea server answers on {GITEA_PORT} | `curl -s http://{GITEA_HOST}:{GITEA_PORT}/api/v1/version` |
| 9 | the four repositories exist and carry the `v1.0-handover` tag | `git ls-remote` against each of them, section 3.10 |

# 4. The Milestones Ahead

| date | what is finished | owner |
|---|---|---|
| 2026-12-11 | the three Ubuntu VMs exist, connected, with the right address, route, DNS and SSH | done |
| **2026-12-14** | **the first-boot packages on all three hosts, the image test on the CI host, and the four repository patches merged** | **this document** |
| 2026-12-14 | the Gitea server installed on the CI host and the four repositories seeded — the source control the on-site build reads | this document |
| 2026-12-16 | the CI host is a working DEV host — Jenkins, the registry, Trivy, and the DEV site answering on 8095 | the pipeline |
| 2026-12-21 | the UAT host answers on 8095 and the PROD host on 8095 | the pipeline |

The order matters. The CI host comes first, because it is where the images are built **and where the pipeline's SSH key is created** — the site bundles need that key's public half before their own installer runs, or every deployment fails with `Permission denied (publickey)`.

# 5. Traps

| # | trap | the symptom it produces | the fix |
|---|---|---|---|
| 1 | ufw left enabled | the site listens but cannot be reached; the build post-check fails with `curl: (7) Could not connect` | section 3.1 |
| 2 | `--no-install-recommends` on the podman line | *"cannot set up uid mapping"* at the rootless test | section 3.2 |
| 3 | the inventory still pins python3.9 | *"the requested Python interpreter is not usable"* on the first Ansible run | section 3.9 |
| 4 | a short image name without the search list | *"short-name did not resolve to an alias"* on the first pull and on the first build | section 3.7 |
| 5 | a duplicate key in `registries.conf` | podman refuses to start at all — the file is TOML | section 3.7 |
| 6 | the CI host's address is contested on the LAN | about half the image pulls fail, and the address resolves to the wrong machine | the ARP pin, on the two site hosts only |
| 7 | an IPv6 default route with nothing behind it | `apt` hangs and looks like a network outage | element 4 in section 2.2 |
| 8 | a Gitea older than 1.27.1 | CVE-2026-60004, a **pre-authentication** remote code execution: a malicious repository can run code on the server while it is being viewed | the version is pinned in `ci/install-gitea.sh`; mirror the image into the local registry for an air-gapped site |
| 9 | the SQLite database left inside the container filesystem, or the volume owned by root | the database and the repositories are lost when the container is recreated, or the server dies with *"permission denied"* on the database | the `/data` directory is a named volume, handed to uid 1000 before the first start |
| 10 | the service-account token reaching the promotion record | the record is written into the build workspace and read by the next tier, and the token travels with it | the token lives in `/etc/hku-ci/gitea-token.txt`, mode 0600, and enters Jenkins only as a credential |
