<!-- cover-title: HKU ENGG Intranet -->
<!-- cover-subtitle: Site preparation — what HKU does before the on-site session -->
<!-- cover-tagline: The three VMs, the network, and the decisions — everything that has to be settled before anyone travels -->
<!-- cover-note: Part A is the short version — the six things that must be true before the on-site day. Part B is the input sheet: every value HKU has to confirm, in one table, with the lab's value beside it. Part C is the decisions HKU makes. Parts D to G are the day itself, and what HKU receives at the end. -->
<!-- cover-meta: Document | SITE-PREP.md (the source of truth) → SITE-PREP.docx -->
<!-- cover-meta: Audience | the HKU team who prepares the environment and hosts the on-site session -->
<!-- cover-meta: Companion | UBUNTU-DEPLOY.md — the input sheet and the DEV / UAT / PROD use case -->
<!-- cover-meta: Lab | 192.168.147.110 (DEV + CI) · .111 (UAT) · .112 (PROD) — the rehearsal these steps were proven on -->
<!-- cover-meta: Network | 192.168.128.0/17 · gateway 192.168.128.1 · DNS 8.8.8.8 · domain intranet.hku -->
<!-- cover-meta: Source control | Gitea on the CI host (8083) — installed and seeded by Rainbow Tech -->
<!-- cover-meta: Date | 2026-12-14 -->

# SITE PREP — what HKU does before the on-site session

## 0. The short version

**The lab is the rehearsal.** The three VMs at `192.168.147.110`, `.111` and
`.112` are a complete, working copy of what will be built on site — same
Ubuntu, same podman, same pipeline, same three tiers. Every step in
`UBUNTU-DEPLOY.md` was run against them and the output recorded. **On site
we run the same recipe again; only the inputs change.**

So this document is not a build guide. It is the list of **inputs HKU has to
settle** — because they cannot be guessed on the day, and a wrong network
setting is the one thing that cannot be fixed without rebuilding.

### Six things that must be true before anyone travels

1. **The three VMs exist**, built from HKU's Ubuntu 26.04 template, with
   **static** addresses on HKU's network.
2. **The network is written down** — subnet, netmask, gateway, DNS, and the
   three addresses — and it is the **same /17-or-larger** shape the lab uses.
3. **The accounts exist**: `dev`, `uat` and `prod`, each with a password and
   sudo, and each with **root locked**.
4. **The firewall ports are open** between the three VMs and to whoever will
   test the sites.
5. **The image policy is decided**: can the machines reach Docker Hub, or
   must the base images be brought in as files.
6. **The source control is settled**: a Gitea server on the CI host, which
   **we install and seed**. If HKU already runs a git server of its own, we
   point the pipeline at that instead.

Everything else on the day is mechanical, and it is written down.

### What HKU does **not** have to do

Worth saying plainly, because it is the part of a pipeline that usually
falls to the customer:

| | |
|---|---|
| install podman, firewalld, ansible | **we do that, on the day** |
| install or seed the Gitea server | **we do that, on the day** |
| run `install.sh` on the site hosts | **we do that, on the day** |
| build, scan or push any image | **the pipeline does that** |
| write a Jenkinsfile, a Dockerfile, a playbook | **already written** |
| know what podman, Ansible or Trivy are | **you do not** |

HKU provides an environment and a decision. We provide the pipeline.

---

## Part A — The input sheet

## 1. Every value that has to be confirmed

Each row is one thing that **cannot be discovered on the day**. The middle
column is what the lab uses — it is a worked example, not a requirement.
The right-hand column is for HKU to fill in.

### 1.1 The network

| # | what | the lab's value | HKU's value | why it matters |
|---|---|---|---|---|
| 1 | the three IP addresses | `192.168.147.110` / `.111` / `.112` | | the site user, the inventory and the registry all name them |
| 2 | the subnet | `192.168.128.0/17` | | see §2 — the netmask is the single most error-prone value |
| 3 | the netmask | `255.255.128.0` | | derived from the subnet; `/17` in the lab |
| 4 | the default gateway | `192.168.128.1` | | without it the VM has no route and `apt` hangs |
| 5 | the DNS servers | `8.8.8.8` | | name resolution — nothing else works without it |
| 6 | the domain | `intranet.hku` | | the hostname suffix; goes in vSphere's **Domain** box |
| 7 | the NIC name | `ens192` | | the site bundles pin `CI_INTERFACE=ens192` for the ARP pin (§5) |
| 8 | the IP of the CI host | `192.168.147.110` | | the site hosts pull the images from it |
| 9 | the registry port | `8082` | | same on every site |

### 1.2 The machines

| # | what | the lab's value | HKU's value | why it matters |
|---|---|---|---|---|
| 10 | the guest OS template | Ubuntu 26.04.1 LTS (64-bit) | | 24.04 also works, but the lab is proven on 26.04 |
| 11 | the three hostnames | `dev` / `uat` / `prod` | | each matches its site user and its inventory entry |
| 12 | the installer users | `dev` / `uat` / `prod` | | the Ansible user **and** the account the site container runs as |
| 13 | the passwords | one per user | | these are the accounts the whole lab authenticates with |
| 14 | vCPU / RAM / disk | DEV 8/12 GB/100 GB · UAT and PROD 2/4 GB/50 GB | | §3 explains why DEV is the large one |
| 15 | one network adapter each | yes | | a second adapter is not used and confuses the ARP pin |

### 1.3 Access

| # | what | the lab's value | HKU's value | why it matters |
|---|---|---|---|---|
| 16 | console access to all three VMs | yes | | **required** — the SSH host key is read on the console, and the installer is driven from it |
| 17 | SSH from the administrator's machine | yes | | every verification step in `UBUNTU-DEPLOY.md` §9 is run over SSH |
| 18 | SSH **between** the three VMs | yes | | the CI host pushes images; the sites pull them |
| 19 | who can open firewall rules | — | | we will ask for specific ports (§4) |
| 20 | the Jenkins administrator account | `admin` | | HKU's own name and password is better than ours |
| 21 | the notification mailbox and SMTP relay | — | | the pipeline emails on every build; HKU should own the address |

### 1.4 The sources

| # | what | the lab's value | HKU's value | why it matters |
|---|---|---|---|---|
| 22 | the source control | Gitea on the CI host, `8083` | | see §3 — **we install it and seed it**; HKU's own git server also works |
| 23 | the branch naming | the branch name **is** the version | | a human copies a branch from one tier's repo to the next |
| 24 | can the machines reach Docker Hub | yes | | see §3 — this decides whether the base images come in as files |
| 25 | if not: who mirrors them | — | | a named person with a laptop and a USB disk |

## 2. The netmask — the one value that costs a day

The lab runs on **`192.168.128.0/17`**, which is why its netmask is
`255.255.128.0` and **not** `255.255.255.0`.

A `/17` means the third octet can be `0` or `128`. Both `192.168.147.x` and
`192.168.129.x` are on the same network; anything from `192.168.0.x` to
`192.168.127.x` is not.

Getting it wrong is the single most common reason a guest comes up with no
route. The VM believes `192.168.147.1` is on-link, sends its traffic into the
void, and `apt` hangs on *"Reading package lists..."* — which looks like a
broken mirror, and sends people off to fix the wrong thing.

| | |
|---|---|
| **the netmask HKU gives us** | `_________________` |
| **the gateway is on the same subnet?** | yes ☐  no ☐ |
| **is the /17 shape preserved, or larger?** | ☐ same ☐ larger (`/16`, `/15`) ☐ smaller |

If HKU's network is a `/16` or larger, that is fine — the recipe does not
care, as long as the **netmask matches the real subnet**. We will read the
real values off the VMs on the day and use those.

## 3. The decisions HKU makes

Three decisions change what we do. Each has a consequence that is felt on
the day, so they are worth making **before** anyone travels.

### 3.1 Does the site reach Docker Hub?

| | **A — the machines reach Docker Hub** | **B — the site is air-gapped** |
|---|---|---|
| what changes | nothing; this is how the lab was built | the base images travel in as files and are mirrored into HKU's own registry |
| work on the day | none | an extra 30 minutes to import and mirror the images |
| risk | the build depends on outbound internet | a stale image set; **it must be re-mirrored whenever a base image is updated** |

The images that are fetched from outside in option B:

| image | what it is | who pulls it |
|---|---|---|
| `oven/bun:1.4` | the build base | the CI host |
| `oven/bun:1.4-alpine` | the runtime base | the CI host |
| `docker.io/library/postgres:14-alpine` | the site's database | the site hosts |
| `docker.io/library/registry:2` | the internal registry | the CI host |
| `docker.io/jenkins/jenkins:2.568.3` | the CI controller | the CI host |
| `docker.io/aquasec/trivy:0.76.1` + `aquasec/trivy-db:2` | the scanner and its advisory database | the CI host |

> **The advisory database is the awkward one.** The Trivy database is
> refreshed on *every scan*, not baked into an image. An air-gapped site
> therefore needs the database mirrored too, and it needs re-mirroring on a
> schedule — a scanner with a stale database is a scanner that misses things.
> This is the single biggest argument for letting the CI host reach the
> internet, and it is worth a conversation before the day rather than on it.

In both options, **the application image itself never comes from outside**.
It is built on HKU's own CI host, scanned there, and served from HKU's own
registry. The site hosts only ever pull from `192.168.147.110:8082` — on
site, from whatever address HKU gives that host.

### 3.2 Where does the source code live?

| | **A — Gitea on the CI host** | **B — HKU's own git server** |
|---|---|---|
| what changes | nothing — **this is the answer we are building to** | the job configuration points at HKU's server, and the CI host needs an SSH key or a token for it |
| HKU provides | nothing | a repository, a project, and a deploy key |
| who installs it | **we do** — the server, the account, the token and the seed | HKU does, or we do it against their server |
| note | the build never depends on github.com being reachable from inside the university network | the lab already proved this pattern on another project |

**Why not github.com.** The pipeline has to check the application out from
somewhere, and on the customer's network that must not depend on an external
SaaS being reachable — and the source of an intranet should sit inside the
intranet's own infrastructure. So the source control is a Gitea server on the
CI host, on port **8083**, beside Jenkins on 8081 and the registry on 8082.

It is one container and one volume, which is the smallest thing that can be a
git server, and it is the **community** edition: the Enterprise edition
refuses SQLite, wants a database provisioned first, and asks for a licence.
The four repositories arrive **as bundles we carry on site**, so the seed
works with no route to the internet at all.

Each tier — DEV, UAT, PROD — is **its own repository**, and each carries its
own committed copy of the application. Promoting a release means a human
copies a branch name from one repository to the next. That is deliberate: no
one deployment can quietly change what another tier is running.

### 3.3 Is the CI host's IP address safe?

On the lab network, `192.168.147.110` is **contested**: a storage filer also
answers ARP for it. Half the time the site hosts resolve the registry to the
wrong machine, and every image pull fails.

The fix is a small service on the two site hosts that finds the real machine
and pins the neighbour entry. It needs the `iputils-arping` package, which is
on two hosts, not three.

| | |
|---|---|
| **is HKU's CI-host address unique on the LAN?** | yes ☐  no ☐  not sure ☐ |
| **if not sure** | we check it on the day — it is one command |

### 3.4 Who holds the secrets?

The database password, the Entra client secret and the SSO cookie secret are
**generated on each host** and never leave it. They are written to two files
with `0600` permissions, owned by the site user, and they are **not** copied
between the DEV, UAT and PROD hosts.

HKU's own secret store is therefore the right home for the **Entra** secrets
that HKU's identity tenant issues. Everything else the pipeline generates
itself and keeps local.

## 4. The firewall ports

Nothing is opened on the site hosts by the pipeline — the firewall rules are
part of the on-site work. But the **network** must let these through from the
start, or we open them and hit a wall.

| port | on | from | what |
|---|---|---|---|
| 22 | all three | the administrator's machine, and the CI host | SSH — the pipeline deploys the sites |
| 8081 | the CI host | the administrator's machine | the Jenkins UI |
| 8082 | the CI host | the two site hosts | the image registry — **the site hosts pull from here** |
| 8083 | the CI host | the CI host itself | the Gitea server — **the pipeline checks the source out from here** |
| 8095 | the DEV host | the administrator's machine | the DEV site |
| 8095 | the UAT host | the administrator's machine | the UAT site |
| 8095 | the PROD host | the administrator's machine | the PROD site |
| — | **5432** | **nobody** | the database — **loopback only, and it must stay that way** |

Two port ranges are opened by the build itself, on the CI host only, for a
throwaway instance used to verify an image before it is deployed. They do not
need to be pre-approved.

The Gitea server is the one that is **not** opened to the site hosts. Only the
CI host reads the source; the site hosts pull *images* from the registry on
8082, and never need the source at all.

## 5. The day itself

### 5.1 What we need in the room

| | |
|---|---|
| console access | all three VMs — **this is the one thing we cannot work without** |
| the credentials | the `dev` / `uat` / `prod` passwords, and the Jenkins admin account |
| someone who can open firewall rules | a network or infrastructure contact |
| a browser | on the administrator's machine, for the Jenkins UI and the three sites |
| the base images | if option B in §3.1 — on a USB disk, or already mirrored |
| a way to read the SSH host key | it is read **on the VM console**, not from the administrator's machine |

### 5.2 The sequence

Each step has a check that must pass before the next one starts.

| # | step | the check that says it worked |
|---|---|---|
| 1 | confirm the network on all three | the address, the `/17` route and the gateway are as written in §1.1 |
| 2 | the firewall and the container runtime | `firewall-cmd --state` is running, `podman --version` answers |
| 3 | the rootless id ranges | `/etc/subuid` lists the site user |
| 4 | the CI host on the DEV box | Jenkins answers on `:8081`, the registry on `:8082` |
| 5 | the Gitea server | it answers on `:8083`, and the four repositories carry the `v1.0-handover` tag |
| 6 | the site hosts | each site's own PostgreSQL container is up, on loopback only |
| 7 | the pipeline SSH key | the CI host can reach each site without a password |
| 8 | the first build | an image appears in the registry, and the DEV site answers on `:8095` |
| 9 | promote to UAT | the UAT site answers on `:8095`, and a promotion record is written |
| 10 | promote to PROD | the PROD site answers on `:8095`, and it is running the bytes UAT tested |
| 11 | handback | the documents, the credentials, the runbook |

### 5.3 The rule for the day

**No step is skipped because it looks unnecessary.** In particular:

- the site hosts' databases are **never** exposed on the LAN — the port stays
  closed, and the check in step 5 is that it times out from outside;
- the three environments are **never** given each other's database password;
- a build that is scanned and blocked is **not** deployed, even when someone
  asks for it to go through — the report is the authority.

## 6. The off-site work that has to be finished before we travel

This is our side of the list, and HKU can hold us to it.

| # | what | done? |
|---|---|---|
| 1 | the four Ubuntu patches in the three repositories — the Python interpreter pin, `ufw` against firewalld, the subordinate id ranges, and the short-name registry list | ☐ |
| 2 | the supply-chain section in `UBUNTU-DEPLOY.md` — where the images come from, and what HKU is *not* promised | ☐ |
| 3 | a full dry run on the lab — build, scan, promote DEV → UAT → PROD, on **Ubuntu**, from a clean set of VMs | ☐ |
| 4 | the air-gapped image bundle, if §3.1 comes out as option B | ☐ |
| 5 | the four repository bundles, and the Gitea image, ready to carry on site — the seed needs no route to the internet | ☐ |
| 6 | these two documents, as `.docx`, delivered to HKU | ☐ |

The dry run in item 3 is the important one. It is the proof that the recipe
works end to end on Ubuntu, before it is attempted on someone else's
network. **A dry run that has not been done is a guess.**

## 7. What HKU receives

| | |
|---|---|
| the running lab | three hosts, the pipeline, and the three tiers — DEV, UAT and PROD — with their own databases |
| the source control | a Gitea server on the CI host with the four repositories seeded, the `hku-ci` service account, and the `v1.0-handover` tag |
| the documents | `UBUNTU-DEPLOY.md` (the input sheet and the use case), `SITE-PREP.md` (this one), `FROM-ZERO.md` (the build guide), `SETUP-CHEATSHEET.md` (the build sheet), `COMMAND-SHEET.md` (every command) |
| the repositories | the three tier repositories and the application repository, seeded into the Gitea server, and the site bundles |
| the accounts | the site users, the Jenkins administrator, the registry, and the Gitea owner accounts |
| the knowledge | the runbook, so that HKU can rebuild a host without us |

Nothing is left behind that only we understand. If a host dies, HKU rebuilds
it from the document — that is what the documents are for.

---

## Appendix A — the whole thing on one page

```
  HKU, before the day          HKU, on the day           we, on the day
  ─────────────────────        ────────────────────       ─────────────────
  ☐ three VMs, static IPs      ☐ console for all three    ☐ verify the network
  ☐ netmask / gateway / DNS    ☐ the credentials          ☐ firewall + podman
  ☐ dev / uat / prod users     ☐ firewall changes         ☐ CI host on the CI box
  ☐ the ports (§4)             ☐ a browser                ☐ Gitea + the four repos
  ☐ Docker Hub, or images      ☐ the images (if offline)  ☐ site hosts + databases
  ☐ HKU's own GitLab, if any                              ☐ first build → DEV
  ☐ a Jenkins admin account                                ☐ promote UAT, PROD
  ☐ a notification mailbox                                ☐ handback
```

## Appendix B — the one-line answer to "do we have to run anything?"

**No.** HKU prepares an environment and makes three decisions. The pipeline
is built, tested and documented; on the day it is installed, and it runs by
itself from then on.
