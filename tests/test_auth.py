from datetime import UTC, datetime, timedelta

from app.core import clock
from app.security import passwords, service
from tests.conftest import TEST_PASSWORD, csrf_from, login


def test_password_hash_is_argon2id_and_verifies():
    h = passwords.hash_password("a sufficiently long one")
    assert h.startswith("$argon2id$")
    assert passwords.verify_password(h, "a sufficiently long one")
    assert not passwords.verify_password(h, "wrong password!!")
    assert not passwords.verify_password(None, "anything at all")


def test_short_password_rejected():
    import pytest

    with pytest.raises(ValueError):
        passwords.hash_password("short")


def test_pages_require_login(client):
    r = client.get("/account", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login?next=/account"


def test_htmx_request_gets_hx_redirect(client):
    r = client.get("/account", headers={"HX-Request": "true"}, follow_redirects=False)
    assert r.status_code == 401
    assert r.headers["hx-redirect"].startswith("/login")


def test_login_success_sets_hardened_cookie(client, user):
    r = login(client)
    assert r.status_code == 303
    cookie = r.headers["set-cookie"]
    assert "__Host-kaizen_session=" in cookie
    assert "HttpOnly" in cookie
    assert "Secure" in cookie
    assert "SameSite=lax" in cookie.replace("Lax", "lax")
    assert client.get("/account").status_code == 200


def test_login_wrong_password(client, user):
    r = login(client, password="not the password")
    assert r.status_code == 401
    assert "Wrong username or password" in r.text


def test_login_requires_csrf(client, user):
    client.get("/login")
    r = client.post("/login", data={"username": "operator", "password": TEST_PASSWORD})
    assert r.status_code == 403


def test_login_throttled_after_repeated_failures(client, user):
    from app.security.routes import throttle

    throttle._by_client.clear()
    throttle._global.clear()
    for _ in range(5):
        assert login(client, password="nope nope nope").status_code == 401
    r = login(client)  # even the right password is refused while locked out
    assert r.status_code == 429
    throttle._by_client.clear()
    throttle._global.clear()


def test_open_redirect_blocked(client, user):
    page = client.get("/login")
    r = client.post(
        "/login",
        data={
            "username": "operator",
            "password": TEST_PASSWORD,
            "csrf_token": csrf_from(page.text),
            "next": "//evil.example.com",
        },
        follow_redirects=False,
    )
    assert r.headers["location"] == "/"


def test_post_without_csrf_rejected(auth_client):
    r = auth_client.post("/logout")
    assert r.status_code == 403


def test_cross_origin_post_rejected(auth_client, csrf):
    r = auth_client.post(
        "/logout", data={"csrf_token": csrf}, headers={"origin": "https://evil.example.com"}
    )
    assert r.status_code == 403


def test_logout_revokes_session(auth_client, csrf):
    r = auth_client.post("/logout", data={"csrf_token": csrf}, follow_redirects=False)
    assert r.status_code == 303
    assert auth_client.get("/account", follow_redirects=False).status_code == 303


def test_session_token_not_stored_in_plaintext(auth_client, session):
    from sqlmodel import select

    from app.security.models import AuthSession

    token = next(v for k, v in auth_client.cookies.items() if "kaizen_session" in k)
    rows = session.exec(select(AuthSession)).all()
    assert rows
    assert all(r.token_hash != token for r in rows)


def test_session_expires_after_idle_period(session, user):
    start = datetime(2026, 1, 1, tzinfo=UTC)
    clock.freeze(start)
    token, _ = service.create_session(session, user, idle_days=30, absolute_days=90)
    assert service.resolve_session(session, token, idle_days=30, absolute_days=90)
    clock.freeze(start + timedelta(days=31))
    assert service.resolve_session(session, token, idle_days=30, absolute_days=90) is None


def test_session_absolute_expiry(session, user):
    start = datetime(2026, 1, 1, tzinfo=UTC)
    clock.freeze(start)
    token, _ = service.create_session(session, user, idle_days=30, absolute_days=40)
    for day in (20, 39):
        clock.freeze(start + timedelta(days=day))
        assert service.resolve_session(session, token, idle_days=30, absolute_days=40)
    clock.freeze(start + timedelta(days=41))
    assert service.resolve_session(session, token, idle_days=30, absolute_days=40) is None


def test_password_change_signs_out_everywhere(session, user):
    token, _ = service.create_session(session, user, idle_days=30, absolute_days=90)
    service.set_password(session, "operator", "a brand new passphrase")
    assert service.resolve_session(session, token, idle_days=30, absolute_days=90) is None


def test_revoke_other_device(auth_client, csrf, session, user):
    service.create_session(session, user, idle_days=30, absolute_days=90, label="wall")
    page = auth_client.get("/account")
    assert "wall" in page.text
    from sqlmodel import select

    from app.security.models import AuthSession

    wall_id = session.exec(select(AuthSession.id).where(AuthSession.label == "wall")).one()
    r = auth_client.post(
        f"/account/sessions/{wall_id}/revoke", data={"csrf_token": csrf}, follow_redirects=False
    )
    assert r.status_code == 303
    session.expunge_all()
    assert session.get(AuthSession, wall_id) is None


def test_rotating_secret_key_signs_everyone_out(app, session, user):
    token, _ = service.create_session(session, user, idle_days=30, absolute_days=90)
    assert service.resolve_session(session, token, idle_days=30, absolute_days=90)
    service.configure("a-completely-different-secret-key-value-123")
    try:
        assert service.resolve_session(session, token, idle_days=30, absolute_days=90) is None
    finally:
        service.configure(app.state.settings.secret_key.get_secret_value())
