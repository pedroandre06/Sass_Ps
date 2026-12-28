import re
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator


def digits(value: str | None) -> str:
    return re.sub(r"\D", "", value or "")


def _cpf(value: str | None) -> str | None:
    d = digits(value)
    if not d:
        return None
    if len(d) != 11 or d == d[0] * 11:
        raise ValueError("CPF inválido.")
    for size in (9, 10):
        total = sum(int(d[i]) * (size + 1 - i) for i in range(size))
        if int(d[size]) != total * 10 % 11 % 10:
            raise ValueError("CPF inválido.")
    return d


def _phone(value: str | None) -> str | None:
    """Guarda em formato internacional só com dígitos: 5521999998888."""
    d = digits(value)
    if not d:
        return None
    if len(d) in (10, 11):
        d = "55" + d
    if not 11 <= len(d) <= 15:
        raise ValueError("Telefone inválido. Informe DDD e número.")
    return d


def _url(value: str | None) -> str | None:
    if not value:
        return None
    if not re.match(r"^https?://[^\s]+$", value):
        raise ValueError("Informe um link começando com https://.")
    return value


def _time(value: str) -> str:
    if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", value):
        raise ValueError("Horário inválido.")
    return value


def _blank(value):
    return None if isinstance(value, str) and not value.strip() else value


def _hours(value: dict) -> dict:
    """{"0": [["08:00", "12:00"], ...], ...}; 0 = segunda-feira."""
    clean = {}
    for day, ranges in value.items():
        if day not in set("0123456"):
            raise ValueError("Dia da semana inválido.")
        last = ""
        for item in ranges:
            start, end = _time(item[0]), _time(item[1])
            if start >= end or start < last:
                raise ValueError("Confira os horários: o início precisa vir antes do fim, sem sobreposição.")
            last = end
        clean[day] = list(ranges)
    return clean


Cpf = Annotated[str | None, AfterValidator(_cpf)]
Phone = Annotated[str | None, AfterValidator(_phone)]
Url = Annotated[str | None, AfterValidator(_url)]
Time = Annotated[str, AfterValidator(_time)]
WorkingHours = Annotated[dict[str, list[tuple[str, str]]], AfterValidator(_hours)]
OptEmailInput = BeforeValidator(_blank)
