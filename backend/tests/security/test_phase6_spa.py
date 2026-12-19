"""Phase 6A/6B single-origin SPA serving, CSP nonce and S20 retarget tests."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest
from django.core.exceptions import RequestDataTooBig
from django.test import Client, override_settings

ROOT = Path(__file__).resolve().parents[3]
FRONTEND_DIR = ROOT / "frontend"
PLACEHOLDER = "__CSP_NONCE__"
SAMPLE_TEMPLATE = (
    "<!doctype html><html><head>"
    f'<script nonce="{PLACEHOLDER}" src="/_next/static/app.js"></script>'
    f'<link rel="preload" as="script" href="/_next/static/chunk.js" nonce="{PLACEHOLDER}">'
    '</head><body><div id="root">page</div>'
    f'<script nonce="{PLACEHOLDER}">window.__x=1;</script>'
    "</body></html>"
)


def _make_dist(tmp_path: Path) -> dict[str, str]:
    dist = tmp_path / "dist"
    templates = dist / "templates"
    rsc = dist / "rsc"
    static = dist / "static"
    (static / "_next" / "static").mkdir(parents=True)
    (static / "_next" / "static" / "app.js").write_text("console.log('ok');\n", encoding="utf-8")
    (templates / "projects" / "_" / "audit").mkdir(parents=True)
    (templates / "projects" / "_" / "requirements" / "_" / "compare").mkdir(parents=True)
    (templates / "reset-password" / "confirm").mkdir(parents=True)
    (templates / "projects" / "_" / "audit" / "index.html").write_text(
        SAMPLE_TEMPLATE, encoding="utf-8"
    )
    (templates / "projects" / "_" / "requirements" / "_" / "compare" / "index.html").write_text(
        SAMPLE_TEMPLATE, encoding="utf-8"
    )
    (templates / "reset-password" / "confirm" / "index.html").write_text(
        SAMPLE_TEMPLATE, encoding="utf-8"
    )
    (templates / "index.html").write_text(SAMPLE_TEMPLATE, encoding="utf-8")
    (rsc / "projects" / "_" / "audit").mkdir(parents=True)
    (rsc / "projects" / "_" / "audit" / "index.txt").write_text("rsc-audit", encoding="utf-8")
    (rsc / "projects" / "_" / "audit" / "__next._tree.txt").write_text("rsc-tree", encoding="utf-8")
    (rsc / "projects" / "_" / "audit" / "__next.projects.$d$id.audit.__PAGE__.txt").write_text(
        "rsc-page", encoding="utf-8"
    )
    # Route-group builds hash the page segment with a `!` prefix segment.
    (
        rsc / "projects" / "_" / "audit" / "__next.!KGFwcCk.projects.$d$id.audit.__PAGE__.txt"
    ).write_text("rsc-group-page", encoding="utf-8")
    (dist / "routes.json").write_text(
        json.dumps(
            {
                "version": 1,
                "routes": [
                    {"pattern": "/", "template": "index.html", "params": []},
                    {
                        "pattern": "/projects/{id}/audit/",
                        "template": "projects/_/audit/index.html",
                        "params": ["id"],
                    },
                    {
                        "pattern": "/projects/{id}/requirements/{reqId}/compare/",
                        "template": "projects/_/requirements/_/compare/index.html",
                        "params": ["id", "reqId"],
                    },
                    {
                        "pattern": "/reset-password/confirm/",
                        "template": "reset-password/confirm/index.html",
                        "params": [],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    return {
        "FRONTEND_DIST_DIR": str(dist),
        "FRONTEND_STATIC_ROOT": str(static),
        "WHITENOISE_ROOT": str(static),
        "FRONTEND_TEMPLATES_ROOT": str(templates),
        "FRONTEND_RSC_ROOT": str(rsc),
        "FRONTEND_ROUTES_FILE": str(dist / "routes.json"),
    }


def _nonce_from_csp(header: str) -> str:
    match = re.search(r"'nonce-([A-Za-z0-9_-]+)'", header)
    assert match, header
    return match.group(1)


@pytest.mark.django_db
def test_s37_spa_response_substitutes_unique_nonce_and_csp(tmp_path: Path) -> None:
    settings_overrides = _make_dist(tmp_path)
    with override_settings(**settings_overrides):
        client = Client()
        first = client.get("/projects/proj-1/audit/")
        second = client.get("/projects/proj-1/audit/")
    assert first.status_code == 200
    assert second.status_code == 200
    csp = first.headers["Content-Security-Policy"]
    nonce = _nonce_from_csp(csp)
    assert f"script-src 'self' 'nonce-{nonce}' 'strict-dynamic'" in csp
    assert "'unsafe-inline'" not in csp.split("style-src", 1)[0]
    assert PLACEHOLDER not in first.content.decode()
    script_tags = re.findall(r"<script\b[^>]*>", first.content.decode())
    assert script_tags and all(f'nonce="{nonce}"' in tag for tag in script_tags)
    preload_links = re.findall(r"<link\b[^>]*>", first.content.decode())
    assert preload_links and all(f'nonce="{nonce}"' in tag for tag in preload_links)
    assert first.headers["Permissions-Policy"] == "camera=(self)"
    assert first.headers["X-Content-Type-Options"] == "nosniff"
    assert first.headers["Referrer-Policy"] == "same-origin"
    assert first.headers["Cache-Control"] == "no-store"
    assert first.headers["Content-Type"].startswith("text/html")
    second_nonce = _nonce_from_csp(second.headers["Content-Security-Policy"])
    assert second_nonce != nonce


@pytest.mark.django_db
def test_s37_spa_serves_required_route_shapes_and_rsc_payloads(tmp_path: Path) -> None:
    settings_overrides = _make_dist(tmp_path)
    with override_settings(**settings_overrides):
        client = Client()
        assert client.get("/").status_code == 200
        assert client.get("/reset-password/confirm/").status_code == 200
        assert client.get("/projects/proj-1/requirements/req-9/compare/").status_code == 200
        assert client.get("/projects/proj-1/audit/").status_code == 200
        assert client.get("/projects/proj-1/audit").status_code == 200
        rsc = client.get("/projects/proj-1/audit/index.txt")
        assert rsc.status_code == 200
        assert rsc.content == b"rsc-audit"
        assert rsc.headers["Content-Type"].startswith("text/plain")
        assert rsc.headers["Cache-Control"] == "no-store"
        tree = client.get("/projects/proj-1/audit/__next._tree.txt")
        assert tree.status_code == 200
        assert tree.content == b"rsc-tree"
        page_payload = client.get("/projects/proj-1/audit/__next.projects.$d$id.audit.__PAGE__.txt")
        assert page_payload.status_code == 200
        assert page_payload.content == b"rsc-page"
        group_payload = client.get(
            "/projects/proj-1/audit/__next.!KGFwcCk.projects.$d$id.audit.__PAGE__.txt"
        )
        assert group_payload.status_code == 200
        assert group_payload.content == b"rsc-group-page"
        header_rsc = client.get("/projects/proj-1/audit/", HTTP_RSC="1")
        assert header_rsc.status_code == 200
        assert header_rsc.content == b"rsc-audit"
        # Unknown route shapes and template traversal are 404.
        assert client.get("/projects/proj-1/nope/").status_code == 404
        assert client.get("/projects/proj-1/audit/..%2f..%2findex.txt").status_code == 404
        assert client.get("/projects/proj-1/audit/..%2findex.txt").status_code == 404
        assert client.get("/projects/proj-1/audit/!..%2findex.txt").status_code == 404


@pytest.mark.django_db
def test_s37_spa_never_serves_api_health_media_or_unknown_paths(tmp_path: Path) -> None:
    settings_overrides = _make_dist(tmp_path)
    with override_settings(**settings_overrides):
        client = Client()
        api_unknown = client.get("/api/v1/does-not-exist/")
        assert api_unknown.status_code == 404
        assert api_unknown.json()["error"]["code"] == "not_found"
        assert client.get("/api/v1/health/live").status_code == 200
        assert client.get("/api/v1/health/ready").status_code == 200
        healthz = client.get("/healthz")
        assert healthz.status_code == 200
        assert healthz.json() == {"status": "ok"}
        assert healthz.headers["Content-Type"].startswith("application/json")
        media = client.get("/media/secret.png")
        assert media.status_code == 404
        assert client.get("/_next/static/missing.js").status_code == 404
        assert client.get("/does/not/exist/").status_code == 404
        # Non-GET methods are rejected on the SPA route with the ADR 0049
        # standard envelope and Allow header.
        refused = client.post("/projects/proj-1/audit/")
        assert refused.status_code == 405
        assert refused.headers["Allow"] == "GET, HEAD"
        assert refused.headers["Cache-Control"] == "no-store"
        assert refused.headers["X-Request-ID"]
        assert refused.json() == {
            "error": {
                "code": "method_not_allowed",
                "message": "Method not allowed.",
                "details": {},
                "request_id": refused.headers["X-Request-ID"],
            }
        }


@pytest.mark.django_db
def test_s37_malformed_route_pattern_fails_closed_404(tmp_path: Path) -> None:
    settings_overrides = _make_dist(tmp_path)
    routes_file = Path(settings_overrides["FRONTEND_ROUTES_FILE"])
    routes = json.loads(routes_file.read_text(encoding="utf-8"))
    routes["routes"].append(
        {
            "pattern": "/broken/{id}/{id}/",
            "template": "index.html",
            "params": ["id", "id"],
        }
    )
    routes_file.write_text(json.dumps(routes), encoding="utf-8")
    with override_settings(**settings_overrides):
        response = Client().get("/projects/proj-1/audit/")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_s37_inject_nonce_placeholder_covers_scripts_and_preloads(tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    html = (
        "<!doctype html><html><head>"
        '<link rel="preload" as="script" href="/_next/static/a.js">'
        '<script src="/_next/static/a.js"></script>'
        '<link rel="stylesheet" href="/_next/static/a.css">'
        "</head><body><script>self.__next_f=[]</script></body></html>"
    )
    (out / "index.html").write_text(html, encoding="utf-8")
    script = FRONTEND_DIR / "scripts" / "inject-nonce-placeholder.mjs"
    result = subprocess.run(
        ["node", str(script), str(out)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    injected = (out / "index.html").read_text(encoding="utf-8")
    script_tags = re.findall(r"<script\b[^>]*>", injected)
    assert script_tags and all(f'nonce="{PLACEHOLDER}"' in tag for tag in script_tags)
    links = re.findall(r"<link\b[^>]*>", injected)
    preload = next((tag for tag in links if 'rel="preload"' in tag and 'as="script"' in tag), None)
    assert preload and f'nonce="{PLACEHOLDER}"' in preload
    stylesheet = next((tag for tag in links if 'rel="stylesheet"' in tag), None)
    assert stylesheet and "nonce=" not in stylesheet
    assert result.stdout.count("tagged element(s)") == 1
    # A script-preload link that retains a different nonce must fail the build.
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "index.html").write_text(
        "<!doctype html><html><head>"
        '<link rel="preload" as="script" href="/_next/static/a.js" nonce="stale-nonce">'
        "</head><body><script>self.__next_f=[]</script></body></html>",
        encoding="utf-8",
    )
    failed = subprocess.run(
        ["node", str(script), str(bad)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert failed.returncode != 0
    assert "preload" in failed.stderr.lower()


def test_s37_prepare_dist_separates_and_requires_nonce_placeholder(tmp_path: Path) -> None:
    frontend = tmp_path / "frontend"
    out = frontend / "out"
    (out / "_next" / "static" / "chunks").mkdir(parents=True)
    (out / "_next" / "static" / "chunks" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (out / "routes.json").write_text('{"version": 1, "routes": []}', encoding="utf-8")
    (out / "index.html").write_text(SAMPLE_TEMPLATE, encoding="utf-8")
    (out / "index.txt").write_text("rsc", encoding="utf-8")
    script = FRONTEND_DIR / "scripts" / "prepare-dist.mjs"
    result = subprocess.run(
        ["node", str(script), str(frontend)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    dist = frontend / ".dist"
    assert (dist / "static" / "_next" / "static" / "chunks" / "app.js").is_file()
    assert (dist / "templates" / "index.html").is_file()
    assert (dist / "rsc" / "index.txt").is_file()
    assert (dist / "routes.json").is_file()
    assert not (dist / "static" / "index.html").exists()
    # A template without the placeholder must fail closed.
    (out / "index.html").write_text(
        '<!doctype html><html><body><script src="/x.js"></script></body></html>',
        encoding="utf-8",
    )
    failed = subprocess.run(
        ["node", str(script), str(frontend)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert failed.returncode != 0


@pytest.mark.django_db
def test_s20_body_cap_rejects_oversize_before_parse() -> None:
    client = Client()
    with override_settings(MAX_REQUEST_BODY_BYTES=16):
        oversize = client.generic(
            "POST",
            "/api/v1/auth/login/",
            data=b"{}",
            content_type="application/json",
            CONTENT_LENGTH="17",
        )
    assert oversize.status_code == 413
    assert oversize.json()["error"]["code"] == "payload_too_large"
    assert oversize.headers["Cache-Control"] == "no-store"
    assert oversize.headers["X-Request-ID"]
    with override_settings(MAX_REQUEST_BODY_BYTES=1048576):
        invalid = client.generic(
            "POST",
            "/api/v1/auth/login/",
            data=b"not-json",
            content_type="application/json",
        )
    assert invalid.status_code != 413


@pytest.mark.django_db
def test_s20_streaming_request_data_too_big_maps_to_413_envelope() -> None:
    from rest_framework.request import Request as DRFRequest
    from rest_framework.test import APIRequestFactory

    from apps.core.exceptions import exception_handler

    raw_request = APIRequestFactory().post(
        "/api/v1/auth/login/", data=b"x" * 64, content_type="application/json"
    )
    response = exception_handler(RequestDataTooBig("too big"), {"request": DRFRequest(raw_request)})
    assert response is not None
    assert response.status_code == 413
    assert response.data["error"]["code"] == "payload_too_large"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/%2e%2e/secret/",
        "/api/v1/%2fetc/passwd/",
        "/api/v1/..%2fsecret/",
        "/api/v1/%5csecret/",
    ],
)
def test_s20_rejects_encoded_traversal_paths(path: str) -> None:
    response = Client().get(path)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_s20_path_safety_middleware_rejects_double_slash_and_backslash() -> None:
    from django.http import HttpResponse
    from django.test import RequestFactory

    from apps.core.middleware import PathSafetyMiddleware

    def ok(_request: object) -> HttpResponse:
        return HttpResponse("ok")

    middleware = PathSafetyMiddleware(ok)
    request = RequestFactory().get("/api/v1//projects/")
    response = middleware(request)
    assert response.status_code == 404
    assert json.loads(response.content)["error"]["code"] == "not_found"

    backslash = RequestFactory().get("/api/v1/projects\\..\\secret")
    # RequestFactory normalises some paths; build a request with a raw path.
    backslash.path = "/api/v1/projects\\..\\secret"
    response = middleware(backslash)
    assert response.status_code == 404


@pytest.mark.django_db
def test_s20_request_id_and_security_headers_on_api_and_spa(tmp_path: Path) -> None:
    client = Client()
    api = client.get("/api/v1/health/live", HTTP_X_REQUEST_ID="req-valid_123")
    assert api.status_code == 200
    assert api.headers["X-Request-ID"] == "req-valid_123"
    assert api.headers["X-Content-Type-Options"] == "nosniff"
    assert api.headers["Referrer-Policy"] == "same-origin"
    assert api.headers["Cache-Control"] == "no-store"
    invalid = client.get("/api/v1/health/live", HTTP_X_REQUEST_ID="bad id with spaces!")
    assert invalid.headers["X-Request-ID"] != "bad id with spaces!"
    assert len(invalid.headers["X-Request-ID"]) == 36

    settings_overrides = _make_dist(tmp_path)
    with override_settings(**settings_overrides):
        spa = client.get("/projects/proj-1/audit/")
    assert spa.status_code == 200
    assert spa.headers["X-Content-Type-Options"] == "nosniff"
    assert spa.headers["Referrer-Policy"] == "same-origin"
    assert spa.headers["Cache-Control"] == "no-store"
    assert "Content-Security-Policy" in spa.headers


@pytest.mark.django_db
def test_s20_security_headers_on_404_413_503_and_static(tmp_path: Path) -> None:
    settings_overrides = _make_dist(tmp_path)
    with override_settings(**settings_overrides):
        client = Client()
        missing = client.get("/does/not/exist/")
        assert missing.status_code == 404
        assert missing.headers["X-Content-Type-Options"] == "nosniff"
        assert missing.headers["Referrer-Policy"] == "same-origin"
        api_missing = client.get("/api/v1/does-not-exist/")
        assert api_missing.status_code == 404
        assert api_missing.headers["X-Content-Type-Options"] == "nosniff"
        assert api_missing.headers["Referrer-Policy"] == "same-origin"
        assert api_missing.headers["Cache-Control"] == "no-store"
        static = client.get("/_next/static/app.js")
        assert static.status_code == 200
        assert b"".join(static.streaming_content) == b"console.log('ok');\n"
        assert static.headers["X-Content-Type-Options"] == "nosniff"
        assert static.headers["Referrer-Policy"] == "same-origin"
        assert "immutable" in static.headers["Cache-Control"].lower()

    with override_settings(MAX_REQUEST_BODY_BYTES=16, **settings_overrides):
        oversize = Client().generic(
            "POST",
            "/api/v1/auth/login/",
            data=b"{}",
            content_type="application/json",
            CONTENT_LENGTH="17",
        )
    assert oversize.status_code == 413
    assert oversize.json()["error"]["code"] == "payload_too_large"
    assert oversize.headers["X-Content-Type-Options"] == "nosniff"
    assert oversize.headers["Referrer-Policy"] == "same-origin"
    assert oversize.headers["Cache-Control"] == "no-store"

    flag = tmp_path / "maintenance"
    flag.write_text("on", encoding="utf-8")
    with override_settings(DATA_DIR=str(tmp_path), **settings_overrides):
        maintenance = Client().get("/projects/")
    assert maintenance.status_code == 503
    assert maintenance.json()["error"]["code"] == "maintenance_mode"
    assert maintenance.headers["X-Content-Type-Options"] == "nosniff"
    assert maintenance.headers["Referrer-Policy"] == "same-origin"
    assert maintenance.headers["Cache-Control"] == "no-store"
    assert maintenance.headers["Retry-After"] == "120"
    assert maintenance.headers["X-Request-ID"]


def test_s20_whitenoise_immutable_static_configuration() -> None:
    from django.conf import settings

    assert settings.STORAGES["staticfiles"]["BACKEND"] == (
        "whitenoise.storage.CompressedStaticFilesStorage"
    )
    assert "whitenoise.middleware.WhiteNoiseMiddleware" in settings.MIDDLEWARE
    assert settings.WHITENOISE_MAX_AGE == 60
    test = settings.WHITENOISE_IMMUTABLE_FILE_TEST
    assert test("/app/frontend-dist/static/_next/static/chunks/a.js", "/_next/static/chunks/a.js")
    assert not test("/app/frontend-dist/static/index.txt", "/index.txt")


@pytest.mark.django_db
def test_phase6_healthz_stays_public_during_maintenance(tmp_path: Path) -> None:
    flag = tmp_path / "maintenance"
    flag.write_text("on", encoding="utf-8")
    with override_settings(DATA_DIR=str(tmp_path)):
        client = Client()
        assert client.get("/healthz").status_code == 200
        assert client.get("/api/v1/health/live").status_code == 200
        assert client.get("/projects/").status_code == 503
