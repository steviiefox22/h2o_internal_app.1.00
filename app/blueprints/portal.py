from __future__ import annotations

from flask import Blueprint, render_template

from ..auth import login_required
from ..models import Assistance, Boleto, Delivery, MontagemClient, MontagemEntry, ProductivityRecord

bp = Blueprint("portal", __name__)


@bp.route("/")
@login_required
def index():
    resumo = {
        "produtividade": ProductivityRecord.query.count(),
        "boletos": Boleto.query.count(),
        "montagem_clientes": MontagemClient.query.count(),
        "montagem_lancamentos": MontagemEntry.query.count(),
        "entregas": Delivery.query.count(),
        "assistencias": Assistance.query.count(),
    }
    return render_template("portal/index.html", resumo=resumo)
