# HKU ENGG Intranet — React + Vite + TypeScript demo

This is the React port of the HKU ENGG Faculty Intranet faculty intranet demo. The original static build runs on **port 8090** (`products/Demo_hku/webpage/`); this React port runs on **port 8091** with a small Express + pg backend on **port 8092** that persists the audit trail + system logs to PostgreSQL on **`192.168.147.103`** (`engg_intranet` DB).

## Quick start

```bash
# Install (one time)
bun install
cd server && bun install && cd ..

# Start the audit API (port 8092 — talks to .103 PostgreSQL)
cd server && bun run src/index.ts

# Start the Vite dev server (port 8091 — proxies /api to 8092)
bun run dev
```

Open <http://localhost:8091/login> in a browser. Hard-refresh after the API stops/starts so `/admin` reflects the new ONLINE/OFFLINE state.

## CI/CD pipeline — UAT → manual approval → PROD

`Jenkinsfile` builds the image **once**, scans it, deploys it to UAT, and then
**stops and waits for a human**. The same tag and the same digest that passed
the UAT check is what goes to production — the approval decides *whether those
exact bytes* ship, never *which* bytes ship.

```
Checkout → Resolve Version → Code Scan → Build Image → Push to Registry
  → Image Scan → Deploy & Verify → DEPLOY UAT → SMOKE TEST UAT
  → [ MANUAL APPROVAL ] → DEPLOY PROD → VERIFY PROD
```

| Stage | What it does | Gate |
|---|---|---|
| `Code Scan (secrets + dependencies)` | `trivy fs --scanners secret` on the source tree + `bun audit --audit-level=high` — **before** the build, so a hardcoded secret is caught before it is baked into a layer | **yes** |
| `Build Image` | Podman build of the builder image and the runtime image | |
| `Push to Registry` | Pushes to the registry on `.105` and records the digest | |
| `Image Scan` | Aqua registry scan + Trivy on the OS packages and the libraries | **yes** |
| `Deploy & Verify` | Boots the image once on the CI host (port 8094) to prove it starts | |
| `Deploy UAT (Database & Application)` | Ansible deploys to `.104:8097`, database `engg_intranet_uat` | |
| `Manual Approval` | A Jenkins `input` step — the build waits here | **yes** |
| `Deploy PROD (Database & Application)` | Ansible deploys to `.105:8093`, database `engg_intranet` | |

### The hosts — it is not one machine

| Host | What of the intranet runs there | Deploy user |
|---|---|---|
| `192.168.147.103` | **the data tier** — PostgreSQL 14, holding BOTH databases (one role per environment) | — |
| `192.168.147.104` | **UAT** — the intranet container | `uat` |
| `192.168.147.105` | **PROD** — the live site, plus Jenkins, the image registry and Aqua | `rhai` |

Jenkins on `.105` builds the image, pushes it to the registry on `.105`, and
Ansible pushes it **over the network** to `.104` for UAT and back to `.105` for
PROD. The PostgreSQL server stays on `.103` for both environments — each
reaches it with its own role (`engg_uat` / `engg_prod`), so UAT cannot open the
PROD database even though both live on the same instance.

CI shares the `.105` box with PROD until it gets a host of its own, and the
other demo's DR site joins `.103` (the standby replica goes there).

| | UAT | PROD |
|---|---|---|
| URL | <http://192.168.147.104:8097/> | <http://192.168.147.105:8093/> (also `http://intranet.mango.demo/`) |
| Database | `engg_intranet_uat` | `engg_intranet` |
| DB role | `engg_uat` | `engg_prod` |
| Container | `hku-intranet-uat` | `hku-intranet` |
| systemd unit | `hku-intranet-uat.service` | `hku-intranet.service` |

Check which environment you are talking to:

```bash
curl -s http://192.168.147.104:8097/health/ready     # -> "database":"engg_intranet_uat"
curl -s http://192.168.147.105:8093/health/ready     # -> "database":"engg_intranet"
```

### The approval gate

`input` is **core Jenkins** — no plugin needed. The message shows the image
tag, the digest and the UAT URL, so the approver can check UAT first. Reject
(or let the 30-minute timeout expire) and the build fails at that stage —
PROD is not touched and the old container keeps running.

### The secrets never travel through Jenkins

The environment file (database password, Entra client secret, SSO cookie
secret) lives on each host with mode 0600. Jenkins only chooses the image, the
port and the database name. The UAT environment file is **derived** from the
one on the UAT host — with `PORT` and `DB_NAME` rewritten. Its database role
and password are UAT's own, so UAT never holds a credential that can open the
PROD database.

### One repo, one branch

UAT and PROD run the same code. The difference between them is configuration
(host, port, env file, database), not branches. Branches are for feature work
merged into `main`; the environment gate is the `input` step, not the branch.

> The repo now lives on the GitLab server at `192.168.147.52`, in the group
> `hku`, as `hku_intranet`. `GITLAB_REPO_URL` in the `environment` block of
> the `Jenkinsfile` points at it. The project is public for now, so the git
> step needs no credential — add one when it is made private.

See `ansible/README.md` for the one-time host setup and how to run the
playbook by hand.

## Demo users

All seeded in `src/lib/data.ts` (`USERS`). Login is a one-click picker — no password required:

| Username | Role | Team |
|---|---|---|
| `dean` | TASK_MANAGER | Dean's Office |
| `sec1` / `sec2` | TASK_MANAGER | Dean's Office |
| `it_lead` (Grace Ng) | ADMIN | IT Admin |
| `it1` (Carl Ho) | ADMIN | IT Admin |
| `it2` (Betty Lam) | ADMIN | IT Admin |
| `auditor1` (Helen Audit) | AUDITOR | IT Admin |
| `acc_lead` / `oa_lead` / `fac_lead` | TASK_MANAGER | various |
| everyone else | USER | various |

Demo is single-user — only one session at a time per browser.

## Architecture

```
Browser (8091)  →  Vite proxy  →  Express + pg  →  PostgreSQL
                                   (8092)         (.103 / engg_intranet)
       │                                  
       ├── React app (8091)
       │   ├── Auth context (session)
       │   ├── AppShell + Sidebar + Topbar
       │   ├── Module pages (Dashboard, Tasks, Bookings, Leave,
       │   │                Announcements, Notifications, Profile)
       │   └── Admin pages (Home, Rooms, Users, Task settings,
       │                    Holidays, Database, Backup,
       │                    Audit, System Logs)
       │
       └── localStorage keys (per-browser overrides)
            encmq_user_rooms, _tasks, _bookings, _leave,
            _announcements, _notification_state, _settings,
            _holidays, _database_config, _backup_config,
            _user_overrides
```

| Layer | Storage | Notes |
|---|---|---|
| Users (auth) | seed only | No LS override for credentials (login is one-click) |
| User role/enable overrides | LS `engg_user_user_overrides` | Admin Users page |
| Rooms / Bookings / Leave / Tasks / Announcements | seed + LS override | Last-writer-wins merge by id |
| Notifications (read state) | LS per-user state map | Per-user, not per-record |
| Holidays | seed + LS added + LS removed (date set) | Reset to seed clears LS keys |
| Task alert window | LS `engg_user_settings` | |
| DB + Backup config | LS | Last-writer-wins merge |
| **Audit events** | **`.103/engg_intranet/audit_events`** | API server on 8092 |
| **System logs** | **`.103/engg_intranet/system_logs`** | API server on 8092 |

## Audit + Backup API (port 8092)

```
GET  /health                 → { status: "ok", db: "ok" }
GET  /api/audit-events       → AuditEvent[]
POST /api/audit-events       → AuditEvent (201)
GET  /api/system-logs        → SystemLog[]
POST /api/system-logs        → SystemLog (201)
PATCH /api/system-logs/:id   → SystemLog (toggles `resolved`)
GET  /api/backups            → BackupMeta[] (newest first; sizeBytes + per-key item counts)
POST /api/backups            → BackupMeta (201) — body: { label, keys, retention }
GET  /api/backups/:id        → BackupSnapshot (full JSON incl. all captured LS keys)
DELETE /api/backups/:id      → 204
```

Backups are stored as standalone JSON files under `server/backups/` — each snapshot is one file keyed by ISO timestamp + sanitised label. Retention is enforced on every save (oldest pruned past the limit).

Auto-bootstraps on first start:
- Creates `engg_intranet` DB on `192.168.147.103:5432` if missing
- Creates `audit_events` + `system_logs` tables (with `created_at DESC` indexes)
- Seeds from `src/lib/data.ts` (`AUDIT_EVENTS` + `SYSTEM_LOGS`) only if tables are empty
- Re-syncs the SERIAL past the max seeded id so subsequent inserts don't collide

Override host/user/password via env vars:
```bash
DB_HOST=... DB_USER=... DB_PASSWORD=... bun run db.server.ts
```

## Module map

| Module | Lib | Pages |
|---|---|---|
| Auth | `lib/auth` (in `contexts/`) | `Login` |
| Dashboard | — | `Dashboard` |
| Bookings | `lib/bookings` | `Bookings`, `BookingForm`, `BookingDetail` |
| Leave | `lib/leave` | `Leave`, `LeaveForm`, `LeaveDetail` |
| Tasks | `lib/tasks` | `Tasks`, `TasksMy`, `TaskForm`, `TaskDetail` |
| Announcements | `lib/announcements` | `Announcements`, `AnnouncementForm`, `AnnouncementDetail` |
| Notifications | `lib/notifications` | `Notifications` |
| Profile | — | `Profile` |
| Admin: Rooms | `lib/rooms` | `AdminRooms`, `AdminRoomForm` |
| Admin: Users | `lib/userAdmin` | `AdminUsers` |
| Admin: Holidays + Task settings + Database + Backup | `lib/settings` | `AdminHolidays`, `AdminTaskSettings`, `AdminDatabase`, `AdminBackup` |
| Admin: Audit + System Logs | `lib/audit` (remote API) | `AdminAudit`, `AdminSystemLogs` |
| Admin: SSO + Database + Backup + Audit + System Logs + Identity | — | `AdminHome` + placeholders |

## Roles

```ts
ROLE.isAdmin()       // ADMIN — full access
ROLE.isTaskManager() // TASK_MANAGER + ADMIN — task CRUD
ROLE.canSeeAudit()   // ADMIN + AUDITOR — /admin/audit, /admin/system-logs
```

Users without ADMIN role are redirected from `/admin/*` to `/dashboard`.

## Phases (build history)

| Phase | Scope |
|---|---|
| 1 | Skeleton + design system + sidebar |
| 2 | Bookings (calendar + new/edit/detail + ICS + team filter) |
| 3 | Leave (month + new + ICS + holiday block) |
| 4 | Tasks (list + new + detail + progress + due-soon + history) |
| 5 | Announcements + Notifications + Profile |
| 6 | Admin overview + Rooms + Users + Task settings + Holidays |
| 7a | Admin: Database + Backup (UI demo, LS-backed) |
| 7b | Admin: SSO + Identity providers — **on hold** awaiting network team input |
| 8 | Admin: Audit + System Logs (real `.103` PostgreSQL via API on :8092) |
| 9 | Polish (README, a11y, responsive, disabled-room fix) |
| 10 | **Real backup wiring** (POST /api/backups + restore reloads) |

## Gotchas (worth knowing)

- **`/admin/sso` is a placeholder** — awaiting specs from your network team
- **Database admin page is UI-only** — connection config stored in LS; the probe returns canned messages for `.103` / `sqlserver.engg.hku` / localhost. No real connection.
- **Backup** — Run now POSTs a snapshot of all `engg_user_*` localStorage keys to `:8092/api/backups`; restore GETs the snapshot and writes the keys back, then reloads. Auto-scheduling is UI-only (cron field accepts input but no scheduler runs).
- **Audit events are not auto-generated** — only seed + manual POSTs. CRUD on rooms/tasks/bookings/leave does NOT currently emit audit events. (Could be wired if needed.)
- **Vite proxy** — `/api` + `/health` on :8091 forward to :8092 (configured in `vite.config.ts`). Restart Vite after changing the proxy.
- **localStorage is per-browser** — open in a fresh browser/private window to see the seed state (no overrides).
- **Browser tabs share LS** — `Ctrl+Shift+R` (hard-refresh) is required after switching modules or restarting Vite to avoid seeing stale JS modules.
- **DB credentials are hardcoded** in `server/src/db.ts` (defaults to `postgres/redhat@192.168.147.103`). Override via env vars before sharing.