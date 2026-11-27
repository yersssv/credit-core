from conftest import make_payload


def test_login_page_and_redirects(asgi_app):
    from fastapi.testclient import TestClient
    anon = TestClient(asgi_app)
    r = anon.get("/")
    assert r.status_code == 200 and "CreditCore" in r.text
    for path in ("/client", "/client/advisor", "/analyst", "/client/applications/abc"):
        resp = anon.get(path, follow_redirects=False)
        assert resp.status_code == 303 and resp.headers["location"] == "/"


def test_client_pages_render(client):
    for path in ("/client", "/client/advisor", "/client/assistant"):
        assert client.get(path).status_code == 200
    app = client.post("/api/applications", json={"payload": make_payload()}).json()
    page = client.get(f"/client/applications/{app['id']}")
    assert page.status_code == 200 and app["id"] in page.text
    assert client.get("/analyst", follow_redirects=False).status_code == 303


def test_analyst_pages_render(analyst):
    assert analyst.get("/analyst").status_code == 200
    assert analyst.get("/analyst/applications/xyz").status_code == 200
    assert analyst.get("/client", follow_redirects=False).status_code == 303


def test_static_assets_and_health(client):
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/app.css").status_code == 200
    assert client.get("/static/samples/healthy.csv").status_code == 200
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/docs").status_code == 200


def test_logout_clears_session(client):
    assert client.get("/logout", follow_redirects=False).status_code == 303
    assert client.get("/api/applications").status_code == 401
