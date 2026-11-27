"""Área do administrador: painel, meus projetos (RF19) e cadastro/edição de projeto (RF04-RF09)."""

import re

import pymysql
from flask import Blueprint, abort, flash, g, jsonify, render_template, request, url_for

from .auth import exigir_designacao, login_obrigatorio
from .db import commit, consultar, executar, rollback
from .publico import (ORDENACOES, buscar_projetos, carregar_projeto, detalhes_projeto,
                      filtros_da_requisicao)
from .rotulos import (AGENCIAS_SUGERIDAS, COORDENADOR, DOCENTE, EM_ANDAMENTO, FUNCOES, SITUACOES,
                      TIPOS_FOMENTO_SUGERIDOS, TIPOS_PRODUCAO, codigo as codigo_da_lista, data_iso,
                      para_data, para_decimal)

bp = Blueprint("admin", __name__, url_prefix="/admin")

ANO_MIN, ANO_MAX = 1900, 2100
DESCRICAO_MAX = 2000  # projeto.descricao é varchar(2000)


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

def _sugestoes(coluna, padrao):
    """Valores já usados em financiamento + sugestões fixas (para os campos de texto livre)."""
    usados = [l[coluna] for l in consultar(f"SELECT DISTINCT {coluna} FROM financiamento ORDER BY {coluna}")]
    return list(dict.fromkeys(padrao + usados))


def _opcoes_formulario():
    participantes = consultar(
        "SELECT cpf, nome, tipo, email_institucional, ativo FROM participante ORDER BY nome")
    admins = consultar(
        """SELECT a.cpf, p.nome FROM administrador a JOIN participante p ON p.cpf = a.cpf
           WHERE a.ativo = 1 AND p.ativo = 1 ORDER BY p.nome""")
    for p in participantes:
        p["ativo"] = bool(p["ativo"])
    return {"participantes": participantes, "admins": admins,
            "agencias": _sugestoes("agencia", AGENCIAS_SUGERIDAS),
            "tipos_fomento": _sugestoes("tipo_fomento", TIPOS_FOMENTO_SUGERIDOS)}


@bp.route("/projetos/novo")
@login_obrigatorio
def novo_projeto():
    dados = {
        "modo": "novo",
        "projeto": {"codigo_projeto": "", "titulo_projeto": "", "descricao": "",
                    "data_inicio": "", "data_fim": "", "situacao": EM_ANDAMENTO,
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
    equipe, producoes, financiamentos = detalhes_projeto(codigo, incluir_inativos=True)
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
        "financiamentos": [{"programa": f["programa"], "agencia": f["agencia"],
                            "tipo_fomento": f["tipo_fomento"],
                            "valor_total": str(f["valor_total"]).replace(".", ","),
                            "data_inicio": data_iso(f["data_inicio"]),
                            "data_fim": data_iso(f["data_fim"]),
                            "ativo": bool(f["ativo"])} for f in financiamentos],
        "admins": designados,
    }
    return render_template("admin/projeto_form.html", dados=dados, opcoes=_opcoes_formulario())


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
    situacao = codigo_da_lista(p.get("situacao"), SITUACOES)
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
    elif len(descricao) > DESCRICAO_MAX:
        erros.add(f"A descrição deve ter no máximo {DESCRICAO_MAX} caracteres.")
    if not inicio or not fim:
        erros.add("Informe datas de início e de fim válidas.")
    elif fim <= inicio:
        erros.add("RN10: a data de fim deve ser posterior à data de início.")
    if situacao is None:
        erros.add("RN07: escolha a situação (Em andamento, Concluído ou Cancelado).")

    coordenador = consultar(
        "SELECT nome, tipo, ativo FROM participante WHERE cpf = %s", (cpf_coord,), um=True)
    if coordenador is None:
        erros.add("RN05: escolha o coordenador do projeto.")
    elif coordenador["tipo"] != DOCENTE:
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
        funcao = codigo_da_lista(membro.get("funcao"), FUNCOES)
        if funcao is None:
            erros.add(f"RN11: informe a função de {nome}.")
        elif funcao == COORDENADOR and cpf != cpf_coord:
            erros.add(f"RN05: {nome} não pode ter a função Coordenador; o projeto tem um único coordenador.")
        elif cpf == cpf_coord and funcao != COORDENADOR:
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
        equipe.insert(0, (cpf_coord, COORDENADOR, inicio, None))  # coordenador entra na equipe

    # Produções (RF06, RF09, RN16, RN17, RN18)
    producoes = []
    for i, prod in enumerate(dados.get("producoes") or [], start=1):
        rotulo = (prod.get("titulo") or "").strip() or f"produção {i}"
        if not (prod.get("titulo") or "").strip():
            erros.add(f"Produção {i}: informe o título.")
        tipo_producao = codigo_da_lista(prod.get("tipo"), TIPOS_PRODUCAO)
        if tipo_producao is None:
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
            "tipo": tipo_producao, "ano": ano, "meio": meio, "autores": autores,
            "ativo": bool(prod.get("ativo", True)),
        })

    # Financiamentos (RF08, RN13): cada um pertence a este projeto; chave = (codigo_projeto, programa)
    ja_cadastrados = set()
    if modo == "editar":
        ja_cadastrados = {l["programa"].casefold() for l in consultar(
            "SELECT programa FROM financiamento WHERE codigo_projeto = %s", (codigo,))}
    financiamentos, programas = [], set()
    for i, fin in enumerate(dados.get("financiamentos") or [], start=1):
        programa = (fin.get("programa") or "").strip()
        existente = bool(fin.get("existente"))
        rotulo = programa or f"financiamento {i}"
        if not programa:
            erros.add(f"Financiamento {i}: informe o programa (ele identifica o financiamento no projeto).")
        elif len(programa) > 100:
            erros.add(f"Financiamento {i}: o programa deve ter no máximo 100 caracteres.")
        elif programa.casefold() in programas:
            erros.add(f"O programa '{programa}' aparece mais de uma vez neste projeto.")
        elif existente and programa.casefold() not in ja_cadastrados:
            erros.add(f"O financiamento '{programa}' não existe mais neste projeto. Recarregue a página.")
        elif not existente and programa.casefold() in ja_cadastrados:
            erros.add(f"Já existe um financiamento do programa '{programa}' neste projeto.")
        programas.add(programa.casefold())
        agencia = (fin.get("agencia") or "").strip()
        tipo_fomento = (fin.get("tipo_fomento") or "").strip()
        if not agencia or len(agencia) > 100:
            erros.add(f"Informe a agência financiadora de '{rotulo}' (até 100 caracteres).")
        if not tipo_fomento or len(tipo_fomento) > 50:
            erros.add(f"Informe o tipo de fomento de '{rotulo}' (até 50 caracteres).")
        valor = para_decimal(fin.get("valor_total"))
        if valor is None or valor <= 0:
            erros.add(f"Informe um valor total maior que zero para '{rotulo}'.")
        f_inicio, f_fim = para_data(fin.get("data_inicio")), para_data(fin.get("data_fim"))
        if not f_inicio or not f_fim:
            erros.add(f"Informe o período de vigência de '{rotulo}'.")
        elif f_fim <= f_inicio:
            erros.add(f"O fim da vigência de '{rotulo}' deve ser posterior ao início.")
        financiamentos.append({
            "programa": programa, "existente": existente, "agencia": agencia,
            "tipo_fomento": tipo_fomento, "valor": valor, "inicio": f_inicio, "fim": f_fim,
            "ativo": bool(fin.get("ativo", True)) if existente else True,
        })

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
    return erros, projeto, equipe, producoes, financiamentos, admins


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

    erros, projeto, equipe, producoes, financiamentos, admins = _validar(dados, modo, codigo_original)
    codigo = projeto["codigo"]
    try:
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

        # Financiamentos pertencem ao projeto (1:N): atualizados ou criados, nunca excluídos (RN19).
        # O programa faz parte da chave, por isso não muda depois de cadastrado.
        for fin in financiamentos:
            campos = (fin["agencia"], fin["tipo_fomento"], fin["valor"], fin["inicio"], fin["fim"],
                      fin["ativo"], codigo, fin["programa"])
            if fin["existente"]:
                executar("""UPDATE financiamento SET agencia = %s, tipo_fomento = %s, valor_total = %s,
                                data_inicio = %s, data_fim = %s, ativo = %s
                            WHERE codigo_projeto = %s AND programa = %s""", campos)
            else:
                executar("""INSERT INTO financiamento (agencia, tipo_fomento, valor_total, data_inicio,
                                data_fim, ativo, codigo_projeto, programa)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""", campos)
        commit()
    except pymysql.err.IntegrityError as erro:
        rollback()
        return jsonify(ok=False, erros=[f"O banco recusou os dados: {erro.args[-1]}"]), 422
    except Exception:
        rollback()
        raise

    flash("Projeto cadastrado com sucesso." if modo == "novo" else "Projeto atualizado.", "sucesso")
    return jsonify(ok=True, redirect=url_for("publico.projeto", codigo=codigo))
