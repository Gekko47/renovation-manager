# Renovation Manager

Plan a home renovation room by room, on your own server. Pick a room and see everything
planned in it: what still needs a decision, what to buy and where, and what has arrived.
Your data stays with you. The app sends nothing to third parties.

**Contents:** [What it does](#what-it-does) ·
[Install](#install) ·
[First steps](#first-steps) ·
[Look after your data](#look-after-your-data) ·
[Configuration](#configuration) ·
[Troubleshooting](#troubleshooting) ·
[Development](#development) ·
[Documentation](#documentation)

## What it does

- **Rooms:** pick a room and see everything planned there as pictures: what you still have to
  choose, and what is chosen with its store and unit price.
- **One Add button:** take a photo, pick the room and the type (flooring, tiles, sofa and so on),
  and save. A name, price and store are optional.
- **Photos:** each photo belongs to one place and is listed by room. Photos you want to place later
  are counted until you do.
- **Alternatives and prices:** compare them side by side, keep the price history, and see
  which store sells what.
- **Stores and visits:** log a visit on your phone, with photos, prices and barcodes. What
  you add without signal is sent when the connection returns.
- **Decisions:** choose one of the alternatives, or propose it to someone who may decide. Each item has one approved choice at a time.
- **Orders and deliveries:** order what was approved and tick off what arrives.
- **Budget:** planned, approved, ordered and actual costs. Prices in another currency are
  shown but left out of the totals.
- **Schedules:** issue a numbered, unchangeable list for your builder and download it as CSV.
- **Sharing:** invite others by link and choose what they see.

| Role | Can |
|---|---|
| Owner | Do everything, including members, settings and the audit log |
| Editor | Edit rooms, items, alternatives, visits and orders. Approving is optional |
| Builder | See what is shared and comment. Prices, budget and orders are optional |
| Viewer | See what is shared. Prices, budget and orders are optional |

It does not place orders with stores, take payments or convert currencies. There is no open
sign-up and no native phone app; it runs in the phone's browser. Photos can be JPEG, PNG or
WebP, not HEIC or PDF.

## Install

You need an amd64 machine with [Docker Engine](https://docs.docker.com/engine/install/) and
the Compose plugin. The two containers may use up to 1.5 GB of memory together.

This example uses release `v1.0.0-rc5`. If it is not on the
[releases page](https://github.com/Gekko47/renovation-manager/releases) yet,
[build from source](#build-from-source) instead.

### 1. Create `compose.yaml`

Make an empty folder and save this in it as `compose.yaml`. You can use it as it is: your own
values go in `.env` in the next step.

```yaml
services:
  app:
    image: ${APP_IMAGE:-ghcr.io/gekko47/renovation-app}:${APP_VERSION:-v1.0.0-rc5}
    restart: unless-stopped
    depends_on:
      db: { condition: service_healthy }
    # The only published port. By default only this computer can reach it.
    ports: ["${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000"]
    environment:
      PUBLIC_APP_URL: ${PUBLIC_APP_URL:?set PUBLIC_APP_URL}
      DATABASE_URL: postgres://${POSTGRES_USER:-app}:${POSTGRES_PASSWORD:?set POSTGRES_PASSWORD}@db:5432/${POSTGRES_DB:-app}
      APP_BIND: ${APP_BIND:-127.0.0.1}
      ALLOW_INSECURE_HTTP: ${ALLOW_INSECURE_HTTP:-false}
      ALLOW_DIRECT_EXPOSURE: ${ALLOW_DIRECT_EXPOSURE:-false}
      TRUSTED_PROXY_CIDRS: ${APP_TRUSTED_PROXY_CIDRS:-}
      # "true" suggests details read from photos of labels and price tags.
      FEATURE_OCR_IMPORT: ${FEATURE_OCR_IMPORT:-false}
    volumes:
      - ${DATA_LOCATION:-app-data}:/data
    networks: [private, edge]
    dns: ["127.0.0.1"] # no outside DNS lookups
    stop_grace_period: 60s
    # No extra privileges and no writable system disk.
    init: true
    read_only: true
    tmpfs: ["/tmp", "/dev/shm"]
    cap_drop: ["ALL"]
    security_opt: ["no-new-privileges:true"]
    pids_limit: 256
    mem_limit: 1g
    cpus: "1.0"

  db:
    image: postgres:17.12-alpine@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325
    restart: unless-stopped
    command: ["postgres", "-c", "max_connections=100", "-c", "shared_buffers=128MB"]
    environment:
      POSTGRES_USER: ${POSTGRES_USER:-app}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?set POSTGRES_PASSWORD}
      POSTGRES_DB: ${POSTGRES_DB:-app}
    volumes:
      - ${DB_DATA_LOCATION:-db-data}:/var/lib/postgresql/data
    networks: [private]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER:-app} -d $${POSTGRES_DB:-app}"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 15s
    user: "70:70"
    read_only: true
    tmpfs: ["/tmp", "/var/run/postgresql"]
    cap_drop: ["ALL"]
    security_opt: ["no-new-privileges:true"]
    pids_limit: 256
    mem_limit: 512m
    cpus: "1.0"

volumes:
  app-data:
  db-data:

networks:
  # Only app and db, with no way out.
  private:
    internal: true
    ipam:
      config:
        - subnet: ${PRIVATE_NETWORK_SUBNET:-172.30.0.0/24}
  # Needed for the published port to work.
  edge:
    driver_opts:
      com.docker.network.bridge.enable_ip_masquerade: "false"
    ipam:
      config:
        - subnet: ${EDGE_NETWORK_SUBNET:-172.28.0.0/24}
```

| Part | What it is |
|---|---|
| `app` | The website, the API and the background jobs |
| `db` | The PostgreSQL database. It cannot be reached from outside Docker |
| `volumes` | Where your data is kept between restarts and upgrades |
| `${NAME:-value}` | Uses `NAME` from `.env`, or `value` if it is not there |

### 2. Create `.env`

Save this as `.env` in the same folder. These values are for trying the app on the computer
that runs it:

```bash
PUBLIC_APP_URL=http://localhost:8080
ALLOW_INSECURE_HTTP=true
# Letters and digits only. Create one with: openssl rand -hex 24
POSTGRES_PASSWORD=
```

Choose the password once. Changing it here later does not change it in the database.

To use the app from other devices, replace the first two lines:

<table>
<tr><th>With HTTPS (recommended)</th><th>Home network without HTTPS</th></tr>
<tr><td>

```bash
PUBLIC_APP_URL=https://app.example.com
```

</td><td>

```bash
PUBLIC_APP_URL=http://192.168.1.50:8080
ALLOW_INSECURE_HTTP=true
APP_BIND=0.0.0.0
ALLOW_DIRECT_EXPOSURE=true
```

</td></tr>
<tr><td>

Point your reverse proxy at `127.0.0.1:8080`. There are examples for
[Traefik, Caddy, nginx, Tailscale and Cloudflare](docs/NETWORKING.md#proxy-examples).

</td><td>

Use this computer's own address. Passwords and photos travel unencrypted, so only do this on
a network you trust. Phones block the barcode scanner without HTTPS.

</td></tr>
</table>

### 3. Start it

```bash
chmod 600 .env
docker compose up -d --wait
docker compose exec app cat /data/secrets/bootstrap/admin-credentials.txt
```

Open your `PUBLIC_APP_URL` and sign in with the email and one-time password from the last
command. You then choose your own password, and the file is deleted.

### Build from source

This needs `git`, and internet access during the build:

```bash
git clone https://github.com/Gekko47/renovation-manager.git
cd renovation-manager
cp .env.example .env     # fill it in as in step 2
chmod 600 .env
docker compose -f compose.yaml -f compose.build.yaml up -d --build --wait
docker compose exec app cat /data/secrets/bootstrap/admin-credentials.txt
```

## First steps

1. Create a project and tick the rooms you are renovating.
2. Open a room and press **Add**. Take a photo or skip it, choose a type such as Tiles, and save.
3. Open the item and press **Add alternative** for each other one you like, with a store and a price.
4. Press **Choose this one**. The room now shows the item under **Chosen**.
5. Under **Members**, invite your partner or builder. The app gives you a link to send them,
   and they choose their own password.
6. When you are finished, download everything as one zip file and archive the project under
   **Project settings**. Builders and viewers can no longer open an archived project.

## Look after your data

Everything is in two Docker volumes: `app-data` (photos, backups and signing key) and
`db-data` (database). They survive restarts, upgrades and `docker compose down`.

> [!WARNING]
> `docker compose down -v` deletes both volumes, **including the backups**.

### Back up

The app makes a backup every night, on the same disk as the data. Copy the backups to another
machine regularly, and keep them private:

```bash
docker compose exec app python manage.py backup_bundle   # back up now
docker compose cp app:/data/backups/. ./backups-copy     # copy them out
```

### Restore

On a new machine, install and start the app first. `<TS>` is the timestamp in the backup file
names. **This overwrites the current data:**

```bash
tar -C ./backups-copy -cf - . | docker compose exec -T app tar -xf - -C /data/backups
docker compose stop app
docker compose run --rm app python manage.py restore_bundle /data/backups --timestamp <TS> \
  --confirm --force --confirm-force --restore-secret --force-secret
docker compose up -d --wait
```

Leave out the two `secret` options if you set your own `DJANGO_SECRET_KEY`. Use `tar` as
shown: the app cannot read files copied in with `docker compose cp`. More in
[Backup and recovery](docs/BACKUP_AND_RECOVERY.md).

### Upgrade

Set the new version in `.env`, for example `APP_VERSION=v1.0.0`, then:

```bash
docker compose pull
docker compose up -d --wait
```

The app backs up the database before it changes it. Read the [changelog](CHANGELOG.md) first.

### Use folders instead of volumes

Prepare two folders on a local disk (not SMB or NFS) **before the first start**:

```bash
mkdir -p ./data ./postgres
sudo chown -R 10001:10001 ./data
sudo chown -R 70:70 ./postgres
```

Then add them to `.env`. Changing this later does not move existing data.

```bash
DATA_LOCATION=./data
DB_DATA_LOCATION=./postgres
```

## Configuration

These settings go in `.env`. Run `docker compose up -d` after a change.

| Setting | Default | What it does |
|---|---|---|
| `PUBLIC_APP_URL` | required | The address people open |
| `POSTGRES_PASSWORD` | required | The database password |
| `APP_VERSION` | `v1.0.0-rc5` | The release to run |
| `APP_PORT` | `8080` | The port on this computer |
| `APP_BIND` | `127.0.0.1` | Who can reach the port. `0.0.0.0` means every device on the network and also needs `ALLOW_DIRECT_EXPOSURE=true` |
| `ALLOW_INSECURE_HTTP` | `false` | Allows an `http://` address |
| `APP_TRUSTED_PROXY_CIDRS` | empty | Your reverse proxy's network, so the app sees each visitor's real address |
| `FEATURE_OCR_IMPORT` | `false` | [Suggests details from photos](#read-text-from-photos) |
| `DATA_LOCATION`, `DB_DATA_LOCATION` | Docker volumes | [Folders](#use-folders-instead-of-volumes) to use instead |

For anything else, add a `compose.override.yaml` next to `compose.yaml`. Compose reads it
automatically, so `compose.yaml` stays untouched. This example changes the backups and the
defaults for new projects:

```yaml
services:
  app:
    environment:
      BACKUP_SCHEDULE: "30 2 * * *"
      BACKUP_KEEP_DAILY: "14"
      DEFAULT_CURRENCY: EUR
      DEFAULT_TIME_ZONE: Europe/Paris
```

All settings are listed in [Configuration](docs/CONFIGURATION.md). The repository's
[`compose.yaml`](compose.yaml) is a longer version of the same setup. It reads the release
settings in [`.env.example`](.env.example) from `.env` and adds the optional product import
from web addresses, which is off by default.

**Signing key:** on the first start the app creates `/data/secrets/secret_key`, and its backups
include it. If you set `DJANGO_SECRET_KEY` yourself, it must be backed up separately. Changing
the key signs everyone out and cancels open invitation and password-reset links.

### Read text from photos

`FEATURE_OCR_IMPORT=true` lets the app suggest names, prices and store details from photos. It runs on
your server only and needs about 400 MB of memory while reading. In a trial on 39 shop photos,
22 of 24 prices and 20 of 29 names were right first time, so check every suggestion before you
save.

Reading takes 5 to 8 seconds a photo on a fast processor and 30 to 45 on a small one, such as an Intel
N5095. You can keep using the app meanwhile.

**Many photos at once:** press **Add**, take or choose all photos, and answer "Different products" and
the room. The app reads them in the background, puts photos of the same product together and suggests
what each one is. Under **Photos** you save what fits with one button and choose the type of the rest.

## Troubleshooting

Start with `docker compose ps` and `docker compose logs app`.

| Problem | What to do |
|---|---|
| `set PUBLIC_APP_URL` or `set POSTGRES_PASSWORD` | The value is missing in `.env`, or `.env` is in another folder |
| `app` keeps restarting | The log names the setting that failed the safety check, often an `http://` address without `ALLOW_INSECURE_HTTP=true` |
| After updating to `v1.0.0-rc3` the log says `bootstrap: failed: ProgrammingError` | Your data is unchanged. Follow [updating to rc3](docs/OPERATIONS.md#updating-an-existing-installation-to-v100-rc3) |
| The page opens on the server but not on other devices | Use one of the two setups in [step 2](#2-create-env) |
| Permission errors with your own folders | Run the `chown` commands [above](#use-folders-instead-of-volumes) |
| A network address clash on start | Set `PRIVATE_NETWORK_SUBNET` or `EDGE_NETWORK_SUBNET` in `.env` to a free range |
| The app is empty after moving `compose.yaml` | Docker names volumes after the folder. Move it back, or [restore a backup](#restore) |
| Signing in says there were too many wrong passwords | Wait up to 15 minutes, or `docker compose exec app python manage.py unlock_account person@example.com` |
| Someone forgot their password | `docker compose exec app python manage.py set_password person@example.com` |

More in the [operations guide](docs/OPERATIONS.md).

## Development

You need Docker with Compose, Python 3.14 with
[`uv`](https://docs.astral.sh/uv/getting-started/installation/), Node.js 26 and `make`.

```bash
make setup    # check tools, create .env, install dependencies
make up       # start the app at http://localhost:3000
```

In a second terminal, load the demo project and set a password for its owner:

```bash
dev="docker compose -f compose.yaml -f compose.build.yaml -f compose.dev.yaml"
$dev exec app python manage.py seed_demo
$dev exec app python manage.py set_password demo-owner@example.invalid
```

| Command | What it does |
|---|---|
| `make logs`, `make down` | Follow the logs, stop the stack |
| `make test-db-up` | Start the PostgreSQL that the backend tests need |
| `make test-backend`, `make test-frontend` | Run the tests |
| `make e2e-deps`, `make e2e` | Install the browser, then run the browser tests. Stop the dev stack first |
| `make schema` | Update the API schema and frontend types after an API change |
| `make ci` | Run everything a change must pass. Needs `make test-db-up` |

### How it fits together

```mermaid
flowchart LR
  B["Browser"] -->|HTTPS| P["Your reverse proxy"]
  P --> A["app<br/>Django API, static Next.js pages<br/>and background worker"]
  A --> D[("db<br/>PostgreSQL: data, job queue, cache")]
  A --> M["/data<br/>photos, backups, signing key"]
  I["importer (optional)"] --> D
```

- `backend/`: Django 5.2 and Django REST Framework. Writes go in `services.py`, reads in
  `selectors.py`, and `make layers` checks which app may import which.
- `frontend/`: Next.js 16 and TypeScript, exported as static files that Django serves. There
  is no Node server in production.

### Contributing

- Keep changes small, include tests, and use Conventional Commits.
- Run `make ci`, plus `make e2e` if the change is visible to users.
- Never weaken a test, a security check or a coverage limit to make a change pass.
- Use made-up data only. Never commit secrets, real addresses or `.env` files.
- Do not add tracking or calls to third-party services.

## Documentation

| For running it | For developing it |
|---|---|
| [Configuration](docs/CONFIGURATION.md) | [Architecture](docs/ARCHITECTURE.md) and [data model](docs/DATA_MODEL.md) |
| [Deployment](docs/DEPLOYMENT.md) | [API](docs/API.md) and [OpenAPI schema](backend/openapi.yaml) |
| [Networking and proxies](docs/NETWORKING.md) | [Testing](docs/TESTING.md) |
| [Operations](docs/OPERATIONS.md) | [Extending the code](docs/EXTENDING.md) |
| [Backup and recovery](docs/BACKUP_AND_RECOVERY.md) | [Interface guide](docs/UX_GUIDE.md) |
| [Operator checklist](docs/HANDOVER.md) | [Decision records](docs/decisions/) and [remaining work](docs/plans/completion-plan.md) |

## Security

Every request is checked for sign-in, project membership and role. Uploaded photos are
re-encoded, which removes location data. The containers run without root and with a read-only
file system. Details are in [Security](docs/SECURITY.md).

Report a suspected vulnerability privately to the maintainer, never in a public issue. Include
the version and the steps to reproduce it, but no passwords or personal data.

## Licence

Renovation Manager is free software under the [GNU Affero General Public License, version 3
only](LICENSE). You may use, change and share it. If you let other people use a changed version
over a network, you must offer them its source code.
