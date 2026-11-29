def test_healthz(client):
    # public endpoint: no login required
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.text == "ok"


def test_security_headers(client):
    r = client.get("/healthz")
    csp = r.headers["content-security-policy"]
    assert "script-src 'self'" in csp
    assert "unsafe-inline" not in csp
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["x-content-type-options"] == "nosniff"


def test_untrusted_host_rejected(client):
    r = client.get("/healthz", headers={"host": "evil.example.com"})
    assert r.status_code == 400


def test_static_assets_served(client):
    assert client.get("/static/css/app.css").status_code == 200
    assert client.get("/static/vendor/htmx.min.js").status_code == 200


def test_pwa_files_are_public(client):
    m = client.get("/manifest.webmanifest")
    assert m.status_code == 200 and m.json()["display"] == "standalone"
    sw = client.get("/sw.js")
    assert sw.status_code == 200 and sw.headers["service-worker-allowed"] == "/"
    assert client.get("/offline").status_code == 200
    for icon in m.json()["icons"]:
        assert client.get(icon["src"]).status_code == 200, icon["src"]


def test_versioned_static_is_immutable(client):
    r = client.get("/static/css/app.css?v=abc")
    assert "immutable" in r.headers["cache-control"]


def test_api_docs_disabled(client):
    for url in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(url).status_code in (303, 404)


def test_cli_backup(tmp_path, monkeypatch, settings, app):
    from app import cli
    from app.config import get_settings

    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    get_settings.cache_clear()
    dest = tmp_path / "copy.db"
    assert cli.main(["backup", str(dest)]) == 0
    assert dest.exists() and dest.stat().st_size > 0
