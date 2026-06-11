from __future__ import annotations

from pathlib import Path

from flask import Flask, redirect, url_for
from sqlalchemy import inspect, text
from werkzeug.security import generate_password_hash

from .auth import auth_bp
from .blueprints.assistencias import bp as assistencias_bp
from .blueprints.boletos import bp as boletos_bp
from .blueprints.entregas import bp as entregas_bp
from .blueprints.montagens import bp as montagens_bp
from .blueprints.portal import bp as portal_bp
from .blueprints.produtividade import bp as produtividade_bp
from .config import Config
from .extensions import db
from .models import User
from .utils import client_label, format_br_money, format_date_br


def create_app() -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_object(Config)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    db.init_app(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(portal_bp)
    app.register_blueprint(produtividade_bp)
    app.register_blueprint(boletos_bp)
    app.register_blueprint(montagens_bp)
    app.register_blueprint(entregas_bp)
    app.register_blueprint(assistencias_bp)


    app.jinja_env.filters["date_br"] = format_date_br
    app.jinja_env.filters["number_br"] = format_br_money
    app.jinja_env.filters["money_br"] = lambda value: f"R$ {format_br_money(value)}" if value not in (None, "") else ""
    app.jinja_env.filters["client_label"] = client_label

    @app.route("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.route("/favicon.ico")
    def favicon():
        return redirect(url_for("static", filename="favicon.ico"))

    with app.app_context():
        db.create_all()
        _ensure_runtime_schema()
        _seed_admin_if_needed(app)

    return app


def _seed_admin_if_needed(app: Flask) -> None:
    username = app.config["DEFAULT_ADMIN_USERNAME"]
    password = app.config["DEFAULT_ADMIN_PASSWORD"]

    if not username or not password:
        return

    existing = User.query.filter_by(username=username).first()
    if existing:
        return

    user = User(
        username=username,
        password_hash=generate_password_hash(password),
        is_active=True,
        is_admin=True,
    )
    db.session.add(user)
    db.session.commit()



def _ensure_runtime_schema() -> None:
    inspector = inspect(db.engine)
    tables = set(inspector.get_table_names())
    if "productivity_records" in tables:
        columns = {col["name"] for col in inspector.get_columns("productivity_records")}
        if "observation" not in columns:
            with db.engine.begin() as conn:
                conn.execute(text("ALTER TABLE productivity_records ADD COLUMN observation TEXT"))
