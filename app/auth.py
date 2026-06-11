from __future__ import annotations

from functools import wraps

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

from .extensions import db
from .models import User

auth_bp = Blueprint("auth", __name__)


@auth_bp.before_app_request
def load_logged_user() -> None:
    user_id = session.get("user_id")
    g.user = User.query.get(user_id) if user_id else None


@auth_bp.app_context_processor
def inject_current_user() -> dict[str, object]:
    return {"current_user": g.get("user")}


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.get("user") is None:
            return redirect(url_for("auth.login", next=request.path))
        if not g.user.is_active:
            flash("Seu usuário está inativo.", "error")
            session.clear()
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)
    return wrapped_view


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped_view(*args, **kwargs):
        if not g.user.is_admin:
            flash("Acesso restrito ao administrador.", "error")
            return redirect(url_for("portal.index"))
        return view(*args, **kwargs)
    return wrapped_view


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = (request.form.get("password") or "").strip()
        next_url = (request.form.get("next") or "").strip()

        user = User.query.filter_by(username=username).first()
        if user and user.is_active and user.check_password(password):
            session.clear()
            session["user_id"] = user.id
            if next_url.startswith("/"):
                return redirect(next_url)
            return redirect(url_for("portal.index"))

        flash("Usuário ou senha inválidos.", "error")
        return redirect(url_for("auth.login", next=next_url) if next_url else url_for("auth.login"))

    return render_template("login.html", next_url=request.args.get("next", ""))


@auth_bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))


@auth_bp.route("/usuarios", methods=["GET", "POST"])
@admin_required
def usuarios():
    if request.method == "POST":
        acao = (request.form.get("acao") or "").strip()

        if acao == "criar":
            username = (request.form.get("username") or "").strip()
            password = (request.form.get("password") or "").strip()
            ativo = request.form.get("ativo") == "1"
            is_admin = request.form.get("is_admin") == "1"

            if not username or not password:
                flash("Informe usuário e senha.", "error")
            elif User.query.filter_by(username=username).first():
                flash("Esse usuário já existe.", "error")
            else:
                user = User(username=username, is_active=ativo, is_admin=is_admin)
                user.set_password(password)
                db.session.add(user)
                db.session.commit()
                flash("Usuário cadastrado com sucesso.", "success")

        elif acao == "alternar":
            user_id = request.form.get("user_id", type=int)
            user = User.query.get(user_id)
            if user:
                user.is_active = not user.is_active
                db.session.commit()
                flash("Status do usuário atualizado.", "success")

        elif acao == "senha":
            user_id = request.form.get("user_id", type=int)
            password = (request.form.get("password") or "").strip()
            user = User.query.get(user_id)
            if user and password:
                user.set_password(password)
                db.session.commit()
                flash("Senha atualizada com sucesso.", "success")

        return redirect(url_for("auth.usuarios"))

    users = User.query.order_by(User.username.asc()).all()
    return render_template("usuarios.html", usuarios=users)
