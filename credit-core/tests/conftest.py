from fastapi.testclient import TestClient
import pytest
import os
import tempfile
import uuid
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="scp-tests-")
os.environ.update(
    SCP_DATA_DIR=_tmp, SCP_MODEL_DIR=f"{_tmp}/models", SCP_STEP_DELAY="0",
    SCP_TRAIN_ROWS="8000", SCP_SECRET_KEY="test-secret", SCP_DEMO_MODE="true",
)
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("SCP_WEBHOOK_URL", None)


SAMPLES = Path(__file__).resolve(
).parents[1] / "src" / "scp" / "web" / "static" / "samples"


def make_payload(**overrides) -> dict:
    base = dict(
        company_name="ТОО Альфа Трейд", bin_iin="111456789012", legal_form="TOO", sector="retail",
        tax_regime="simplified", owner_age=35, months_in_business=36, avg_monthly_revenue=3_100_000,
        avg_monthly_expenses=1_900_000, existing_monthly_debt_payments=100_000, purpose="inventory",
        requested_amount=3_000_000, term_months=24, has_collateral=False, collateral_value=0,
        consent_data_processing=True, consent_bureau=True,
    )
    base.update(overrides)
    return base


@pytest.fixture(scope="session")
def asgi_app():
    from scp.main import app
    with TestClient(app):
        yield app


def _login(asgi_app, role: str) -> TestClient:
    c = TestClient(asgi_app)
    r = c.post("/login", data={"role": role,
               "name": f"{role}-{uuid.uuid4().hex[:6]}"}, follow_redirects=False)
    assert r.status_code == 303
    return c


@pytest.fixture()
def client(asgi_app):
    return _login(asgi_app, "client")


@pytest.fixture()
def other_client(asgi_app):
    return _login(asgi_app, "client")


@pytest.fixture()
def analyst(asgi_app):
    return _login(asgi_app, "analyst")


@pytest.fixture()
def run_application(client):
    def _run(payload: dict, statement: str | None = None, who: TestClient | None = None) -> dict:
        c = who or client
        app = c.post("/api/applications", json={"payload": payload}).json()
        if statement:
            r = c.post(f"/api/applications/{app['id']}/statement",
                       files={"file": ("s.csv", (SAMPLES / statement).read_bytes(), "text/csv")})
            assert r.status_code == 200, r.text
        r = c.post(f"/api/applications/{app['id']}/submit")
        assert r.status_code == 200, r.text
        return c.get(f"/api/applications/{app['id']}").json()
    return _run
