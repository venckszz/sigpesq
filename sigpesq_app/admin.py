"""Área do administrador: painel, meus projetos (RF19) e cadastro/edição de projeto (RF04-RF09)."""

import re
from decimal import Decimal

import pymysql
from flask import Blueprint, abort, flash, g, jsonify, render_template, request, url_for

from .auth import exigir_designacao, login_obrigatorio
from .db import commit, consultar, executar, rollback
from .publico import (ORDENACOES, buscar_projetos, carregar_projeto, detalhes_projeto,
                      filtros_da_requisicao)
from .rotulos import (FUNCOES, SITUACOES, TIPOS_PRODUCAO, data_iso, moeda, para_data,
                      para_decimal)

bp = Blueprint("admin", __name__, url_prefix="/admin")

ANO_MIN, ANO_MAX = 1900, 2100


@bp.route("/")
@login_obrigatorio
def painel():
    return render_template("admin/painel.html")


@bp.route("/meus-projetos")
@login_obrigatorio
def meus_projetos():
    ordem = request.args.get("ordem", "titulo")
    try:
        pagina = int(request.args.get("pagina", 1))
    except ValueError:
        pagina = 1
    projetos, total, pagina, paginas = buscar_projetos(
        filtros_da_requisicao(), ordem, pagina, somente_designados_de=g.admin["cpf"])
    return render_template(
        "resultados.html", titulo="Meus projetos", projetos=projetos, total=total,
        pagina=pagina, paginas=paginas, ordem=ordem, ordenacoes=ORDENACOES,
        endpoint="admin.meus_projetos", filtros={}, meus=True)


# ---------------------------------------------------------------- formulário

def _opcoes_formulario(codigo=None):
    participantes = consultar(
        "SELECT cpf, nome, tipo, email_institucional, ativo FROM participante ORDER BY nome")
    financiamentos = consultar(
        """SELECT f.id_financiamento, f.agencia, f.tipo_fomento, f.programa, f.valor_total, f.ativo,
                  COALESCE(SUM(CASE WHEN a.codigo_projeto <> %s THEN a.valor_destinado END), 0)
                    AS alocado_outros
           FROM financiamento f
           LEFT JOIN alocacao_financiamento a ON a.id_financiamento = f.id_financiamento
           GROUP BY f.id_financiamento
           ORDER BY f.agencia, f.programa""", (codigo or "",))
    admins = consultar(
        """SELECT a.cpf, p.nome FROM administrador a JOIN participante p ON p.cpf = a.cpf
           WHERE a.ativo = 1 AND p.ativo = 1 ORDER BY p.nome""")
    for f in financiamentos:
        f["valor_total"] = float(f["valor_total"])
        f["alocado_outros"] = float(f["alocado_outros"])
        f["ativo"] = bool(f["ativo"])
    for p in participantes:
        p["ativo"] = bool(p["ativo"])
    return {"participantes": participantes, "financiamentos": financiamentos, "admins": admins}


@bp.route("/projetos/novo")
@login_obrigatorio
def novo_projeto():
    dados = {
        "modo": "novo",
        "projeto": {"codigo_projeto": "", "titulo_projeto": "", "descricao": "",
                    "data_inicio": "", "data_fim": "", "situacao": "Em_andamento",
                    "cpf_coordenador": "", "ativo": True},
        "equipe": [], "producoes": [], "financiamentos": [],
        "admins": [g.admin["cpf"]],
    }
    return render_template("admin/projeto_form.html", dados=dados, opcoes=_opcoes_formulario())


@bp.route("/projetos/<codigo>/editar")
@login_obrigatorio
def editar_projeto(codigo):
    projeto = carregar_projeto(codigo)
    exigir_designacao(codigo)
    equipe, producoes, financiamentos = detalhes_projeto(codigo, incluir_producoes_inativas=True)
    designados = [l["cpf_admin"] for l in consultar(
        "SELECT cpf_admin FROM designacao WHERE codigo_projeto = %s", (codigo,))]
    dados = {
        "modo": "editar",
        "projeto": {
            "codigo_projeto": projeto["codigo_projeto"],
            "titulo_projeto": projeto["titulo_projeto"],
            "descricao": projeto["descricao"],
            "data_inicio": data_iso(projeto["data_inicio"]),
            "data_fim": data_iso(projeto["data_fim"]),
            "situacao": projeto["situacao"],
            "cpf_coordenador": projeto["cpf_coordenador"],
            "ativo": bool(projeto["ativo"]),
        },
        "equipe": [{"cpf": v["cpf_participante"], "funcao": v["funcao"],
                    "data_entrada": data_iso(v["data_entrada"]),
                    "data_saida": data_iso(v["data_saida"])} for v in equipe],
        "producoes": [{"codigo_producao": p["codigo_producao"], "titulo": p["titulo_producao"],
                       "tipo": p["tipo_producao"], "ano": p["ano_publicacao"],
                       "meio": p["meio_divulgacao"], "ativo": bool(p["ativo"]),
                       "autores": [a["cpf"] for a in p["autores"]]} for p in producoes],
        "financiamentos": [{"id_financiamento": f["id_financiamento"],
                            "valor_destinado": str(f["valor_destinado"])} for f in financiamentos],
        "admins": designados,
    }
    return render_template("admin/projeto_form.html", dados=dados, opcoes=_opcoes_formulario(codigo))


# ---------------------------------------------------------------- validação

class Erros(list):
    def add(self, msg):
        self.append(msg)


def _validar(dados, modo, codigo_original):
    erros = Erros()
    p = dados.get("projeto") or {}

    codigo = (p.get("codigo_projeto") or "").strip() if modo == "novo" else codigo_original
    titulo = (p.get("titulo_projeto") or "").strip()
    descricao = (p.get("descricao") or "").strip()
    inicio, fim = para_data(p.get("data_inicio")), para_data(p.get("data_fim"))
    situacao = p.get("situacao")
    cpf_coord = p.get("cpf_coordenador") or ""

    # RN09: todos os campos do projeto são obrigatórios
    if not codigo:
        erros.add("Informe o código do projeto.")
    elif not re.fullmatch(r"[A-Za-z0-9\-]{1,8}", codigo):
        erros.add("O código do projeto deve ter até 8 caracteres (letras, números ou hífen).")
    elif modo == "novo" and consultar(
            "SELECT 1 FROM projeto WHERE codigo_projeto = %s", (codigo,), um=True):
        erros.add(f"RN08: já existe um projeto com o código {codigo}.")
    if not titulo:
        erros.add("Informe o título do projeto.")
    elif len(titulo) > 255:
        erros.add("O título deve ter no máximo 255 caracteres.")
    if not descricao:
        erros.add("Informe a descrição do projeto.")
    if not inicio or not fim:
        erros.add("Informe datas de início e de fim válidas.")
    elif fim <= inicio:
        erros.add("RN10: a data de fim deve ser posterior à data de início.")
    if situacao not in SITUACOES:
        erros.add("RN07: escolha a situação (Em andamento, Concluído ou Cancelado).")

    coordenador = consultar(
        "SELECT nome, tipo, ativo FROM participante WHERE cpf = %s", (cpf_coord,), um=True)
    if coordenador is None:
        erros.add("RN05: escolha o coordenador do projeto.")
    elif coordenador["tipo"] != "Docente":
        erros.add("RN06: o coordenador deve ser um docente.")

    # Equipe (RF07, RN11, RN12)
    equipe, vistos = [], set()
    for i, membro in enumerate(dados.get("equipe") or [], start=1):
        cpf = membro.get("cpf") or ""
        pessoa = consultar("SELECT nome FROM participante WHERE cpf = %s", (cpf,), um=True)
        if pessoa is None:
            erros.add(f"Equipe, linha {i}: escolha um participante.")
            continue
        nome = pessoa["nome"]
        if cpf in vistos:
            erros.add(f"Equipe: {nome} aparece mais de uma vez.")
            continue
        vistos.add(cpf)
        funcao = membro.get("funcao")
        if funcao not in FUNCOES:
            erros.add(f"RN11: informe a função de {nome}.")
        elif funcao == "Coordenador" and cpf != cpf_coord:
            erros.add(f"RN05: {nome} não pode ter a função Coordenador; o projeto tem um único coordenador.")
        elif cpf == cpf_coord and funcao != "Coordenador":
            erros.add(f"{nome} é o coordenador e deve ter a função Coordenador.")
        entrada = para_data(membro.get("data_entrada"))
        saida = para_data(membro.get("data_saida")) if membro.get("data_saida") else None
        if entrada is None:
            erros.add(f"RN12: informe a data de entrada de {nome}.")
        elif inicio and fim:
            if entrada < inicio:
                erros.add(f"RN12: a entrada de {nome} é anterior ao início do projeto.")
            if entrada > fim:
                erros.add(f"RN12: a entrada de {nome} é posterior ao término do projeto.")
        if membro.get("data_saida") and saida is None:
            erros.add(f"Data de saída inválida para {nome}.")
        if saida and entrada and saida < entrada:
            erros.add(f"RN12: a saída de {nome} é anterior à entrada.")
        if saida and fim and saida > fim:
            erros.add(f"RN12: a saída de {nome} é posterior ao término do projeto.")
        equipe.append((cpf, funcao, entrada, saida))

    if coordenador is not None and cpf_coord not in vistos and inicio:
        equipe.insert(0, (cpf_coord, "Coordenador", inicio, None))  # coordenador entra na equipe

    # Produções (RF06, RF09, RN16, RN17, RN18)
    producoes = []
    for i, prod in enumerate(dados.get("producoes") or [], start=1):
        rotulo = (prod.get("titulo") or "").strip() or f"produção {i}"
        if not (prod.get("titulo") or "").strip():
            erros.add(f"Produção {i}: informe o título.")
        if prod.get("tipo") not in TIPOS_PRODUCAO:
            erros.add(f"RN17: escolha o tipo de '{rotulo}'.")
        try:
            ano = int(prod.get("ano"))
            if not ANO_MIN <= ano <= ANO_MAX:
                raise ValueError
        except (TypeError, ValueError):
            ano = None
            erros.add(f"Informe um ano de publicação válido para '{rotulo}'.")
        meio = (prod.get("meio") or "").strip()
        if not meio:
            erros.add(f"Informe o meio de divulgação de '{rotulo}'.")
        autores = list(dict.fromkeys(prod.get("autores") or []))
        if not autores:
            erros.add(f"RN16: '{rotulo}' precisa de pelo menos um autor.")
        elif len(consultar(
                f"SELECT cpf FROM participante WHERE cpf IN ({', '.join(['%s'] * len(autores))})",
                autores)) != len(autores):
            erros.add(f"RN16: todos os autores de '{rotulo}' devem ser participantes cadastrados.")
        producoes.append({
            "codigo": prod.get("codigo_producao") or None, "titulo": (prod.get("titulo") or "").strip(),
            "tipo": prod.get("tipo"), "ano": ano, "meio": meio, "autores": autores,
            "ativo": bool(prod.get("ativo", True)),
        })

    # Financiamentos (RF08, RN13, RN14)
    alocacoes, ids = [], set()
    for i, aloc in enumerate(dados.get("financiamentos") or [], start=1):
        try:
            id_fin = int(aloc.get("id_financiamento"))
        except (TypeError, ValueError):
            erros.add(f"Financiamento, linha {i}: escolha um financiamento.")
            continue
        if id_fin in ids:
            erros.add("O mesmo financiamento foi vinculado mais de uma vez.")
            continue
        ids.add(id_fin)
        valor = para_decimal(aloc.get("valor_destinado"))
        if valor is None or valor <= 0:
            erros.add(f"Financiamento, linha {i}: informe um valor destinado maior que zero.")
            continue
        alocacoes.append((id_fin, valor))

    admins = list(dict.fromkeys(dados.get("admins") or []))
    if modo == "novo" and g.admin["cpf"] not in admins:
        admins.insert(0, g.admin["cpf"])
    if not admins:
        erros.add("RF19: designe pelo menos um administrador para o projeto.")
    elif len(consultar(
            f"SELECT cpf FROM administrador WHERE ativo = 1 AND cpf IN ({', '.join(['%s'] * len(admins))})",
            admins)) != len(admins):
        erros.add("RF19: há administrador designado inválido ou inativo.")

    projeto = {"codigo": codigo, "titulo": titulo, "descricao": descricao, "inicio": inicio,
               "fim": fim, "situacao": situacao, "cpf_coordenador": cpf_coord,
               "ativo": bool(p.get("ativo", True))}
    return erros, projeto, equipe, producoes, alocacoes, admins


def _verificar_rn14(alocacoes, codigo, erros):
    """RN14: bloqueia as linhas do financiamento e confere a soma das alocações."""
    for id_fin, valor in alocacoes:
        fin = consultar(
            "SELECT agencia, programa, valor_total FROM financiamento WHERE id_financiamento = %s FOR UPDATE",
            (id_fin,), um=True)
        if fin is None:
            erros.add("Financiamento inexistente.")
            continue
        outros = consultar(
            """SELECT COALESCE(SUM(valor_destinado), 0) AS soma FROM alocacao_financiamento
               WHERE id_financiamento = %s AND codigo_projeto <> %s""", (id_fin, codigo), um=True)["soma"]
        disponivel = Decimal(fin["valor_total"]) - Decimal(outros)
        if valor > disponivel:
            nome = fin["agencia"] + (f" - {fin['programa']}" if fin["programa"] else "")
            erros.add(f"RN14: {nome} só tem {moeda(disponivel)} disponíveis.")


@bp.route("/projetos/salvar", methods=["POST"])
@login_obrigatorio
def salvar_projeto():
    dados = request.get_json(silent=True) or {}
    modo = dados.get("modo")
    codigo_original = dados.get("codigo_original") or ""
    if modo not in ("novo", "editar"):
        abort(400)
    if modo == "editar":
        carregar_projeto(codigo_original)
        exigir_designacao(codigo_original)

    erros, projeto, equipe, producoes, alocacoes, admins = _validar(dados, modo, codigo_original)
    codigo = projeto["codigo"]
    try:
        _verificar_rn14(alocacoes, codigo, erros)  # trava os financiamentos até o commit
        if erros:
            rollback()
            return jsonify(ok=False, erros=erros), 422

        valores = (projeto["titulo"], projeto["descricao"], projeto["inicio"], projeto["fim"],
                   projeto["situacao"], projeto["cpf_coordenador"], projeto["ativo"])
        if modo == "novo":
            executar("""INSERT INTO projeto (titulo_projeto, descricao, data_inicio, data_fim,
                            situacao, cpf_coordenador, ativo, codigo_projeto)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""", valores + (codigo,))
        else:
            executar("""UPDATE projeto SET titulo_projeto = %s, descricao = %s, data_inicio = %s,
                            data_fim = %s, situacao = %s, cpf_coordenador = %s, ativo = %s
                        WHERE codigo_projeto = %s""", valores + (codigo,))

        # Associações: substituídas pelo conteúdo do formulário
        executar("DELETE FROM vinculo WHERE codigo_projeto = %s", (codigo,))
        for cpf, funcao, entrada, saida in equipe:
            executar("""INSERT INTO vinculo (cpf_participante, codigo_projeto, funcao, data_entrada, data_saida)
                        VALUES (%s, %s, %s, %s, %s)""", (cpf, codigo, funcao, entrada, saida))

        executar("DELETE FROM alocacao_financiamento WHERE codigo_projeto = %s", (codigo,))
        for id_fin, valor in alocacoes:
            executar("""INSERT INTO alocacao_financiamento (id_financiamento, codigo_projeto, valor_destinado)
                        VALUES (%s, %s, %s)""", (id_fin, codigo, valor))

        executar("DELETE FROM designacao WHERE codigo_projeto = %s", (codigo,))
        for cpf in admins:
            executar("INSERT INTO designacao (cpf_admin, codigo_projeto) VALUES (%s, %s)", (cpf, codigo))

        # Produções são entidades: atualizadas ou criadas, nunca excluídas (RN19)
        existentes = {l["codigo_producao"] for l in consultar(
            "SELECT codigo_producao FROM producao_cientifica WHERE codigo_projeto = %s", (codigo,))}
        proximo = max([int(c) for c in existentes if c.isdigit()] + [0]) + 1
        for prod in producoes:
            campos = (prod["titulo"], prod["tipo"], prod["ano"], prod["meio"], prod["ativo"])
            if prod["codigo"] in existentes:
                executar("""UPDATE producao_cientifica SET titulo_producao = %s, tipo_producao = %s,
                                ano_publicacao = %s, meio_divulgacao = %s, ativo = %s
                            WHERE codigo_projeto = %s AND codigo_producao = %s""",
                         campos + (codigo, prod["codigo"]))
                cod_prod = prod["codigo"]
            else:
                cod_prod = str(proximo)
                proximo += 1
                executar("""INSERT INTO producao_cientifica (titulo_producao, tipo_producao,
                                ano_publicacao, meio_divulgacao, ativo, codigo_projeto, codigo_producao)
                            VALUES (%s, %s, %s, %s, %s, %s, %s)""", campos + (codigo, cod_prod))
            executar("DELETE FROM autoria WHERE codigo_projeto = %s AND codigo_producao = %s",
                     (codigo, cod_prod))
            for cpf in prod["autores"]:
                executar("""INSERT INTO autoria (cpf_autor, codigo_projeto, codigo_producao)
                            VALUES (%s, %s, %s)""", (cpf, codigo, cod_prod))
        commit()
    except pymysql.err.IntegrityError as erro:
        rollback()
        return jsonify(ok=False, erros=[f"O banco recusou os dados: {erro.args[-1]}"]), 422
    except Exception:
        rollback()
        raise

    flash("Projeto cadastrado com sucesso." if modo == "novo" else "Projeto atualizado.", "sucesso")
    return jsonify(ok=True, redirect=url_for("publico.projeto", codigo=codigo))
