import uuid
from fastapi.testclient import TestClient
from app.database.session import init_db
from main import app


def test_public_and_protected_pages_when_logged_out():
    init_db()
    with TestClient(app) as client:
        # Public pages are accessible without login
        assert client.get("/").status_code == 200
        assert client.get("/index.html").status_code == 200
        assert client.get("/about.html").status_code == 200
        assert client.get("/login.html").status_code == 200

        # Protected pages redirect (302) to login.html when not logged in
        for page in ("knowledge-base.html", "chat.html", "feedback.html"):
            res = client.get(f"/{page}", follow_redirects=False)
            assert res.status_code == 302
            assert res.headers["location"] == f"/login.html?next={page}"

        # Protected API routes return 401 Unauthorized when not logged in
        assert client.get("/api/v1/knowledge-bases").status_code == 401
        assert client.get("/api/v1/conversations").status_code == 401
        assert client.get("/api/v1/feedback").status_code == 401
        assert client.get("/api/v1/auth/me").status_code == 401


def test_signup_login_session_and_logout_flow():
    init_db()
    username = f"user_{uuid.uuid4().hex[:8]}"
    password = "secret123"

    with TestClient(app) as client:
        # 1. Missing fields -> 400 Bad Request
        bad_res = client.post("/api/v1/auth/signup", json={"username": "", "password": ""})
        assert bad_res.status_code == 400

        # 2. Sign up -> 201 Created
        signup_res = client.post("/api/v1/auth/signup", json={"username": username, "password": password})
        assert signup_res.status_code == 201
        assert signup_res.json()["username"] == username

        # 3. Duplicate username -> 409 Conflict
        dup_res = client.post("/api/v1/auth/signup", json={"username": username, "password": password})
        assert dup_res.status_code == 409

        # 4. Wrong password -> 401 Unauthorized
        wrong_res = client.post("/api/v1/auth/login", json={"username": username, "password": "wrong"})
        assert wrong_res.status_code == 401

        # 5. Valid login -> 200 OK + HttpOnly sessionId cookie
        login_res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
        assert login_res.status_code == 200
        set_cookie = login_res.headers.get("set-cookie", "")
        assert "sessionId=" in set_cookie
        assert "HttpOnly" in set_cookie
        assert "SameSite=lax" in set_cookie
        saved_cookie = client.cookies.get("sessionId")
        assert saved_cookie

        # 6. Authenticated requests succeed
        me_res = client.get("/api/v1/auth/me")
        assert me_res.status_code == 200
        assert me_res.json()["username"] == username
        assert client.get("/knowledge-base.html").status_code == 200
        assert client.get("/chat.html").status_code == 200
        assert client.get("/feedback.html").status_code == 200
        assert client.get("/api/v1/knowledge-bases").status_code == 200

        # 7. Logout destroys server-side session and clears cookie
        logout_res = client.post("/api/v1/auth/logout")
        assert logout_res.status_code == 200

        # 8. Even if old cookie is resent manually, server rejects it with 401
        replay_res = client.get("/api/v1/auth/me", cookies={"sessionId": saved_cookie})
        assert replay_res.status_code == 401
