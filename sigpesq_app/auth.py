"""Login do administrador (técnico-administrativo), proteção CSRF e permissões (RN21)."""

import secrets
from functools import wraps
from urllib.parse import urlparse

import click
from flask import (Blueprint, abort, flash, g, redirect, render_template, request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from .db import commit, consultar, executar
from .rotulos import TECNICO_ADMINISTRATIVO, somente_digitos

bp = Blueprint("auth", __name__)


def registrar(app):
    @app.before_request
    def carregar_admin():
        g.admin = None
        cpf = session.get("admin_cpf")
        if cpf:
            g.admin = consultar(
                """SELECT a.cpf, p.nome, p.email_institucional
                   FROM administrador a JOIN participante p ON p.cpf = a.cpf
                   WHERE a.cpf = %s AND a.ativo = 1 AND p.ativo = 1""",
                (cpf,), um=True)
            if g.admin is None:
                session.pop("admin_cpf", None)

    @app.before_request
    def verificar_csrf():
        if request.method == "POST":
            enviado = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
            if not enviado or enviado != session.get("csrf_token"):
                abort(400, "Token CSRF inválido. Recarregue a página.")

    @app.context_processor
    def injetar_csrf():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(32)
        return {"csrf_token": session["csrf_token"]}

    @app.cli.command("criar-admin")
    @click.option("--cpf", prompt="CPF do técnico-administrativo (já cadastrado como participante)")
    @click.password_option("--senha", prompt="Senha", confirmation_prompt="Repita a senha")
    def criar_admin(cpf, senha):
        """Cria (ou redefine a senha de) uma conta de administrador. RF01, RN20."""
        cpf = somente_digitos(cpf)
        pessoa = consultar("SELECT nome, tipo, ativo FROM participante WHERE cpf = %s", (cpf,), um=True)
        if pessoa is None:
            raise click.ClickException("Participante não encontrado. Cadastre-o antes.")
        if pessoa["tipo"] != TECNICO_ADMINISTRATIVO:
            raise click.ClickException("RN20: o administrador deve ser técnico-administrativo.")
        if not pessoa["ativo"]:
            raise click.ClickException("Participante está inativo.")
        if len(senha) < 6:
            raise click.ClickException("A senha deve ter pelo menos 6 caracteres.")
        executar(
            """INSERT INTO administrador (cpf, senha_hash, ativo) VALUES (%s, %s, 1)
               ON DUPLICATE KEY UPDATE senha_hash = VALUES(senha_hash), ativo = 1""",
            (cpf, generate_password_hash(senha)))
        commit()
        click.echo(f"Administrador pronto: {pessoa['nome']}")


def login_obrigatorio(view):
    @wraps(view)
    def envolvida(*args, **kwargs):
        if g.admin is None:
            flash("Entre como administrador para continuar.", "atencao")
            return redirect(url_for("auth.login", proximo=request.full_path))
        return view(*args, **kwargs)
    return envolvida


def pode_editar(codigo_projeto):
    """RN21: o administrador só altera os projetos aos quais foi designado."""
    if g.admin is None:
        return False
    return consultar(
        "SELECT 1 FROM designacao WHERE cpf_admin = %s AND codigo_projeto = %s",
        (g.admin["cpf"], codigo_projeto), um=True) is not None


def exigir_designacao(codigo_projeto):
    if not pode_editar(codigo_projeto):
        abort(403)


def _destino_seguro(destino):
    if destino and not urlparse(destino).netloc and destino.startswith("/"):
        return destino
    return url_for("admin.painel")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.admin:
        return redirect(url_for("admin.painel"))
    email = ""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")
        conta = consultar(
            """SELECT a.cpf, a.senha_hash FROM administrador a
               JOIN participante p ON p.cpf = a.cpf
               WHERE LOWER(p.email_institucional) = %s AND a.ativo = 1 AND p.ativo = 1""",
            (email,), um=True)
        if conta and check_password_hash(conta["senha_hash"], senha):
            session.clear()
            session["admin_cpf"] = conta["cpf"]
            flash("Bem-vindo(a) ao SIGPesq.", "liso")
            return redirect(_destino_seguro(request.args.get("proximo")))
        flash("E-mail ou senha inválidos.", "erro")
    return render_template("login.html", email=email)


@bp.route("/sair", methods=["POST"])
def sair():
    session.clear()
    flash("Sessão encerrada.", "sucesso")
    return redirect(url_for("publico.inicio"))
