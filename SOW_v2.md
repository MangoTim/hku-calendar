# Statement of Work — HKU ENGG Intranet Proof of Concept

| | |
|---|---|
| **Document** | SOW-POC-ENGG-INTRANET-001, Version 2.0 |
| **Date** | 2026-10-30 |
| **Supersedes** | Version 1.0 (2026-10-26) |
| **POC period** | 1 month (4 weeks) from the date the container image is handed over |
| **Deployment target** | Customer RHEL VM, container runtime (podman or Docker) |
| **Parties** | [Provider] and [Customer] |

**Change summary for Version 2.0.** Version 2.0 restates the agreement to match the build that is actually delivered. The functional scope in Section 3 is unchanged. The security and operability posture is materially different, and Section 8 (Limitations) has been rewritten to say so. The substantive changes are:

- **Server-side authorisation.** Administrative API routes are gated on a signed session cookie and on the ADMIN / AUDITOR role. Version 1.0 relied on the browser to hide administrative pages, which did not protect the API behind them.
- **Entra ID client secret sealed at rest.** AES-256-GCM under a key derived from `SSO_COOKIE_SECRET`.
- **PKCE.** The authorisation-code flow is bound with an S256 code challenge.
- **Server-side database backup and restore.** The application can dump and restore its own PostgreSQL tables from the admin UI, into the backup volume.
- **Fail-fast configuration.** The server refuses to start in production without a real `SSO_COOKIE_SECRET`, and the image no longer carries a provider host, password, or mailbox as a default.
- **Timezone-aware scheduler.** The leave digests fire at 08:00 in the deployment timezone (default `Asia/Hong_Kong`), not 08:00 UTC.
- **Split health endpoints.** `/health` is liveness, `/health/ready` is a live database probe.

Sections 10 to 13 (Acceptance criteria, Support during the POC, Post-POC, Assumptions) are restored from the Version 1.0 body, where they had been trimmed out. Section numbering is unchanged from Version 1.0 in Sections 1 to 9; the sign-off table is Section 14.

---

## 1. Purpose

This Statement of Work defines a proof-of-concept (POC) engagement for the HKU ENGG Faculty Intranet, delivered as a containerised React application. The POC's purpose is to allow the Customer to evaluate the application's functional scope, user experience, and integration readiness **in the Customer's own environment** — using the Customer's own server, database, and Microsoft Entra ID (Azure AD) identity provider — prior to any commitment to productionisation.

The POC is an evaluation exercise. It is **not** a production deployment, and Section 8 (Limitations) forms part of this agreement.

## 2. Objectives

1. Allow the Customer to run the application on Customer-controlled infrastructure without requiring Provider access to that infrastructure.
2. Validate the functional scope against the Customer's requirements for an engineering faculty intranet: room booking, leave management, task tracking, announcements, notifications, and administrative control.
3. Validate the end-to-end single sign-on integration against the Customer's Entra ID tenant, including role-based access control and user lifecycle (allowlist) management.
4. Identify the gap between POC-grade and production-grade readiness, and produce a costed path to production.

## 3. Scope

### 3.1 In scope

The POC covers evaluation of the following functional areas:

| Area | Functionality covered |
|---|---|
| **Authentication & access** | Entra ID authorisation-code sign-in with PKCE, session cookie, role model (USER / TASK_MANAGER / ADMIN / AUDITOR), SSO user allowlist and directory administration, server-side enforcement of role checks on administrative API routes, dual local/SSO admin access |
| **Room booking** | Month / week / day calendar views, three-column day timetable, team filter, create / edit / cancel, room administration, ICS export, IT-support flag |
| **Leave management** | Leave request, approval state, monthly view, public-holiday awareness, ICS export, weekly reporting input |
| **Task management** | Task list, create / edit, progress tracking, due-soon view, per-task history, task settings |
| **Announcements & notifications** | Announcement publishing, per-user read state, notification feed |
| **Administration** | Rooms, users, task settings, holidays (incl. iCalendar / CSV / XLSX import), email templates, database inspector, browser-state backup **and server-side database backup & restore**, audit trail, system logs, SSO configuration, digest configuration |
| **Email** | IT-support request emails, daily leave digest, weekly leave report, admin-editable templates with live preview, configurable SMTP |
| **Auditability** | Audit event and system log tables, written by room, task, and announcement changes as well as by the administrative actions, queryable via the admin UI, persisted in the Customer's database |
| **Deployment** | Container image, run command, environment variable specification, liveness and readiness endpoints, backup volume |

### 3.2 Out of scope

The following are **excluded** from the POC and are not delivered, tested, or supported during the POC period:

- Production hardening, performance tuning, load or soak testing, and capacity sizing.
- High availability, multi-node clustering, disaster recovery, and database replication.
- Point-in-time recovery, incremental backup, and retention management for the Customer's PostgreSQL database. (The in-application dump is a POC aid, not a backup regime — see Section 8.)
- Migration of any Customer production data into the application.
- Redesign of the visual identity, or implementation of Customer branding beyond the existing theme.
- Native mobile applications, offline mode, or multi-language / bilingual interface.
- Integration with any system not listed in Section 3.1, including HR, calendar (Microsoft 365 / Google).
- Removing or restricting the password-less local sign-in path, which is retained for evaluation purposes (Section 8, item 5).
- Formal penetration testing, security accreditation, or compliance certification.
- Ongoing maintenance, feature development, or SLA-bearing support beyond the POC period (Section 11).

## 4. Deliverables

| # | Deliverable | Format | Contents |
|---|---|---|---|
| D1 | Container image | `hku-intranet:latest` (OCI image, loadable by podman or Docker) | Complete application — React bundle, API server, schema bootstrap for all 12 tables, seed data |
| D2 | Deployment runbook | Markdown (`RUNBOOK.md`) | Image transfer, PostgreSQL provisioning, container run command, environment variable reference and the four ways to supply them, reverse proxy and TLS configuration, health checks, backup volume, upgrade and rollback procedure, troubleshooting |
| D3 | POC support | Remote, during the POC period | Ad-hoc assistance with deployment, configuration, and defect triage (Section 11) |
| D4 | POC findings report | Markdown, issued at POC close | Findings against each acceptance criterion in Section 10, an itemised list of defects and observations, and a production-readiness gap assessment with indicative effort to close it |

The configuration specification (Section 6) and the prerequisite checklist (Section 5) are part of this document rather than separate deliverables.

**Illustrative material.** A product overview containing screenshots of the application interface is available on request for evaluation purposes. It is not a contractual deliverable, forms no part of the acceptance criteria in Section 10, and the interface shown may differ from the build delivered under this POC.

## 5. Customer prerequisites and responsibilities

**These must be in place before the POC deployment.** The Provider's support during the POC period is limited to the application; the Provider does not administer the Customer's infrastructure, database, or identity tenant.

### 5.1 Infrastructure

- One RHEL (or equivalent) VM reachable by the Provider's test users, with:
  - `podman` or Docker installed and the current user able to run rootless or rootful containers.
  - A persistent host directory for backups (e.g. `/home/<user>/hku-intranet/backups`) mounted into the container at `/app/backups`. The container runs as uid 1000 (`bun`), so this directory must be writable by that uid.
- Outbound network access from the VM to the Customer's PostgreSQL server (TCP 5432) and to `login.microsoftonline.com` (HTTPS 443) for the Entra ID redirect.
- Inbound access to the application on TCP port **8093** from the Provider's test network, and from the Customer's users' network.
- **A TLS-terminating reverse proxy in front of the application, with a stable public URL.** This is now a hard requirement, not a recommendation — see below.
- The reverse proxy **must** forward `X-Forwarded-Proto` with the original scheme (`https`). The application uses it to decide whether to set the `Secure` flag on the session cookies, and a missing header causes the session cookie to be dropped by the browser, which presents as a sign-in that succeeds and then fails on every subsequent request.

**Why HTTPS is required for sign-in.** The session cookies are issued with the `Secure` attribute whenever the request arrived over TLS. A browser discards a `Secure` cookie that it receives over plain `http://`, so on a plain-HTTP deployment the sign-in appears to succeed, the cookie is discarded, and every subsequent administrative request is rejected as unauthenticated. The symptom resembles a broken authorisation check rather than a transport detail. The Entra ID redirect URI is registered as `https://<public-url>/api/sso/callback` and must be reachable over TLS for the same reason. A sample nginx configuration is in RUNBOOK Section 7.

### 5.2 Database

- A PostgreSQL instance, version 13 or later, reachable from the VM.
- A dedicated application role and password, supplied to the Provider via a secure channel.
- **The application creates the database and all 12 of its own tables on first start**, if the role is permitted to. The role therefore needs one of the following, and the Customer's DBA chooses which:
  - the role has `CREATEDB` on the target server, and the application creates the database itself; **or**
  - the DBA pre-creates the database and grants the role ownership of it (`GRANT ALL ON DATABASE engg_intranet TO intranet_app`), and the application creates only the tables.
- The application connects with that role as the only database user. It never escalates to a superuser and does not require one.
- **Access control.** The Customer's `pg_hba.conf` must permit the application VM's address to connect to the `engg_intranet` database as the application role. The Provider's recommended entry is in RUNBOOK Section 3.
- A decision on the connection string, supplied at deployment (Section 6).

**Role and table ownership.** The role that the application connects as owns the 12 tables it creates, and only those tables. The database-dump feature reads from a fixed table list compiled into the application, so a backup can never pull in a Customer table that happens to share the schema.

### 5.3 Identity — Microsoft Entra ID (Azure AD)

- An **App registration** in the Customer's Entra ID tenant:
  - **Authentication type:** Web.
  - **Redirect URI:** `https://<your-public-url>/api/sso/callback` — must match the deployed `SSO_REDIRECT_URI` exactly, including scheme and path.
  - **API permissions (Microsoft Graph):** `openid`, `profile`, `email`, `User.Read` (delegated).
  - A **client secret** for the confidential client.
- A **group or role design** mapped to the application's four roles: USER, TASK_MANAGER, ADMIN, AUDITOR. The application maps users by email address, so the Customer must decide the mapping rule before UAT.
- **An initial list of users to allowlist.** The application does **not** auto-provision users from Entra ID — a user must exist in the application before they can sign in. The allowlist is managed in **Admin → Identity & SSO**, or seeded on first start via `SSO_SEED_ADMIN_EMAIL` (Section 6).
- If the application will sit behind an existing identity gateway, the Customer must confirm whether direct Entra ID redirect is permitted, or whether the redirect must be rewritten to the gateway.

### 5.4 Test users

The application ships with a seeded reference directory of 21 local demonstration accounts, so that the four roles can be exercised before the Customer's Entra ID accounts are in place. **Local sign-in has no password** — the login page presents a picker — so these accounts are an evaluation affordance, not an authentication control (Section 8, item 5).

| Role | Seeded local accounts | What the role can reach |
|---|---|---|
| `USER` | `acc1`, `acc2`, `oa1`, `oa2`, `fac1`, `fac2`, `gen1`, `gen2`, `gen3`, `gen4`, `gen5` | Dashboard, bookings, leave, tasks, announcements, notifications, own profile |
| `TASK_MANAGER` | `dean`, `sec1`, `sec2`, `acc_lead`, `oa_lead`, `fac_lead` | As `USER`, plus team-scoped task assignment and the team digest |
| `ADMIN` | `it_lead`, `it1`, `it2` | As `TASK_MANAGER`, plus Admin → Identity & SSO, Rooms, Users, Task settings, Holidays, Email, Database, Backup, Audit, System logs |
| `AUDITOR` | `auditor1` | Audit trail and system logs only. No user administration, no configuration changes |

For the Entra ID evaluation the Customer nominates **one account per role** — at least one `USER`, one `TASK_MANAGER`, one `ADMIN`, and one `AUDITOR` — and adds each to the allowlist on **Admin → Identity & SSO**. The mapping from Entra ID group to application role is the Customer's decision (Section 5.3); the Provider will configure it with the Customer during Phase 3 of Section 9.

A named Customer POC coordinator is required, with a two-day turnaround expectation on access and data issues raised through the Provider's support channel.

### 5.5 Other

- An SMTP relay the VM can reach, plus a permitted sender address, if email is exercised during the POC. The Provider will be given host, port, optional credentials, and from-address.
- Confirmation of the **digest recipient** — a single mailbox, since per-user digest subscription is not implemented in this release (Section 8, item 8).

## 6. Configuration specification

All configuration is by environment variable at container start. No configuration file is shipped.

### 6.1 Required — must be overridden

| Variable | Purpose | Notes |
|---|---|---|
| `DB_HOST` | PostgreSQL hostname | **No default is baked into the image.** The server refuses to start without it, rather than silently connecting to a stale address. Must be overridden |
| `DB_PORT` | PostgreSQL port | Default `5432` |
| `DB_USER` | PostgreSQL role | **No default.** Should be a dedicated application role, not `postgres` |
| `DB_PASSWORD` | PostgreSQL password | **No default.** Required unless the server trusts the connection (local socket, or a `trust` rule in `pg_hba.conf`) |
| `DB_NAME` | Database name | Default `engg_intranet`. The application creates it if the role has `CREATEDB` |
| `AZURE_TENANT_ID` | Entra ID tenant | From the Customer's app registration |
| `AZURE_CLIENT_ID` | Application (client) ID | From the Customer's app registration |
| `AZURE_CLIENT_SECRET` | Client secret | From the Customer's app registration. Sealed with AES-256-GCM before it is written to the database; masked before it is returned to the browser. Supplied at container start only |
| `SSO_REDIRECT_URI` | OAuth redirect URI | Must exactly match the app registration entry, including scheme and path. **Environment-only — deliberately not editable in the UI** |
| `SSO_COOKIE_SECRET` | Signs the session cookies and derives the key that seals the Entra client secret | **Must be set.** See the wording below |
| `HOST` | Bind address | Default `0.0.0.0` |
| `PORT` | Listen port | Default `8093` |

**`SSO_COOKIE_SECRET` wording.** The built-in fallback is a **published development value**: it is present in the delivered source, so anyone who has read the code can forge a session cookie signed with it. The server therefore **refuses to start** when `NODE_ENV=production` and `SSO_COOKIE_SECRET` is unset or set to that fallback, exiting with an explanatory message. There is no "known development value is acceptable for a smoke test" path in production. Generate one with `openssl rand -base64 48` and keep it constant for the life of the deployment: changing it invalidates every issued session **and** makes the stored Entra client secret unreadable, which must then be re-entered on Admin → Identity & SSO.

### 6.2 Optional

| Variable | Purpose | Default |
|---|---|---|
| `NODE_ENV` | Runtime mode | `production` |
| `SSO_SEED_ADMIN_EMAIL` | Creates an ADMIN allowlist row on first start | unset |
| `SSO_SEED_ADMIN_NAME` | Display name for that user | unset |
| `SSO_POST_LOGIN_REDIRECT` | Landing page after sign-in | `/dashboard` |
| `APP_TIMEZONE` | IANA timezone for the leave digests | `Asia/Hong_Kong` |
| `COOKIE_SECURE` | When to set the `Secure` flag on the session cookies: `auto`, `always`, or `never` | `auto` (Secure if and only if the request arrived over HTTPS) |
| `DB_CONNECT_TIMEOUT_MS` | Per-connection timeout | `5000` |
| `DB_RECONNECT_INTERVAL_MS` | Retry cadence while the database is unreachable | `5000` |
| `BACKUP_DIR` | Where the database dumps are written | `/app/backups` |
| `SMTP_HOST` | SMTP relay | `127.0.0.1` |
| `SMTP_PORT` | SMTP port | `25` |
| `SMTP_USER` / `SMTP_PASSWORD` | SMTP credentials, if the relay requires auth | unset |
| `SMTP_FROM` | Envelope sender | `ENGG Intranet <noreply@intranet.engg.hku.hk>` |

`APP_TIMEZONE` may also be changed at runtime by an admin on Admin → Email, without a redeploy. The digest hour itself (the "08:00") is set on the same page.

### 6.3 Volumes

| Path | Purpose |
|---|---|
| `/app/backups` | Browser-state snapshots (downloaded by the browser) and server-side database dumps (written by the application). Mount a persistent host directory here, or both kinds of backup are lost on container replacement |

### 6.4 How the environment variables are supplied

All configuration is by environment variable at container start. The four supported mechanisms — inline `-e`, `--env-file`, a `run.sh` wrapper, and a `systemd` unit or Podman Quadlet — together with the secret-generation step are in RUNBOOK Section 4.

Inline `-e` on the command line is for short-lived trials only: the values are visible to every user on the host through `ps` and `/proc`, and are recorded in the container's own command line. **Do not use it for the client secret or the cookie secret in a deployment that persists.**

## 7. Deployment approach

The application is delivered as a single container serving both the API and the React bundle on one port, so no reverse-proxy path rewriting is required.

**Receiving the image**

```bash
# Provider: export
podman save hku-intranet:latest | gzip > hku-intranet-latest.tar.gz

# Customer: import
gunzip -c hku-intranet-latest.tar.gz | podman load
```

**Running (reference)**

```bash
podman run -d --name hku-intranet --net=host --restart=unless-stopped \
  --env-file /etc/hku-intranet.env \
  -v /home/<user>/hku-intranet/backups:/app/backups \
  hku-intranet:latest
```

with the environment file at `/etc/hku-intranet.env` — its full contents are in RUNBOOK Section 4.2.

**Reverse proxy.** The application is reached through a TLS-terminating proxy on the public URL. The proxy must forward `X-Forwarded-Proto`. A sample nginx configuration, including the redirect URI and the `COOKIE_SECURE=always` recommendation, is in RUNBOOK Section 7.

**Health checks — two endpoints, deliberately separated.**

- `GET /health` is **liveness**: it reports that the process is up and returns `200` for as long as the server is running. It does **not** depend on PostgreSQL. The container's own healthcheck polls this every 30 seconds; probing the database there would turn a database outage into a restart loop, in which the application never gets the chance to reconnect.
- `GET /health/ready` is **readiness**: it runs a real `SELECT 1` against the configured database and returns `200` with `{"status":"ok","db":"ok","database":"<name>"}`, or `503` with the database name and the error. Use this as the orchestrator's readiness probe, and use `GET /api/db/connection` from the admin UI.

**Upgrade path** — the image is rebuilt from source; the customer redeploys with the same run command. The database schema is created with `IF NOT EXISTS` and is forward-compatible, so upgrades do not require manual migration for the schema as it stands at POC entry. A restore from backup is available from Admin → Backup during the POC (Section 8, item 7).

**Rollback** — re-import or re-pull the previous tag and re-run the same command. Because the schema is additive, the previous image still runs against a database a newer image created.

## 8. Limitations

These are known and accepted characteristics of the POC build. They are listed so that POC findings are interpreted correctly and so the productionisation scope can be estimated accurately.

**Data persistence and multi-user behaviour**

1. **Business data lives in the browser, not the database.** Bookings, leave, tasks, announcements, rooms, holidays, notifications, and user role overrides are stored in the browser's localStorage. The PostgreSQL database holds only: `audit_events`, `system_logs`, `holidays`, `holiday_seed_removed`, `holiday_imports`, `sso_config`, `sso_users`, `email_templates`, `app_config`, `leave_records`, `booking_records`, and `digest_runs`.
2. **Leave and bookings are mirrored to the database one way**, best-effort, after the browser write. The mirror exists so the email scheduler can compose digests; the application does **not** read the mirror back for display. It is a derivative, not a source of truth.
3. **Data is per-browser, not per-user.** Two signed-in users on two different browsers do not see each other's tasks, bookings, leave, or announcements. The POC is therefore a functional and UX evaluation, not a multi-user collaboration evaluation. Concurrent sign-in itself is supported — the session is a stateless signed token, so parallel users each hold their own identity.
4. **Browser state is lost if localStorage is cleared**, and is not shared between browsers or machines. The backup feature is the only protection.

**Access control**

5. **Role enforcement is server-side for the administrative routes, but the local sign-in path has no password.** The administrative API routes — SSO configuration and allowlist, audit trail, system logs, database inspector, database backup and restore, email templates and digest configuration — require a signed session carrying the ADMIN or AUDITOR role, and are rejected with `401` otherwise. The local sign-in path is different in kind: the login page presents a picker of seeded accounts and the server mints a session for whichever one is chosen, without a credential. **The authoritative path for a Customer deployment is Entra ID SSO**, and the local path should be disabled by the Customer's reverse proxy or simply left unused. Removing it is out of scope (Section 3.2).
6. **Some read endpoints remain open.** The holiday list, the holiday import history, the SSO directory lookup, the SSO user profile update, the email configuration, and the read side of leave and bookings are not behind a role check. They expose reference data rather than personal records, but this is a deliberate trade for the POC and is listed here so that the Customer can decide whether it is acceptable on their network.
7. **Entra ID users are not auto-provisioned.** A user must be added to the allowlist before they can sign in. This is intentional — it prevents uncontrolled directory access — but it is an onboarding task the Customer must perform.

**Email**

8. **The digest goes to a single mailbox.** Per-user digest subscription is not implemented; the recipient falls back to one configured address. Profile-page digest toggles are cosmetic in this release and do not affect delivery.
9. **The scheduler runs in the deployment timezone, not UTC.** The "08:00" daily digest and the Monday weekly report fire at 08:00 and 08:00 local time in the deployment timezone, which is `Asia/Hong_Kong` by default. The zone is set by `APP_TIMEZONE` at start and can be changed by an admin on Admin → Email without a redeploy. Daylight-saving transitions are handled by the platform's own timezone database.

**Operational**

10. **`SSO_COOKIE_SECRET` is mandatory and the server will not start without it.** The published development fallback is rejected at boot in production. See Section 6.1.
11. **The Entra ID client secret is sealed at rest, but it is bound to the cookie secret.** It is encrypted with AES-256-GCM under a key derived from `SSO_COOKIE_SECRET` (HKDF-SHA256, domain-separated from the cookie-signing key). Rotating `SSO_COOKIE_SECRET` therefore makes the stored secret unreadable, and it must be re-entered on Admin → Identity & SSO. There is no separate key-management facility; a production deployment that requires independent key rotation would need one.
12. **The sign-in flow uses a client secret and PKCE together.** The authorisation-code exchange is bound with an S256 code challenge, so the code cannot be replayed by a party that intercepts it. The client secret is still required, because Entra treats this as a confidential client; PKCE is an additional binding, not a replacement.
13. **Audit events cover application activity, not authentication events, and not every kind of change.** Room, task, and announcement changes write an audit row from the browser, and the administrative actions — SSO configuration, allowlist changes, holiday imports, email templates, digest runs, administrative logins — write one server-side. **Booking and leave changes do not write an audit row.** They are mirrored into the database so that the digest scheduler can compose them, but the mirror is not an audited operation. Where a row is written, the actor and the source address are resolved server-side from the signed session cookie and the socket, so they cannot be forged by the request body. The trail does not record sign-in attempts, credential changes, or reads of the data.
14. **The database inspector reads the live tables.** It is available to an ADMIN and shows sample rows and row counts from the application's own tables. It is an evaluation tool with no masking of personal data.
15. **The server-side dump is a logical JSON dump, not a physical backup.** It covers a fixed list of the 11 application tables, excluding `sso_config` — restoring one deployment's Entra credentials into another would break that deployment's app registration. It is sufficient for a POC handover and for a restore onto an empty database; it is not a substitute for the Customer's PostgreSQL backup regime.
16. **Restore is destructive.** Restoring truncates and repopulates each table inside a single transaction, so a failure part-way leaves the database as it was. It does not merge, and there is no point-in-time recovery.
17. **No performance, load, or resilience testing has been performed**, and the Provider makes no performance or capacity commitment at this stage.
18. **Health is split in two.** `GET /health` reports only that the process is running; `GET /health/ready` performs the live database probe. A monitor that polls only `/health` will not notice a database outage.

## 9. POC period and timeline

The POC period is **1 month (4 weeks)**, commencing on the date the image is handed over.

| Phase | Days | Activity | Owner |
|---|---|---|---|
| 1 — Prerequisites | 1–5 | Customer provisions the VM, PostgreSQL, and Entra ID app registration, and supplies the configuration values | Customer |
| 2 — Deployment | 6 | Image imported and started; health checks confirmed; schema auto-creation verified; SSO allowlist seeded | Joint |
| 3 — SSO integration | 7–10 | Entra ID sign-in verified per role; redirect URI, cookie secret, and reverse proxy headers validated | Joint |
| 4 — Functional evaluation | 11–20 | Customer exercises the Section 3.1 functional scope; defects and observations logged | Customer, supported by Provider |
| 5 — Fix cycle | 15–25 | Provider triages and addresses defects; re-deploys the image where required | Provider |
| 6 — Close-out | 26–30 | Acceptance review against Section 10; findings report (D4) issued; productionisation gap assessment | Joint |

Timescales assume Customer action within two working days on items in Phase 1. Delays in prerequisite provisioning extend the POC period correspondingly.

## 10. Acceptance criteria

The POC is accepted when each criterion below is demonstrated in the Customer's environment and recorded in the findings report.

| # | Criterion | Verification |
|---|---|---|
| A1 | The container starts and reports healthy | `GET /health` returns HTTP 200; `GET /health/ready` returns HTTP 200 against the Customer's database; container healthcheck reports healthy |
| A2 | The application schema is created in the Customer's database | All 12 tables present in the target database, populated with the reference dataset where applicable |
| A3 | Sign-in through the Customer's Entra ID tenant succeeds | At least one user in each of the four roles signs in via the Customer's identity provider and reaches the dashboard, over HTTPS |
| A4 | Access control behaves as designed | A USER cannot reach administrative pages or administrative API routes; an ADMIN can; an AUDITOR can reach audit and system logs but not user administration. An unauthenticated request to an administrative API route is rejected with HTTP 401 |
| A5 | The allowlist is operable | The Customer's admin adds a user, changes a role, disables a user, and the change takes effect on next sign-in |
| A6 | Room booking is complete | A booking is created from the day timetable, appears on the month and week views, is edited, is cancelled, and is exported as ICS |
| A7 | Leave, tasks, announcements, and notifications are complete | One end-to-end flow per area, including progress tracking and per-user read state |
| A8 | Administrative areas are complete | Holidays import, email template edit and preview, database inspector, backup creation, audit and system log review |
| A9 | Backup and restore work | A browser-state snapshot is created, the application state is reset, and the snapshot is restored successfully; a server-side database dump is created and restored successfully, and the restored rows are verified |
| A10 | Email functions | An IT-support email is sent, and the daily digest is generated and delivered to the agreed mailbox **at 08:00 in the deployment timezone** |
| A11 | Audit trail records real activity | A room change, a task update, and an announcement each produce an audit row that names the acting user, and the rows are visible in Admin → Audit |
| A12 | No unresolved severity-1 defect | No defect that blocks a documented functional flow remains open at close-out |
| A13 | Findings report issued | D4 delivered, including the production-readiness gap assessment |

Severity-1 is defined as: a defect that prevents a user from signing in, or prevents an entire functional area in Section 3.1 from being used at all.

## 11. Support during the POC

- **Channel:** a single named contact on each side, with email as the primary channel and a working telephone number for severity-1 issues.
- **Response targets** during the POC period:

| Severity | Definition | Response |
|---|---|---|
| 1 | Sign-in unavailable, or a functional area in Section 3.1 entirely unusable | 4 business hours |
| 2 | A functional flow is degraded but a workaround exists | 1 business day |
| 3 | Cosmetic, or a defect in a secondary flow | 2 business days |

- **Response targets are best-effort during a POC** and do not constitute an availability or service-level commitment. No uptime guarantee, on-call roster, or 24×7 coverage is provided during the POC period.
- Defect fixes are delivered as a rebuilt container image, using the same import and redeploy procedure as Section 7. The Provider does not require access to the Customer's environment to produce a fix.
- The Provider will not modify the Customer's database, identity configuration, or host outside the container's own schema bootstrap and the documented image upgrade, without written authorisation.

## 12. Post-POC

On expiry of the POC period, support under Section 11 ceases. The Customer retains all rights to the delivered image and documentation. Any productionisation work — including the residual hardening items in Section 8, feature development, and ongoing support — is subject to a separate agreement. The findings report (D4) is intended to be the input to that scoping.

The hardening delivered in this build — server-side authorisation, a sealed client secret, PKCE, and server-side database backup — materially reduces the productionisation scope relative to Version 1.0 of this document. The residual items are listed in Section 8 and are expected to be a small part of that scoping.

## 13. Assumptions

1. The Customer provisions the infrastructure, database, and identity provider as described in Section 5, and provides the configuration values in a usable form before Phase 2.
2. The Customer's Entra ID tenant permits the redirect flow in Section 5.3, and no additional identity gateway is interposed without prior agreement.
3. The Customer's PostgreSQL server is reachable from the application VM and permits the required database and table creation, either through `CREATEDB` on the application role or through a pre-created database owned by that role.
4. The test users nominated by the Customer represent real usage patterns for the functional areas under evaluation.
5. All testing during the POC is performed against non-production data. The application is not certified for handling production or personal data at POC readiness — Section 8, items 5, 6, 13, and 14 apply.
6. The POC period is otherwise as stated in Section 9, with the delay provision in that section applying.

## 14. Sign-off

| | Name | Title | Signature | Date |
|---|---|---|---|---|
| For the Provider | | | | |
| For the Customer | | | | |
