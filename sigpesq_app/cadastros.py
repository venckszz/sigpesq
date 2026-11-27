"""Cadastro de Participantes (RF03, RF14) e consulta de Financiamentos (RF13).

Financiamentos pertencem a um projeto (1:N) e são cadastrados no formulário do projeto (admin.py)."""

import re

import pymysql
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from .auth import login_obrigatorio
from .db import commit, consultar, executar, rollback
from .rotulos import DOCENTE, TECNICO_ADMINISTRATIVO, TIPOS_PARTICIPANTE, codigo, somente_digitos

bp = Blueprint("cadastros", __name__, url_prefix="/admin")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------------------------------------------------------------- participantes

@bp.route("/participantes")
@login_obrigatorio
def participantes():
    busca = request.args.get("busca", "").strip()
    tipo = codigo(request.args.get("tipo"), TIPOS_PARTICIPANTE)
    condicoes, params = [], []
    if busca:
        condicoes.append("(p.nome LIKE %s OR p.cpf LIKE %s OR p.email_institucional LIKE %s)")
        params += [f"%{busca}%", f"%{somente_digitos(busca) or busca}%", f"%{busca}%"]
    if tipo is not None:
        condicoes.append("p.tipo = %s")
        params.append(tipo)
    where = ("WHERE " + " AND ".join(condicoes)) if condicoes else ""
    lista = consultar(
        f"""SELECT p.*, COUNT(v.codigo_projeto) AS n_projetos
            FROM participante p LEFT JOIN vinculo v ON v.cpf_participante = p.cpf
            {where} GROUP BY p.cpf ORDER BY p.ativo DESC, p.nome""", params)
    return render_template("admin/participantes.html", participantes=lista, busca=busca, tipo=tipo)


def _form_participante(original=None):
    form = request.form
    dados = {
        "cpf": original["cpf"] if original else somente_digitos(form.get("cpf")),
        "nome": form.get("nome", "").strip(),
        "email_institucional": form.get("email_institucional", "").strip().lower(),
        "tipo": codigo(form.get("tipo"), TIPOS_PARTICIPANTE),
        "ativo": form.get("ativo", "1") == "1",
    }
    erros = []
    if len(dados["cpf"]) != 11:
        erros.append("O CPF deve ter 11 dígitos.")
    elif original is None and consultar("SELECT 1 FROM participante WHERE cpf = %s", (dados["cpf"],), um=True):
        erros.append("RN03: já existe um participante com este CPF.")
    if not dados["nome"]:
        erros.append("Informe o nome.")
    if not EMAIL_RE.match(dados["email_institucional"]):
        erros.append("Informe um e-mail institucional válido.")
    elif consultar("SELECT 1 FROM participante WHERE email_institucional = %s AND cpf <> %s",
                   (dados["email_institucional"], dados["cpf"]), um=True):
        erros.append("Este e-mail já pertence a outro participante.")
    if dados["tipo"] is None:
        erros.append("RN02: escolha o tipo (Docente, Discente ou Técnico-Administrativo).")
    if original:
        if original["tipo"] == DOCENTE and dados["tipo"] != DOCENTE and consultar(
                "SELECT 1 FROM projeto WHERE cpf_coordenador = %s", (dados["cpf"],), um=True):
            erros.append("RN06: este docente coordena projetos; o tipo não pode deixar de ser Docente.")
        if original["tipo"] == TECNICO_ADMINISTRATIVO and dados["tipo"] != TECNICO_ADMINISTRATIVO \
                and consultar("SELECT 1 FROM administrador WHERE cpf = %s AND ativo = 1", (dados["cpf"],), um=True):
            erros.append("RN20: este técnico é administrador; o tipo não pode ser alterado.")
    return dados, erros


@bp.route("/participantes/novo", methods=["GET", "POST"])
@login_obrigatorio
def novo_participante():
    dados, erros = {"cpf": "", "nome": "", "email_institucional": "", "tipo": None, "ativo": True}, []
    if request.method == "POST":
        dados, erros = _form_participante()
        if not erros:
            try:
                executar("""INSERT INTO participante (cpf, nome, email_institucional, tipo, ativo)
                            VALUES (%s, %s, %s, %s, %s)""",
                         (dados["cpf"], dados["nome"], dados["email_institucional"], dados["tipo"], dados["ativo"]))
                commit()
                flash(f"{dados['nome']} cadastrado(a).", "sucesso")
                return redirect(url_for("cadastros.participantes"))
            except pymysql.err.IntegrityError as erro:
                rollback()
                erros.append(f"O banco recusou os dados: {erro.args[-1]}")
    return render_template("admin/participante_form.html", dados=dados, erros=erros, novo=True)


@bp.route("/participantes/<cpf>/editar", methods=["GET", "POST"])
@login_obrigatorio
def editar_participante(cpf):
    original = consultar("SELECT * FROM participante WHERE cpf = %s", (cpf,), um=True)
    if original is None:
        abort(404)
    dados, erros = dict(original), []
    if request.method == "POST":
        dados, erros = _form_participante(original)
        if not erros:
            try:
                executar("""UPDATE participante SET nome = %s, email_institucional = %s, tipo = %s, ativo = %s
                            WHERE cpf = %s""",
                         (dados["nome"], dados["email_institucional"], dados["tipo"], dados["ativo"], cpf))
                commit()
                flash("Participante atualizado.", "sucesso")
                return redirect(url_for("cadastros.participantes"))
            except pymysql.err.IntegrityError as erro:
                rollback()
                erros.append(f"O banco recusou os dados: {erro.args[-1]}")
    return render_template("admin/participante_form.html", dados=dados, erros=erros, novo=False)


# ---------------------------------------------------------------- financiamentos

@bp.route("/financiamentos")
@login_obrigatorio
def financiamentos():
    agencia = request.args.get("agencia", "")
    params, where = [], ""
    if agencia:
        where, params = "WHERE f.agencia = %s", [agencia]
    lista = consultar(
        f"""SELECT f.*, p.titulo_projeto
            FROM financiamento f JOIN projeto p ON p.codigo_projeto = f.codigo_projeto
            {where} ORDER BY f.agencia, f.data_inicio DESC, f.codigo_projeto""", params)
    # RF13: total por agência
    totais = consultar(
        f"""SELECT f.agencia, SUM(f.valor_total) AS total, COUNT(*) AS n
            FROM financiamento f {where} GROUP BY f.agencia ORDER BY total DESC""", params)
    agencias = [l["agencia"] for l in consultar("SELECT DISTINCT agencia FROM financiamento ORDER BY agencia")]
    return render_template("admin/financiamentos.html", financiamentos=lista, totais=totais,
                           agencias=agencias, agencia=agencia)
