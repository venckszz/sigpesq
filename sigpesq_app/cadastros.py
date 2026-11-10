"""Cadastros de Participantes (RF03, RF14) e Financiamentos (RF05, RF13, RF16)."""

import re
from decimal import Decimal

import pymysql
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from .auth import login_obrigatorio
from .db import commit, consultar, executar, rollback
from .rotulos import (AGENCIAS_SUGERIDAS, TIPOS_FOMENTO_SUGERIDOS, TIPOS_PARTICIPANTE,
                      data_iso, moeda, para_data, para_decimal, somente_digitos)

bp = Blueprint("cadastros", __name__, url_prefix="/admin")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------------------------------------------------------------- participantes

@bp.route("/participantes")
@login_obrigatorio
def participantes():
    busca = request.args.get("busca", "").strip()
    tipo = request.args.get("tipo", "")
    condicoes, params = [], []
    if busca:
        condicoes.append("(p.nome LIKE %s OR p.cpf LIKE %s OR p.email_institucional LIKE %s)")
        params += [f"%{busca}%", f"%{somente_digitos(busca) or busca}%", f"%{busca}%"]
    if tipo in TIPOS_PARTICIPANTE:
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
        "tipo": form.get("tipo", ""),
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
    if dados["tipo"] not in TIPOS_PARTICIPANTE:
        erros.append("RN02: escolha o tipo (Docente, Discente ou Técnico-Administrativo).")
    if original:
        if original["tipo"] == "Docente" and dados["tipo"] != "Docente" and consultar(
                "SELECT 1 FROM projeto WHERE cpf_coordenador = %s", (dados["cpf"],), um=True):
            erros.append("RN06: este docente coordena projetos; o tipo não pode deixar de ser Docente.")
        if original["tipo"] == "Tecnico_Administrativo" and dados["tipo"] != "Tecnico_Administrativo" \
                and consultar("SELECT 1 FROM administrador WHERE cpf = %s AND ativo = 1", (dados["cpf"],), um=True):
            erros.append("RN20: este técnico é administrador; o tipo não pode ser alterado.")
    return dados, erros


@bp.route("/participantes/novo", methods=["GET", "POST"])
@login_obrigatorio
def novo_participante():
    dados, erros = {"cpf": "", "nome": "", "email_institucional": "", "tipo": "", "ativo": True}, []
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
        f"""SELECT f.*, COALESCE(SUM(a.valor_destinado), 0) AS alocado,
                   COUNT(a.codigo_projeto) AS n_projetos
            FROM financiamento f
            LEFT JOIN alocacao_financiamento a ON a.id_financiamento = f.id_financiamento
            {where} GROUP BY f.id_financiamento
            ORDER BY f.agencia, f.data_inicio DESC""", params)
    projetos = consultar(
        """SELECT a.id_financiamento, a.valor_destinado, p.codigo_projeto, p.titulo_projeto
           FROM alocacao_financiamento a JOIN projeto p ON p.codigo_projeto = a.codigo_projeto
           ORDER BY p.titulo_projeto""")
    for fin in lista:
        fin["projetos"] = [p for p in projetos if p["id_financiamento"] == fin["id_financiamento"]]
    # RF13: total por agência
    totais = consultar(
        f"""SELECT f.agencia, SUM(f.valor_total) AS total, COUNT(*) AS n
            FROM financiamento f {where} GROUP BY f.agencia ORDER BY total DESC""", params)
    agencias = [l["agencia"] for l in consultar("SELECT DISTINCT agencia FROM financiamento ORDER BY agencia")]
    return render_template("admin/financiamentos.html", financiamentos=lista, totais=totais,
                           agencias=agencias, agencia=agencia)


def _form_financiamento(id_fin=None):
    form = request.form
    dados = {
        "agencia": form.get("agencia", "").strip(),
        "tipo_fomento": form.get("tipo_fomento", "").strip(),
        "programa": form.get("programa", "").strip() or None,
        "valor_total": form.get("valor_total", "").strip(),
        "data_inicio": form.get("data_inicio", ""),
        "data_fim": form.get("data_fim", ""),
        "ativo": form.get("ativo", "1") == "1",
    }
    erros = []
    if not dados["agencia"]:
        erros.append("Informe a agência financiadora.")
    if not dados["tipo_fomento"]:
        erros.append("Informe o tipo de fomento.")
    valor = para_decimal(dados["valor_total"])
    if valor is None or valor <= 0:
        erros.append("Informe um valor total maior que zero.")
    inicio, fim = para_data(dados["data_inicio"]), para_data(dados["data_fim"])
    if not inicio or not fim:
        erros.append("Informe o período de vigência.")
    elif fim <= inicio:
        erros.append("O fim da vigência deve ser posterior ao início.")
    if id_fin and valor is not None:
        alocado = consultar("""SELECT COALESCE(SUM(valor_destinado), 0) AS soma FROM alocacao_financiamento
                               WHERE id_financiamento = %s""", (id_fin,), um=True)["soma"]
        if valor < Decimal(alocado):
            erros.append(f"RN14: já há {moeda(alocado)} destinados a projetos; o total não pode ser menor.")
    return dados, valor, inicio, fim, erros


@bp.route("/financiamentos/novo", methods=["GET", "POST"])
@login_obrigatorio
def novo_financiamento():
    dados, erros = {"agencia": "", "tipo_fomento": "", "programa": "", "valor_total": "",
                    "data_inicio": "", "data_fim": "", "ativo": True}, []
    if request.method == "POST":
        dados, valor, inicio, fim, erros = _form_financiamento()
        if not erros:
            executar("""INSERT INTO financiamento (agencia, tipo_fomento, programa, valor_total,
                            data_inicio, data_fim, ativo) VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                     (dados["agencia"], dados["tipo_fomento"], dados["programa"], valor, inicio, fim, dados["ativo"]))
            commit()
            flash("Financiamento cadastrado.", "sucesso")
            return redirect(url_for("cadastros.financiamentos"))
    return render_template("admin/financiamento_form.html", dados=dados, erros=erros, novo=True,
                           agencias=AGENCIAS_SUGERIDAS, tipos=TIPOS_FOMENTO_SUGERIDOS)


@bp.route("/financiamentos/<int:id_fin>/editar", methods=["GET", "POST"])
@login_obrigatorio
def editar_financiamento(id_fin):
    original = consultar("SELECT * FROM financiamento WHERE id_financiamento = %s", (id_fin,), um=True)
    if original is None:
        abort(404)
    dados = dict(original, valor_total=str(original["valor_total"]).replace(".", ","),
                 data_inicio=data_iso(original["data_inicio"]), data_fim=data_iso(original["data_fim"]))
    erros = []
    if request.method == "POST":
        dados, valor, inicio, fim, erros = _form_financiamento(id_fin)
        if not erros:
            executar("""UPDATE financiamento SET agencia = %s, tipo_fomento = %s, programa = %s,
                            valor_total = %s, data_inicio = %s, data_fim = %s, ativo = %s
                        WHERE id_financiamento = %s""",
                     (dados["agencia"], dados["tipo_fomento"], dados["programa"], valor, inicio, fim,
                      dados["ativo"], id_fin))
            commit()
            flash("Financiamento atualizado.", "sucesso")
            return redirect(url_for("cadastros.financiamentos"))
    return render_template("admin/financiamento_form.html", dados=dados, erros=erros, novo=False,
                           agencias=AGENCIAS_SUGERIDAS, tipos=TIPOS_FOMENTO_SUGERIDOS)
