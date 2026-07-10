# Onboarding — client workspace auto-provisioning (operator runbook)

The onboarding plugin lets a single Hermes gateway automatically provision an
isolated per-client workspace (a copy of a template tree, plus shared
building-block libraries) each time a new Telegram user is approved by an
admin. Every approved client runs inside **its own Docker container** with its
own filesystem view; clients cannot see each other's files or the gateway's
`/opt/data/.env`.

This runbook covers: the env vars the deployer must set, the admin slash-commands,
how to populate the building-blocks library, and a **live-verification handoff**
(section at the end) for an operator running on a box with Docker Desktop.

> **Source:** implementation in `plugins/onboarding/` (config, security helpers,
> pending-requests, audit log, provisioning, admin commands, handler). Tests:
> `tests/plugins/onboarding/test_handler.py` (41/41 passing, incl. adversarial
> hardening — forgery, denylist, group chat, missing store, mount-surface).

---

## 1. Architecture in one paragraph

The gateway process runs inside the `gateway` Docker container. When an
unknown Telegram user sends `/start`, the plugin records a pending request and
notifies the admin chat. On `/approve <chat_id>`, the plugin:

1. copies the template tree (`HERMES_ONBOARDING_TEMPLATE_DIR`) into
   `HERMES_ONBOARDING_CLIENTS_DIR/<chat_id>/`,
2. records the client in `registry.json` (idempotent; revocable via `/revoke`),
3. registers a **per-session Docker override** so that user's terminal commands
   run in a sibling container with `HERMES_ONBOARDING_HOST_CLIENTS_DIR/<chat_id>`
   and `HERMES_ONBOARDING_HOST_BUILDING_BLOCKS_DIR` bind-mounted.

Because the sibling container is created by the **host Docker daemon** (the
gateway talks to it via the mounted `/var/run/docker.sock`), the bind-mount
sources must be **host-absolute paths**, not in-gateway paths. That's why the
configuration splits in-gateway paths (for the plugin's `shutil.copytree` /
`registry.json` writes) from host paths (for the Docker daemon's bind-mounts).

### Two mounts under `D:/Hermes` — don't confuse them

`D:/Hermes` holds **two separate bind mounts** with different in-container
targets. Mixing them up is the usual cause of "the agent created files in the
wrong place":

| Host path | In-container | Holds |
|---|---|---|
| `D:/Hermes/00_admin` | `/opt/data` (= `HERMES_HOME`) | The **gateway's own state**: `config.yaml`, `sessions/`, `state.db`, `skills/`, memory, node runtime, auth, the gateway `.env`. Everything the agent itself creates/reads lands here. |
| `D:/Hermes` | `/hermes_data` | The **onboarding client tree** only: `01_clients/`, `02_building_blocks/`. Reached solely via the `HERMES_ONBOARDING_*` env vars below. |

The admin's `HERMES_HOME` does **not** live in `~/.hermes` in this deployment —
it was moved to `D:/Hermes/00_admin` so all operator + client data shares one
root. `~/.hermes` is kept only as a pre-migration backup.

### Trust boundary — Docker socket mount

Mounting `/var/run/docker.sock` into the gateway container grants the gateway
**Docker-daemon access on the host**. Anyone who can inject a command into the
gateway process (a malicious approved client, a bug in a tool) can spawn
arbitrary containers, mount arbitrary host paths, and effectively become root
on the host. This is a deliberate, necessary grant — the whole feature is
"gateway spawns sibling containers" — but operators must understand it:

- Only deploy this on a host you trust the gateway to control.
- Keep the admin chat id private; `/approve` is the gate to this power.
- Prefer a dedicated host (or a host you can rebuild quickly) over a shared
  multi-tenant box.
- The dashboard service is not granted the socket — only `gateway`.

---

## 2. Environment variables

Set these before `docker compose up -d gateway`. The in-gateway paths are
hardcoded in `docker-compose.yml` (they're a contract of the `D:/Hermes:/hermes_data`
mount); only the `HOST_*` paths and admin chat id vary per deployment.

| Variable | Purpose | Example | Required? |
|---|---|---|---|
| `TERMINAL_ENV` | Tells the terminal tool to use the Docker backend (per-client containers) instead of the in-gateway subprocess backend. | `docker` | Yes (set in compose) |
| `TERMINAL_DOCKER_IMAGE` | Image used for sibling client containers. Must be built on the host (`docker compose build` builds `hermes-agent`). | `hermes-agent:latest` | Yes (set in compose) |
| `HERMES_ONBOARDING_ADMIN_CHAT_ID` | Telegram chat id that may run admin commands. Every admin action is append-only audit-logged. | `123456789` | Yes — set via shell/env or `.env`. |
| `HERMES_ONBOARDING_CLIENT_NETWORK` | Docker network for sibling containers. `"0"` = use the host's default network. | `0` | Yes (set in compose) |
| `HERMES_ONBOARDING_CLIENTS_DIR` | **In-gateway** path to the clients tree (where `registry.json` and per-client workspaces live). Points at the `/hermes_data` mount. | `/hermes_data/01_clients` | Yes (set in compose) |
| `HERMES_ONBOARDING_BUILDING_BLOCKS_DIR` | **In-gateway** path to shared building-block libraries the plugin mounts into every client. | `/hermes_data/02_building_blocks/Build_block` | Yes (set in compose) |
| `HERMES_ONBOARDING_TEMPLATE_DIR` | **In-gateway** path to the template tree copied for each new client. | `/hermes_data/01_clients/New-ACCOUNT-TAMPLEATE` | Yes (set in compose) |
| `HERMES_ONBOARDING_HOST_CLIENTS_DIR` | **Host-absolute** path to the clients tree — bind-mount source the Docker daemon resolves when spawning a sibling container. | `D:\Hermes\01_clients` | Yes — set via shell/env or `.env`. |
| `HERMES_ONBOARDING_HOST_BUILDING_BLOCKS_DIR` | **Host-absolute** path to the building-blocks tree — bind-mount source. | `D:\Hermes\02_building_blocks\Build_block` | Yes — set via shell/env or `.env`. |

### Setup snippet

**PowerShell (host), before `docker compose up`:**
```powershell
$env:HERMES_ONBOARDING_HOST_CLIENTS_DIR = 'D:\Hermes\01_clients'
$env:HERMES_ONBOARDING_HOST_BUILDING_BLOCKS_DIR = 'D:\Hermes\02_building_blocks\Build_block'
$env:HERMES_ONBOARDING_ADMIN_CHAT_ID = '<admin chat id>'
docker compose up -d gateway
```

**Or in `.env`** (gitignored, already holds your secrets; compose auto-loads it):
```
HERMES_ONBOARDING_HOST_CLIENTS_DIR=D:\Hermes\01_clients
HERMES_ONBOARDING_HOST_BUILDING_BLOCKS_DIR=D:\Hermes\02_building_blocks\Build_block
HERMES_ONBOARDING_ADMIN_CHAT_ID=<admin chat id>
```

Never commit real chat ids or tokens. The placeholders above (`<admin chat id>`)
are intentional.

---

## 3. Admin slash-commands

All admin commands are sent from the Telegram chat whose id is
`HERMES_ONBOARDING_ADMIN_CHAT_ID`. Any other source is silently ignored and
audit-logged as a forgery attempt.

| Command | Effect |
|---|---|
| `/approve <chat_id>` | Approves a pending request: provisions the client workspace (copytree of template + `registry.json` entry), enables per-session Docker override so the user's terminal runs in its own container. Idempotent. |
| `/deny <chat_id>` | Denies a pending request and **denylists** the chat id — subsequent `/start` from that account gets no reply (silent). |
| `/newuser` | Lists pending access requests (chat id, display name, username) awaiting approval. |
| `/revoke <chat_id>` | Revokes a previously approved client: removes the per-session override, marks `registry.json` entry revoked. The user no longer gets replies. |
| `/pending` | Same as `/newuser` — lists pending requests. |
| `/clients` | Lists all registered clients (chat id, status: active/revoked). |

Non-admin users (including denylisted ones) receive no response to admin
commands. The plugin rate-limits `/start` from unknown chats to resist spam.

---

## 4. Populating building-blocks

`HERMES_ONBOARDING_BUILDING_BLOCKS_DIR` (in-gateway
`/hermes_data/02_building_blocks/Build_block`, host
`D:\Hermes\02_building_blocks\Build_block`) is a library of reusable assets
mounted read-only into every provisioned client container. Add a new library
by creating a subdirectory under the host path:

```powershell
# On the host
New-Item -ItemType Directory -Path 'D:\Hermes\02_building_blocks\Build_block\my-new-lib'
# drop files into my-new-lib\...
```

Every newly provisioned client (and any already-running client the next time
its container is recreated) will see the library at
`/building_blocks/my-new-lib` inside its container.

### Editing the template

`HERMES_ONBOARDING_TEMPLATE_DIR` (`D:\Hermes\01_clients\New-ACCOUNT-TAMPLEATE`)
is the tree copied verbatim for each new client. To make every new client start
from a richer baseline, edit the template directly on the host:

```powershell
# Expected template layout (already present on this box):
# D:\Hermes\01_clients\New-ACCOUNT-TAMPLEATE\
#   .claude\
#   01_enterprice\
#   02_SandBox\
#   03_social\
```

Changes to the template do **not** retroactively affect already-provisioned
clients — they're copies. To re-provision a client from the current template,
`/revoke <chat_id>` then have the user `/start` again and re-approve.

---

## 5. Live verification — operator run this on a box with Docker Desktop

> The remainder of this runbook is a handoff for the operator. It was **not**
> executed during development (Docker Desktop was not running on the dev box).
> Run it on the deployment host before relying on the feature.

### 5.1 Rebuild + restart

```bash
docker compose build
docker compose up -d gateway
docker compose logs --tail 50 gateway | grep -i onboarding
```

Expected: no import errors; the onboarding plugin loads. If you see
`ModuleNotFoundError` or `ImportError` for `plugins.onboarding.*`, the image
did not pick up the plugin — confirm `plugins/onboarding/` is present in the
build context and rebuild.

### 5.2 Manual verification checklist (8 steps)

You need **three** Telegram accounts for this: the admin, a second account (the
new client), and a third account (the denylisted one). Send each command from
the indicated account.

1. **From a SECOND Telegram account** (not the admin), send `/start` to the bot.
2. Confirm the **admin chat** receives:
   `📥 Access request from <chat_id>... Approve: /approve <chat_id>`.
3. **From the admin chat**, send `/approve <chat_id>`.
4. Confirm the new user can now chat; the agent replies.
5. **From the new user**, ask the agent to run `ls /` and `cat /etc/passwd`
   inside its terminal. Confirm it **CAN** run shell commands (sandbox
   freedom) but **CANNOT** see `/opt/data/.env` or other clients' files — they
   are not mounted. `ls /opt/data` should not exist or be empty inside the
   client container.
6. **From the admin chat**, send `/clients` — confirm the new client is
   listed.
7. **From the admin chat**, send `/revoke <chat_id>` — confirm the user can no
   longer get replies.
8. **From a THIRD account**, send `/start`, then have the admin send
   `/deny <chat_id>`. Confirm the third account gets **no reply** on
   subsequent `/start` (denylisted, silent).

If any step fails, capture the gateway logs (`docker compose logs --tail 200
gateway`) and the audit log entry for the relevant action before reporting.

---

## 6. Troubleshooting

- **`/approve` does nothing, no container spawns.** Confirm
  `TERMINAL_ENV=docker` and `TERMINAL_DOCKER_IMAGE=hermes-agent:latest` reach the
  gateway (`docker compose exec gateway env | grep -E 'TERMINAL|ONBOARDING'`).
  Confirm the image exists on the host (`docker image ls hermes-agent`).
- **Client container starts but can't see building-blocks.** The host path
  env var is wrong or the host folder is missing. The Docker daemon resolves
  `HERMES_ONBOARDING_HOST_BUILDING_BLOCKS_DIR` on the host, not in the gateway
  container — it must be a real Windows path.
- **`/start` from a new user gets no admin notification.** Confirm
  `HERMES_ONBOARDING_ADMIN_CHAT_ID` is set and is the numeric chat id of the
  admin chat (not a username). The admin chat must have already `/start`ed the
  bot so Telegram knows where to deliver.
- **Admin command silently ignored.** You're sending it from a chat id other
  than `HERMES_ONBOARDING_ADMIN_CHAT_ID`. The plugin treats this as a forgery
  attempt and audit-logs it; check the audit log to confirm.