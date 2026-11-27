"""Cadastro de Participantes (RF03, RF14) e de Financiamentos (RF05, RF13, RF16).

Um financiamento pode apoiar vários projetos (1:N); o vínculo e o valor destinado ficam no projeto (admin.py)."""

import re
from decimal import Decimal

import pymysql
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from .auth import login_obrigatorio
from .db import commit, consultar, executar, rollback
from .rotulos import (AGENCIAS_SUGERIDAS, DOCENTE, TECNICO_ADMINISTRATIVO, TIPOS_FOMENTO_SUGERIDOS,
                      TIPOS_PARTICIPANTE, codigo, data_iso, moeda, para_data, para_decimal, somente_digitos)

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
# 1:N: um financiamento pode apoiar vários projetos; cada projeto tem no máximo um (projeto.id_financiamento)
# e o valor destinado a ele (projeto.valor_destinado). RN14: a soma destinada não passa do valor total.

OUTRA = "__outra__"   # opção "Outra..." dos campos de lista (agência e tipo de fomento)


def opcoes_lista(coluna):
    """Opções dos campos de lista: valores sugeridos + os já usados nos financiamentos."""
    padrao = {"agencia": AGENCIAS_SUGERIDAS, "tipo_fomento": TIPOS_FOMENTO_SUGERIDOS}[coluna]
    usados = [l[coluna] for l in consultar(f"SELECT DISTINCT {coluna} FROM financiamento ORDER BY {coluna}")]
    return list(dict.fromkeys(padrao + usados))


def _valor_lista(origem, campo):
    """Valor escolhido na lista ou, se a opção for 'Outra...', o texto digitado no campo complementar."""
    valor = (origem.get(campo) or "").strip()
    if valor == OUTRA:
        valor = (origem.get(f"{campo}_outra") or "").strip()
    return valor


def destinado_a_projetos(id_fin, exceto_projeto=None):
    """Soma do valor destinado pelos projetos apoiados por este financiamento (RN14)."""
    return Decimal(consultar(
        """SELECT COALESCE(SUM(valor_destinado), 0) AS soma FROM projeto
           WHERE id_financiamento = %s AND codigo_projeto <> %s""",
        (id_fin, exceto_projeto or ""), um=True)["soma"])


def validar_financiamento(origem, id_fin=None):
    """Valida os dados de um financiamento (tela de financiamentos ou cadastro rápido no projeto).

    Devolve (dados, erros); em dados, valor_total é Decimal e as datas são date (ou None se inválidos)."""
    dados = {
        "programa": (origem.get("programa") or "").strip(),
        "agencia": _valor_lista(origem, "agencia"),
        "tipo_fomento": _valor_lista(origem, "tipo_fomento"),
        "valor_total": para_decimal(origem.get("valor_total")),
        "data_inicio": para_data(origem.get("data_inicio")),
        "data_fim": para_data(origem.get("data_fim")),
    }
    erros = []
    if not dados["programa"] or len(dados["programa"]) > 100:
        erros.append("Informe o programa (até 100 caracteres), por exemplo PIBIC 2026.")
    if not dados["agencia"] or len(dados["agencia"]) > 100:
        erros.append("Selecione a agência financiadora (ou informe outra, com até 100 caracteres).")
    if not dados["tipo_fomento"] or len(dados["tipo_fomento"]) > 50:
        erros.append("Selecione o tipo de fomento (ou informe outro, com até 50 caracteres).")
    if dados["valor_total"] is None or dados["valor_total"] <= 0:
        erros.append("Informe um valor total maior que zero.")
    if not dados["data_inicio"] or not dados["data_fim"]:
        erros.append("Informe o período de vigência.")
    elif dados["data_fim"] <= dados["data_inicio"]:
        erros.append("O fim da vigência deve ser posterior ao início.")
    if dados["programa"] and dados["agencia"] and consultar(
            """SELECT 1 FROM financiamento WHERE agencia = %s AND programa = %s
               AND id_financiamento <> %s""", (dados["agencia"], dados["programa"], id_fin or 0), um=True):
        erros.append(f"Já existe o financiamento '{dados['programa']}' da agência {dados['agencia']}.")
    if id_fin and dados["valor_total"] is not None:
        destinado = destinado_a_projetos(id_fin)
        if dados["valor_total"] < destinado:
            erros.append(f"RN14: já há {moeda(destinado)} destinados a projetos; o valor total não pode ser menor.")
    return dados, erros


@bp.route("/financiamentos")
@login_obrigatorio
def financiamentos():
    agencia = request.args.get("agencia", "")
    params, where = [], ""
    if agencia:
        where, params = "WHERE f.agencia = %s", [agencia]
    lista = consultar(
        f"""SELECT f.*, COALESCE(SUM(p.valor_destinado), 0) AS destinado,
                   COUNT(p.codigo_projeto) AS n_projetos
            FROM financiamento f LEFT JOIN projeto p ON p.id_financiamento = f.id_financiamento
            {where} GROUP BY f.id_financiamento
            ORDER BY f.agencia, f.data_inicio DESC, f.programa""", params)
    projetos = consultar(
        """SELECT id_financiamento, codigo_projeto, titulo_projeto, valor_destinado FROM projeto
           WHERE id_financiamento IS NOT NULL ORDER BY titulo_projeto""")
    for fin in lista:
        fin["projetos"] = [p for p in projetos if p["id_financiamento"] == fin["id_financiamento"]]
    # RF13: total por agência
    totais = consultar(
        f"""SELECT f.agencia, SUM(f.valor_total) AS total, COUNT(*) AS n
            FROM financiamento f {where} GROUP BY f.agencia ORDER BY total DESC""", params)
    agencias = [l["agencia"] for l in consultar("SELECT DISTINCT agencia FROM financiamento ORDER BY agencia")]
    return render_template("admin/financiamentos.html", financiamentos=lista, totais=totais,
                           agencias=agencias, agencia=agencia)


def _gravar_financiamento(id_fin=None):
    dados, erros = validar_financiamento(request.form, id_fin)
    ativo = request.form.get("ativo", "1") == "1"
    if not erros:
        campos = (dados["programa"], dados["agencia"], dados["tipo_fomento"], dados["valor_total"],
                  dados["data_inicio"], dados["data_fim"], ativo)
        try:
            if id_fin:
                executar("""UPDATE financiamento SET programa = %s, agencia = %s, tipo_fomento = %s,
                                valor_total = %s, data_inicio = %s, data_fim = %s, ativo = %s
                            WHERE id_financiamento = %s""", campos + (id_fin,))
            else:
                executar("""INSERT INTO financiamento (programa, agencia, tipo_fomento, valor_total,
                                data_inicio, data_fim, ativo) VALUES (%s, %s, %s, %s, %s, %s, %s)""", campos)
            commit()
            return None
        except pymysql.err.IntegrityError as erro:
            rollback()
            erros.append(f"O banco recusou os dados: {erro.args[-1]}")
    # devolve o formulário preenchido com o que foi digitado (agência/tipo já resolvidos, inclusive 'Outra...')
    tela = {campo: request.form.get(campo, "") for campo in ("programa", "valor_total", "data_inicio", "data_fim")}
    tela["agencia"], tela["tipo_fomento"] = dados["agencia"], dados["tipo_fomento"]
    tela["ativo"] = ativo
    return tela, erros


def _render_form_financiamento(dados, erros, novo):
    return render_template("admin/financiamento_form.html", dados=dados, erros=erros, novo=novo,
                           agencias=opcoes_lista("agencia"), tipos=opcoes_lista("tipo_fomento"))


@bp.route("/financiamentos/novo", methods=["GET", "POST"])
@login_obrigatorio
def novo_financiamento():
    dados, erros = {"programa": "", "agencia": "", "tipo_fomento": "", "valor_total": "",
                    "data_inicio": "", "data_fim": "", "ativo": True}, []
    if request.method == "POST":
        resultado = _gravar_financiamento()
        if resultado is None:
            flash("Financiamento cadastrado. Ele já pode ser escolhido no cadastro de projetos.", "sucesso")
            return redirect(url_for("cadastros.financiamentos"))
        dados, erros = resultado
    return _render_form_financiamento(dados, erros, novo=True)


@bp.route("/financiamentos/<int:id_fin>/editar", methods=["GET", "POST"])
@login_obrigatorio
def editar_financiamento(id_fin):
    original = consultar("SELECT * FROM financiamento WHERE id_financiamento = %s", (id_fin,), um=True)
    if original is None:
        abort(404)
    dados = dict(original, valor_total=str(original["valor_total"]).replace(".", ","),
                 data_inicio=data_iso(original["data_inicio"]), data_fim=data_iso(original["data_fim"]),
                 ativo=bool(original["ativo"]))
    erros = []
    if request.method == "POST":
        resultado = _gravar_financiamento(id_fin)
        if resultado is None:
            flash("Financiamento atualizado.", "sucesso")
            return redirect(url_for("cadastros.financiamentos"))
        dados, erros = resultado
    dados["destinado"] = destinado_a_projetos(id_fin)
    return _render_form_financiamento(dados, erros, novo=False)
