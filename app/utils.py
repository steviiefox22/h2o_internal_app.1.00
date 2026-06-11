from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any

from flask import current_app


PROJECTISTS = ["Jesse", "Leonardo", "Rafael", "Negativo"]
PRODUCTIVITY_STATUS_OPTIONS = [
    "Perdido",
    "Levantamento",
    "Em desenvolvimento",
    "Projeto pronto",
    "Apresentado",
    "Em negociação",
    "Fechado",
    "Financiamento",
    "Pausado",
    "Aguardando Pagamento",
    "Aguardando Desenvolvimento",
]
ASSISTANCE_STATUS_OPTIONS = [
    "Solicitado",
    "Contato realizado",
    "Agendado",
    "Em atendimento",
    "Concluído",
    "Atrasado",
]
ASSISTANCE_RESPONSAVEIS_PADRAO = [
    "Rodrigo Jessé",
    "Maria Eduarda",
    "Vanderson",
    "Equipe Externa 01",
]
PROBLEM_OPTIONS = [
    "Sem problema",
    "Falta de material",
    "Erro de projeto",
    "Dificuldade no terreno",
    "Problema elétrico",
    "Problema hidráulico",
    "Atraso de terceiros",
    "Cliente solicitou alteração",
]
SATISFACTION_OPTIONS = [
    "Muito satisfeito",
    "Satisfeito",
    "Regular",
    "Insatisfeito",
    "Não avaliado",
]
DELIVERY_CATEGORIES = ["H2O", "ATACADO"]


def normalize_text(value: Any) -> str:
    return " ".join(str(value or "").strip().split())


def parse_br_money(value: str | None) -> float | None:
    raw = normalize_text(value)
    if not raw:
        return None
    raw = raw.replace("R$", "").replace(" ", "")
    if "," in raw and "." in raw:
        raw = raw.replace(".", "").replace(",", ".")
    else:
        raw = raw.replace(",", ".")
    return float(raw)


def parse_decimal_number(value: str | None) -> float | None:
    raw = normalize_text(value)
    if not raw:
        return None
    raw = raw.replace(" ", "")
    if "," in raw and "." in raw:
        if raw.rfind(",") > raw.rfind("."):
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "," in raw:
        raw = raw.replace(",", ".")
    return float(raw)


def format_br_money(value: Any) -> str:
    if value in (None, ""):
        return ""
    return f"{float(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def parse_date(value: Any) -> date | None:
    if value in (None, "", "None"):
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()

    text = str(value).strip()
    if not text:
        return None

    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d%m%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_datetime(value: Any) -> datetime | None:
    if value in (None, "", "None"):
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())

    text = str(value).strip()
    if not text:
        return None

    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def format_date_br(value: date | datetime | None) -> str:
    if not value:
        return ""
    if isinstance(value, datetime):
        value = value.date()
    return value.strftime("%d/%m/%Y")


def format_datetime_br(value: datetime | None) -> str:
    if not value:
        return ""
    return value.strftime("%d/%m/%Y %H:%M")


def parse_time_like(value: Any) -> str:
    if value in (None, ""):
        return ""
    if isinstance(value, datetime):
        return value.strftime("%H:%M")
    text = str(value).strip()
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(text, fmt).strftime("%H:%M")
        except ValueError:
            continue
    return text


def logo_path() -> str | None:
    path = Path(current_app.config["H2O_LOGO_PATH"])
    return str(path) if path.exists() else None


def compute_delivery_status(data_agendamento: date | None, data_entrega: date | None) -> str:
    if data_entrega:
        return "Entregue"
    if data_agendamento:
        if data_agendamento < date.today():
            return "Em atraso"
        return "Agendada"
    return "Pendente"


def assistance_status_visual(status: str, data_agendada: date | None) -> str:
    if status == "Concluído":
        return status
    if data_agendada and data_agendada < date.today():
        return "Atrasado"
    return status



def client_label(record: Any) -> str:
    city = getattr(record, "city", None) if not isinstance(record, dict) else record.get("city")
    state = getattr(record, "state", None) if not isinstance(record, dict) else record.get("state")
    client_name = getattr(record, "client_name", None) if not isinstance(record, dict) else record.get("client_name")
    city = city or ""
    state = state or ""
    client_name = client_name or ""
    prefix = f"{city}/{state}".strip("/")
    return f"{prefix} - {client_name}" if prefix else client_name


def format_number(value: Any) -> str:
    if value in (None, ""):
        return ""
    try:
        number = float(value)
        if number.is_integer():
            return str(int(number))
        return f"{number:.2f}".replace(".", ",")
    except (TypeError, ValueError):
        return str(value)
