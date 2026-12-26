# Renovation Manager — Decision Log

> **Reference only (2026-12-26).** The remaining work and its order are in [`completion-plan.md`](completion-plan.md) (ADR 0064). Blank answers in sections E–H take the recommended default unless a later ADR decided otherwise.

Written: 2026-12-17
Covers: the consolidation plan, the UX and visual revision plan, and the security and operations review
Purpose: one list of every decision the owner still has to make, split into the **current build** and **future extensions**, with a recommended default for each so work can continue if a question is not answered.

---

## 0. How to read this

- **Priority**
  - **Now**: blocks the next piece of work.
  - **Pre-launch**: must be settled before real use or real data.
  - **In build**: can wait until its phase.
- **Recommended default**: what the coding agent will do if you give no answer. Change it in the last column if you disagree.
- **Needed by**: the plan phase that depends on the answer (P = consolidation plan phase P1–P8, U = UX plan phase U0–U10).
- IDs are stable: use them in ADRs, commit messages and `docs/BLOCKERS.md`.
- Items marked **VERIFY** rest on something not yet confirmed in the code.

---

## 1. Decisions already made (for reference)

| # | Decision | Where it came from |
|---|----------|--------------------|
| M1 | PostgreSQL 17 stays the database; SQLite is tested later, not now | Database discussion |
| M2 | Media is stored locally under `/data`, no SMB or NFS needed | Data discussion |
| M3 | PDF uploads are not allowed and PDF generation is removed | Consolidation plan, Phase 1 |
| M4 | ClamAV is not bundled with the app | Consolidation plan, Phase 1 |
| M5 | Traefik handles external access; the app exposes one local port | Networking discussion |
| M6 | Forwarded headers are trusted only from configured proxies, and the app works with no proxy | Consolidation plan, Phase 2 |
| M7 | URL import is kept with its SSRF checks, in a separate optional importer container | Security discussion |
| M8 | Distribution follows the Immich model: versioned images, one release compose file, a short `.env` | Consolidation plan, Phase 3 |
| M9 | End shape is `app` + `db` (+ optional `importer`), reached in stages | Consolidation plan |
| M10 | Phone flow is store -> renovation item -> room; desktop flow is room -> renovation item -> store | UX plan |
| M11 | Settings live in side menus, breadcrumbs show only the current trail, navigation uses hamburger menus | UX plan |
| M12 | Add actions are icon buttons opening pop-ups, with a camera option that can read a photo | UX plan |
| M13 | One uniform modern visual system across every page | UX plan |
| M14 | Existing URLs do not change | Both plans |

---

## 2. Decide first

These unblock the most work. Each links to the full entry below.

| Order | ID | Question | Why it comes first |
|-------|----|----------|--------------------|
| 1 | B1 | How is the app reached: LAN, VPN or the internet? | Sets how much security work is needed everywhere else |
| 2 | F1 | Which tag is the release baseline? | Blocks the release pipeline |
| 3 | C1 | Is MFA required, and for whom? | Affects onboarding and sign-in screens |
| 4 | E6 | How do invitations and password resets reach people? | Production sends no email unless SMTP is set |
| 5 | G1–G3 | Are the palette, typeface and icon set acceptable? | Gate at the end of UX phase U1 |
| 6 | G10 | Is OCR approved, and with which backend? | Reverses an original non-goal |
| 7 | E5 | What happens when two people edit the same item? | Changes the data rules |
| 8 | D7, D8 | Can a project be exported, archived and deleted? | Needed before real data goes in |
| 9 | B6 | What are the NAS limits? | Sets memory and OCR sizing |

---

## 3. Current build

### A. Product and users

| ID | Decision | Options | Recommended default | Priority | Needed by | Your call |
|----|----------|---------|---------------------|----------|-----------|-----------|
| A1 | Households per install | One household with several projects; several unrelated households | One household, several projects | Pre-launch | Whole build | one hosuehold with several projects |
| A2 | Who can create projects and invite people | Any signed-in user; owners only; an instance admin only | Keep the current rule and write it down (VERIFY the current behaviour) | Pre-launch | P3, U3 | admin only |
| A3 | Builder and viewer defaults | Prices hidden or shown; access expiry none, 30, 90 days; who may share a schedule revision | Prices hidden, 90-day expiry, owner-only sharing | Pre-launch | U2, U6 | recomended default with option when creating the builder account to be 30 or 90 day expiry |
| A4 | Keep the read-only viewer role | Keep; remove | Keep | In build | U2 | Keep |
| A5 | Interface terms | "Renovation item", "Alternative", "Store", "Store visit" as in the UX plan; or keep today's mix | Adopt the UX plan glossary | Now | U1 | as per the UX plan |
| A6 | Scope of this version | Keep the v1 non-goals (accounting, payments, marketplace, multi-currency conversion, native apps); or pull some in | Keep them | Now | Whole build | keep the current scope with OCR and keep the v1 non-goals as future implementation options |
| A7 | Seeded lists | Confirm the store types, default renovation types and room types shown in the first-run wizard | Keep the seeded lists | In build | U3 | keep seeded lists |

### B. Hosting and network

| ID | Decision | Options | Recommended default | Priority | Needed by | Your call |
|----|----------|---------|---------------------|----------|-----------|-----------|
| B1 | How the app is reached | LAN only; VPN only; internet through Traefik with an edge layer (forward-auth, Cloudflare Access, CrowdSec) | VPN or LAN only; internet only with edge authentication and rate limiting | Now | P2, P8, security review | LAN, VPN and internet, the user gets to decide how they manage their network. my setup will be traefik to manage domains internal and cloudflared for external web access. but a tailscale VPN approach must also be possible |
| B2 | Reverse proxy support | Traefik only; also Caddy or nginx examples | Traefik only | In build | P3 | also caddy and nginx examples |
| B3 | Hostname and certificate | LAN hostname with a real certificate (DNS challenge); public hostname | LAN hostname with a real certificate, because the in-app camera needs HTTPS | Pre-launch | P3, U7 | its up to th euser to implement this, state the limitations of not having a real cert as https is requried. I will be using Traefik and cloudflared with real certs |
| B4 | Plain-HTTP LAN mode | Support it; refuse it | Support, loopback by default, documented as setup only (the camera and barcode scanner then fall back to the file picker) | In build | P3 | recomended default |
| B5 | Published port binding | Loopback; LAN address | Loopback | In build | P3 | loopback |
| B6 | Host limits | Minimum RAM, CPU and disk to support | Measure after Phase 5 and 7, then document (expect about 1 GB for the app and 512 MB for the database, more with OCR) | Pre-launch | P5, P7, U7 | recomended default |
| B7 | CPU architecture | amd64 only; amd64 and arm64 | amd64 unless the host is arm | In build | P3 | both, but note the limitations of arm64 low powered devices and the apps requreiments |
| B8 | Image registry and visibility | Public images on GHCR; private images with `docker login` on the host | Public images, private repository | In build | P3 | public image, public repo, anyone can use it or fork it, feedback is welcomed |
| B9 | Repository visibility and licence | Stay private; open source with a licence | Private; choose a licence only if it opens | In build | — | recomend a licence for this repo, possibly a GPL |
| B10 | Network-level block for URL import | Add `DOCKER-USER` firewall rules; accept app-level checks only; leave the feature off | Rules if the host OS allows (investigate); otherwise leave URL import off | Pre-launch | P8 | recomended default |
| B11 | Defaults for new projects | Locale, time zone and currency | `en-GB` and the owner's usual currency | In build | U3 | recomended, identify location by an IP check and use the local standards of the region for the settings |

### C. Security and access

| ID | Decision | Options | Recommended default | Priority | Needed by | Your call |
|----|----------|---------|---------------------|----------|-----------|-----------|
| C1 | MFA policy | Optional; required for owners; required for all; required for anyone with external access | Required for owners and members who can write; optional for viewers (VERIFY: no requirement exists today) | Now | U3 | not requried for the moment, a setup option can enable it for admins, adding new people should be able to set whether they are requried to create an MFA |
| C2 | Failed-login handling | Throttle only (today); temporary lockout after repeated failures | Progressive throttle plus a short lockout after 10 failures, with an email notice (VERIFY: no lockout found) | Pre-launch | P2 |progressive throttle to severe with lockout |
| C3 | Session lengths | Keep 12 hours idle and 30 days absolute; shorten | Keep; shorter absolute limit (14 days) for external members | Pre-launch | — | recomended default |
| C4 | Password policy | Length 12 only (confirmed); add common-password and breach checks | Add a common-password check | Pre-launch | — | min 12 length, max 30 length, with common-password and breach detection |
| C5 | Authorisation testing | Own automated negative tests; external penetration test | Cross-project and external-member negative tests in CI, plus one scan | Pre-launch | P8 | recomended default |
| C6 | Malware scanning | None; optional external ClamAV kept in code with no bundled container; delete the code | Keep the optional code, no container | In build | P1 | recomended default |
| C7 | Accepted image types | JPEG, PNG, WebP; add HEIC | JPEG, PNG, WebP only | In build | P1 | add HEIC for iPhone support, if this adds additional security limitations add a flow for ipones sending jpeg ratehr than HEIC |
| C8 | Upload limits | Keep 25 MB and 50 million pixels; per-project storage quota | Keep limits; add a storage alert, not a cap | In build | P1 | keep the upload limit with storage allerts, but compress the images to a reasonable size once OCRd and delete the originals |
| C9 | Secret handling | Environment file; secret files (`_FILE`); Docker secrets | Secret files with 0600 permissions | In build | P3 | recomended default |
| C10 | Backup encryption | App-level encryption; encrypted off-site copies by the owner's tools | Owner-encrypted off-site copies | Pre-launch | P4 | owner responsibility to create off site copies, investigate the ability to have this backup flow as a post v1 feature |
| C11 | Supply chain | Pin CI actions by commit; sign images; weekly dependency updates | All three | In build | P3, P8 | recomended default |
| C12 | Threat model and scanning | Refresh the model and run a web scanner (OWASP ZAP) against the production-style stack | Yes, before launch | Pre-launch | P8 | recomended |
| C13 | Logging and privacy | What personal data may appear in logs; log retention | Hashed identifiers (already used), 30-day retention | Pre-launch | P8 | recomended |
| C14 | Lost MFA device recovery | Email reset; owner-run command; both | Documented owner-run command, usable without email | Pre-launch | P3 | recomended |
| C15 | Invitation links | Single-use link only; link plus code; expiry | Single-use link, 7-day expiry (VERIFY current values) | In build | U3 | recomended |

### D. Data and storage

| ID | Decision | Options | Recommended default | Priority | Needed by | Your call |
|----|----------|---------|---------------------|----------|-----------|-----------|
| D1 | Host paths and ownership | Media and database paths, owner of the files, same disk or separate | Separate folders; files owned by the container user (UID 10001) | In build | P3, P4 | recomeneded |
| D2 | Backup schedule and retention | Daily at 03:00 with 7 daily, 4 weekly, 3 monthly bundles; include the media archive or not | As stated, media included | In build | P4 | recomended |
| D3 | Backup destinations | `/data/backups` only; plus a second path (NAS share or USB) | Both | Pre-launch | P4 | recomended, but for the user to set u the locations and if no lcoation provided backup flow is switched off |
| D4 | Restore drills | None; quarterly; after each major release | Quarterly and after each major release | Pre-launch | P4 | if backup is enabled then the recomended defaults |
| D5 | Retention of operational data | Security events, idempotency keys, import jobs (90 days), OCR results (with their asset), audit (never purged) | As in the consolidation plan | In build | P4 | recomended |
| D6 | Project export | None; full export (CSV plus images) | Full export before launch | Pre-launch | — | full export (CSV plus images) |
| D7 | Project end and deletion | Archive keeps data; hard delete by the owner; grace period; what happens to builder access and media on archive | Archive keeps everything and removes external access; hard delete needs confirmation and a 30-day grace | Pre-launch | P4, U2 | recomended default |
| D8 | Existing data | Does real data exist in the current version | Assume none, but test migration paths | Now | P1, P4 | should be none on a new clean install |
| D9 | Legacy PDFs | Keep downloadable as attachments; purge | Keep read-only | In build | P1 | should be none as pre-release |
| D10 | Stored image size and quality | Keep re-encoded images at a set maximum size; keep larger originals | Re-encode to a maximum long edge (about 2,048 px) | In build | P1, U7 | recomended default |
| D11 | Audit log | Keep forever; archive by CSV export | Keep, with a read-only export command | In build | P4 | recomended default |

### E. How the app behaves

| ID | Decision | Options | Recommended default | Priority | Needed by | Your call |
|----|----------|---------|---------------------|----------|-----------|-----------|
| E1 | Money rules | Prices shown including or excluding tax by default; rounding rule; meaning of "approved" and "committed" | Follow the per-project price basis, round half up to 2 decimals, write the definitions in `docs/UX_GUIDE.md` | Pre-launch | U6, U8 | |
| E2 | Currency | One currency per project; default for new projects | One per project, default chosen in B11 | In build | U3 | |
| E3 | Status model | Keep the 13 requirement statuses; simplify to about 6 stages | Keep in the backend, show as six tones in the UI | In build | U1, U6 | |
| E4 | Items with no room | Allowed (today); room required | Allowed, with a "No room yet" prompt | In build | U5, U6 | |
| E5 | Simultaneous edits | Last write wins (today for most records); version check (`If-Match`) on items and alternatives | Add a version check and a "changed by someone else" prompt (VERIFY: only exports and media have it today) | Pre-launch | U4–U6 | |
| E6 | Email | SMTP provider; which emails are sent; behaviour when SMTP is unset (production sends nothing today) | SMTP configured, plus a copy-invite-link option for owners | Now | U3 | |
| E7 | Poor signal in stores | Fail fast; queue captures and retry; full offline (a v1 non-goal) | Queue and retry uploads; full offline stays future | Pre-launch | U5 | |
| E8 | Schedules without PDF | CSV only; CSV plus a print view; add another format | CSV plus a print stylesheet | In build | P1, U8 | |
| E9 | Orders and deliveries | Records only, no payments | Records only | In build | — | |
| E10 | Store visit rules | Required fields; follow-up due date; is the finish step mandatory | Store only is required, follow-ups due in 7 days, finish optional | In build | U5 | |
| E11 | Barcode lookup | Keep as a non-goal; add a lookup service | Keep as a non-goal | In build | — | |
| E12 | Who can comment and approve | Owner only; members; builders can propose | Keep the current rules and document them | In build | U6 | |

### F. Architecture and build

| ID | Decision | Options | Recommended default | Priority | Needed by | Your call |
|----|----------|---------|---------------------|----------|-----------|-----------|
| F1 | Release baseline and first version | Re-cut tags from the green head; keep the existing tags at the earlier commit; version number for the first consolidation release | Re-cut from the green head; `v1.1.0-rc1` | Now | P3 | |
| F2 | Background queue | Procrastinate (closes the SQLite option); `django-tasks`; keep Celery and Redis | Procrastinate if the one-day spike passes | In build | P5 | |
| F3 | Drop Node (static frontend) | Go; no-go and keep Node | Go if the two-day spike is clean | In build | P6, U2 | |
| F4 | Where to stop shipping | Release after Phase 3; also 4; 5; 7 | Ship after Phases 3 and 4, then decide | In build | P3–P7 | |
| F5 | One-container runtime | Custom two-process runner; separate worker container | Runner, or separate worker if Node stays | In build | P7 | |
| F6 | Base images | Debian 13 variants; Debian 12 with an extended allowlist | Debian 13 | In build | P3 | |
| F7 | Importer isolation | Separate container with its own secret key; merged | Separate, own key | In build | P7 | |
| F8 | Security register | Adopt control IDs C01–C20 (from S27 onward in the register) | Adopt | In build | P1, P2 | |
| F9 | Frontend dependencies | Radix, `lucide-react`, a toast library; or build in-house | Adopt, pinned | In build | U1 | |
| F10 | CI additions | New `prod-boot`, `release-dry-run`, `upgrade` jobs | Add all | In build | P3 | |

### G. UX and design

| ID | Decision | Options | Recommended default | Priority | Needed by | Your call |
|----|----------|---------|---------------------|----------|-----------|-----------|
| G1 | Palette | Plaster, blueprint navy, tape-yellow for add and capture only; or another set | As proposed, confirmed at the U1 gallery review | Now | U1 | |
| G2 | Typeface | Archivo (variable); another | Archivo | Now | U1 | |
| G3 | Icon set | `lucide-react`; another | `lucide-react` | Now | U1 | |
| G4 | Default landing in a project | Phones open Stores and larger screens open Rooms; Rooms everywhere | As stated, remembered per device | In build | U2 | |
| G5 | Phone tab bar | Stores, Items, add, Rooms, Home; other | As stated | In build | U2 | |
| G6 | First-run wizard | Three steps with only the name required; shorter; none | Three steps | In build | U3 | |
| G7 | Open a lone project automatically | Yes; no | Yes, with a switch under Account | In build | U3 | |
| G8 | Room colours | Swatch derived from room type; user-chosen | Derived from type | In build | U1, U6 | |
| G9 | Home-screen install | Add a web app manifest; skip | Add it | In build | U9 | |
| G10 | OCR in this build | Approve now with backend B (in-app Tesseract); approve later; do not build; or use a LAN service (C) | Build everything else first; decide at U7 after you supply a 30-photo test set | Now | U7 | |
| G11 | Navigation labels | "Stores" for suppliers; other names | "Stores" | Now | U2 | |
| G12 | Review process | Owner reviews screenshots at 390×844 and 1440×900 at each phase gate; owner tests on a real phone | Yes | In build | U1–U10 | |

### H. Operations and release

| ID | Decision | Options | Recommended default | Priority | Needed by | Your call |
|----|----------|---------|---------------------|----------|-----------|-----------|
| H1 | Alerts | None; email; a push or status tool | Email or push on failed backup, low disk and a stuck queue | Pre-launch | P4, P5 | |
| H2 | Disk thresholds | Warn at a set free-space level | Warn at 85% used; backups pause below 5 GB free | Pre-launch | P4 | |
| H3 | Update process | Manual pull and up; automatic updater; dependency-update pull requests | Manual with release notes, pinned versions | Pre-launch | P3 | |
| H4 | Rollback | Restore the pre-migration bundle | As stated, documented | Pre-launch | P4 | |
| H5 | Versioning and notes | Semantic versions with a changelog | Yes | In build | P3 | |
| H6 | Container logs | Rotation settings | JSON logs, 10 MB × 3 files | In build | P3 | |
| H7 | Host maintenance | Who patches the host OS and when | Owner, monthly | Pre-launch | — | |
| H8 | Runbooks | Which procedures are written down | Install, upgrade, backup, restore, lost-MFA, rotate secret | Pre-launch | P8 | |

---

## 4. Future extensions

Each item lists what to decide when it is picked up, what should trigger the decision, and what it depends on. None of these block the current build.

### X1. Capture and AI

| ID | Extension | Decide when picked up | Revisit when | Depends on |
|----|-----------|----------------------|--------------|-----------|
| X1.1 | Receipt and quote reading into orders | Which fields, line-item matching, privacy of personal data on receipts | OCR (G10) is live and accurate | G10, E9 |
| X1.2 | Vision or language model for labels and product pages | Local model versus cloud, what leaves the home network, prompt-injection handling | OCR accuracy is not enough | G10, F7 |
| X1.3 | OCR service on the LAN (backend C) | Which service, isolation, endpoint ownership | CPU limits on the host hurt | B6, S35 |
| X1.4 | Barcode or product lookup service | Which service, what data is sent out | Manual entry becomes the bottleneck | E11 |
| X1.5 | Photo specification reading (listed in `docs/IDEAS.md`) | Scope beyond price tags and labels | After the OCR evaluation | G10 |

### X2. Identity and access

| ID | Extension | Decide when picked up | Revisit when | Depends on |
|----|-----------|----------------------|--------------|-----------|
| X2.1 | Passkeys | Replace or add to passwords and MFA | Browsers and the host support them well | C1 |
| X2.2 | Single sign-on with an existing identity provider | Which provider, how accounts map | More than one household or a provider already runs | A1 |
| X2.3 | Several households on one install | Isolation model, instance admin role | Someone else wants to use the app | A1, A2 |
| X2.4 | Finer permissions | Roles beyond owner, member, builder, viewer | A real need appears | A3 |
| X2.5 | API tokens for integrations | Scope, expiry, audit | An integration is wanted | X4.x |

### X3. Connectivity and devices

| ID | Extension | Decide when picked up | Revisit when | Depends on |
|----|-----------|----------------------|--------------|-----------|
| X3.1 | Full offline mode | Which data is cached, conflict handling, service worker | Poor signal remains a problem after E7 | E5, E7 |
| X3.2 | Push notifications | Which events, which channel | Email is not enough | E6 |
| X3.3 | Native or wrapped phone app | Camera, share sheet, store listing | The web app's camera is limiting | G9, B3 |
| X3.4 | Store suggestions from location | Privacy and permissions | Store entry feels slow | B3 |

### X4. Data, scale and integrations

| ID | Extension | Decide when picked up | Revisit when | Depends on |
|----|-----------|----------------------|--------------|-----------|
| X4.1 | SQLite as a single-file option | Concurrency settings, queue choice, backup branch (Procrastinate is PostgreSQL-only) | After the consolidation phases | F2, D1 |
| X4.2 | Multi-currency conversion | Rates source, rounding | A project spans currencies | E1, E2 |
| X4.3 | Accounting or spreadsheet export | Format and fields | The builder or accountant asks | E8 |
| X4.4 | Calendar feed for deliveries and visits | What is shared and with whom | Delivery tracking gets used | E9 |
| X4.5 | Supplier price feeds or integrations | Which suppliers, licences | Manual price entry is the bottleneck | E11 |
| X4.6 | Home automation or webhook notifications | Events, authentication | Alerts (H1) need more channels | H1 |
| X4.7 | Payments | Whether to ever include them | Not planned | — |

### X5. Collaboration and workflow

| ID | Extension | Decide when picked up | Revisit when | Depends on |
|----|-----------|----------------------|--------------|-----------|
| X5.1 | Builder quoting and approval workflow | Who proposes, who signs off, signatures | Builders use the portal heavily | A3, E12 |
| X5.2 | Task and schedule planning | Gantt or list, dependencies | Delivery dates need coordination | E9 |
| X5.3 | Mentions and comment notifications | Channels and noise control | Several people use comments daily | X3.2 |
| X5.4 | Custom workflows per project | Configuration model | Statuses (E3) do not fit | E3 |

### X6. Interface and language

| ID | Extension | Decide when picked up | Revisit when | Depends on |
|----|-----------|----------------------|--------------|-----------|
| X6.1 | Dark mode | Second token set, contrast checks | After the UX plan ships | G1 |
| X6.2 | Other languages | Translation process, plural and date rules | Another language is needed | A5 |
| X6.3 | User-chosen room colours | Where to store, palette limits | Swatches from type feel limiting | G8 |
| X6.4 | Command palette and shortcuts | Scope | Desktop use grows | U2 |
| X6.5 | Customisable dashboard | Widgets and storage | The overview feels fixed | U6 |

### X7. Operations and resilience

| ID | Extension | Decide when picked up | Revisit when | Depends on |
|----|-----------|----------------------|--------------|-----------|
| X7.1 | Metrics and tracing | Tool, retention, hosting | Problems are hard to diagnose | H1 |
| X7.2 | Object storage for media | Self-hosted object store, migration | Media outgrows the disk | D1, D10 |
| X7.3 | Database on its own host or replica | Failover and restore | Availability matters more | D2 |
| X7.4 | Automatic signed updates | Trust and rollback | Updates are routine | H3, C11 |
| X7.5 | Multi-architecture builds | CI time and hosts | A second host type appears | B7 |

### X8. Compliance and privacy

| ID | Extension | Decide when picked up | Revisit when | Depends on |
|----|-----------|----------------------|--------------|-----------|
| X8.1 | Data-subject tooling (export and erase per person) | Process and timelines | Other people's personal data is held | D6, D7 |
| X8.2 | Encryption at rest | Disk-level or app-level, key handling | The host is shared or leaves your control | C10 |
| X8.3 | Audit export to a log system | Format and destination | More than one admin | D11 |
| X8.4 | External penetration test | Scope and timing | Before any internet exposure (B1) | C5 |
| X8.5 | Published security contact and disclosure policy | Whether to publish | If the repository becomes public | B9 |

---

## 5. Investigations that feed decisions

These are checks, not choices. Each produces facts that settle one or more decisions above.

| ID | Investigation | Output | Feeds |
|----|---------------|--------|-------|
| I1 | Cross-project and external-member access tests across every endpoint | Pass list and fixes | C5, A3 |
| I2 | Web scanner run against the production-style stack | Findings report | C12 |
| I3 | Refresh the threat model for Traefik, the published port, the importer and the OCR worker | Updated `docs/SECURITY.md` | C12, B1 |
| I4 | Measure memory, CPU and disk on the real host under a photo-batch test | Sizing numbers | B6, F5 |
| I5 | Procrastinate spike (one day) | Go or no-go | F2 |
| I6 | Static export spike (two days) | Go or no-go | F3 |
| I7 | Whether the Next.js server exposes the connecting address to route handlers | Which interim rule applies in Phases 2–5 | C2 |
| I8 | Whether `DOCKER-USER` rules work on the host OS, and DNS behaviour after applying them | Feasibility | B10 |
| I9 | Debian 13 image tags and PostgreSQL 17 client availability | Base image path | F6, C4 |
| I10 | Email delivery test (SMTP, spam folder, invite and reset flows) | Working email path | E6, C15 |
| I11 | Real-phone test of camera, barcode and file picker over HTTPS | Camera support | B3, G10 |
| I12 | 30-photo OCR evaluation set supplied by the owner | Hit rates | G10 |
| I13 | Check what the current code does for A2, C1, C2, C15, E5 (marked VERIFY) | Confirmed current behaviour | Those decisions |
| I14 | Restore drill on the real host | Tested procedure and timing | D4, H4 |

---

## 6. Recording decisions

- Record each answer as an ADR (next free number is 0041) or in `docs/BLOCKERS.md` until an ADR is written.
- When a decision changes a security control, update `docs/IMPLEMENTATION_PLAN.md` section 11.2, `docs/SECURITY.md` and the register test together.
- When a default is accepted unchanged, the coding agent notes "default accepted" in the ADR so the history shows the choice was deliberate.
