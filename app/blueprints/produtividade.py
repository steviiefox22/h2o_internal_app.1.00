from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from flask import Blueprint, flash, redirect, render_template, request, url_for, make_response

from ..auth import login_required
from ..extensions import db
from ..models import ProductivityRecord
from ..pdfs import build_table_pdf
from ..utils import PRODUCTIVITY_STATUS_OPTIONS, PROJECTISTS, client_label, format_br_money, format_date_br, parse_date, parse_br_money, parse_decimal_number

bp = Blueprint("produtividade", __name__, url_prefix="/produtividade")


def _read_filters() -> dict[str, str]:
    return {
        "projectist": (request.args.get("projectist") or "").strip(),
        "status": (request.args.get("status") or "").strip(),
        "search": (request.args.get("search") or "").strip(),
        "contact_from": (request.args.get("contact_from") or "").strip(),
        "contact_to": (request.args.get("contact_to") or "").strip(),
        "payment_from": (request.args.get("payment_from") or "").strip(),
        "payment_to": (request.args.get("payment_to") or "").strip(),
    }


def _query_filtered(filters: dict[str, str]):
    query = ProductivityRecord.query

    if filters["projectist"] in PROJECTISTS:
        query = query.filter_by(projectist=filters["projectist"])
    if filters["status"] in PRODUCTIVITY_STATUS_OPTIONS:
        query = query.filter_by(status=filters["status"])
    if filters["search"]:
        like = f"%{filters['search']}%"
        query = query.filter(
            db.or_(
                ProductivityRecord.client_name.ilike(like),
                ProductivityRecord.city.ilike(like),
                ProductivityRecord.state.ilike(like),
                ProductivityRecord.status.ilike(like),
                ProductivityRecord.observation.ilike(like),
            )
        )
    if filters["contact_from"]:
        dt = parse_date(filters["contact_from"])
        if dt:
            query = query.filter(ProductivityRecord.first_contact_date >= dt)
    if filters["contact_to"]:
        dt = parse_date(filters["contact_to"])
        if dt:
            query = query.filter(ProductivityRecord.first_contact_date <= dt)
    if filters["payment_from"]:
        dt = parse_date(filters["payment_from"])
        if dt:
            query = query.filter(ProductivityRecord.payment_date >= dt)
    if filters["payment_to"]:
        dt = parse_date(filters["payment_to"])
        if dt:
            query = query.filter(ProductivityRecord.payment_date <= dt)

    return query.order_by(ProductivityRecord.projectist.asc(), ProductivityRecord.city.asc(), ProductivityRecord.client_name.asc())


def _summary(records: list[ProductivityRecord]) -> list[dict]:
    grouped = defaultdict(lambda: {
        "projectist": "",
        "total_clientes": 0,
        "area_total": 0.0,
        "projetos_prontos": 0,
        "apresentados": 0,
        "em_negociacao": 0,
        "fechados": 0,
        "perdidos": 0,
        "valor_recebido": 0.0,
    })
    for record in records:
        item = grouped[record.projectist]
        item["projectist"] = record.projectist
        item["total_clientes"] += 1
        item["area_total"] += float(record.area_ha or 0)
        item["valor_recebido"] += float(record.amount_paid or 0)
        if record.project_ready_date:
            item["projetos_prontos"] += 1
        if record.presentation_date:
            item["apresentados"] += 1
        if record.status == "Em negociação":
            item["em_negociacao"] += 1
        if record.status == "Fechado":
            item["fechados"] += 1
        if record.status == "Perdido":
            item["perdidos"] += 1
    return [grouped[name] for name in PROJECTISTS if name in grouped]


def _filter_badges(filters: dict[str, str]) -> list[str]:
    labels: list[str] = []
    if filters["projectist"]:
        labels.append(f"Projetista: {filters['projectist']}")
    if filters["status"]:
        labels.append(f"Status: {filters['status']}")
    if filters["search"]:
        labels.append(f"Busca: {filters['search']}")
    if filters["contact_from"]:
        labels.append(f"1º contato de: {format_date_br(parse_date(filters['contact_from']))}")
    if filters["contact_to"]:
        labels.append(f"1º contato até: {format_date_br(parse_date(filters['contact_to']))}")
    if filters["payment_from"]:
        labels.append(f"Pagamento de: {format_date_br(parse_date(filters['payment_from']))}")
    if filters["payment_to"]:
        labels.append(f"Pagamento até: {format_date_br(parse_date(filters['payment_to']))}")
    return labels


def _empty_record() -> dict[str, object]:
    return {
        "projectist": PROJECTISTS[0],
        "client_name": "",
        "city": "",
        "state": "ES",
        "first_contact_date": None,
        "area_ha": None,
        "project_ready_date": None,
        "presentation_date": None,
        "status": PRODUCTIVITY_STATUS_OPTIONS[0],
        "amount_paid": None,
        "payment_date": None,
        "observation": "",
    }


@bp.route("/")
@login_required
def index():
    filters = _read_filters()
    records = _query_filtered(filters).all()
    summary = _summary(records)
    totals = {
        "clientes": sum(row["total_clientes"] for row in summary),
        "area": sum(row["area_total"] for row in summary),
        "negociacao": sum(row["em_negociacao"] for row in summary),
        "fechados": sum(row["fechados"] for row in summary),
        "recebido": sum(row["valor_recebido"] for row in summary),
    }
    return render_template(
        "produtividade/index.html",
        records=records,
        summary=summary,
        totals=totals,
        projectists=PROJECTISTS,
        statuses=PRODUCTIVITY_STATUS_OPTIONS,
        filters=filters,
        filter_labels=_filter_badges(filters),
        format_br_money=format_br_money,
        format_date_br=format_date_br,
        client_label=client_label,
    )



def _read_form() -> dict:
    area_raw = (request.form.get("area_ha") or "").strip()
    return {
        "projectist": (request.form.get("projectist") or "").strip(),
        "client_name": (request.form.get("client_name") or "").strip(),
        "city": (request.form.get("city") or "").strip(),
        "state": (request.form.get("state") or "").strip().upper(),
        "first_contact_date": parse_date(request.form.get("first_contact_date")),
        "area_ha": parse_decimal_number(area_raw),
        "project_ready_date": parse_date(request.form.get("project_ready_date")),
        "presentation_date": parse_date(request.form.get("presentation_date")),
        "status": (request.form.get("status") or "").strip(),
        "amount_paid": parse_br_money(request.form.get("amount_paid")),
        "payment_date": parse_date(request.form.get("payment_date")),
        "observation": (request.form.get("observation") or "").strip(),
    }


def _validate_form(data: dict) -> list[str]:
    errors: list[str] = []
    if data["projectist"] not in PROJECTISTS:
        errors.append("Projetista inválido.")
    if not data["client_name"]:
        errors.append("Informe o nome do cliente.")
    if not data["city"]:
        errors.append("Informe a cidade.")
    if len(data["state"]) != 2:
        errors.append("Informe a UF com 2 letras.")
    if data["status"] not in PRODUCTIVITY_STATUS_OPTIONS:
        errors.append("Status inválido.")
    if data["payment_date"] and data["status"] != "Fechado":
        errors.append("A data de pagamento só deve ser usada para projeto fechado.")
    return errors


@bp.route("/novo", methods=["GET", "POST"], endpoint="create_record")
@login_required
def create_record():
    if request.method == "POST":
        data = _read_form()
        errors = _validate_form(data)
        if errors:
            for error in errors:
                flash(error, "error")
            return render_template(
                "produtividade/form.html",
                record=data,
                projectists=PROJECTISTS,
                statuses=PRODUCTIVITY_STATUS_OPTIONS,
                is_edit=False,
            )

        record = ProductivityRecord(**data)
        db.session.add(record)
        db.session.commit()
        flash("Registro cadastrado com sucesso.", "success")
        return redirect(url_for("produtividade.index"))

    return render_template(
        "produtividade/form.html",
        record=_empty_record(),
        projectists=PROJECTISTS,
        statuses=PRODUCTIVITY_STATUS_OPTIONS,
        is_edit=False,
    )


@bp.route("/editar/<int:record_id>", methods=["GET", "POST"], endpoint="edit_record")
@login_required
def edit_record(record_id: int):
    record = ProductivityRecord.query.get_or_404(record_id)
    if request.method == "POST":
        data = _read_form()
        errors = _validate_form(data)
        if errors:
            for error in errors:
                flash(error, "error")
            data["id"] = record_id
            return render_template("produtividade/form.html", record=data, projectists=PROJECTISTS, statuses=PRODUCTIVITY_STATUS_OPTIONS, is_edit=True)

        for key, value in data.items():
            setattr(record, key, value)
        db.session.commit()
        flash("Registro atualizado com sucesso.", "success")
        return redirect(url_for("produtividade.index"))

    return render_template("produtividade/form.html", record=record, projectists=PROJECTISTS, statuses=PRODUCTIVITY_STATUS_OPTIONS, is_edit=True)


@bp.route("/excluir/<int:record_id>", methods=["POST"], endpoint="delete_record")
@login_required
def delete_record(record_id: int):
    record = ProductivityRecord.query.get_or_404(record_id)
    db.session.delete(record)
    db.session.commit()
    flash("Registro excluído com sucesso.", "success")
    return redirect(url_for("produtividade.index"))


@bp.route("/relatorio/pdf")
@login_required
def report_pdf():
    filters = _read_filters()
    scope = (request.args.get("scope") or "filtrado").strip()
    projectist_override = (request.args.get("projectist_pdf") or "").strip()

    if scope == "todos":
        filters["projectist"] = ""
    elif projectist_override in PROJECTISTS:
        filters["projectist"] = projectist_override

    records = _query_filtered(filters).all()
    headers = ["Projetista", "Cliente", "Cidade/UF", "1º contato", "Área (ha)", "Projeto pronto", "Apresentação", "Status", "Valor pago", "Pagamento", "Observação"]
    rows = [
        [
            r.projectist,
            r.client_name,
            f"{r.city}/{r.state}",
            format_date_br(r.first_contact_date),
            f"{(r.area_ha or 0):.2f}".replace(".", ",") if r.area_ha is not None else "",
            format_date_br(r.project_ready_date),
            format_date_br(r.presentation_date),
            r.status,
            f"R$ {format_br_money(r.amount_paid)}" if r.amount_paid not in (None, 0, 0.0) else "",
            format_date_br(r.payment_date),
            r.observation or "",
        ]
        for r in records
    ]
    title = "Relatório de Produtividade dos Projetistas"
    if projectist_override in PROJECTISTS:
        title = f"Relatório individual - {projectist_override}"
    elif scope == "todos":
        title = "Relatório consolidado - todos os projetistas"

    pdf_bytes = build_table_pdf(
        title=title,
        subtitle=f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}",
        headers=headers,
        rows=rows,
        footer="H2O Irrigação - Produtividade",
        landscape_mode=True,
    )
    response = make_response(pdf_bytes)
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = "inline; filename=produtividade.pdf"
    return response


# aliases para compatibilidade com versões anteriores do projeto
bp.add_url_rule("/novo", view_func=create_record, methods=["GET", "POST"], endpoint="create")
bp.add_url_rule("/editar/<int:record_id>", view_func=edit_record, methods=["GET", "POST"], endpoint="edit")
bp.add_url_rule("/excluir/<int:record_id>", view_func=delete_record, methods=["POST"], endpoint="delete")
