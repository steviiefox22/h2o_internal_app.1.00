from __future__ import annotations

import calendar
from datetime import date, datetime

from flask import Blueprint, flash, make_response, redirect, render_template, request, url_for

from ..auth import login_required
from ..extensions import db
from ..models import Boleto
from ..pdfs import build_table_pdf
from ..utils import format_br_money, format_date_br, parse_br_money, parse_date

bp = Blueprint("boletos", __name__, url_prefix="/boletos")


def _fetch_month(year: int, month: int, fornecedor: str = ""):
    query = Boleto.query.filter(
        Boleto.data_vencimento >= date(year, month, 1),
        Boleto.data_vencimento <= date(year, month, calendar.monthrange(year, month)[1]),
    )
    if fornecedor.strip():
        query = query.filter(Boleto.fornecedor.ilike(f"%{fornecedor.strip()}%"))
    return query.order_by(Boleto.data_vencimento.asc(), Boleto.fornecedor.asc(), Boleto.id.asc()).all()


@bp.route("/")
@login_required
def index():
    today = date.today()
    month = request.args.get("month", type=int) or today.month
    year = request.args.get("year", type=int) or today.year
    fornecedor_filtro = (request.args.get("fornecedor") or "").strip()

    rows = _fetch_month(year, month, fornecedor_filtro)
    resumo = {
        "total_valor": sum(float(r.valor or 0) for r in rows),
        "total_pago": sum(float(r.valor or 0) for r in rows if r.pago),
        "total_aberto": sum(float(r.valor or 0) for r in rows if not r.pago),
        "por_fornecedor": {},
    }
    for r in rows:
        resumo["por_fornecedor"][r.fornecedor] = resumo["por_fornecedor"].get(r.fornecedor, 0.0) + float(r.valor or 0)

    return render_template(
        "boletos/index.html",
        boletos=rows,
        month=month,
        year=year,
        month_name=calendar.month_name[month],
        fornecedor_filtro=fornecedor_filtro,
        total_boletos=len(rows),
        total_valor=resumo["total_valor"],
        total_pago=resumo["total_pago"],
        total_aberto=resumo["total_aberto"],
        resumo_fornecedor=sorted(resumo["por_fornecedor"].items(), key=lambda x: x[0].lower()),
        format_br_money=format_br_money,
        format_date_br=format_date_br,
        today=today,
    )


@bp.route("/novo", methods=["GET", "POST"])
@login_required
def create():
    default_date = request.args.get("date") or date.today().isoformat()

    if request.method == "POST":
        try:
            data_vencimento = parse_date(request.form.get("data_vencimento"))
            fornecedor = (request.form.get("fornecedor") or "").strip()
            numero_nota = (request.form.get("numero_nota") or "").strip()
            valor = parse_br_money(request.form.get("valor"))
            pago = request.form.get("pago") == "1"
            data_pagamento = parse_date(request.form.get("data_pagamento")) if pago else None
            observacao = (request.form.get("observacao") or "").strip() or None

            if not data_vencimento:
                raise ValueError("Informe a data de vencimento.")
            if not fornecedor:
                raise ValueError("Informe o fornecedor.")
            if not numero_nota:
                raise ValueError("Informe o número da nota.")
            if valor is None:
                raise ValueError("Informe o valor do boleto.")

            boleto = Boleto(
                data_vencimento=data_vencimento,
                fornecedor=fornecedor,
                numero_nota=numero_nota,
                valor=valor,
                pago=pago,
                data_pagamento=data_pagamento,
                observacao=observacao,
            )
            db.session.add(boleto)
            db.session.commit()
            flash("Boleto cadastrado com sucesso.", "success")
            return redirect(url_for("boletos.index", month=data_vencimento.month, year=data_vencimento.year))
        except ValueError as exc:
            flash(str(exc), "error")

    boleto = {"data_vencimento": parse_date(default_date), "pago": False}
    return render_template("boletos/form.html", boleto=boleto, heading="Novo boleto", format_br_money=format_br_money)


@bp.route("/editar/<int:boleto_id>", methods=["GET", "POST"])
@login_required
def edit(boleto_id: int):
    boleto = Boleto.query.get_or_404(boleto_id)

    if request.method == "POST":
        try:
            data_vencimento = parse_date(request.form.get("data_vencimento"))
            fornecedor = (request.form.get("fornecedor") or "").strip()
            numero_nota = (request.form.get("numero_nota") or "").strip()
            valor = parse_br_money(request.form.get("valor"))
            pago = request.form.get("pago") == "1"
            data_pagamento = parse_date(request.form.get("data_pagamento")) if pago else None
            observacao = (request.form.get("observacao") or "").strip() or None

            if not data_vencimento:
                raise ValueError("Informe a data de vencimento.")
            if not fornecedor:
                raise ValueError("Informe o fornecedor.")
            if not numero_nota:
                raise ValueError("Informe o número da nota.")
            if valor is None:
                raise ValueError("Informe o valor do boleto.")

            boleto.data_vencimento = data_vencimento
            boleto.fornecedor = fornecedor
            boleto.numero_nota = numero_nota
            boleto.valor = valor
            boleto.pago = pago
            boleto.data_pagamento = data_pagamento
            boleto.observacao = observacao

            db.session.commit()
            flash("Boleto atualizado com sucesso.", "success")
            return redirect(url_for("boletos.index", month=data_vencimento.month, year=data_vencimento.year))
        except ValueError as exc:
            flash(str(exc), "error")

    return render_template("boletos/form.html", boleto=boleto, heading="Editar boleto", format_br_money=format_br_money)


@bp.route("/excluir/<int:boleto_id>", methods=["POST"])
@login_required
def delete(boleto_id: int):
    boleto = Boleto.query.get_or_404(boleto_id)
    month = boleto.data_vencimento.month
    year = boleto.data_vencimento.year
    db.session.delete(boleto)
    db.session.commit()
    flash("Boleto excluído com sucesso.", "success")
    return redirect(url_for("boletos.index", month=month, year=year))


@bp.route("/relatorio/pdf")
@login_required
def monthly_pdf():
    today = date.today()
    month = request.args.get("month", type=int) or today.month
    year = request.args.get("year", type=int) or today.year
    fornecedor_filtro = (request.args.get("fornecedor") or "").strip()
    rows = _fetch_month(year, month, fornecedor_filtro)

    headers = ["Vencimento", "Fornecedor", "Nota", "Valor", "Status", "Data pagamento", "Observação"]
    data = [
        [
            format_date_br(r.data_vencimento),
            r.fornecedor,
            r.numero_nota,
            f"R$ {format_br_money(r.valor)}",
            r.status_legenda,
            format_date_br(r.data_pagamento),
            r.observacao or "",
        ]
        for r in rows
    ]
    pdf_bytes = build_table_pdf(
        title="Relatório Mensal de Boletos a Pagar",
        subtitle=f"Mês/Ano: {month:02d}/{year} | Fornecedor: {fornecedor_filtro or 'Todos'} | Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}",
        headers=headers,
        rows=data,
        footer="H2O Irrigação - Financeiro",
        landscape_mode=False,
    )
    response = make_response(pdf_bytes)
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = f"inline; filename=relatorio_boletos_{year}_{month:02d}.pdf"
    return response
