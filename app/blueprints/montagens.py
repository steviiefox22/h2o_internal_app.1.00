from __future__ import annotations

import csv
import io
from datetime import date, datetime
from pathlib import Path

from flask import Blueprint, current_app, flash, make_response, redirect, render_template, request, send_file, url_for
from openpyxl import load_workbook
from sqlalchemy import func

from ..auth import login_required
from ..extensions import db
from ..models import MontagemClient, MontagemEntry
from ..pdfs import build_table_pdf
from ..utils import PROBLEM_OPTIONS, SATISFACTION_OPTIONS, format_date_br, normalize_text, parse_date, parse_time_like

bp = Blueprint("montagens", __name__, url_prefix="/montagens")

HEADER_MAP = {
    "data": "data",
    "equipe / montador": "equipe_montador",
    "equipe/montador": "equipe_montador",
    "cliente": "cliente",
    "chegada no cliente": "chegada_cliente",
    "saída do cliente no final do dia": "saida_cliente",
    "saida do cliente no final do dia": "saida_cliente",
    "serviço feito no dia": "servico_feito_dia",
    "servico feito no dia": "servico_feito_dia",
    "serviço que ainda falta": "servico_ainda_falta",
    "servico que ainda falta": "servico_ainda_falta",
    "previsão de tempo para término": "previsao_termino",
    "previsao de tempo para termino": "previsao_termino",
    "tipo de problema": "tipo_problema",
    "material faltante": "material_faltante",
    "observações do problema": "observacoes_problema",
    "observacoes do problema": "observacoes_problema",
    "observações problema": "observacoes_problema",
    "observacoes problema": "observacoes_problema",
    "observações": "observacoes_problema",
    "observacoes": "observacoes_problema",
    "satisfação do cliente": "satisfacao_cliente",
    "satisfacao do cliente": "satisfacao_cliente",
    "observações da satisfação": "observacoes_satisfacao",
    "observacoes da satisfacao": "observacoes_satisfacao",
    "observações satisfação": "observacoes_satisfacao",
    "observacoes satisfacao": "observacoes_satisfacao",
    "observações cliente": "observacoes_satisfacao",
    "observacoes cliente": "observacoes_satisfacao",
}


def _upsert_client(name: str) -> MontagemClient:
    client = MontagemClient.query.filter_by(name=name).first()
    if client:
        return client
    client = MontagemClient(name=name)
    db.session.add(client)
    db.session.flush()
    return client


def _read_excel_rows(file_path: Path) -> list[dict]:
    wb = load_workbook(file_path, data_only=True)
    imported_rows: list[dict] = []

    for sheet_name in wb.sheetnames:
        if sheet_name.strip().upper() in {"LISTAS", "MODELO CLIENTE"}:
            continue

        ws = wb[sheet_name]
        header_row_idx = None
        header_map_by_col: dict[int, str] = {}

        for row_idx in range(1, min(ws.max_row, 15) + 1):
            row_values = [normalize_text(ws.cell(row_idx, col).value).lower() for col in range(1, ws.max_column + 1)]
            if "data" in row_values and ("equipe / montador" in row_values or "equipe/montador" in row_values):
                header_row_idx = row_idx
                for col_idx, raw_header in enumerate(row_values, start=1):
                    normalized = HEADER_MAP.get(raw_header)
                    if normalized:
                        header_map_by_col[col_idx] = normalized
                break

        if not header_row_idx or not header_map_by_col:
            continue

        default_client_name = normalize_text(ws.cell(header_row_idx + 1, 3).value) or sheet_name.strip()

        for row_idx in range(header_row_idx + 1, ws.max_row + 1):
            row_data = {field: "" for field in HEADER_MAP.values()}
            for col_idx, field_name in header_map_by_col.items():
                row_data[field_name] = ws.cell(row_idx, col_idx).value

            non_client_values = [
                row_data.get("data"),
                row_data.get("equipe_montador"),
                row_data.get("chegada_cliente"),
                row_data.get("saida_cliente"),
                row_data.get("servico_feito_dia"),
                row_data.get("servico_ainda_falta"),
                row_data.get("previsao_termino"),
                row_data.get("tipo_problema"),
                row_data.get("material_faltante"),
                row_data.get("satisfacao_cliente"),
            ]
            if not any(value not in (None, "") for value in non_client_values):
                continue

            imported_rows.append(
                {
                    "cliente": normalize_text(row_data.get("cliente")) or default_client_name,
                    "data": parse_date(row_data.get("data")) or date.today(),
                    "equipe_montador": normalize_text(row_data.get("equipe_montador")) or "Não informado",
                    "chegada_cliente": parse_time_like(row_data.get("chegada_cliente")),
                    "saida_cliente": parse_time_like(row_data.get("saida_cliente")),
                    "servico_feito_dia": normalize_text(row_data.get("servico_feito_dia")),
                    "servico_ainda_falta": normalize_text(row_data.get("servico_ainda_falta")),
                    "previsao_termino": normalize_text(row_data.get("previsao_termino")),
                    "tipo_problema": normalize_text(row_data.get("tipo_problema")),
                    "material_faltante": normalize_text(row_data.get("material_faltante")),
                    "observacoes_problema": normalize_text(row_data.get("observacoes_problema")),
                    "satisfacao_cliente": normalize_text(row_data.get("satisfacao_cliente")),
                    "observacoes_satisfacao": normalize_text(row_data.get("observacoes_satisfacao")),
                }
            )

    return imported_rows


@bp.route("/")
@login_required
def index():
    search = (request.args.get("q") or "").strip()
    query = db.session.query(
        MontagemClient.id,
        MontagemClient.name,
        func.count(MontagemEntry.id).label("total_registros"),
        func.max(MontagemEntry.data).label("ultima_data"),
    ).outerjoin(MontagemEntry, MontagemEntry.client_id == MontagemClient.id)

    if search:
        query = query.filter(MontagemClient.name.ilike(f"%{search}%"))

    clients = query.group_by(MontagemClient.id, MontagemClient.name).order_by(MontagemClient.name.asc()).all()

    totals = {
        "total_clientes": MontagemClient.query.count(),
        "total_lancamentos": MontagemEntry.query.count(),
    }
    return render_template("montagens/index.html", clients=clients, totals=totals, search=search)


@bp.route("/clientes/novo", methods=["POST"])
@login_required
def create_client():
    name = (request.form.get("name") or "").strip()
    if not name:
        flash("Informe o nome do cliente.", "error")
        return redirect(url_for("montagens.index"))

    if MontagemClient.query.filter_by(name=name).first():
        flash("Esse cliente já está cadastrado.", "error")
        return redirect(url_for("montagens.index"))

    client = MontagemClient(name=name)
    db.session.add(client)
    db.session.commit()
    flash("Cliente cadastrado com sucesso.", "success")
    return redirect(url_for("montagens.index"))


@bp.route("/importar", methods=["POST"])
@login_required
def import_excel():
    uploaded = request.files.get("arquivo_excel")
    if not uploaded or not uploaded.filename:
        flash("Selecione um arquivo Excel para importar.", "error")
        return redirect(url_for("montagens.index"))

    suffix = Path(uploaded.filename).suffix.lower()
    if suffix not in {".xlsx", ".xlsm"}:
        flash("Envie um arquivo Excel no formato .xlsx ou .xlsm.", "error")
        return redirect(url_for("montagens.index"))

    upload_dir = Path(current_app.instance_path) / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    temp_path = upload_dir / f"import_{datetime.now().strftime('%Y%m%d%H%M%S')}{suffix}"
    uploaded.save(temp_path)

    try:
        rows = _read_excel_rows(temp_path)
        imported_clients: set[str] = set()
        imported_entries = 0

        for row in rows:
            client = _upsert_client(row["cliente"] or "Cliente sem nome")
            imported_clients.add(client.name)
            db.session.add(MontagemEntry(
                client=client,
                data=row["data"],
                equipe_montador=row["equipe_montador"],
                chegada_cliente=row["chegada_cliente"],
                saida_cliente=row["saida_cliente"],
                servico_feito_dia=row["servico_feito_dia"],
                servico_ainda_falta=row["servico_ainda_falta"],
                previsao_termino=row["previsao_termino"],
                tipo_problema=row["tipo_problema"],
                material_faltante=row["material_faltante"],
                observacoes_problema=row["observacoes_problema"],
                satisfacao_cliente=row["satisfacao_cliente"],
                observacoes_satisfacao=row["observacoes_satisfacao"],
            ))
            imported_entries += 1

        db.session.commit()
        if imported_entries == 0:
            flash("A planilha foi lida, mas não foram encontrados registros preenchidos para importar.", "error")
        else:
            flash(f"Importação concluída: {len(imported_clients)} cliente(s) e {imported_entries} lançamento(s) inseridos.", "success")
    except Exception as exc:
        db.session.rollback()
        flash(f"Erro ao importar planilha: {exc}", "error")
    finally:
        if temp_path.exists():
            temp_path.unlink()

    return redirect(url_for("montagens.index"))


@bp.route("/clientes/<int:client_id>")
@login_required
def client_detail(client_id: int):
    client = MontagemClient.query.get_or_404(client_id)
    entries = MontagemEntry.query.filter_by(client_id=client_id).order_by(MontagemEntry.data.desc(), MontagemEntry.id.desc()).all()
    return render_template(
        "montagens/client_detail.html",
        client=client,
        entries=entries,
        problem_options=PROBLEM_OPTIONS,
        satisfaction_options=SATISFACTION_OPTIONS,
        today=date.today(),
        format_date_br=format_date_br,
    )


@bp.route("/clientes/<int:client_id>/editar", methods=["POST"])
@login_required
def update_client(client_id: int):
    client = MontagemClient.query.get_or_404(client_id)
    name = (request.form.get("name") or "").strip()
    if not name:
        flash("Informe o nome do cliente.", "error")
        return redirect(url_for("montagens.client_detail", client_id=client_id))
    existing = MontagemClient.query.filter(MontagemClient.name == name, MontagemClient.id != client_id).first()
    if existing:
        flash("Já existe outro cliente com esse nome.", "error")
        return redirect(url_for("montagens.client_detail", client_id=client_id))

    client.name = name
    db.session.commit()
    flash("Cliente atualizado com sucesso.", "success")
    return redirect(url_for("montagens.client_detail", client_id=client_id))


@bp.route("/clientes/<int:client_id>/excluir", methods=["POST"])
@login_required
def delete_client(client_id: int):
    client = MontagemClient.query.get_or_404(client_id)
    db.session.delete(client)
    db.session.commit()
    flash("Cliente excluído com sucesso.", "success")
    return redirect(url_for("montagens.index"))


def _entry_from_form(client: MontagemClient) -> MontagemEntry:
    return MontagemEntry(
        client=client,
        data=parse_date(request.form.get("data")) or date.today(),
        equipe_montador=(request.form.get("equipe_montador") or "").strip() or "Não informado",
        chegada_cliente=(request.form.get("chegada_cliente") or "").strip(),
        saida_cliente=(request.form.get("saida_cliente") or "").strip(),
        servico_feito_dia=(request.form.get("servico_feito_dia") or "").strip(),
        servico_ainda_falta=(request.form.get("servico_ainda_falta") or "").strip(),
        previsao_termino=(request.form.get("previsao_termino") or "").strip(),
        tipo_problema=(request.form.get("tipo_problema") or "").strip(),
        material_faltante=(request.form.get("material_faltante") or "").strip(),
        observacoes_problema=(request.form.get("observacoes_problema") or "").strip(),
        satisfacao_cliente=(request.form.get("satisfacao_cliente") or "").strip(),
        observacoes_satisfacao=(request.form.get("observacoes_satisfacao") or "").strip(),
    )


@bp.route("/clientes/<int:client_id>/lancamentos/novo", methods=["POST"])
@login_required
def create_entry(client_id: int):
    client = MontagemClient.query.get_or_404(client_id)
    entry = _entry_from_form(client)
    db.session.add(entry)
    db.session.commit()
    flash("Lançamento salvo com sucesso.", "success")
    return redirect(url_for("montagens.client_detail", client_id=client_id))


@bp.route("/lancamentos/<int:entry_id>/editar", methods=["POST"])
@login_required
def update_entry(entry_id: int):
    entry = MontagemEntry.query.get_or_404(entry_id)
    data = _entry_from_form(entry.client)
    for field in (
        "data", "equipe_montador", "chegada_cliente", "saida_cliente", "servico_feito_dia",
        "servico_ainda_falta", "previsao_termino", "tipo_problema", "material_faltante",
        "observacoes_problema", "satisfacao_cliente", "observacoes_satisfacao"
    ):
        setattr(entry, field, getattr(data, field))
    db.session.commit()
    flash("Lançamento atualizado com sucesso.", "success")
    return redirect(url_for("montagens.client_detail", client_id=entry.client_id))


@bp.route("/lancamentos/<int:entry_id>/excluir", methods=["POST"])
@login_required
def delete_entry(entry_id: int):
    entry = MontagemEntry.query.get_or_404(entry_id)
    client_id = entry.client_id
    db.session.delete(entry)
    db.session.commit()
    flash("Lançamento excluído com sucesso.", "success")
    return redirect(url_for("montagens.client_detail", client_id=client_id))


@bp.route("/clientes/<int:client_id>/exportar")
@login_required
def export_client_csv(client_id: int):
    client = MontagemClient.query.get_or_404(client_id)
    entries = MontagemEntry.query.filter_by(client_id=client_id).order_by(MontagemEntry.data.desc(), MontagemEntry.id.desc()).all()

    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow([
        "Data",
        "Equipe / Montador",
        "Chegada no cliente",
        "Saída do cliente no final do dia",
        "Serviço feito no dia",
        "Serviço que ainda falta",
        "Previsão de tempo para término",
        "Tipo de problema",
        "Material faltante",
        "Observações do problema",
        "Satisfação do cliente",
        "Observações da satisfação",
    ])
    for e in entries:
        writer.writerow([
            format_date_br(e.data),
            e.equipe_montador,
            e.chegada_cliente or "",
            e.saida_cliente or "",
            e.servico_feito_dia or "",
            e.servico_ainda_falta or "",
            e.previsao_termino or "",
            e.tipo_problema or "",
            e.material_faltante or "",
            e.observacoes_problema or "",
            e.satisfacao_cliente or "",
            e.observacoes_satisfacao or "",
        ])

    mem = io.BytesIO(output.getvalue().encode("utf-8-sig"))
    filename = f"historico_{client.name.replace(' ', '_').lower()}.csv"
    return send_file(mem, mimetype="text/csv", as_attachment=True, download_name=filename)


@bp.route("/clientes/<int:client_id>/relatorio-pdf")
@login_required
def export_client_pdf(client_id: int):
    client = MontagemClient.query.get_or_404(client_id)
    entries = MontagemEntry.query.filter_by(client_id=client_id).order_by(MontagemEntry.data.desc(), MontagemEntry.id.desc()).all()

    headers = [
        "Data", "Equipe", "Chegada", "Saída", "Serviço feito", "Ainda falta",
        "Previsão", "Problema", "Material", "Obs. problema", "Satisfação", "Obs. satisfação"
    ]
    rows = [
        [
            format_date_br(e.data),
            e.equipe_montador,
            e.chegada_cliente or "",
            e.saida_cliente or "",
            e.servico_feito_dia or "",
            e.servico_ainda_falta or "",
            e.previsao_termino or "",
            e.tipo_problema or "",
            e.material_faltante or "",
            e.observacoes_problema or "",
            e.satisfacao_cliente or "",
            e.observacoes_satisfacao or "",
        ]
        for e in entries
    ]
    pdf_bytes = build_table_pdf(
        title=f"Relatório de Montagens - {client.name}",
        subtitle=f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}",
        headers=headers,
        rows=rows,
        footer="H2O Irrigação - Controle de Montagens",
        landscape_mode=True,
    )
    response = make_response(pdf_bytes)
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = f"attachment; filename=relatorio_{client.name.replace(' ', '_').lower()}.pdf"
    return response
