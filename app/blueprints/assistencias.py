from __future__ import annotations

from datetime import date, datetime

from flask import Blueprint, flash, make_response, redirect, render_template, request, url_for

from ..auth import login_required
from ..extensions import db
from ..models import Assistance
from ..pdfs import build_table_pdf
from ..utils import ASSISTANCE_RESPONSAVEIS_PADRAO, ASSISTANCE_STATUS_OPTIONS, assistance_status_visual, format_br_money, format_date_br, parse_br_money, parse_date

bp = Blueprint("assistencias", __name__, url_prefix="/assistencias")


def _query_filtered():
    busca = (request.args.get("busca") or "").strip()
    status = (request.args.get("status") or "").strip()
    responsavel = (request.args.get("responsavel") or "").strip()
    data_ini = parse_date(request.args.get("data_ini"))
    data_fim = parse_date(request.args.get("data_fim"))
    ordem = (request.args.get("ordem") or "recentes").strip()

    query = Assistance.query
    if busca:
        like = f"%{busca}%"
        query = query.filter(
            db.or_(
                Assistance.cliente.ilike(like),
                Assistance.telefone.ilike(like),
                Assistance.cidade.ilike(like),
                Assistance.descricao_pedido.ilike(like),
                Assistance.observacoes.ilike(like),
                Assistance.equipamento.ilike(like),
                Assistance.pecas_utilizadas.ilike(like),
            )
        )
    if status:
        query = query.filter_by(status=status)
    if responsavel:
        query = query.filter_by(responsavel=responsavel)
    if data_ini:
        query = query.filter(Assistance.data_solicitacao >= data_ini)
    if data_fim:
        query = query.filter(Assistance.data_solicitacao <= data_fim)

    if ordem == "antigas":
        query = query.order_by(Assistance.data_solicitacao.asc(), Assistance.id.asc())
    else:
        query = query.order_by(Assistance.data_solicitacao.desc(), Assistance.id.desc())

    return query, {
        "busca": busca,
        "status": status,
        "responsavel": responsavel,
        "data_ini": data_ini,
        "data_fim": data_fim,
        "ordem": ordem,
    }


def _from_form() -> dict:
    garantia_raw = (request.form.get("garantia_dias") or "").strip()
    return {
        "cliente": (request.form.get("cliente") or "").strip(),
        "telefone": (request.form.get("telefone") or "").strip() or None,
        "cidade": (request.form.get("cidade") or "").strip() or None,
        "equipamento": (request.form.get("equipamento") or "").strip() or None,
        "data_solicitacao": parse_date(request.form.get("data_solicitacao")),
        "descricao_pedido": (request.form.get("descricao_pedido") or "").strip(),
        "data_contato": parse_date(request.form.get("data_contato")),
        "data_agendada": parse_date(request.form.get("data_agendada")),
        "data_assistencia": parse_date(request.form.get("data_assistencia")),
        "responsavel": (request.form.get("responsavel") or "").strip() or None,
        "status": (request.form.get("status") or "Solicitado").strip(),
        "observacoes": (request.form.get("observacoes") or "").strip() or None,
        "valor_cobrado": parse_br_money(request.form.get("valor_cobrado")),
        "garantia_dias": int(garantia_raw) if garantia_raw.isdigit() else None,
        "pecas_utilizadas": (request.form.get("pecas_utilizadas") or "").strip() or None,
    }


def _validate(data: dict) -> list[str]:
    errors = []
    if not data["cliente"]:
        errors.append("Informe o cliente.")
    if not data["data_solicitacao"]:
        errors.append("Informe a data da solicitação.")
    if not data["descricao_pedido"]:
        errors.append("Informe a descrição do pedido.")
    if data["status"] not in ASSISTANCE_STATUS_OPTIONS:
        errors.append("Status inválido.")
    return errors


@bp.route("/")
@login_required
def index():
    query, filtros = _query_filtered()
    itens = query.all()

    total = Assistance.query.count()
    solicitados = Assistance.query.filter_by(status="Solicitado").count()
    contato = Assistance.query.filter(Assistance.status.in_(["Contato realizado", "Agendado", "Em atendimento"])).count()
    concluidos = Assistance.query.filter_by(status="Concluído").count()
    atrasados = sum(1 for i in Assistance.query.all() if assistance_status_visual(i.status, i.data_agendada) == "Atrasado")
    valores = [float(i.valor_cobrado or 0) for i in Assistance.query.all() if i.valor_cobrado]
    valor_total = sum(valores)
    ticket_medio = (valor_total / len(valores)) if valores else 0

    return render_template(
        "assistencias/index.html",
        itens=itens,
        filtros=filtros,
        total=total,
        solicitados=solicitados,
        contato=contato,
        concluidos=concluidos,
        atrasados=atrasados,
        valor_total=valor_total,
        ticket_medio=ticket_medio,
        status_opcoes=ASSISTANCE_STATUS_OPTIONS,
        responsaveis=ASSISTANCE_RESPONSAVEIS_PADRAO,
        assistance_status_visual=assistance_status_visual,
        format_date_br=format_date_br,
        format_br_money=format_br_money,
    )


@bp.route("/nova", methods=["GET", "POST"])
@login_required
def nova():
    if request.method == "POST":
        data = _from_form()
        errors = _validate(data)
        if errors:
            for error in errors:
                flash(error, "error")
            return render_template("assistencias/form.html", item=data, hoje=date.today(), acao=url_for("assistencias.nova"), responsaveis=ASSISTANCE_RESPONSAVEIS_PADRAO, status_opcoes=ASSISTANCE_STATUS_OPTIONS)

        item = Assistance(**data)
        db.session.add(item)
        db.session.commit()
        flash("Assistência cadastrada com sucesso.", "success")
        return redirect(url_for("assistencias.index"))

    return render_template("assistencias/form.html", item=None, hoje=date.today(), acao=url_for("assistencias.nova"), responsaveis=ASSISTANCE_RESPONSAVEIS_PADRAO, status_opcoes=ASSISTANCE_STATUS_OPTIONS)


@bp.route("/editar/<int:item_id>", methods=["GET", "POST"])
@login_required
def editar(item_id: int):
    item = Assistance.query.get_or_404(item_id)

    if request.method == "POST":
        data = _from_form()
        errors = _validate(data)
        if errors:
            for error in errors:
                flash(error, "error")
            data["id"] = item_id
            return render_template("assistencias/form.html", item=data, hoje=date.today(), acao=url_for("assistencias.editar", item_id=item_id), responsaveis=ASSISTANCE_RESPONSAVEIS_PADRAO, status_opcoes=ASSISTANCE_STATUS_OPTIONS)

        for key, value in data.items():
            setattr(item, key, value)
        db.session.commit()
        flash("Assistência atualizada com sucesso.", "success")
        return redirect(url_for("assistencias.index"))

    return render_template("assistencias/form.html", item=item, hoje=date.today(), acao=url_for("assistencias.editar", item_id=item_id), responsaveis=ASSISTANCE_RESPONSAVEIS_PADRAO, status_opcoes=ASSISTANCE_STATUS_OPTIONS)


@bp.route("/historico/<path:cliente>")
@login_required
def historico(cliente: str):
    registros = Assistance.query.filter_by(cliente=cliente).order_by(Assistance.data_solicitacao.desc(), Assistance.id.desc()).all()
    if not registros:
        flash("Nenhum histórico encontrado para este cliente.", "error")
        return redirect(url_for("assistencias.index"))
    return render_template("assistencias/historico.html", cliente=cliente, registros=registros, format_date_br=format_date_br, format_br_money=format_br_money)


@bp.route("/pdf/<int:item_id>")
@login_required
def gerar_pdf(item_id: int):
    item = Assistance.query.get_or_404(item_id)
    headers = ["Campo", "Valor"]
    rows = [
        ["Cliente", item.cliente],
        ["Telefone", item.telefone or ""],
        ["Cidade", item.cidade or ""],
        ["Equipamento", item.equipamento or ""],
        ["Data solicitação", format_date_br(item.data_solicitacao)],
        ["Data contato", format_date_br(item.data_contato)],
        ["Data agendada", format_date_br(item.data_agendada)],
        ["Data assistência", format_date_br(item.data_assistencia)],
        ["Responsável", item.responsavel or ""],
        ["Status", assistance_status_visual(item.status, item.data_agendada)],
        ["Valor cobrado", f"R$ {format_br_money(item.valor_cobrado)}" if item.valor_cobrado else ""],
        ["Garantia", f"{item.garantia_dias} dias" if item.garantia_dias else ""],
        ["Descrição do pedido", item.descricao_pedido],
        ["Peças utilizadas", item.pecas_utilizadas or ""],
        ["Observações", item.observacoes or ""],
    ]
    pdf = build_table_pdf(
        title=f"Ordem de Assistência #{item.id}",
        subtitle=f"Emitido em {datetime.now().strftime('%d/%m/%Y %H:%M')}",
        headers=headers,
        rows=rows,
        footer="H2O Irrigação - Assistências Técnicas",
        landscape_mode=False,
    )
    response = make_response(pdf)
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = f"attachment; filename=ordem_assistencia_{item.id}.pdf"
    return response


@bp.route("/status/<int:item_id>/<novo_status>")
@login_required
def atualizar_status(item_id: int, novo_status: str):
    item = Assistance.query.get_or_404(item_id)
    if novo_status not in ASSISTANCE_STATUS_OPTIONS:
        flash("Status inválido.", "error")
        return redirect(url_for("assistencias.index"))

    hoje = date.today()
    if novo_status == "Contato realizado" and not item.data_contato:
        item.data_contato = hoje
    if novo_status == "Agendado" and not item.data_agendada:
        item.data_agendada = hoje
    if novo_status == "Concluído" and not item.data_assistencia:
        item.data_assistencia = hoje

    item.status = novo_status
    db.session.commit()
    flash("Status atualizado com sucesso.", "success")
    return redirect(url_for("assistencias.index"))


@bp.route("/excluir/<int:item_id>", methods=["POST"])
@login_required
def excluir(item_id: int):
    item = Assistance.query.get_or_404(item_id)
    db.session.delete(item)
    db.session.commit()
    flash("Registro excluído com sucesso.", "success")
    return redirect(url_for("assistencias.index"))
