import itertools
import os

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://alento_app:app@localhost:5433/alento_test")
os.environ.setdefault("DATABASE_OWNER_URL", "postgresql+psycopg://alento_owner:owner@localhost:5433/alento_test")
os.environ["ENVIRONMENT"] = "test"
os.environ["SMTP_HOST"] = ""

import httpx  # noqa: E402
import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.main import app  # noqa: E402
from app.services import http  # noqa: E402

counter = itertools.count(1)
PASSWORD = "senha-forte-123"
ALL_DAY = {str(d): [["00:00", "23:59"]] for d in range(7)}


@pytest.fixture(scope="session", autouse=True)
def database():
    config = Config("alembic.ini")
    engine = create_engine(settings.database_owner_url)
    assert engine.url.database.endswith("_test"), "os testes apagam o banco: use um banco terminado em _test"
    with engine.begin() as db:
        db.execute(text("drop schema public cascade"))
        db.execute(text("create schema public"))
    engine.dispose()
    command.upgrade(config, "head")


@pytest.fixture(autouse=True)
def clean_limits(database):
    engine = create_engine(settings.database_owner_url)
    with engine.begin() as db:
        db.execute(text("delete from rate_limits"))
    engine.dispose()


class Api:
    """Cliente autenticado com atalhos; falha alto se o status não for o esperado."""

    def __init__(self):
        self.http = TestClient(app, headers={"X-Requested-With": "alento"})

    def call(self, method, path, expect=200, **kwargs):
        res = self.http.request(method, f"/api{path}", **kwargs)
        assert res.status_code == expect, f"{method} {path}: {res.status_code} {res.text}"
        return res.json() if "json" in res.headers.get("content-type", "") else res

    def get(self, path, expect=200, **params):
        return self.call("GET", path, expect, params=params)

    def post(self, path, body=None, expect=200):
        return self.call("POST", path, expect, json=body or {})

    def put(self, path, body, expect=200):
        return self.call("PUT", path, expect, json=body)

    def delete(self, path, expect=200):
        return self.call("DELETE", path, expect)

    def login(self, email, password=PASSWORD, **extra):
        self.post("/auth/login", {"email": email, "password": password, **extra})
        self.me = self.get("/auth/me")
        return self


def accept_invite(link: str) -> None:
    Api().post("/auth/reset", {"token": link.split("#")[1], "password": PASSWORD})


@pytest.fixture
def owner():
    return new_clinic()


def new_clinic(plan="clinica", crp="06/12345"):
    api, email = Api(), f"dona{next(counter)}@exemplo.com"
    api.post("/auth/signup", {"clinic_name": "Consultório Teste", "name": "Ana Souza", "email": email, "password": PASSWORD,
                              "plan": plan, "crp": crp, "accept_terms": True}, 201)
    api.me, api.email = api.get("/auth/me"), email
    settings_ = api.get("/clinic")
    settings_.pop("id")
    api.put("/clinic", settings_ | {"working_hours": ALL_DAY})
    return api


def member(owner: Api, role: str, crp=None) -> Api:
    email = f"{role}{next(counter)}@exemplo.com"
    accept_invite(owner.post("/team", {"name": f"Pessoa {role}", "email": email, "role": role, "crp": crp}, 201)["link"])
    api = Api().login(email)
    api.email = email
    return api


def patient(api: Api, prof=None, **extra):
    n = next(counter)
    return api.post("/patients", {"full_name": f"Paciente {n}", "professional_id": prof or api.me["professional_id"], "price_cents": 15000,
                                  "email": f"p{n}@exemplo.com", "whatsapp": f"219{n:08d}", **extra}, 201)["id"]


def book(api: Api, pid, day, start="10:00", expect=201, prof=None, **extra):
    return api.post("/appointments", {"patient_id": pid, "professional_id": prof or api.me["professional_id"], "day": str(day), "start": start,
                                      "duration": 50, "price_cents": 15000, **extra}, expect)


@pytest.fixture
def provider():
    """Simula os provedores externos e guarda as chamadas recebidas."""
    calls, routes = [], []

    def handler(request: httpx.Request):
        calls.append(request)
        for method, fragment, response in routes:
            if request.method == method and fragment in str(request.url):
                return response(request) if callable(response) else httpx.Response(200, json=response)
        return httpx.Response(404, json={})

    http._transport = httpx.MockTransport(handler)
    handler.calls, handler.on = calls, lambda *r: routes.insert(0, r)
    yield handler
    http._transport = None
