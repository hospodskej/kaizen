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
