# ADR 0072: The app stays cheap on small servers

- Status: accepted (2026-12-27)
- Date: 2026-12-27
- Requested and approved by the owner after running `v1.0.0-rc4` on an Intel N5095
- Amends the healthcheck of ADR 0050, the time limits of ADR 0068 and ADR 0069, and the session timing of ADR 0007

## Context

The server ran hot while nobody used the app, and the app could not be opened while many photos were
read. Measured on the published `v1.0.0-rc4` image with its own limits:

- An idle app used 16 s of processor time in 2 minutes. 96% of that was the healthcheck, which started
  Django every 15 s.
- With half a processor core and photos being read, the healthcheck passed its limit of 5 s every time, so
  the container became unhealthy. A proxy such as Traefik then stops sending requests to it. The web
  server itself still answered in about 50 ms.
- On the owner's server one photo took 34 to 46 s, close to the fixed limit of 60 s.
- The image held no compiled Python for the app or the standard library. The file system is
  read-only, so every start compiled both again.
- Opening a photo in a tab that already had it cached gave a 500: the answer "not modified" was drawn
  as a web page, and the templates for that are not installed.

## Decision

1. **The healthcheck does not start Django.** `backend/healthcheck.py` fetches the readiness address and checks
   the age of a file. The worker touches that file only after it wrote its heartbeat to the database, so a
   hung worker or a lost database is still found. It runs every 30 s, with 10 s to answer and 3 tries.
   `manage.py worker_heartbeat` stays for operators.
2. **The image contains compiled Python.**
3. **Reading photos gives way.** Reading and comparing run at the lowest priority, preparing uploads at a low one.
4. **Pictures are compared only when the labels leave it open,** and the points of the last 4 pictures are kept in
   the worker's memory. They come from a sandboxed child and go only to the next one, without pickling.
   Both leave the grouping of ADR 0070 as it was.
5. **`OCR_TIMEOUT_SECONDS`** (default 180) replaces the fixed 60 s for processor time and total time. S46 still
   requires both limits.
6. **The API answers in JSON only.** Unexpected errors are logged with type and place, never their message.
7. **The time of last activity is saved at most once a minute.** An idle session can end up to a minute early,
   never late.

## Measured result

The same 39 real product photos through the real queue, with half a processor core and 1 GB:

| | rc4 | rc5 |
| --- | --- | --- |
| Time until all photos were read | 1,142 s | 607 s |
| Processor time | 573 s | 304 s |
| Health, checked every 15 s after the first 4 minutes | always unhealthy | always healthy |
| Readiness request (uses the database), median / 95% | 111 / 237 ms | 50 / 138 ms |
| Photos that failed | 1 | 0 |
| Processor time in 2 idle minutes (1 core) | 16.0 s | 0.8 s |

32 of the 33 suggested groups were identical. The other one holds the photo rc4 failed to read. The slowest
single request took longer on rc5 (1.4 s against 0.8 s).
The memory of the worker stayed between 98 and 105 MB over 156 photos.

## Not chosen

- A smaller reading model: ADR 0070 found that faster settings read fewer prices and names correctly.
- One long-running reading process: it would save about a second a photo, but keep 400 MB in use and lose
  the fresh process per photo that S46 relies on.
- A separate container for reading: another service to run, for the same work.

## Consequences

- Reading a photo still takes about half a minute on such a processor.
- Docker notices a dead web server after about 90 s, as before. If a process of the app stops, the
  container still restarts at once (ADR 0050).
- The image is slightly larger.
- Going back to an image before rc5 needs the `compose.yaml` of that release: older images lack the
  healthcheck script. An older compose file with a newer image keeps working.
