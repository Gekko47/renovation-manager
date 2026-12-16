# ADR 0033 — Phase 15 final Compose hardening review (S22)

Status: Accepted (2026-12-16; updated after final review B1/B4).
Scope: Final review of `compose.yaml` and overrides against plan §12.1 and S22,
including worker healthchecks, official-image posture, per-service S23 roles and
strengthened S22 tests (review B10/§6; final-review B1/B4).

## Context

The base Compose file currently has no published ports, an internal private
network and an application hardening anchor, but the Phase 15 review found
`worker`, `beat` and `worker-imports` lack healthchecks, the non-root/capability
posture of the official `postgres`, `redis` and `clamav` images is unaddressed,
the S22 tests assert only part of §12.1, and the Docker-render test only checks
exit code. Plan §12.1 requires hardened application services and says official
PostgreSQL/Redis/ClamAV images run non-root where the image supports it; if an
image needs extra capabilities, only the proven minimum may be added and must be
recorded in an ADR.

## Decisions

1. **Base invariants stay strict.** `compose.yaml` publishes no `ports:` on any
   service and keeps the `private` network internal. Only `frontend` may join an
   operator proxy network through the documented Traefik example override. No
   service uses `privileged`, `network_mode: host` or the Docker socket. Base
   Compose remains production-shaped/self-contained with no secrets or host
   paths. `compose.dev.yaml`, `compose.test.yaml` and `compose.e2e.yaml` add
   only loopback/localhost ports and test-only overrides; `compose.e2e.yaml`
   alone may relax the private network for the test stack.
2. **Application-service hardening and S23 roles.** `frontend`, `backend`,
   `worker`, `beat` and `worker-imports` each have a non-root `user`,
   `read_only: true` with tmpfs mounts for `/tmp` (and documented per-service
   runtime paths where required), `cap_drop: [ALL]`, `security_opt:
   ["no-new-privileges:true"]`, `pids_limit`, memory and CPU limits,
   `restart: unless-stopped`, a healthcheck and `depends_on` with `condition:
   service_healthy` for their dependencies. All four backend processes
   (`backend`, `worker`, `beat`, `worker-imports`) go through the S23 startup
   entrypoint (ADR 0029) and set an explicit `APP_SERVICE_ROLE` equal to their
   service name: `backend`, `worker`, `beat` and `worker-imports`. Only `beat`
   and `worker-imports` are exempt from the S23 media marker/writability checks
   because they mount no media volume; every other production check still runs
   for them, and S22 tests assert the role wiring per service. `worker-imports`
   remains under the `imports` profile, on the private and egress networks, with
   no media volume and no ports.
3. **Worker/beat/imports healthchecks.**
   - `worker`: Celery worker ping against the broker
     (`celery -A config inspect ping -d celery@$(hostname) --timeout 5`).
   - `worker-imports`: the same ping for the `imports` queue worker.
   - `beat`: beat has no remote ping protocol; its healthcheck verifies the
     `/tmp/celerybeat-schedule` file exists (created on startup), combined with
     the container restart policy. This method is documented in the S22 tests
     and DEPLOYMENT notes rather than pretending beat is a Celery worker.
4. **Official third-party images.** `postgres`, `redis` and `clamav` are
   official images, not our Dockerfiles, and cannot set `runAsUser` without
   image support. Apply `cap_drop: [ALL]`, `security_opt:
   ["no-new-privileges:true"]`, read-only root with tmpfs where the image
   supports it, and a non-root `user:` only where the image documents/supports
   it and volume permissions allow it. Do not override an image's user/entrypoint
   when that breaks its documented startup/ownership handling. Where an image
   genuinely requires extra capabilities or a deviation, add only the proven
   minimum `cap_add`/setting and record the exact image/version and rationale in
   an addendum here and in `docs/DEPLOYMENT.md`; privileged mode is never allowed.
   Named `pgdata` and `media` volumes remain; the media bind-mount example stays
   operator-only.

   **ClamAV final posture (addendum, final-review B4):** the pinned image is
   `clamav/clamav:1.4.7` (the `1.4.2` tag is not present on Docker Hub). With
   `cap_drop: [ALL]` inherited from the application hardening anchor, the image
   init still needs exactly `cap_add: [CHOWN, FOWNER, SETUID, SETGID]` for
   volume/run ownership and dropping to the `clamd` user; no other capabilities
   are added. No `user:` override is set (the image owns its freshclam/clamd
   startup and `/var/lib/clamav` ownership). `CLAMAV_NO_FRESHCLAMD=true` is set
   (the signature database is baked into the image and the private network is
   internal), with read-only rootfs and tmpfs `/tmp`, `/run` and
   `/var/log/clamav`. The healthcheck is the image's official
   `clamdcheck.sh` (not `clamdscan --ping`), verified live against the pinned
   1.4.7 image; `start_period` is 120 s. In CI `.github/workflows/ci.yml` pins
   the same `clamav/clamav:1.4.7` service image and uses the same
   `clamdcheck.sh` healthcheck, with `REQUIRE_CLAMAV=1` so the real-ClamAV test
   fails rather than skips if the daemon is unavailable.
5. **Strengthened S22 tests.** Extend `backend/tests/infra/test_compose_render.py`
   (keeping `test_s22_*` names) to assert §12.1 invariants uniformly for every
   service: no published ports, no privileged/host-network/Docker socket, app
   non-root/read-only/tmpfs/cap_drop/no-new-privileges/pids/memory/CPU limits,
   restart policy, healthchecks, `depends_on` healthy conditions, worker-imports
   profile/no-media/no-ports, explicit `APP_SERVICE_ROLE` per backend service,
   official-image posture and documented exceptions (including ClamAV
   `cap_add`/tmpfs/`CLAMAV_NO_FRESHCLAMD`/`clamdcheck.sh`), and base network
   internal. The rendered `docker compose config --format json` test must assert
   the resolved JSON invariants (ports absent, hardened fields, env defaults,
   roles), not merely exit code 0. Local skip is allowed only when Docker is
   genuinely unavailable, with an explicit reason; CI runs it.
6. **Overrides documented.** Traefik, media-bind and any official-image
   exception/override are documented for the operator with placeholders only (no
   real hostnames or secrets) in `docs/DEPLOYMENT.md` / `docs/HANDOVER.md`.

## Consequences

The S22 claim covers every required Compose invariant and is enforced by tests
against both YAML and rendered JSON. Worker, beat and imports health is visible
and restarts/healthchecks behave predictably. Production services declare their
S23 role explicitly, so `beat` and `worker-imports` can start without a media
volume while all other production checks remain enforced. Official-image
limitations are explicit and any deviation is minimal, justified and documented
rather than hidden; the ClamAV capability/tmpfs/healthcheck posture is verified
against the pinned `clamav/clamav:1.4.7` image locally (GitHub CI integration
job result remains unobserved until the operator pushes).
