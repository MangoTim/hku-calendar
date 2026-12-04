# The CI host of the independent lab — 192.168.147.110

This directory is everything it takes to turn a bare RHEL 9 host into the
CI host of the new DEV/UAT/PROD lab: the image registry, the Jenkins
controller, the agent image, the three pipeline jobs and the key the pipeline
authenticates with.

It does **not** touch the old .103/.104/.105 lab. Different controller,
different registry, different repository, different SSH key, different
databases. The live site that is being tested from outside through the
ngrok tunnel cannot be reached from here.

---

## The three things it brings up

| | | |
|---|---|---|
| Jenkins controller | `192.168.147.110:8081` | runs the three pipeline jobs |
| Image registry | `192.168.147.110:8082` | plain HTTP, the v2 API |
| Trivy cache | the `trivy-cache` volume | the vulnerability database, downloaded once |

Both containers are **rootful podman on the host network**, managed by
systemd units (`hku-registry.service`, `hku-jenkins.service`), so they
come back after a reboot.

---

## Running it

```bash
# on the CI host, as root
sudo bash install-ci-host.sh
```

It is idempotent: run it again and it changes only what it has to. The
first run takes several minutes, because it pulls the Jenkins base image
and ~95 plugins.

The script needs **this whole directory** on the host, because it builds
the agent image from `Containerfile.jenkins` and applies the job
definitions from `jobs/`.

---

## What it leaves behind

```
/etc/hku-ci/jenkins.env              the admin password, mode 0600
/etc/hku-ci/admin-token.txt          the API token, mode 0600
/etc/hku-ci/ssh/id_intranet_lab_rsa  the pipeline's SSH key
/etc/systemd/system/hku-registry.service
/etc/systemd/system/hku-jenkins.service
```

The admin password is generated **on the host** and never travels through
Git, through the image or through a build.

The SSH key is **this lab's own**. The .103/.104/.105 lab has its own
key, and a key that can reach one lab must not be able to reach the
other.

---

## The agent image — `Containerfile.jenkins`

It is the official `jenkins/jenkins:2.568.3` (Debian 13) plus:

* **podman** — the *client* of the host's rootful podman, not a runtime of
  its own. A nested runtime cannot work here: the agent's own rootfs is
  overlayfs (so a nested overlay graphdriver refuses to start) and its
  cgroup tree is read-only (so the nested runtime cannot create its own).
* **python3 + ansible** — the deploy stages
* **git, curl, jq** — the checkout and the registry's v2 API
* **the plugin set** (`plugins.txt`) — 95 plugins, resolved to the newest
  version compatible with this core
* **the bootstrap** (`init.groovy.d/hku-bootstrap.groovy`)

The agent runs as **root**, and that is not an accident: the host's podman
socket is `srw-rw---- root root`, and a process that is not root cannot
open it.

### Why the `aqua-security-scanner` plugin is not in the list

The .103/.104/.105 lab's CI band had a commercial scanner. This lab's is
100% open source — Trivy, Apache-2.0 — so there is no console to
authenticate against and no plugin to install.

---

## The bootstrap — `init.groovy.d/hku-bootstrap.groovy`

It runs **once**, on the first boot of a fresh `JENKINS_HOME`, from the
image's reference directory. The image's entrypoint copies the reference
tree into `JENKINS_HOME` on first boot and never again, so the bootstrap
does not run on a container recreate.

It:

* sets the security realm with **signup disabled** — the stock realm lets
  an anonymous visitor create an account, which would hand that visitor
  full control of the pipeline;
* sets the authorisation strategy to *full control once logged in, nothing
  to an anonymous one*;
* creates the `admin` account with the password from the environment.

To re-run it after changing it:

```bash
podman cp init.groovy.d/hku-bootstrap.groovy \
    hku-jenkins:/var/jenkins_home/init.groovy.d/
systemctl restart hku-jenkins.service
```

---

## The three jobs

All three are applied from `jobs/*.xml` over the REST API, so the controller
comes up with the jobs already there.

### `pipeline-dev` (`pipeline/Jenkinsfile`)

* SCM: `https://github.com/MangoTim/hku-calendar.git`, branch `*/demo`
* Credentials: **none** — the repository is public on GitHub
* Trigger: `pollSCM`, every five minutes
* Parameter: `DEPLOY_UAT`, default **false**

A push to the `demo` branch starts a build. It runs the whole CI band and
deploys **DEV** — and stops. It never reaches UAT and never writes a
promotion record, so a push can never change what production is promoted
from.

### `pipeline-uat` (`pipeline/Jenkinsfile`)

* SCM: the same, branch `*/demo`
* Credentials: **none**
* Trigger: **none**
* Parameter: `DEPLOY_UAT`, default **true**

A human starts it. It deploys DEV, then UAT, then writes the promotion
record. It never touches production.

### `pipeline-prod` (`pipeline/Jenkinsfile.prod`)

* SCM: the same, branch `*/demo`
* Credentials: **none**
* Trigger: **none**
* Parameters: `PROMOTION_ID` (default `latest`), `MAX_AGE_HOURS` (default `72`)

A push can never start it. A human starts it, after the UAT test has
passed, and approves the promotion in the `input` step.

### Why the trigger and the parameter are in the XML

`pipeline-dev` and `pipeline-uat` run **the same Jenkinsfile**, and a
Declarative `triggers` or `parameters` block applies to *whatever job runs
the file* — and is re-applied on every run. So a `triggers` block in the
file would give the UAT job a trigger as well, and a `parameters` block
would reset the DEV job's default back to `true` the first time that job
ran. Both belong in the job definition instead.

---

## Why the trigger is pollSCM and not a webhook

The controller's only public address is an ephemeral tunnel whose hostname
changes on every restart, so there is nothing stable for a webhook to
post to. `pollSCM` is a **core** Jenkins trigger — nothing to install,
nothing to renew, nothing to break on a restart.

It is also not a GitLab webhook: there is no `gitlab` plugin on this
controller (and one would need a GitLab API token, which this lab does
not have); the GitHub plugin's `githubPush()` derives the watched
repositories by parsing a GitHub URL, and a `git@host:path` URL is not
one, so it would fire for nothing.

---

## The site hosts

The pipeline drives the three sites over SSH with the key above. The
**public** half of that key goes into the site bundle:

```
sites/dev/pipeline_ssh.pub
sites/uat/pipeline_ssh.pub
sites/prod/pipeline_ssh.pub
```

and `sites/<env>/install.sh` puts it into the site's
`~/.ssh/authorized_keys`. The key that is in the bundle now belongs to the
old lab — replace it with this lab's:

```bash
cat /etc/hku-ci/ssh/id_intranet_lab_rsa.pub
```

then re-run that site's `install.sh`. It is idempotent, and the site's
database credentials come out of its own `db.env`, so a re-run cannot
change them.

---

## The host settings it changes

`/etc/containers/registries.conf`:

```
short-name-mode = "permissive"
```

RHEL 9 ships `"enforcing"`, which refuses to resolve a short image name
when there is no TTY to prompt in, so every build dies with *"short-name
resolution enforced but cannot prompt without a TTY"*. The .104 CI host
runs this very pipeline and is configured with `"permissive"`, so this
host is configured the same way.

`podman.socket` is enabled and started — it is what the agent drives the
host's podman through.

---

## Checking it

```bash
# the registry
curl -fsS http://192.168.147.110:8082/v2/_catalog

# the controller
curl -fsS -o /dev/null -w '%{http_code}\n' http://192.168.147.110:8081/login

# the jobs
podman exec hku-jenkins ls /var/jenkins_home/jobs/

# the agent can drive the host's podman
podman exec hku-jenkins podman --remote info --format '{{.Host.Security.Rootless}}'
```
