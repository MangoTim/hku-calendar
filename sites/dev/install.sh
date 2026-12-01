#!/usr/bin/env bash
# install.sh — prepare ONE intranet site host.
#
# Run it as root ON THE TARGET VM:
#
#     sudo bash install.sh
#
# It is idempotent. Run it again on a host that is already prepared and it
# changes only what it has to.
#
# What it does:
#
#   1. the site's own non-root user — the site never runs as root
#   2. `loginctl enable-linger` — so the systemd USER manager survives a reboot
#   3. the directories the site needs
#   4. the pipeline's SSH public key — so Ansible can drive the site
#   5. the firewall rule for the site's port
#   6. the environment file — the ONLY place the secrets live
#   7. the site's OWN PostgreSQL container, with its own database and role
#   8. the systemd unit that keeps that database running
#
# What it deliberately does NOT do: it does not install the application.
# The application is deployed by the pipeline (Ansible), and the image it
# deploys is the one the pipeline built, scanned and pushed.
#
# The values it uses come from site.conf, next to this script.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONF="${HERE}/site.conf"

if [ ! -f "${CONF}" ]; then
    echo "ERROR: ${CONF} is missing — this folder is not a site bundle." >&2
    exit 1
fi
# shellcheck disable=SC1090
. "${CONF}"

log() { echo "[install:${SITE_ROLE}] $*"; }
die() { echo "[install:${SITE_ROLE}] ERROR: $*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "run this as root"

# The host prerequisites, checked BEFORE anything is created, so a
# missing one is reported here and not as a confusing failure later.
#
#   podman        the site's own PostgreSQL runs in a container
#   python3.9    the Ansible inventory pins it as the interpreter
#                (ansible-core >= 2.15 rejects the older 3.6 of RHEL 8)
command -v podman >/dev/null 2>&1 || die "podman is not installed on this host"
[ -x /usr/bin/python3.9 ] || die "/usr/bin/python3.9 is missing — the Ansible inventory pins it"

# ---------------------------------------------------------------------------
# 0. The values. Everything else can be overridden from the environment.
# ---------------------------------------------------------------------------
SITE_HOST="${SITE_HOST:-$(hostname -I | awk '{print $1}')}"
PG_IMAGE="${PG_IMAGE:-docker.io/library/postgres:14-alpine}"

# The password for the application's database role. It is generated once and
# then lives in exactly two files on this host, both mode 0600: the
# environment file the application reads, and the database's own bootstrap
# file. Set DB_PASSWORD in the environment to choose it yourself.
DB_PASSWORD="${DB_PASSWORD:-}"
if [ -z "${DB_PASSWORD}" ]; then
    DB_PASSWORD="$(openssl rand -base64 24 | tr -d '/+=' | cut -c1-32)"
fi

# The superuser of the site's own PostgreSQL. It never leaves this host.
PG_PASSWORD="${PG_PASSWORD:-}"
if [ -z "${PG_PASSWORD}" ]; then
    PG_PASSWORD="$(openssl rand -base64 24 | tr -d '/+=' | cut -c1-32)"
fi

# The cookie secret. The application REFUSES to start in production mode
# without one.
SSO_COOKIE_SECRET="${SSO_COOKIE_SECRET:-}"
if [ -z "${SSO_COOKIE_SECRET}" ]; then
    SSO_COOKIE_SECRET="$(openssl rand -base64 48)"
fi

# ---------------------------------------------------------------------------
# 1. The site's own user
# ---------------------------------------------------------------------------
if ! id -u "${SITE_USER}" >/dev/null 2>&1; then
    log "creating the site user ${SITE_USER}"
    useradd --create-home --shell /bin/bash "${SITE_USER}"
else
    log "the site user ${SITE_USER} already exists"
fi

loginctl enable-linger "${SITE_USER}"

# ---------------------------------------------------------------------------
# 2. The directories
# ---------------------------------------------------------------------------
install -d -m 0700 -o "${SITE_USER}" -g "${SITE_USER}" "${SITE_HOME}"
install -d -m 0700 -o "${SITE_USER}" -g "${SITE_USER}" "/home/${SITE_USER}/.ssh"

# The backups directory is 0777 on purpose: the container runs as uid 1000
# (`bun`), and under rootless podman that uid is mapped into a subuid range,
# so the host directory has to be writable by the mapped user, which the
# deploy user is not.
install -d -m 0777 "${SITE_HOME}/backups"

# ---------------------------------------------------------------------------
# 3. The pipeline's SSH key
# ---------------------------------------------------------------------------
if [ -f "${HERE}/pipeline_ssh.pub" ]; then
    install -m 0644 -o "${SITE_USER}" -g "${SITE_USER}"         "${HERE}/pipeline_ssh.pub" "/home/${SITE_USER}/.ssh/authorized_keys"
    chmod 0600 "/home/${SITE_USER}/.ssh/authorized_keys"
    chown "${SITE_USER}:${SITE_USER}" "/home/${SITE_USER}/.ssh/authorized_keys"
    log "installed the pipeline's public key for ${SITE_USER}"
else
    log "WARNING: ${HERE}/pipeline_ssh.pub is missing — Ansible cannot deploy to this host"
fi

# ---------------------------------------------------------------------------
# 4. The firewall
# ---------------------------------------------------------------------------
if systemctl is-active --quiet firewalld; then
    firewall-cmd --permanent --add-port="${SITE_PORT}/tcp" >/dev/null
    firewall-cmd --reload >/dev/null
    log "opened ${SITE_PORT}/tcp in firewalld"
    # 5432/tcp is NOT opened: the database binds the loopback address
    # only (listen_addresses=127.0.0.1), so nothing on the LAN can
    # reach it even with a password.
else
    log "firewalld is not running — no port was opened"
fi

# ---------------------------------------------------------------------------
# 5. The environment file — the only place the secrets live
# ---------------------------------------------------------------------------
ENVFILE="${SITE_HOME}/env.list"
if [ -f "${ENVFILE}" ]; then
    log "${ENVFILE} already exists — keeping it (delete it first to regenerate)"
else
    sed -e "s|@PORT@|${SITE_PORT}|" \
        -e "s|@DB_NAME@|${SITE_DB_NAME}|" \
        -e "s|@DB_ROLE@|${SITE_DB_ROLE}|" \
        -e "s|@DB_PASSWORD@|${DB_PASSWORD}|" \
        -e "s|@SSO_COOKIE_SECRET@|${SSO_COOKIE_SECRET}|" \
        -e "s|@AZURE_TENANT_ID@|${AZURE_TENANT_ID:-}|" \
        -e "s|@AZURE_CLIENT_ID@|${AZURE_CLIENT_ID:-}|" \
        -e "s|@AZURE_CLIENT_SECRET@|${AZURE_CLIENT_SECRET:-}|" \
        -e "s|@SSO_REDIRECT_URI@|${SSO_REDIRECT_URI:-}|" \
        -e "s|@COOKIE_SECURE@|${COOKIE_SECURE:-false}|" \
        "${HERE}/env.list.template" > "${ENVFILE}"
    chmod 0600 "${ENVFILE}"
    chown "${SITE_USER}:${SITE_USER}" "${ENVFILE}"
    log "wrote ${ENVFILE}"
fi

# ---------------------------------------------------------------------------
# 6. The site's own PostgreSQL
#
# A CONTAINER, not a native install: the hosts are not subscribed to a
# RHEL repository, so `dnf install postgresql-server` cannot work. The same
# image the pipeline already uses for its throwaway verify database is used
# here.
#
# The container listens on 127.0.0.1 ONLY. The application container runs on
# the host network too, so DB_HOST=127.0.0.1 reaches it — and nothing on
# the LAN can.
# ---------------------------------------------------------------------------
install -d -m 0700 -o "${SITE_USER}" -g "${SITE_USER}" "${SITE_HOME}/pg-init.d"

install -m 0755 -o "${SITE_USER}" -g "${SITE_USER}" \
    "${HERE}/pg-init.d/10-init.sh" "${SITE_HOME}/pg-init.d/10-init.sh"

PGENV="${SITE_HOME}/db.env"
if [ -f "${PGENV}" ]; then
    log "${PGENV} already exists — keeping it"
else
    cat > "${PGENV}" <<EOF
# The site's own PostgreSQL bootstrap. Mode 0600, never leaves this host.
POSTGRES_USER=dbadmin
POSTGRES_PASSWORD=${PG_PASSWORD}
POSTGRES_DB=postgres
APP_DB_ROLE=${SITE_DB_ROLE}
APP_DB_PASSWORD=${DB_PASSWORD}
APP_DB_NAME=${SITE_DB_NAME}
EOF
    chmod 0600 "${PGENV}"
    chown "${SITE_USER}:${SITE_USER}" "${PGENV}"
    log "wrote ${PGENV}"
fi

UNIT="/etc/systemd/system/${SITE_PG_CONTAINER}.service"
cat > "${UNIT}" <<EOF
[Unit]
Description=HKU ENGG Intranet PostgreSQL (${SITE_ROLE} site ${SITE_HOST})
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
Restart=always
RestartSec=5
TimeoutStartSec=120

# --network host   the database is reached over 127.0.0.1
# listen_addresses the server binds the LOOPBACK address only, so nothing on
#                  the LAN can reach the database even with a password
# :ro              the init scripts are read-only
ExecStartPre=-/usr/bin/podman rm -f ${SITE_PG_CONTAINER}
ExecStart=/usr/bin/podman run --rm --name ${SITE_PG_CONTAINER} --network host \
  --env-file ${PGENV} \
  -v ${SITE_PG_VOLUME}:/var/lib/postgresql/data \
  -v ${SITE_HOME}/pg-init.d:/docker-entrypoint-initdb.d:ro \
  ${PG_IMAGE} \
  postgres -c listen_addresses=127.0.0.1 -c port=5432
ExecStop=/usr/bin/podman stop -t 15 ${SITE_PG_CONTAINER}
ExecStopPost=/usr/bin/podman rm -f ${SITE_PG_CONTAINER}

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable "${SITE_PG_CONTAINER}.service" >/dev/null
systemctl restart "${SITE_PG_CONTAINER}.service"

log "waiting for PostgreSQL to answer"
for i in $(seq 1 60); do
    if podman exec "${SITE_PG_CONTAINER}" \
         /usr/local/bin/pg_isready -h 127.0.0.1 -p 5432 -U dbadmin -d postgres \
         >/dev/null 2>&1; then
        break
    fi
    sleep 2
done

if ! podman exec "${SITE_PG_CONTAINER}" \
     /usr/local/bin/pg_isready -h 127.0.0.1 -p 5432 -U dbadmin -d postgres >/dev/null 2>&1; then
    podman logs --tail 50 "${SITE_PG_CONTAINER}" || true
    die "PostgreSQL did not start"
fi

# The role and the database are created by the init script on FIRST start.
# On a volume that already holds a cluster the init scripts do not run
# again, so create anything that is missing now.
# The password has to be passed explicitly: pg_hba.conf demands
# scram-sha-256 for local connections, and `podman exec` does not
# inherit POSTGRES_PASSWORD as PGPASSWORD.
podman exec -e PGPASSWORD="${PG_PASSWORD}" "${SITE_PG_CONTAINER}" \
    /usr/local/bin/psql -v ON_ERROR_STOP=1 \
    --username dbadmin --dbname postgres \
    -v app_role="${SITE_DB_ROLE}" -v app_pw="${DB_PASSWORD}" -v app_db="${SITE_DB_NAME}" <<'EOSQL' || true
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'app_role', :'app_pw')
  WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app_role') \gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'app_db', :'app_role')
  WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'app_db') \gexec
EOSQL

# ---------------------------------------------------------------------------
# 7. What is left for the pipeline
# ---------------------------------------------------------------------------
cat <<EOF

The ${SITE_ROLE} site host is prepared.

  host        ${SITE_HOST}
  user        ${SITE_USER}
  port        ${SITE_PORT}
  database    ${SITE_DB_NAME} (role ${SITE_DB_ROLE}) on 127.0.0.1
  env file    ${ENVFILE}  (mode 0600, owned by ${SITE_USER})
  db env      ${PGENV}  (mode 0600)
  postgres    ${SITE_PG_CONTAINER}.service  (rootful podman, loopback only)

The application is NOT installed yet — the pipeline installs it, from the
image it built and scanned. The next step is to run the pipeline's deploy
stage for this site:

    ansible-playbook -i inventory.ini deploy.yml \
        -e intranet_target=intranet_${SITE_ROLE} \
        -e intranet_image=<registry>/hku-intranet:<tag>

Check the database before that:

    podman exec ${SITE_PG_CONTAINER} /usr/local/bin/psql \
        --username dbadmin --dbname ${SITE_DB_NAME} -c '\l'
EOF
