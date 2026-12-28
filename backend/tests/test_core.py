from datetime import date, datetime, timedelta

import pyotp
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from app.core.config import settings
from app.core.db import SessionLocal, clinic_session
from app.models import Patient
from app.services.scheduling import occurrences

from .conftest import PASSWORD, Api, accept_invite, book, member, new_clinic, patient

TODAY = date.today()
NEXT = TODAY + timedelta(days=7)


# ---------------------------------------------------------------- acesso
def test_signup_login_refresh_logout(owner):
    assert owner.me["plan"]["state"] == "trial"
    owner.http.cookies.delete("alento_at")
    owner.get("/auth/me", 401)
    old = owner.http.cookies.get("alento_rt")
    owner.post("/auth/refresh")
    assert owner.get("/auth/me")["role"] == "admin"
    assert owner.http.cookies.get("alento_rt") != old
    owner.post("/auth/logout")
    owner.get("/auth/me", 401)
    Api().post("/auth/login", {"email": owner.email, "password": "errada-errada1"}, 401)


def test_logout_invalidates_copied_access_token(owner):
    thief = Api()
    thief.http.cookies.set("alento_at", owner.http.cookies.get("alento_at"))
    thief.get("/auth/me")
    owner.post("/auth/logout")
    thief.get("/auth/me", 401)


def test_reused_refresh_token_closes_session(owner):
    stolen = owner.http.cookies.get("alento_rt")
    owner.post("/auth/refresh")
    engine = create_engine(settings.database_owner_url)
    with engine.begin() as db:
        db.execute(text("update refresh_sessions set rotated_at = now() - interval '1 hour'"))
    thief = Api()
    thief.http.cookies.set("alento_rt", stolen)
    thief.post("/auth/refresh", expect=401)
    owner.get("/auth/me", 401)


def test_account_locks_after_failures(owner):
    api = Api()
    for _ in range(8):
        api.post("/auth/login", {"email": owner.email, "password": "senha-errada-1"}, 401)
    api.post("/auth/login", {"email": owner.email, "password": PASSWORD}, 429)


def test_csrf_header_is_required(owner):
    res = owner.http.post("/api/patients", json={}, headers={"X-Requested-With": ""})
    assert res.status_code == 403


def test_two_factor(owner):
    secret = owner.post("/auth/2fa/setup", {"password": PASSWORD})["secret"]
    now = datetime.now().timestamp()
    owner.post("/auth/2fa/enable", {"password": PASSWORD, "code": pyotp.TOTP(secret).at(now)})
    body = {"email": owner.email, "password": PASSWORD}
    assert Api().post("/auth/login", body, 401)["code"] == "code_required"
    # o código usado para ativar não vale de novo
    assert Api().post("/auth/login", body | {"code": pyotp.TOTP(secret).at(now)}, 401)["code"] == "invalid_code"
    Api().post("/auth/login", body | {"code": pyotp.TOTP(secret).at(now + 30)})


def test_password_reset_token_is_single_use(owner):
    staff = owner.post("/team", {"name": "Rita Lima", "email": f"rita{id(owner)}@exemplo.com", "role": "receptionist"}, 201)
    accept_invite(staff["link"])
    Api().post("/auth/reset", {"token": staff["link"].split("#")[1], "password": PASSWORD}, 410)


# ------------------------------------------------- separação entre clínicas
def test_clinics_never_see_each_other(owner):
    pid = patient(owner)
    appt = book(owner, pid, NEXT)["id"]
    other = new_clinic()
    for path in (f"/patients/{pid}", f"/patients/{pid}/overview", f"/appointments/{appt}"):
        other.get(path, 404)
    assert other.get("/patients")["total"] == 0
    other.post(f"/appointments/{appt}/cancel", expect=404)
    mine = patient(other)
    book(other, mine, NEXT, prof=owner.me["professional_id"], expect=404)
    other.put(f"/patients/{mine}", {"full_name": "Troca Indevida", "professional_id": owner.me["professional_id"]}, 404)


def test_row_level_security_blocks_unfiltered_queries(owner):
    patient(owner)
    other = new_clinic()
    with SessionLocal() as db:
        assert db.query(Patient).count() == 0  # sem clínica definida, nada aparece
    with clinic_session(other.me["clinic"]["id"]) as db:
        assert db.query(Patient).count() == 0
        with pytest.raises(DBAPIError, match="row-level security"):
            db.execute(text("insert into notifications (clinic_id, user_id, title) values (:c, :u, 'x')"),
                       {"c": owner.me["clinic"]["id"], "u": owner.me["id"]})


def test_audit_log_cannot_be_changed(owner):
    with clinic_session(owner.me["clinic"]["id"]) as db, pytest.raises(DBAPIError, match="permission denied"):
        db.execute(text("delete from audit_logs"))


# -------------------------------------------------------------- pacientes
def test_sensitive_fields_are_encrypted_and_cpf_is_unique(owner):
    pid = patient(owner, cpf="529.982.247-25", admin_notes="Prefere contato à tarde", address={"city": "Niterói"})
    assert owner.get(f"/patients/{pid}")["cpf"] == "52998224725"
    engine = create_engine(settings.database_owner_url)
    with engine.connect() as db:
        raw = b"".join(bytes(v) for v in db.execute(text("select cpf, admin_notes, address from patients where id = :i"), {"i": pid}).one())
    assert b"52998224725" not in raw and b"tarde" not in raw
    body = {"full_name": "Outra Pessoa", "professional_id": owner.me["professional_id"], "cpf": "52998224725"}
    assert owner.post("/patients", body, 409)["code"] == "cpf_taken"
    assert owner.post("/patients", body | {"cpf": "11111111111"}, 422)["fields"]["cpf"] == "CPF inválido."
    assert owner.get("/patients", search="529.982.247-25")["total"] == 1


def test_search_ignores_accents(owner):
    patient(owner, full_name="João Conceição")
    assert owner.get("/patients", search="joao conceicao")["total"] == 1


def test_roles(owner):
    ana = member(owner, "psychologist", "06/22222")
    bia = member(owner, "psychologist", "06/33333")
    desk = member(owner, "receptionist")
    pid = patient(ana)
    bia.get(f"/patients/{pid}", 404)
    desk.get(f"/patients/{pid}")
    owner.get(f"/patients/{pid}")
    book(desk, pid, NEXT, prof=ana.me["professional_id"])
    book(bia, pid, NEXT, "15:00", expect=404)
    desk.get("/clinic", 403)
    desk.get("/reports", 403, start=str(TODAY), end=str(TODAY))
    assert "finance" not in desk.get("/dashboard")
    assert "received_cents" not in desk.get("/finance/summary", month=str(TODAY))
    bia.post("/team", {"name": "Fulano Tal", "email": "x@x.com", "role": "admin"}, 403)
    assert bia.get("/appointments", start=str(NEXT), end=str(NEXT)) == []


# ----------------------------------------------------------------- agenda
def test_conflicts_and_adjacent_sessions(owner):
    pid = patient(owner)
    book(owner, pid, NEXT, "10:00")
    assert book(owner, pid, NEXT, "10:30", expect=409)["code"] == "schedule_conflict"
    book(owner, pid, NEXT, "10:50")


def test_database_rejects_overlap_even_without_app_check(owner):
    pid = patient(owner)
    book(owner, pid, NEXT)
    with clinic_session(owner.me["clinic"]["id"]) as db, pytest.raises(DBAPIError, match="ex_appointments_overlap"):
        db.execute(text("insert into appointments (clinic_id, patient_id, professional_id, starts_at, ends_at, modality, price_cents) "
                        "select clinic_id, patient_id, professional_id, starts_at, ends_at, modality, price_cents from appointments"))


def test_simultaneous_bookings_only_one_wins(owner):
    from concurrent.futures import ThreadPoolExecutor
    pid = patient(owner)
    body = {"patient_id": pid, "professional_id": owner.me["professional_id"], "day": str(NEXT), "start": "09:00", "price_cents": 1}
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda _: owner.http.post("/api/appointments", json=body).status_code, range(6)))
    assert sorted(codes) == [201] + [409] * 5


def test_recurrence_and_series(owner):
    pid = patient(owner)
    book(owner, pid, NEXT + timedelta(days=14), "10:20")
    made = book(owner, pid, NEXT, recurrence="weekly", count=6, expect=409)
    assert len(made["conflicts"]) == 1
    made = book(owner, pid, NEXT, recurrence="weekly", count=6, skip_conflicts=True)
    assert (made["created"], made["skipped"]) == (5, 1)
    # mover a série uma semana faz cada sessão ocupar o lugar da seguinte
    pid2 = patient(owner)
    series = book(owner, pid2, NEXT, "16:00", recurrence="weekly", count=4)["id"]
    owner.post(f"/appointments/{series}/reschedule", {"day": str(NEXT + timedelta(days=7)), "start": "16:00", "scope": "following"})
    owner.post(f"/appointments/{series}/cancel", {"scope": "following", "reason": "Férias"})
    view = owner.get(f"/patients/{pid2}/overview")
    assert view["sessions"]["canceled"] == 4 and view["finance"]["future_cents"] == 0 and len(view["reschedules"]) == 4


def test_monthly_keeps_weekday():
    days = occurrences(date(2027, 1, 12), "monthly", 13)  # 2ª terça
    assert all(d.weekday() == 1 and 8 <= d.day <= 14 for d in days) and days[-1] == date(2028, 1, 11)
    assert occurrences(date(2027, 1, 29), "monthly", 2)[1] == date(2027, 2, 26)  # 5ª sexta vira a última


def test_working_hours(owner):
    owner.put(f"/professionals/{owner.me['professional_id']}/hours", {"working_hours": {str(NEXT.weekday()): [["08:00", "12:00"]]}})
    pid = patient(owner)
    assert book(owner, pid, NEXT, "11:30", expect=422)["code"] == "outside_hours"
    book(owner, pid, NEXT, "11:30", force_hours=True)


# ------------------------------------------------------------- financeiro
def test_payment_lifecycle(owner):
    pid = patient(owner)
    past = TODAY - timedelta(days=3)
    aid = book(owner, pid, past, "03:00")["id"]
    owner.post(f"/appointments/{aid}/status", {"status": "completed"})
    row = owner.get("/payments", status="overdue")["items"][0]
    assert row["status"] == "overdue" and owner.get("/finance/debtors")[0]["total_cents"] == 15000
    owner.put(f"/payments/{row['id']}", {"status": "refunded", "amount_cents": 15000}, 422)
    owner.put(f"/payments/{row['id']}", {"status": "paid", "amount_cents": 15000}, 422)
    owner.put(f"/payments/{row['id']}", {"status": "paid", "amount_cents": 15000, "method": "pix", "paid_on": str(TODAY)})
    dash = owner.get("/dashboard")
    assert dash["finance"]["month_cents"] == 15000 and dash["finance"]["open"]["due_cents"] == 0
    assert dash["series"][-1]["received_cents"] == 15000 and len(dash["series"]) == 12
    assert owner.get("/finance/debtors") == []
    owner.put(f"/payments/{row['id']}", {"status": "refunded", "amount_cents": 15000})
    assert owner.get("/dashboard")["finance"]["month_cents"] == 0


def test_no_show_charge_follows_clinic_setting(owner):
    pid, past = patient(owner), TODAY - timedelta(days=2)
    a = book(owner, pid, past, "03:00")["id"]
    owner.post(f"/appointments/{a}/status", {"status": "no_show"})
    assert owner.get(f"/appointments/{a}")["payment"]["status"] == "canceled"
    clinic = owner.get("/clinic")
    owner.put("/clinic", clinic | {"charge_no_show": True})
    b = book(owner, pid, past, "05:00")["id"]
    owner.post(f"/appointments/{b}/status", {"status": "no_show"})
    assert owner.get(f"/appointments/{b}")["payment"]["status"] == "pending"
    owner.post(f"/appointments/{book(owner, pid, NEXT)['id']}/status", {"status": "completed"}, 422)


def test_reports_and_exports(owner):
    pid = patient(owner, full_name="=2+5 Fórmula")
    aid = book(owner, pid, TODAY - timedelta(days=1), "03:00")["id"]
    owner.post(f"/appointments/{aid}/status", {"status": "completed"})
    period = {"start": str(TODAY - timedelta(days=40)), "end": str(TODAY)}
    data = owner.get("/reports", **period)
    assert data["sessions"]["completed"] == 1 and data["sessions"]["attendance_rate"] == 100 and data["professionals"][0]["sessions"]["completed"] == 1
    assert owner.get("/reports/export", format="pdf", **period).content[:4] == b"%PDF"
    import io

    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(owner.get("/reports/export", format="xlsx", **period).content))["Pagamentos"]
    assert ws["B2"].value == "=2+5 Fórmula" and ws["B2"].data_type == "s"


# ------------------------------------------------------------- prontuário
def test_records_are_private_to_the_author(owner):
    ana = member(owner, "psychologist", "06/44444")
    bia = member(owner, "psychologist", "06/55555")
    desk = member(owner, "receptionist")
    pid = patient(ana)
    assert ana.get(f"/records/{pid}", 403)["code"] == "records_locked"
    for api in (ana, bia, owner):
        api.post("/records/unlock", {"password": PASSWORD})
    desk.post("/records/unlock", {"password": PASSWORD}, 403)
    entry = ana.post(f"/records/{pid}", {"kind": "evolution", "occurred_on": str(TODAY), "text": "Relato sigiloso da sessão"}, 201)["id"]
    ana.post(f"/records/{pid}", {"kind": "evolution", "occurred_on": str(TODAY), "text": "Protocolo de teste", "restricted": True}, 201)
    owner.get(f"/records/{pid}", 403)  # nem o administrador
    bia.get(f"/records/{pid}", 403)
    bia.get(f"/records/entries/{entry}/versions", 404)
    owner.post(f"/records/entries/{entry}/revisions", {"text": "x"}, 404)

    # transferir o paciente não entrega os registros anteriores
    body = ana.get(f"/patients/{pid}")
    keep = {k: body[k] for k in ("full_name", "price_cents", "frequency", "email", "whatsapp")}
    owner.put(f"/patients/{pid}", keep | {"professional_id": owner.me["professional_id"]})
    seen = owner.get(f"/records/{pid}")
    assert seen["entries"] == [] and seen["hidden"] == 2
    assert len(ana.get(f"/records/{pid}")["entries"]) == 2  # a autora mantém a guarda

    ana.post(f"/records/{pid}/grants", {"grantee_id": bia.me["professional_id"], "reason": "Supervisão do caso", "days": 7}, 201)
    assert len(bia.get(f"/records/{pid}")["entries"]) == 2
    assert [r["relation"] for r in bia.get("/records")] == ["shared"] and ana.get("/records")[0]["relation"] == "former"
    bia.post(f"/records/entries/{entry}/revisions", {"text": "alterado"}, 403)
    ana.delete(f"/records/{pid}/grants/{ana.get(f'/records/{pid}/grants')[0]['id']}")
    bia.get(f"/records/{pid}", 403)

    ana.post(f"/records/entries/{entry}/revisions", {"text": "Relato corrigido"})
    versions = ana.get(f"/records/entries/{entry}/versions")
    assert [v["text"] for v in versions] == ["Relato corrigido", "Relato sigiloso da sessão"]
    assert ana.get(f"/records/{pid}/export").content[:4] == b"%PDF"
    ana.post(f"/records/{pid}/eliminate", {"password": PASSWORD}, 409)
    actions = [a["action"] for a in owner.get("/audit", action="record.")]
    assert {"record.viewed", "record.denied", "record.shared", "record.exported"} <= set(actions)
    engine = create_engine(settings.database_owner_url)
    with engine.connect() as db:
        blobs = [bytes(r[0]) for r in db.execute(text("select content from record_versions"))]
    assert blobs and not any(b"sigiloso" in b for b in blobs)


def test_patient_with_history_cannot_be_deleted(owner):
    pid = patient(owner)
    aid = book(owner, pid, TODAY - timedelta(days=1), "03:00")["id"]
    owner.post(f"/appointments/{aid}/status", {"status": "completed"})
    assert owner.delete(f"/patients/{pid}", 409)["code"] == "retention"
    owner.delete(f"/patients/{patient(owner)}")


# ----------------------------------------------------------------- portal
def test_portal(owner):
    pid, other = patient(owner), patient(owner)
    mine, theirs = book(owner, pid, NEXT)["id"], book(owner, other, NEXT, "14:00")["id"]
    accept_invite(owner.post(f"/patients/{pid}/portal-invite")["link"])
    email = owner.get(f"/patients/{pid}")["email"]
    Api().post("/auth/login", {"email": email, "password": PASSWORD}, 401)  # não entra pela área da equipe
    p = Api().login(email, portal=True)
    assert [a["id"] for a in p.get("/portal/home")["upcoming"]] == [mine]
    p.get("/patients", 403)
    p.get(f"/appointments/{mine}", 403)
    p.get(f"/records/{pid}", 403)
    p.post(f"/portal/appointments/{theirs}/requests", {"kind": "cancel"}, 404)
    p.post(f"/portal/appointments/{mine}/requests", {"kind": "reschedule", "day": str(NEXT), "start": "18:00"}, 201)
    p.post(f"/portal/appointments/{mine}/requests", {"kind": "cancel"}, 409)
    req = owner.get("/change-requests")[0]
    assert any("reagendamento" in n["title"] for n in owner.get("/notifications"))
    owner.post(f"/change-requests/{req['id']}/resolve", {"approve": True, "day": str(NEXT), "start": "18:00"})
    assert "T18:00" in p.get("/portal/home")["upcoming"][0]["starts_at"]
    p.put("/portal/profile", {"phone": "21988887777", "whatsapp": None, "address": {"city": "Rio"}})
    p.post("/portal/consents", {"kind": "whatsapp", "granted": True}, 422)
    p.post("/portal/consents", {"kind": "email", "granted": True})
    assert owner.get(f"/patients/{pid}/consents")[0]["source"] == "portal"
    assert "admin_notes" not in p.get("/portal/export")["cadastro"]


# ------------------------------------------------------------ assinaturas
def test_plan_limits_and_blocking():
    solo = new_clinic("basico")
    solo.get("/reports", 402, start=str(TODAY), end=str(TODAY))
    solo.post("/team", {"name": "Fulana Tal", "email": "nova@x.com", "role": "receptionist"}, 402)
    engine = create_engine(settings.database_owner_url)
    cid = solo.me["clinic"]["id"]
    with engine.begin() as db:
        db.execute(text("insert into patients (clinic_id, professional_id, full_name) select :c, :p, 'P ' || n from generate_series(1, 50) n"),
                   {"c": cid, "p": solo.me["professional_id"]})
    body = {"full_name": "Paciente 51", "professional_id": solo.me["professional_id"]}
    assert solo.post("/patients", body, 402)["code"] == "patient_limit"
    solo.post("/billing/plan", {"plan": "profissional"})
    solo.post("/patients", body, 201)
    solo.post("/billing/plan", {"plan": "basico"}, 422)
    with engine.begin() as db:
        db.execute(text("update subscriptions set trial_ends_at = now() - interval '1 minute' where clinic_id = :c"), {"c": cid})
    assert solo.post("/patients", body | {"full_name": "Paciente 52"}, 402)["code"] == "subscription_blocked"
    assert solo.get("/patients")["total"] == 51  # consulta continua disponível


def test_platform_panel(owner, monkeypatch):
    import sys

    from app import cli
    monkeypatch.setenv("PLATFORM_ADMIN_PASSWORD", PASSWORD)
    monkeypatch.setattr(sys, "argv", ["cli", "create-platform-admin", "--email", "dono@exemplo.com", "--name", "Dono"])
    cli.main()
    boss = Api().login("dono@exemplo.com")
    owner.get("/platform/overview", 403)
    boss.get("/patients", 403)
    cid = owner.me["clinic"]["id"]
    boss.put(f"/platform/clinics/{cid}/subscription", {"plan": "clinica", "status": "active", "until": str(TODAY + timedelta(days=30))})
    assert boss.get("/platform/overview")["mrr_cents"] >= 19900
    boss.put(f"/platform/clinics/{cid}/suspension", {"suspended": True})
    owner.get("/patients", 403)


def test_key_rotation(owner, monkeypatch):
    import base64

    from app.core import crypto
    pid = patient(owner, cpf="52998224725")
    monkeypatch.setattr(settings, "master_keys", f"k2:{base64.b64encode(b'x' * 32).decode()}," + settings.master_keys)
    crypto._master_keys.cache_clear()
    from app.cli import rotate_keys
    rotate_keys(None)
    assert owner.get(f"/patients/{pid}")["cpf"] == "52998224725"
    monkeypatch.setattr(settings, "master_keys", settings.master_keys.split(",")[0])
    crypto._master_keys.cache_clear()
    assert owner.get(f"/patients/{pid}")["cpf"] == "52998224725"
    monkeypatch.undo()
    # volta para a chave original para não afetar os outros testes
    monkeypatch.setattr(settings, "master_keys", settings.master_keys + f",k2:{base64.b64encode(b'x' * 32).decode()}")
    crypto._master_keys.cache_clear()
    rotate_keys(None)
    monkeypatch.undo()
    crypto._master_keys.cache_clear()
    assert owner.get(f"/patients/{pid}")["cpf"] == "52998224725"
