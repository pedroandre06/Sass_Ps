"""Tarefas administrativas: python -m app.cli <comando>"""
import argparse
import base64
import getpass
import os
import sys

from sqlalchemy import select

from app.core.crypto import unwrap_key, wrap_key
from app.core.db import system_session
from app.core.errors import AppError
from app.core.security import check_password_strength, hash_password
from app.models import Clinic, User


def generate_key(_) -> None:
    print(f"k1:{base64.b64encode(os.urandom(32)).decode()}")


def create_platform_admin(args) -> None:
    password = os.environ.get("PLATFORM_ADMIN_PASSWORD") or getpass.getpass("Senha: ")
    check_password_strength(password)
    with system_session() as db:
        db.add(User(role="platform", name=args.name, email=args.email.lower(), password_hash=hash_password(password)))
        db.commit()
    print("Administrador da plataforma criado.")


def rotate_keys(_) -> None:
    """Recifra as chaves das clínicas com a primeira chave de MASTER_KEYS."""
    with system_session() as db:
        clinics = db.scalars(select(Clinic).with_for_update()).all()
        for clinic in clinics:
            clinic.data_key = wrap_key(unwrap_key(clinic.data_key, clinic.id), clinic.id)
        db.commit()
    print(f"{len(clinics)} clínicas atualizadas. A chave antiga já pode sair de MASTER_KEYS.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(required=True)
    sub.add_parser("generate-key", help="gera uma chave mestra").set_defaults(run=generate_key)
    sub.add_parser("rotate-keys", help="troca a chave mestra").set_defaults(run=rotate_keys)
    admin = sub.add_parser("create-platform-admin", help="cria o acesso ao painel da plataforma")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    admin.set_defaults(run=create_platform_admin)
    args = parser.parse_args()
    try:
        args.run(args)
    except AppError as exc:
        sys.exit(exc.message)


if __name__ == "__main__":
    main()
