# 0063. Release port publishing and invitation delivery

Status: accepted (owner, 2026-12-26)

## Context
- The release `compose.yaml` attached `app` only to the `internal: true`
  `private` network. Docker publishes no port there, so the approved web port
  (ADR 0041 decision 3) never answered. Dev and e2e overrode this.
- The release stack passes no SMTP settings, so it sends no email.

## Decision
- `app` also joins `edge`: not internal, IP masquerading off, subnet
  `${EDGE_NETWORK_SUBNET:-172.28.0.0/24}`. `db` stays on `private` only. Dev,
  e2e and the Traefik overlay override `networks`, so they are unchanged.
- Invitations are delivered by the inviter: the app shows the link once, with
  copy and "Email this link" (`mailto:`) actions. The app makes no mail
  connection and stores no mail credential.

## Consequences
- Disabling masquerade is not an egress block: it only stops replies from
  returning. One-way packets still leave, and LAN hosts with a route back and
  the Docker host stay reachable. Docker Desktop and rootless Docker are
  untested.
- `app` sets `dns: ["127.0.0.1"]` so lookups cannot carry data out.
- A real block is an operator `DOCKER-USER` rule (`docs/NETWORKING.md`), which
  CI exercises against a stand-in outside host.
- A front proxy with `app` on internal networks only would restore the old
  isolation; rejected because it adds a service (ADR 0048).
- With the Traefik overlay, `app` egress depends on the operator's `proxy`
  network, as before.
- Without SMTP, password resets use `manage.py set_password`.

## Future: automatic email (not built)
An opt-in `compose.smtp.yaml` overlay would attach `app` to an operator-created
`--internal` mail network shared with the operator's own relay, and pass
`EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`,
`EMAIL_HOST_PASSWORD` and `DEFAULT_FROM_EMAIL`. The relay holds the provider
credential and has the only internet route. The app side already exists: when
`EMAIL_HOST` is set, invitation and reset emails are queued and sent.
