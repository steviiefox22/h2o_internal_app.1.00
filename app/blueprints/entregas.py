from __future__ import annotations

from datetime import datetime

from flask import Blueprint, flash, make_response, redirect, render_template, request, url_for

from ..auth import login_required
from ..extensions import db
from ..models import Delivery
from ..pdfs import build_table_pdf
from ..utils import DELIVERY_CATEGORIES, compute_delivery_status, format_date_br, format_number, parse_date

bp = Blueprint("entregas", __name__, url_prefix="/entregas")


def _build_query(categoria: str, busca: str = "", status: str = "", responsavel: str = ""):
    query = Delivery.query.filter_by(categoria=categoria)
    if busca:
        like = f"%{busca}%"
        query = query.filter(
            db.or_(
                Delivery.numero_pedido.ilike(like),
                Delivery.cliente.ilike(like),
                Delivery.telefone.ilike(like),
                Delivery.cidade_uf.ilike(like),
                Delivery.produto_descricao.ilike(like),
                Delivery.observacoes.ilike(like),
            )
        )
    if status:
        query = query.filter_by(status=status)
    if responsavel:
        query = query.filter(Delivery.responsavel.ilike(f"%{responsavel}%"))
    return query.order_by(
        db.case(
            (Delivery.status == "Em atraso", 1),
            (Delivery.status == "Agendada", 2),
            (Delivery.status == "Pendente", 3),
            (Delivery.status == "Entregue", 4),
            else_=5,
        ),
        Delivery.data_agendamento.asc().nulls_last(),
        Delivery.id.desc(),
    )


def _resumo(categoria: str):
    rows = Delivery.query.filter_by(categoria=categoria).all()
    return {
        "registros": len(rows),
        "agendadas": sum(1 for r in rows if r.status == "Agendada"),
        "entregues": sum(1 for r in rows if r.status == "Entregue"),
        "atrasadas": sum(1 for r in rows if r.status == "Em atraso"),
        "pendentes": sum(1 for r in rows if r.status == "Pendente"),
    }


def _from_form(categoria: str) -> dict:
    data_agendamento = parse_date(request.form.get("data_agendamento"))
    data_entrega = parse_date(request.form.get("data_entrega"))
    data_pagamento = parse_date(request.form.get("data_pagamento"))
    status = compute_delivery_status(data_agendamento, data_entrega)
    quantidade_raw = (request.form.get("quantidade") or "").strip()

    return {
        "categoria": categoria,
        "numero_pedido": (request.form.get("numero_pedido") or "").strip() or None,
        "cliente": (request.form.get("cliente") or "").strip() or None,
        "telefone": (request.form.get("telefone") or "").strip() or None,
        "cidade_uf": (request.form.get("cidade_uf") or "").strip() or None,
        "produto_descricao": (request.form.get("produto_descricao") or "").strip() or None,
        "quantidade": float(quantidade_raw.replace(",", ".")) if quantidade_raw else None,
        "data_agendamento": data_agendamento,
        "data_entrega": data_entrega,
        "data_pagamento": data_pagamento,
        "status": status,
        "responsavel": (request.form.get("responsavel") or "").strip() or None,
        "observacoes": (request.form.get("observacoes") or "").strip() or None,
    }


@bp.route("/")
@login_required
def index():
    resumo = {categoria: _resumo(categoria) for categoria in DELIVERY_CATEGORIES}
    ultimas = Delivery.query.order_by(Delivery.created_at.desc()).limit(8).all()
    return render_template("entregas/dashboard.html", resumo=resumo, ultimas=ultimas, format_date=format_date_br)


@bp.route("/<categoria>")
@login_required
def listar(categoria: str):
    categoria = categoria.upper()
    if categoria not in DELIVERY_CATEGORIES:
        return redirect(url_for("entregas.index"))

    busca = (request.args.get("busca") or "").strip()
    status = (request.args.get("status") or "").strip()
    responsavel = (request.args.get("responsavel") or "").strip()
    entregas = _build_query(categoria, busca, status, responsavel).all()
    return render_template(
        "entregas/lista.html",
        categoria=categoria,
        entregas=entregas,
        busca=busca,
        filtro_status=status,
        filtro_responsavel=responsavel,
        format_date=format_date_br,
        format_number=format_number,
    )


@bp.route("/nova/<categoria>", methods=["GET", "POST"])
@login_required
def nova(categoria: str):
    categoria = categoria.upper()
    if categoria not in DELIVERY_CATEGORIES:
        return redirect(url_for("entregas.index"))

    if request.method == "POST":
        delivery = Delivery(**_from_form(categoria))
        db.session.add(delivery)
        db.session.commit()
        flash("Entrega cadastrada com sucesso.", "success")
        return redirect(url_for("entregas.listar", categoria=categoria))

    entrega = {"categoria": categoria}
    return render_template("entregas/form.html", modo="nova", entrega=entrega, categoria=categoria)


@bp.route("/editar/<int:entrega_id>", methods=["GET", "POST"])
@login_required
def editar(entrega_id: int):
    entrega = Delivery.query.get_or_404(entrega_id)

    if request.method == "POST":
        data = _from_form(entrega.categoria)
        for key, value in data.items():
            setattr(entrega, key, value)
        db.session.commit()
        flash("Entrega atualizada com sucesso.", "success")
        return redirect(url_for("entregas.listar", categoria=entrega.categoria))

    return render_template("entregas/form.html", modo="editar", entrega=entrega, categoria=entrega.categoria)


@bp.route("/excluir/<int:entrega_id>", methods=["POST"])
@login_required
def excluir(entrega_id: int):
    entrega = Delivery.query.get_or_404(entrega_id)
    categoria = entrega.categoria
    db.session.delete(entrega)
    db.session.commit()
    flash("Entrega excluída com sucesso.", "success")
    return redirect(url_for("entregas.listar", categoria=categoria))


@bp.route("/recalcular-status")
@login_required
def recalcular_status():
    rows = Delivery.query.all()
    for row in rows:
        row.status = compute_delivery_status(row.data_agendamento, row.data_entrega)
    db.session.commit()
    flash("Status recalculados com sucesso.", "success")
    return redirect(url_for("entregas.index"))


@bp.route("/relatorio/pdf/<categoria>")
@login_required
def relatorio_pdf_categoria(categoria: str):
    categoria = categoria.upper()
    if categoria not in DELIVERY_CATEGORIES:
        return redirect(url_for("entregas.index"))

    busca = (request.args.get("busca") or "").strip()
    status = (request.args.get("status") or "").strip()
    responsavel = (request.args.get("responsavel") or "").strip()
    entregas = _build_query(categoria, busca, status, responsavel).all()

    headers = ["Pedido", "Cliente", "Telefone", "Cidade/UF", "Produto", "Qtd.", "Agendamento", "Entrega", "Pagamento", "Status", "Responsável", "Observações"]
    rows = [
        [
            e.numero_pedido or "",
            e.cliente or "",
            e.telefone or "",
            e.cidade_uf or "",
            e.produto_descricao or "",
            str(e.quantidade or ""),
            format_date_br(e.data_agendamento),
            format_date_br(e.data_entrega),
            format_date_br(e.data_pagamento),
            e.status,
            e.responsavel or "",
            e.observacoes or "",
        ]
        for e in entregas
    ]
    pdf = build_table_pdf(
        title=f"Relatório de Entregas - {'H2O Irrigação' if categoria == 'H2O' else 'Atacado'}",
        subtitle=f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}",
        headers=headers,
        rows=rows,
        footer="H2O Irrigação - Controle de Entregas",
        landscape_mode=True,
    )
    response = make_response(pdf)
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = f"attachment; filename=relatorio_entregas_{categoria.lower()}.pdf"
    return response


@bp.route("/relatorio/pdf-geral")
@login_required
def relatorio_pdf_geral():
    entregas = Delivery.query.order_by(Delivery.categoria.asc(), Delivery.status.asc(), Delivery.id.desc()).all()
    headers = ["Categoria", "Pedido", "Cliente", "Cidade/UF", "Produto", "Qtd.", "Agendamento", "Entrega", "Pagamento", "Status", "Responsável", "Observações"]
    rows = [
        [
            e.categoria,
            e.numero_pedido or "",
            e.cliente or "",
            e.cidade_uf or "",
            e.produto_descricao or "",
            str(e.quantidade or ""),
            format_date_br(e.data_agendamento),
            format_date_br(e.data_entrega),
            format_date_br(e.data_pagamento),
            e.status,
            e.responsavel or "",
            e.observacoes or "",
        ]
        for e in entregas
    ]
    pdf = build_table_pdf(
        title="Relatório Geral de Entregas",
        subtitle=f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}",
        headers=headers,
        rows=rows,
        footer="H2O Irrigação - Controle de Entregas",
        landscape_mode=True,
    )
    response = make_response(pdf)
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = "attachment; filename=relatorio_geral_entregas.pdf"
    return response
