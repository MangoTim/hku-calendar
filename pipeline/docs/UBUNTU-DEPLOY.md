<!-- cover-title: HKU ENGG Intranet -->
<!-- cover-subtitle: Ubuntu deployment inputs and the DEV / UAT / PROD use case -->
<!-- cover-tagline: vSphere + Ubuntu 26.04 LTS — 192.168.147.110 (DEV + CI), .111 (UAT), .112 (PROD) -->
<!-- cover-note: Part A is the **input sheet** — every value to type into vSphere, the Ubuntu installer and the first-boot console, in order, and the commands that prove the three hosts are ready. Part B is the **use case** — what the three hosts are for, what runs on them, and how a version travels from DEV to PROD. -->
<!-- cover-meta: Document | UBUNTU-DEPLOY.md (the source of truth) → UBUNTU-DEPLOY.docx -->
<!-- cover-meta: Platform | Ubuntu 26.04.1 LTS · Podman 5.7.0 (rootful + rootless) · crun 1.21 · Bun 1.4.5 in the image -->
<!-- cover-meta: Hosts | 192.168.147.110 (DEV + CI) · .111 (UAT) · .112 (PROD) -->
<!-- cover-meta: Repositories | MangoTim/pipeline-dev · pipeline-uat · pipeline-prod -->
<!-- cover-meta: Jobs | pipeline-dev (pollSCM) · pipeline-uat (human) · pipeline-prod (human + approval) -->
<!-- cover-meta: Network | 192.168.128.0/17 · gateway 192.168.128.1 · DNS 8.8.8.8 · domain intranet.hku -->
<!-- cover-meta: Date | 2026-12-11 -->

# UBUNTU DEPLOY — the three VMs, and the DEV / UAT / PROD use case

Two halves, and they answer two different questions:

- **Part A — the inputs.** What do I type, into which box, in what order, to
  get three Ubuntu virtual machines that the pipeline can actually drive?
- **Part B — the use case.** Once they exist, what is each host for, what
  runs on it, how does a version travel from DEV to PROD, and what do I click?

> **This is the independent lab: `.110` (DEV + CI), `.111` (UAT), `.112` (PROD).**
> It shares nothing with the `.103` / `.104` / `.105` lab where the live site
> is being tested from outside — not a host, not a database, not a Jenkins job,
> not a registry, not an SSH key. Nothing here can start, stop or reconfigure
> anything in that lab.

> **Status, 2026-12-11.** The three VMs **exist**, run **Ubuntu 26.04.1 LTS**,
> and answer on the network: the address, route, DNS and SSH are all verified
> (§9), and the rootless id ranges are in place. What is **not** done yet is
> the first-boot package set (§8) on every host, the image test (§10), and
> the four Ubuntu patches the three repositories still need (§12).

---

## 1. The three VMs at a glance

| | `.110` | `.111` | `.112` |
|---|---|---|---|
| role | **DEV + CI** — builds, scans, serves the registry, runs the DEV site | **UAT** — the candidate that a human tests | **PROD** — the promoted site |
| hostname | `dev.intranet.hku` | `uat.intranet.hku` | `prod.intranet.hku` |
| installer user | `dev` | `uat` | `prod` |
| IP | `192.168.147.110` | `192.168.147.111` | `192.168.147.112` |
| netmask | `255.255.128.0` (/17) | same | same |
| gateway | `192.168.128.1` | same | same |
| DNS | `8.8.8.8` | same | same |
| app port | 8095 | 8095 | 8095 |
| database | `engg_intranet_dev` | `engg_intranet_uat` | `engg_intranet` |
| CI on this box? | **yes** — Jenkins, registry, Trivy | no | **never** |

**One database per host.** Not one server with three databases. The database
of one environment is a different server, a different process and a different
set of credentials — so no copied credential can reach another environment's
data.

**CI sits with DEV, never with PROD.** The pipeline builds and pushes images,
which is untrusted work. With one database per host, a build can only ever
reach the DEV database — the one whose contents are meant to be disposable.

**One DNS server, not two.** The three VMs use `8.8.8.8` alone. The earlier
plan named `8.8.4.4` as well; it is not configured, and nothing needs it —
every lookup in §9 is answered by the one server.

### The network

```
  192.168.128.0/17  ──  192.168.128.1  (the gateway)
       │
       ├── 192.168.147.110   dev
       ├── 192.168.147.111   uat
       └── 192.168.147.112   prod
```

`/17` is why the netmask is `255.255.128.0` and not `255.255.255.0`. Getting
this wrong is the single most common reason a vSphere guest comes up with no
route: the VM thinks `192.168.147.1` is on-link, sends its traffic into the
void, and `apt` hangs on "Reading package lists...".

---

## Part A — the inputs

## 2. Create the VM in vSphere

Create **three** VMs from one Ubuntu 26.04 LTS template. Clone, do not
rebuild three times — the three have to be identical apart from the guest
customization.

| setting | value | note |
|---|---|---|
| guest OS | Ubuntu 26.04 LTS (64-bit) | the template the admin provides |
| network | `Networks` → `VM Lab Network` | the subnet `192.168.128.0/17` |
| hardware | add a second network adapter? | **no** — one adapter, on `VM Lab Network` |

Sizing:

| | DEV `.110` | UAT `.111` | PROD `.112` |
|---|---|---|---|
| vCPU | **8** | **2** | **2** |
| RAM | **12 GB** | **4 GB** | **4 GB** |
| disk | **100 GB** | **50 GB** | **50 GB** |

`.110` is the biggest because it carries three things at once: the Jenkins
controller, the image registry (every built image lands there) and the DEV
site — and it holds the layer store for every image the pipeline has ever
built, plus the Trivy vulnerability database.

## 3. Guest customization — field by field

vSphere → the VM → **Edit Settings** → **Customization / Guest OS
Customization** → *Customize* → *Linux*. Every field, and what goes in it:

| vSphere field | value | why |
|---|---|---|
| **Host name** | `dev` / `uat` / `prod` | matches the site user and the inventory |
| **Domain** | `intranet.hku` | the **name** goes here |
| **DNS Servers** | `8.8.8.8` | **IPs only** |
| **DNS Search Domains** | *leave empty* | a search domain here is not needed; it is set in netplan in step 6 |
| **Network** | `VM Lab Network` | |
| **IP address** | `192.168.147.110` / `.111` / `.112` | |
| **Subnet mask** | `255.255.128.0` | the /17 |
| **Default gateway** | `192.168.128.1` | |
| **Proxy settings** | *Do not configure proxy settings* | |

> **The `intranet.hku` trap.** Typing a domain name into the **DNS Servers**
> box fails with
>
> ```
> 'intranet.hku' does not appear to be an IPv4 or IPv6 address
> ```
>
> That box takes **addresses**, not names. The domain belongs in the
> **Domain** box.

> **An ISO install ignores all of this.** Guest customization is consumed by
> a cloud-init / `cloud-init` style provisioning pass. If you boot an
> installer ISO and answer the questions by hand, vSphere's customization is
> never applied — step 6 does the same job by hand, and you skip straight to
> there.

## 4. The installer screen (Subiquity)

Boot the ISO. The Ubuntu installer asks, in order:

| screen | what to do |
|---|---|
| Language / keyboard | English (US), English (US) |
| Network — *Configure network* | **Manual** (not DHCP) |
| → Subnet | `192.168.128.0/17` — **the same on all three VMs** |
| → Address | `192.168.147.110` for dev, `.111` for uat, `.112` for prod |
| → Gateway | `192.168.128.1` |
| → Name servers | `8.8.8.8` |
| → Search domains | `intranet.hku` |
| → Configure proxy | leave empty / *Do not configure proxy settings* |
| Installation type | *Erase disk and install* (on a fresh disk) |
| User name | `dev` / `uat` / `prod` — **the same word as the role** |
| Authentication | *Use a strong password* (keep it: this is the Ansible user) |
| Machine name | `dev` / `uat` / `prod` |
| → *Install OpenSSH server* | **tick** |
| → *Allow SSH inbound connections from anywhere* | **tick** |
| → *Import SSH keys from GitHub* | **leave OFF** |
| Software / disk / done | defaults, then **Install Now** |

Three notes that each cost an afternoon:
- **The installer user must be `dev` / `uat` / `prod`.** That is the
  `ansible_user` in the inventory, and the account the site container runs
  as. A different name here means every deploy fails with
  `Permission denied (publickey)`.
- **The first user gets sudo. Root gets no password.** Ubuntu's installer
  leaves `/root` with no password and sets `PermitRootLogin
  prohibit-password`, so `ssh root@192.168.147.110` is refused even with the
  right key. Log in as `dev`.
- **Do not import a GitHub key.** These are service accounts, not GitHub
  users. The pipeline's own key is installed later by `install.sh`.

> **Subnet and Address are two different fields, and they mean different
> things.** The installer's manual network form is
> `Subnet` · `Address` · `Gateway` · `Name servers` · `Search domains`.
>
> - **Subnet** = the **network**, in CIDR — `192.168.128.0/17`. The same on
>   all three VMs.
> - **Address** = the **host's own** address, with no prefix —
>   `192.168.147.110`.
>
> The installer joins them and derives the netmask: it takes the prefix from
> the Subnet and applies it to the Address, giving `192.168.147.110/17`. It
> also **refuses an address that is not inside the subnet** —
> *"'192.168.147.110' is not contained in '192.168.147.0/24'"* — so a wrong
> Subnet is caught on the spot, before the install runs.

## 5. What the installer leaves behind

| | |
|---|---|
| `root` | no password, no SSH login |
| the first user | full sudo — `dev` / `uat` / `prod` |
| `openssh-server` | installed and running |
| the firewall | **ufw**, installed but **not enabled** — and the pipeline scripts want **firewalld** instead (step 8) |
| `/etc/subuid`, `/etc/subgid` | **empty for the new user** — Ubuntu's `useradd` does not write them (step 8) |
| `podman`, `firewalld` | **not installed** — neither is in the image |

The last three rows are the difference between Ubuntu and RHEL, and each one
is fixed in step 8.

## 6. The network on the installed VM

Confirm what the installer actually gave the machine:

```bash
ip -br addr
ip route
resolvectl dns
cat /etc/resolv.conf
```

If the address is wrong (DHCP was used, or the netmask was dropped), fix it
in netplan — `/etc/netplan/00-installer-config.yaml` on 24.04 and later:

```yaml
network:
  version: 2
  ethernets:
    ens192:
      match:
        macaddress: 00:50:56:aa:bb:cc      # the NIC's own MAC, from `ip -br link`
      set-name: ens192
      dhcp4: no
      addresses:
        - 192.168.147.110/17
      routes:
        - to: default
          via: 192.168.128.1
      nameservers:
        addresses:
          - 8.8.8.8
        search:
          - intranet.hku
```

Then apply it:

```bash
sudo netplan generate
sudo netplan apply
ip -br addr     # 192.168.147.110/17
ip route        # default via 192.168.128.1
```

> The interface is called **`ens192`** on purpose. `sites/uat/site.conf` and
> `sites/prod/site.conf` both pin `CI_INTERFACE=ens192`, and that is the
> interface `ci-host-pin.sh` watches. If the VM names its NIC `ens160` or
> `enp0s3`, either rename it here with `set-name`, or change `CI_INTERFACE`
> in the site bundle to match.
>
> `gateway4:` also works and is shorter, but it is deprecated in netplan 0.106
> (24.04) and prints a warning. The `routes:` form above is the current one.

## 7. If `apt` hangs — the IPv6 trap

**On 26.04 this has not been needed.** `apt-get update` completes in a few
seconds with no configuration, because the resolver returns both families and
the client falls back to IPv4 by itself. The fix below is kept for the case
where it *does* hang — "Reading package lists..." forever, or
`Connection timed out` — which is almost always the mirror being reached
over IPv6 on a segment that has no IPv6 route.

```bash
sudo tee /etc/apt/apt.conf.d/99force-ipv4 > /dev/null <<'EOF'
Acquire::ForceIPv4 "true";
Acquire::http::Timeout "60";
Acquire::https::Timeout "60";
Acquire::Retries "3";
EOF

sudo apt update
```

If it still stalls, point the sources at a mirror that answers:

```bash
MIRROR=mirrors.hkii.xmission.com/ubuntu
sudo sed -i "s|//archive.ubuntu.com/ubuntu|//${MIRROR}|g" \
    /etc/apt/sources.list.d/ubuntu.sources
sudo sed -i "s|//security.ubuntu.com/ubuntu|//${MIRROR}|g" \
    /etc/apt/sources.list.d/ubuntu.sources
sudo apt update
```

## 8. First boot from the console

One block per host. Run it as the installer user (`sudo bash -c '...'`).

### On the CI host — `.110`

```bash
# 1. the firewall the pipeline scripts expect
sudo systemctl disable --now ufw || true
sudo apt-get install -y firewalld
sudo systemctl enable --now firewalld

# 2. the container runtime — rootful (CI) and rootless (site)
sudo apt-get install -y podman
sudo systemctl enable --now podman.socket

# 3. the tools the CI installer checks for, one by one
sudo apt-get install -y curl openssl ssh-keygen python3 git

# 4. sanity
podman --version          # 5.7.0
firewall-cmd --state      # running
python3 --version         # 3.14.4
```

`podman` pulls **`uidmap`** in with it — it is a `Recommends` on 26.04, and
apt installs Recommends by default. `uidmap` is what provides `newuidmap`
and `newgidmap`, without which rootless podman cannot map the subordinate id
ranges. Do not add `--no-install-recommends` to that `apt-get` line: it
would silently drop it.

> `install-ci-host.sh` **checks** for `podman firewall-cmd curl openssl
> ssh-keygen python3` and refuses to continue if one is missing. It never
> installs them — this step is where they come from.

### On the site hosts — `.111` and `.112`

The site hosts need far less. The pipeline's Ansible roles call `podman`,
`python3` and the `uri` module — nothing else:

```bash
sudo systemctl disable --now ufw || true
sudo apt-get install -y firewalld podman python3
sudo systemctl enable --now firewalld
sudo systemctl enable --now podman.socket
```

> **`iputils-arping` is not in this list, deliberately.** It is needed only
> by `ci-host-pin.sh`, which runs on `.111` and `.112` and only matters if
> the CI host's address is contested on the LAN — see §13 and §21. Install it
> on the two site hosts (`sudo apt-get install -y iputils-arping`) only when
> §9 shows the contest is real.
>
> **`rsync` is not in this list either.** The pipeline copies files with
> Ansible's `copy` module, which does not need rsync on the target. The one
> `rsync` in the repositories runs inside the Jenkins agent container.

### The rootless id ranges — Ubuntu does not create them

Rootless podman maps the site user's uid into a **subordinate** id range.
RHEL's `useradd` allocates one; **Ubuntu's does not** — `USERGROUPS_ENAB yes`
creates a same-named *group*, but nothing writes `/etc/subuid` or
`/etc/subgid`. Without them, rootless podman refuses to start the site's
containers.

Check:

```bash
grep '^dev:' /etc/subuid /etc/subgid
```

If nothing is listed, create the range (65 536 ids, the standard size):

```bash
sudo usermod --add-subuids 100000-165535 --add-subgids 100000-165535 dev
grep '^dev:' /etc/subuid /etc/subgid
```

Do this for `uat` and `prod` on their own hosts.

> **On the three VMs built on 2026-12-11 the range is already there** —
> `dev:100000:65536`, `uat:100000:65536`, `prod:100000:65536` on both files.
> The command above is for a host that is built from scratch.

## 9. Verifying the three VMs

This is the checklist the three hosts were checked against. Every line is a
command you can paste; every "expect" is what a healthy host answers.

**9.1 From your workstation**
```bash
ping 192.168.147.110
ping 192.168.147.111
ping 192.168.147.112
```

**9.2 Log in as the installer user**
```bash
ssh dev@192.168.147.110
```

**9.3 Identity**
```bash
hostname
```
Expect `dev.intranet.hku` (`uat.intranet.hku` on `.111`, `prod.intranet.hku`
on `.112`).

```bash
cat /etc/os-release | head -2
```
Expect `PRETTY_NAME="Ubuntu 26.04.1 LTS"`.

**9.4 Addressing**
```bash
ip -br addr
```
Expect one line — `ens192  UP  192.168.147.110/17`. The interface name and
the `/17` are both load-bearing.

```bash
ip route
```
Expect:
```
default via 192.168.128.1 dev ens192 proto static
192.168.128.0/17 dev ens192 proto kernel scope link src 192.168.147.110
```

```bash
ip -6 route
```
Expect **only** `fe80::/64 dev ens192 ...` — no `default` line. A default
IPv6 route with no IPv6 connectivity behind it is what makes `apt` hang.

**9.5 Reachability**
```bash
ping -c 3 -W 2 192.168.128.1     # the gateway
ping -c 3 -W 2 192.168.147.111   # a peer
ping -c 3 -W 2 192.168.147.112   # a peer
ping -c 3 -W 2 8.8.8.8           # the internet
```
Expect 3 replies and 0% loss on all four. Peers answer in under a
millisecond.

**9.6 Name resolution**
```bash
resolvectl dns
getent ahostsv4 archive.ubuntu.com
```
Expect `8.8.8.8` on the `ens192` link, and IPv4 addresses for the name.

> `getent hosts archive.ubuntu.com` prints the **IPv6** set first, because
> the resolver returns both families. That is a display ordering, not a
> fault — there is no IPv6 route, so the client always connects over IPv4.
> Use `getent ahostsv4` to see the IPv4 records, or check what actually
> carries the traffic:
>
> ```bash
> curl -4 -sS -o /dev/null -w "%{http_code} via %{remote_ip}\n" --max-time 12 \
>   http://archive.ubuntu.com/ubuntu/dists/resolute/Release
> ```
> Expect `200 via 91.189.x.x`.

**9.7 The TCP path to the peers**
```bash
nc -z -w 3 192.168.147.111 22
nc -z -w 3 192.168.147.112 22
```
Expect `Connection to ... port 22 [tcp/ssh] succeeded!`

**9.8 The registry path the pipeline will use**
```bash
nc -z -w 3 192.168.147.110 8082
```
**This fails today, and that is correct** — nothing is installed yet, so no
registry is listening. It becomes a PASS once `.110` runs the CI installer
(§13). Re-run it then; a failure at that point is a real fault.

**9.9 The rootless id ranges**
```bash
grep '^dev:' /etc/subuid /etc/subgid
```
Expect `dev:100000:65536` on both files.

**9.10 Watch the CI host's address**

`192.168.147.110` was **contested** on the earlier lab: a NetApp filer at
`192.168.145.41` also answered ARP for it, so about half the time the site
resolved the registry to the wrong machine, and every image pull failed.
From your workstation:

```powershell
1..10 | ForEach-Object { (Test-Connection 192.168.147.110 -Count 1 -Quiet) }
```
Expect nine or ten `True`. **One `False` means the contest is still there**,
and the fix is §21's `ci-host-pin.sh` on the two site hosts.

## 10. The image test

A pull is the only honest test of a container platform — it exercises DNS,
TLS, the image store, the overlay filesystem and cgroups in one go. What
each host needs is different.

**On `.110` (the CI host)** — these are the images the pipeline itself pulls:

```bash
podman pull oven/bun:1.4              # the builder base
podman pull oven/bun:1.4-alpine       # the runtime base
podman pull docker.io/library/registry:2
podman pull docker.io/jenkins/jenkins:2.568.3
podman pull docker.io/aquasec/trivy:0.76.1
podman pull docker.io/aquasec/trivy-db:2
```

**On `.111` and `.112` (the site hosts)** — one image, the site's own
database:

```bash
podman pull docker.io/library/postgres:14-alpine
```

The site hosts never pull bun. The application image they run is the one the
pipeline built, scanned and pushed; they fetch it from the internal registry.

### The short-name trap

`oven/bun:1.4` is a **short name**, and 26.04 refuses it:

```
Error: short-name "oven/bun:1.4" did not resolve to an alias and no
unqualified-search-registries are defined in "/etc/containers/registries.conf"
```

This is not a test artefact — `app/Containerfile` says `FROM oven/bun:${BUN_VERSION}`,
so `podman build` fails the same way. Two ways out:

```bash
# 1. the fully-qualified name, no configuration at all
podman pull docker.io/oven/bun:1.4

# 2. tell podman where a short name may be resolved — this is what the
#    CI installer does, and it is what the build needs
sudo tee -a /etc/containers/registries.conf > /dev/null <<'EOF'
unqualified-search-registries = ["docker.io"]
short-name-mode = "permissive"
EOF
```

> The file is TOML, so a **duplicate key is a parse error**. If the stock
> file already carries an active `short-name-mode` line, delete it before
> appending:
>
> ```bash
> sudo sed -i -E '/^[[:space:]]*(short-name-mode|unqualified-search-registries)[[:space:]]*=/d' \
>   /etc/containers/registries.conf
> ```
>
> `install-ci-host.sh` handles the `short-name-mode` half of this, but **not**
> the `unqualified-search-registries` half — that is gap 4 in §12.

### The rootless test — the one that matters

```bash
sudo -iu dev podman run --rm docker.io/library/alpine:3.20 echo "rootless OK"
```
Expect `rootless OK`. Three failures are possible, and they mean different
things:

| what you see | what it means | the fix |
|---|---|---|
| *"cannot set up uid mapping"* | `uidmap` is missing, or `/etc/subuid` is empty | install `uidmap`; check `grep '^dev:' /etc/subuid` |
| *"operation not permitted"*, userns | the AppArmor profile for podman is not loaded | `sudo apt-get install -y apparmor && sudo apparmor_parser -r /etc/apparmor.d/podman` |
| *"Failed to create cgroup"* | systemd user delegation is not there | `loginctl enable-linger dev`, then `sudo -iu dev systemctl --user status` |

And with the real image, to prove the app's runtime is intact:

```bash
sudo -iu dev podman run --rm oven/bun:1.4-alpine bun --version
```
Expect `1.4.x`.

## 11. SSH — three gotchas

### 11.1 The host key has to be read from the VM, not from Windows

```bash
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

This has to be run **on the Ubuntu console**. Windows has no `/etc/ssh`, and
the command fails with *"No such file or directory"*. On the VM it prints:

```
256 SHA256:XLzo5zM9fC5KuYFFNvcxOwxasz3f+hZ/u9FB2r8NqIM root@dev (ED25519)
```

That fingerprint is the value to compare against the one the client reports.

### 11.2 A changed host key has to be cleared before the next attempt

When a VM is rebuilt, the host key changes and every client refuses it:

```
@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
@    WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!     @
@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
Offending ECDSA key in known_hosts:31
```

The **removal has to happen first** — one `ssh` attempt per stale key, then
the next one connects:

```powershell
ssh-keygen -R 192.168.147.110
# Host 192.168.147.110 found: line 29/30/31
# known_hosts updated.
ssh dev@192.168.147.110
```

Then answer `yes` to the fingerprint prompt — and check that the fingerprint
it prints is the one from step 11.1.

### 11.3 `dev@`, not `root@`

```powershell
ssh dev@192.168.147.110      # works
ssh root@192.168.147.110     # refused: PermitRootLogin prohibit-password
```

Ubuntu's installer gives root no password, and the SSH daemon refuses root
logins with a key. The first user (`dev` / `uat` / `prod`) has sudo and is
the account the inventory names.

## 12. What the repositories still need changed for Ubuntu

The three repositories were written against **RHEL 9**. Ubuntu differs in
four places that matter, and all four have to be fixed before the jobs will
run.

| # | what | RHEL 9 | Ubuntu 26.04 | the fix |
|---|---|---|---|---|
| 1 | the Python the inventory pins | `python39` package, `/usr/bin/python3.9` | **no python3.9 package** — 3.14 as `/usr/bin/python3` | change `ansible_python_interpreter=/usr/bin/python3.9` → `/usr/bin/python3` in `ansible/inventory.ini` of **all three** repos |
| 2 | the firewall | firewalld installed by default | no firewalld; **ufw** instead | `apt install firewalld` + `ufw disable` on every host (§8) |
| 3 | the rootless id ranges | `useradd` allocates them | `useradd` does **not** | `usermod --add-subuids --add-subgids` (§8) |
| 4 | the short-name resolution | `unqualified-search-registries` already lists docker.io | **the list is absent** | `install-ci-host.sh` must write `unqualified-search-registries = ["docker.io"]` as well as `short-name-mode = "permissive"` (§10) |

The exact line to change, in each of `pipeline-dev`, `pipeline-uat` and
`pipeline-prod`:

```ini
# BEFORE
dev ansible_host=192.168.147.110 ansible_user=dev ansible_python_interpreter=/usr/bin/python3.9 ...

# AFTER
dev ansible_host=192.168.147.110 ansible_user=dev ansible_python_interpreter=/usr/bin/python3 ...
```

### Two things that are handled already

| | |
|---|---|
| **SELinux → AppArmor** | `install.sh` calls `semanage` to label the bind-mounted directories `container_file_t`. On Ubuntu `semanage` is absent — the script already detects that, logs a warning and skips the labelling. The `:z` mount option becomes a no-op without SELinux, so the mounts still work. **Verify** that the app container starts; if podman complains about the relabel, add `--security-opt label=disable` to the run line in `ansible/roles/intranet/templates/intranet.service.j2`. |
| **short image names** | `install-ci-host.sh` sets `short-name-mode = "permissive"`. On Ubuntu it is not the default, so the script must write it — and, per gap 4, the search list with it. |

### One that is a silent trap

`install.sh` opens the site's port only **if firewalld is already running**:

```bash
if systemctl is-active --quiet firewalld; then
    firewall-cmd --permanent --add-port="${SITE_PORT}/tcp"
    ...
else
    log "firewalld is not running — no port was opened"
fi
```

On RHEL 9 firewalld is always there, so the `else` branch is never taken
and nobody notices. On Ubuntu it is taken, the script **logs and carries
on**, and the site comes up listening on the host but unreachable from the
LAN — which presents as a failed post-check in the build
(`curl: (7) Could not connect`), the same symptom as the old `HOST=127.0.0.1`
failure. That branch should be a hard error, not a log line.

## 13. The milestones

| date | what is finished | state |
|---|---|---|
| **2026-12-11** | the three Ubuntu VMs exist, connected, with the right address, route, DNS and SSH (§9). The rootless id ranges are in place. | **done** |
| **2026-12-14** | the first-boot packages on all three hosts (§8) and the image test on `.110` (§10). The four repository patches merged (§12). | next |
| **2026-12-16** | `.110` is a working **DEV + CI** host — Jenkins, the registry, Trivy, and the DEV site answering on `:8095`. | |
| **2026-12-21** | `.111` and `.112` are ready — UAT on `:8095`, PROD on `:8095`. | |

The order matters: `.110` first, because the CI host is where the images are
built and where the SSH key that the other two hosts need is created.

### The ordering dependency between the CI host and the sites

`install-ci-host.sh` on `.110` **generates** the pipeline's SSH key. The
site bundles need that key's public half in `sites/<env>/pipeline_ssh.pub`
**before** `install.sh` runs on the site host — otherwise the site installs
without it and every Ansible deploy fails with
`Permission denied (publickey)`.

```
  .110: install-ci-host.sh  ──►  /root/hku-ci/ssh/id_ed25519.pub
                                        │
                                        ▼
          sites/uat/pipeline_ssh.pub   sites/prod/pipeline_ssh.pub
                                        │
                                        ▼
  .111: install.sh        .112: install.sh
```

`install.sh` is idempotent — run it twice and it changes only what it has to.

---

## Part B — the DEV / UAT / PROD use case

## 14. Three repositories, three jobs

| repository | job | who starts it | parameters | what it does | what it touches |
|---|---|---|---|---|---|
| `MangoTim/pipeline-dev` | `pipeline-dev` | **a push** — `pollSCM`, `H/5 * * * *` | `BRANCH` | code scan → build → push to the registry → image scan → deploy DEV | `.110` only |
| `MangoTim/pipeline-uat` | `pipeline-uat` | **a human** | `BRANCH` | the same, then deploy UAT and **write the promotion record** | `.110`, `.111` |
| `MangoTim/pipeline-prod` | `pipeline-prod` | **a human**, after an approval | `PROMOTION_ID`, `MAX_AGE_HOURS`, `BRANCH` | verify the record → wait for approval → deploy PROD | `.110`, `.112` |

All three jobs: SCM is **public GitHub**, branch `*/main`, script path
`Jenkinsfile`, **no credentials**.

**The branch name IS the version.** The same branch name — `v1.2` — appears
in all three repositories and walks dev → uat → prod as the release is
promoted. Each repository carries its **own committed copy** of the
application, so promoting a release means a human copying a branch from one
repository to the next.

> The trigger and the parameters live in the **job XML**, in
> `ci/jobs/pipeline-<tier>.xml` — never in a `parameters` or `triggers`
> block in the Jenkinsfile. A Declarative block is re-applied on every run
> and would reset the job's own configuration behind your back.
> **Re-apply them with `ci/apply-job.sh` after any change.** The DEV job once
> silently lost its `SCMTrigger` and stopped reacting to pushes; the only
> sign was a live `config.xml` with an empty `<triggers/>`.

## 15. The ports

| port | host | reachable from | what |
|---|---|---|---|
| 22 | all three | your workstation, `.110` | SSH — Ansible deploys the sites |
| 8081 | `.110` | your workstation | the Jenkins UI |
| 8082 | `.110` | `.111`, `.112`, the builds | the image registry |
| 8095 | `.110` | your workstation | the DEV site |
| 8095 | `.111` | your workstation | the UAT site |
| 8095 | `.112` | your workstation | the PROD site |
| 5432 | all three | **127.0.0.1 only** | PostgreSQL — bound to the loopback address, unreachable from the LAN |
| 8096 + 55433 | `.110` | the build only | a throwaway app + database, to verify the image before it is deployed |
| 8094 + 55432 | `.110` | the build only | the same, during the UAT build |

> **There is no internal/external port split.** Every container in the lab
> runs `--network host`, so a container's port *is* the host's port. There is
> no `-p 8095:8095` anywhere to translate.
>
> `podman ps` shows the image's `EXPOSE` in the PORTS column, not the port
> in use — the image declares `EXPOSE 8095` while DEV listens on 8095 and
> UAT on 8095, because the port comes from `PORT` in the site's own
> environment file. **Read `ss -ltnp` for the truth.**

## 16. What runs on each host

| host | podman store | containers |
|---|---|---|
| `.110` | **rootful** (`/var/lib/containers/storage`) | `hku-postgres-dev` · `hku-jenkins` · `hku-registry` · the throwaway verify app and database during a build · the Trivy scan containers (`--rm`) |
| `.110` | **rootless** (`/home/dev/.local/share/containers/storage`) | `hku-intranet-dev` — the DEV site |
| `.111` | rootful | `hku-postgres-uat` |
| `.111` | rootless (user `uat`) | `hku-intranet-uat` |
| `.112` | rootful | `hku-postgres-prod` |
| `.112` | rootless (user `prod`) | `hku-intranet` |

**There are two podman stores on every host.** The rootful store holds
PostgreSQL, Jenkins, the registry and Trivy; the **rootless** store holds
the intranet application. So `podman ps` as root does **not** show the site
container:

```bash
sudo -iu dev podman ps      # the DEV site
podman ps                    # postgres, jenkins, registry
```

The site's container runs as its own non-root user, from a systemd **user**
unit, with `loginctl enable-linger` so it survives a reboot:

| | systemd user unit |
|---|---|
| DEV | `hku-intranet-dev.service` |
| UAT | `hku-intranet-uat.service` |
| PROD | `hku-intranet.service` |

## 17. The three flows

### 17.1 A push → DEV

```
  git push origin v1.2                        (in pipeline-dev)
        │
        ▼  pollSCM, H/5 * * * *
  pipeline-dev
        │  code scan (secrets + dependencies)
        │  build the image        oven/bun:1.4-alpine
        │  push it                192.168.147.110:8082/hku-intranet-dev:v1.2
        │  image scan             Trivy
        │  deploy                 .110:8095
        ▼
  DEV is up, and one line is appended to dev-source.env
```

It stops there. **A push can never reach UAT or PROD.**

### 17.2 A human → UAT

```
  a human starts pipeline-uat with BRANCH=v1.2
        │  the same scan → build → push → scan
        │  deploy                 .111:8095
        ▼
  UAT is up, and the PROMOTION RECORD is written
```

### 17.3 A human → PROD

```
  the human tests UAT at http://192.168.147.111:8095
        │
        ▼  a human starts pipeline-prod with PROMOTION_ID=latest
  pipeline-prod
        │  verify the record three ways
        │  → APPROVAL (a human clicks)
        ▼
  PROD is up on .112:8095 — the exact bytes that were tested
```

`pipeline-prod` **never builds and never pushes**. Its tag and its digest
come from the record.

## 18. The promotion record and the trust chain

The record lives on the CI host, on the `jenkins_data` volume, under
`/var/jenkins_home/promotions/intranet/`:

| file | what |
|---|---|
| `dev-source.env` | one line per DEV build: `<branch> <fingerprint> <build number>` |
| `uat-<n>.env` | one file per UAT build — the record |
| `latest.env` | a copy of the newest record |

The record carries `FULL_IMAGE`, `IMAGE_DIGEST`, `IMAGE_VERSION`,
`APP_REPO/BRANCH/COMMIT/HASH`, `UAT_HOST/PORT/DB` and
`CREATED_AT(_EPOCH)`.

> **The file IS the handoff.** This controller has no parameterized-trigger
> plugin, so there is no way to pass the record from one job to another —
> the UAT job writes it and the PROD job reads it.

The **fingerprint** is what ties the three repositories together.
`scripts/app_hash.sh` hashes the application source — the files that decide
the image: the sources, the lockfiles, the Containerfile, the assets. Not
`node_modules`, not `dist`.

| the UAT job compares its own fingerprint against `dev-source.env` | verdict |
|---|---|
| same branch, same hash | **PASS** — proceed |
| same branch, different bytes | **BLOCK** — the bytes were changed after DEV tested them |
| the branch was never built in DEV | **WARN** — proceed, but say so |

The PROD job then checks the tag's manifest digest against the record, checks
that UAT is still running *that same image*, checks the branch's source
(warning only) and checks the record's age (`MAX_AGE_HOURS`, default 72).

## 19. Day to day

### Publish a version

```bash
# in pipeline-dev
git checkout -b v1.2
git push origin v1.2
```

The DEV job picks it up within five minutes, builds, scans, pushes and
deploys DEV. Watch it:

```
http://192.168.147.110:8081/job/pipeline-dev/
```

### Promote it to UAT

```bash
# in pipeline-uat — the same branch name
git checkout -b v1.2
git push origin v1.2
```

Then start the job **by hand**:

```
http://192.168.147.110:8081/job/pipeline-uat/buildWithParameters
BRANCH = v1.2
```

UAT comes up on `:8095` and the promotion record is written.

### Test UAT

```
http://192.168.147.111:8095
```

### Promote it to PROD

```bash
# in pipeline-prod — the same branch name
git checkout -b v1.2
git push origin v1.2
```

```
http://192.168.147.110:8081/job/pipeline-prod/buildWithParameters
PROMOTION_ID  = latest
MAX_AGE_HOURS = 72
BRANCH        = v1.2
```

The job verifies the record, then **stops for an approval**. A human clicks,
and PROD comes up on `:8095`.

### Roll back

Run `pipeline-prod` again with an **earlier** record:

```
PROMOTION_ID = uat-42
```

The job deploys those exact bytes — nothing is rebuilt.

## 20. Verifying each tier

```bash
# the site is up, and the database it is talking to is the right one
curl -sS http://192.168.147.111:8095/health/ready
# {"status":"ok","db":"ok","database":"engg_intranet_uat"}

# the database is loopback-only — from the LAN it must not answer
nc -vz -w 3 192.168.147.111 5432        # times out, on purpose

# the container is the one you think it is
sudo -iu uat podman ps
```

| endpoint | what it answers |
|---|---|
| `/health` | **liveness** — is the process up? Always 200 while it is. |
| `/health/ready` | **readiness** — can it actually serve? **503** when the database is unreachable. |

## 21. Traps

| the trap | what it looks like | the fix |
|---|---|---|
| the wrong netmask | `apt` hangs on "Reading package lists..." | `255.255.128.0` — it is a /17 |
| a domain name in the DNS box | *"'intranet.hku' does not appear to be an IPv4 or IPv6 address"* | it goes in the **Domain** box |
| the host key changed | *"REMOTE HOST IDENTIFICATION HAS CHANGED"* | `ssh-keygen -R <ip>` **first**, then reconnect |
| `ssh root@` | permission denied | `ssh dev@` — root has no password |
| the site container is missing from `podman ps` | the store is different | `sudo -iu dev podman ps` — rootless store |
| the DEV job stopped reacting to pushes | `config.xml` has an empty `<triggers/>` | re-apply the job XML with `ci/apply-job.sh` |
| `podman ps` shows the wrong port | the PORTS column is the image's `EXPOSE` | `ss -ltnp` |
| `Permission denied` opening the init directory | SELinux labelling | not an Ubuntu problem — `semanage` is absent, the script skips it |
| the rootless container will not start | no subordinate id range | `usermod --add-subuids --add-subgids` |
| `podman pull oven/bun:1.4` will not resolve | *"no unqualified-search-registries are defined"* | §10 — and the build needs it too |
| the deploy fails with `connection refused` and the registry is healthy | **another machine on the LAN also answers for the CI host's address** | on the site host: `arping -I ens192 -c 3 192.168.147.110` — more than one MAC means a contested address. `hku-ci-host-pin.service` (from `sites/<env>/ci-host-pin.sh`) pins the entry to the machine that actually serves the registry. It needs `iputils-arping`, which is why that package is on the two site hosts and not on the CI host |
| the site is up on the host but unreachable from the LAN | `install.sh` logged *"firewalld is not running — no port was opened"* and carried on | install and enable firewalld (§8), then re-run `install.sh` — §12 |
