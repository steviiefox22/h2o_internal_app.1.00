from __future__ import annotations

from datetime import date, datetime

from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db


class TimestampMixin:
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class User(TimestampMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    is_admin = db.Column(db.Boolean, nullable=False, default=False)

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)


class ProductivityRecord(TimestampMixin, db.Model):
    __tablename__ = "productivity_records"

    id = db.Column(db.Integer, primary_key=True)
    projectist = db.Column(db.String(80), nullable=False, index=True)
    client_name = db.Column(db.String(180), nullable=False, index=True)
    city = db.Column(db.String(120), nullable=False)
    state = db.Column(db.String(2), nullable=False)
    first_contact_date = db.Column(db.Date)
    area_ha = db.Column(db.Float)
    project_ready_date = db.Column(db.Date)
    presentation_date = db.Column(db.Date)
    status = db.Column(db.String(80), nullable=False, index=True)
    amount_paid = db.Column(db.Float)
    payment_date = db.Column(db.Date)
    observation = db.Column(db.Text)


class Boleto(TimestampMixin, db.Model):
    __tablename__ = "boletos"

    id = db.Column(db.Integer, primary_key=True)
    data_vencimento = db.Column(db.Date, nullable=False, index=True)
    fornecedor = db.Column(db.String(150), nullable=False, index=True)
    numero_nota = db.Column(db.String(80), nullable=False)
    valor = db.Column(db.Float, nullable=False)
    pago = db.Column(db.Boolean, nullable=False, default=False, index=True)
    data_pagamento = db.Column(db.Date)
    observacao = db.Column(db.Text)

    @property
    def status_legenda(self) -> str:
        if self.pago:
            return "Pago"
        hoje = date.today()
        if self.data_vencimento < hoje:
            return "Vencido"
        if self.data_vencimento == hoje:
            return "Vence hoje"
        return "Futuro"

    @property
    def status_css(self) -> str:
        if self.pago:
            return "pago"
        hoje = date.today()
        if self.data_vencimento < hoje:
            return "vencido"
        if self.data_vencimento == hoje:
            return "hoje"
        return "futuro"


class MontagemClient(TimestampMixin, db.Model):
    __tablename__ = "montagem_clients"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(180), unique=True, nullable=False, index=True)

    entries = db.relationship(
        "MontagemEntry",
        back_populates="client",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class MontagemEntry(TimestampMixin, db.Model):
    __tablename__ = "montagem_entries"

    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("montagem_clients.id"), nullable=False, index=True)
    data = db.Column(db.Date, nullable=False, index=True)
    equipe_montador = db.Column(db.String(120), nullable=False)
    chegada_cliente = db.Column(db.String(20))
    saida_cliente = db.Column(db.String(20))
    servico_feito_dia = db.Column(db.Text)
    servico_ainda_falta = db.Column(db.Text)
    previsao_termino = db.Column(db.String(120))
    tipo_problema = db.Column(db.String(120))
    material_faltante = db.Column(db.Text)
    observacoes_problema = db.Column(db.Text)
    satisfacao_cliente = db.Column(db.String(120))
    observacoes_satisfacao = db.Column(db.Text)

    client = db.relationship("MontagemClient", back_populates="entries")


class Delivery(TimestampMixin, db.Model):
    __tablename__ = "deliveries"

    id = db.Column(db.Integer, primary_key=True)
    categoria = db.Column(db.String(20), nullable=False, index=True)
    numero_pedido = db.Column(db.String(60))
    cliente = db.Column(db.String(180), index=True)
    telefone = db.Column(db.String(60))
    cidade_uf = db.Column(db.String(120))
    produto_descricao = db.Column(db.Text)
    quantidade = db.Column(db.Float)
    data_agendamento = db.Column(db.Date, index=True)
    data_entrega = db.Column(db.Date, index=True)
    data_pagamento = db.Column(db.Date)
    status = db.Column(db.String(30), nullable=False, index=True)
    responsavel = db.Column(db.String(120), index=True)
    observacoes = db.Column(db.Text)


class Assistance(TimestampMixin, db.Model):
    __tablename__ = "assistances"

    id = db.Column(db.Integer, primary_key=True)
    cliente = db.Column(db.String(180), nullable=False, index=True)
    telefone = db.Column(db.String(60))
    cidade = db.Column(db.String(120), index=True)
    equipamento = db.Column(db.String(180))
    data_solicitacao = db.Column(db.Date, nullable=False, index=True)
    descricao_pedido = db.Column(db.Text, nullable=False)
    data_contato = db.Column(db.Date)
    data_agendada = db.Column(db.Date)
    data_assistencia = db.Column(db.Date)
    responsavel = db.Column(db.String(120), index=True)
    status = db.Column(db.String(60), nullable=False, default="Solicitado", index=True)
    observacoes = db.Column(db.Text)
    valor_cobrado = db.Column(db.Float)
    garantia_dias = db.Column(db.Integer)
    pecas_utilizadas = db.Column(db.Text)

    @property
    def status_visual(self) -> str:
        if self.status == "Concluído":
            return self.status
        if self.data_agendada and self.data_agendada < date.today():
            return "Atrasado"
        return self.status
