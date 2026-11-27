"""Telas públicas: início, pesquisa (RF18), resultados e consulta de projeto (RF02, RF11, RF12)."""

import math

from flask import Blueprint, abort, g, redirect, render_template, request, url_for

from .auth import pode_editar
from .db import consultar
from .rotulos import SITUACOES, codigo

bp = Blueprint("publico", __name__)

POR_PAGINA = 10
ORDENACOES = {
    "titulo": ("Título", "p.titulo_projeto"),
    "coordenador": ("Coordenador", "c.nome"),
    # situacao é um código INT; a ordem dos códigos é Em andamento, Concluído, Cancelado
    "situacao": ("Situação", "p.situacao"),
    "codigo": ("Código", "p.codigo_projeto"),
}
CAMPOS_FILTRO = ("codigo", "titulo", "coordenador", "situacao", "participante", "agencia")


def agencias_cadastradas():
    return [l["agencia"] for l in consultar(
        "SELECT DISTINCT agencia FROM financiamento ORDER BY agencia")]


def filtros_da_requisicao():
    return {campo: request.args.get(campo, "").strip() for campo in CAMPOS_FILTRO}


def buscar_projetos(filtros, ordem="titulo", pagina=1, somente_designados_de=None):
    """Monta a consulta de projetos a partir dos filtros (RF10, RF18)."""
    condicoes, params = [], []
    joins = "JOIN participante c ON c.cpf = p.cpf_coordenador"

    if somente_designados_de:
        joins += " JOIN designacao d ON d.codigo_projeto = p.codigo_projeto AND d.cpf_admin = %s"
        params.append(somente_designados_de)
    if g.admin is None:
        condicoes.append("p.ativo = 1")  # visitantes só veem projetos ativos
    if filtros.get("codigo"):
        condicoes.append("p.codigo_projeto LIKE %s")
        params.append(f"%{filtros['codigo']}%")
    if filtros.get("titulo"):
        condicoes.append("(p.titulo_projeto LIKE %s OR p.descricao LIKE %s)")
        params += [f"%{filtros['titulo']}%"] * 2
    if filtros.get("coordenador"):
        condicoes.append("c.nome LIKE %s")
        params.append(f"%{filtros['coordenador']}%")
    situacao = codigo(filtros.get("situacao"), SITUACOES)
    if situacao is not None:
        condicoes.append("p.situacao = %s")
        params.append(situacao)
    if filtros.get("participante"):
        condicoes.append("""EXISTS (SELECT 1 FROM vinculo v
                JOIN participante pa ON pa.cpf = v.cpf_participante
                WHERE v.codigo_projeto = p.codigo_projeto AND pa.nome LIKE %s)""")
        params.append(f"%{filtros['participante']}%")
    if filtros.get("agencia"):
        condicoes.append("""EXISTS (SELECT 1 FROM financiamento f
                WHERE f.id_financiamento = p.id_financiamento AND f.agencia = %s AND f.ativo = 1)""")
        params.append(filtros["agencia"])

    where = ("WHERE " + " AND ".join(condicoes)) if condicoes else ""
    total = consultar(f"SELECT COUNT(*) AS n FROM projeto p {joins} {where}", params, um=True)["n"]

    coluna = ORDENACOES.get(ordem, ORDENACOES["titulo"])[1]
    paginas = max(1, math.ceil(total / POR_PAGINA))
    pagina = min(max(1, pagina), paginas)
    projetos = consultar(
        f"""SELECT p.codigo_projeto, p.titulo_projeto, p.situacao, p.ativo, c.nome AS coordenador
            FROM projeto p {joins} {where}
            ORDER BY {coluna}, p.codigo_projeto
            LIMIT %s OFFSET %s""",
        params + [POR_PAGINA, (pagina - 1) * POR_PAGINA])

    if g.admin:
        designados = {l["codigo_projeto"] for l in consultar(
            "SELECT codigo_projeto FROM designacao WHERE cpf_admin = %s", (g.admin["cpf"],))}
        for projeto in projetos:
            projeto["editavel"] = projeto["codigo_projeto"] in designados
    return projetos, total, pagina, paginas


def _pagina_atual():
    try:
        return int(request.args.get("pagina", 1))
    except ValueError:
        return 1


@bp.route("/")
def inicio():
    if g.admin:
        return redirect(url_for("admin.painel"))
    return render_template("inicio.html", agencias=agencias_cadastradas(), filtros={})


@bp.route("/pesquisa")
def pesquisa():
    return render_template("pesquisa.html", agencias=agencias_cadastradas(), filtros=filtros_da_requisicao())


@bp.route("/resultados")
def resultados():
    filtros = filtros_da_requisicao()
    ordem = request.args.get("ordem", "titulo")
    projetos, total, pagina, paginas = buscar_projetos(filtros, ordem, _pagina_atual())
    return render_template(
        "resultados.html", titulo="Resultado da pesquisa", projetos=projetos, total=total,
        pagina=pagina, paginas=paginas, ordem=ordem, ordenacoes=ORDENACOES,
        endpoint="publico.resultados", filtros=filtros)


def carregar_projeto(codigo):
    projeto = consultar(
        """SELECT p.*, c.nome AS coordenador FROM projeto p
           JOIN participante c ON c.cpf = p.cpf_coordenador
           WHERE p.codigo_projeto = %s""", (codigo,), um=True)
    if projeto is None:
        abort(404)
    return projeto


def detalhes_projeto(codigo, incluir_inativos=False):
    # funcao é um código INT na ordem Coordenador, Bolsista, Colaborador
    equipe = consultar(
        """SELECT v.*, pa.nome, pa.tipo, pa.cpf, pa.email_institucional
           FROM vinculo v JOIN participante pa ON pa.cpf = v.cpf_participante
           WHERE v.codigo_projeto = %s
           ORDER BY v.funcao, pa.nome""",
        (codigo,))
    filtro_ativo = "" if incluir_inativos else "AND ativo = 1"
    producoes = consultar(
        f"""SELECT pc.* FROM producao_cientifica pc
            WHERE pc.codigo_projeto = %s {filtro_ativo}
            ORDER BY pc.ano_publicacao DESC, pc.titulo_producao""", (codigo,))
    autores = consultar(
        """SELECT au.codigo_producao, pa.cpf, pa.nome FROM autoria au
           JOIN participante pa ON pa.cpf = au.cpf_autor
           WHERE au.codigo_projeto = %s ORDER BY pa.nome""", (codigo,))
    for producao in producoes:
        producao["autores"] = [a for a in autores if a["codigo_producao"] == producao["codigo_producao"]]
    # 1:N: o projeto é apoiado por no máximo um financiamento (projeto.id_financiamento)
    financiamento = consultar(
        f"""SELECT f.* FROM financiamento f JOIN projeto p ON p.id_financiamento = f.id_financiamento
            WHERE p.codigo_projeto = %s {'' if incluir_inativos else 'AND f.ativo = 1'}""", (codigo,), um=True)
    return equipe, producoes, financiamento


@bp.route("/projeto/<codigo>")
def projeto(codigo):
    dados = carregar_projeto(codigo)
    if not dados["ativo"] and g.admin is None:
        abort(404)
    equipe, producoes, financiamento = detalhes_projeto(codigo)
    return render_template(
        "projeto.html", projeto=dados, equipe=equipe, producoes=producoes,
        financiamento=financiamento, editavel=pode_editar(codigo),
        aba=request.args.get("aba", "informacoes"))


@bp.route("/projeto/<codigo>/relatorio")
def relatorio(codigo):
    """Relatório do projeto para impressão / PDF (mesmas regras de acesso da consulta)."""
    dados = carregar_projeto(codigo)
    if not dados["ativo"] and g.admin is None:
        abort(404)
    equipe, producoes, financiamento = detalhes_projeto(codigo)
    return render_template(
        "relatorio.html", projeto=dados, equipe=equipe, producoes=producoes,
        financiamento=financiamento)
