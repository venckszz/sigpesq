"""Valores dos ENUMs do banco, rótulos para exibição e filtros de formatação."""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

TIPOS_PARTICIPANTE = {
    "Docente": "Docente",
    "Discente": "Discente",
    "Tecnico_Administrativo": "Técnico-Administrativo",
}
SITUACOES = {
    "Em_andamento": "Em andamento",
    "Concluido": "Concluído",
    "Cancelado": "Cancelado",
}
FUNCOES = {
    "Coordenador": "Coordenador",
    "Bolsista": "Bolsista",
    "Colaborador": "Colaborador",
}
TIPOS_PRODUCAO = {
    "Artigo": "Artigo",
    "Capitulo_Livro": "Capítulo de livro",
    "Software": "Software",
    "Relatorio_Tecnico": "Relatório técnico",
}
TIPOS_FOMENTO_SUGERIDOS = ["Bolsa", "Auxílio", "Convênio"]
AGENCIAS_SUGERIDAS = ["CNPq", "CAPES", "FAPES", "FINEP"]


def data_br(valor):
    if not valor:
        return "-"
    if isinstance(valor, (date, datetime)):
        return valor.strftime("%d/%m/%Y")
    return str(valor)


def data_iso(valor):
    if isinstance(valor, (date, datetime)):
        return valor.strftime("%Y-%m-%d")
    return valor or ""


def moeda(valor):
    if valor is None:
        return "-"
    texto = f"{Decimal(valor):,.2f}"
    return "R$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")


def cpf_formatado(cpf):
    if cpf and len(cpf) == 11:
        return f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"
    return cpf or ""


def somente_digitos(texto):
    return re.sub(r"\D", "", texto or "")


def para_data(texto):
    try:
        return datetime.strptime((texto or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def para_decimal(texto):
    if texto is None:
        return None
    bruto = str(texto).strip().replace("R$", "").replace(" ", "")
    if "," in bruto:  # formato brasileiro 1.234,56
        bruto = bruto.replace(".", "").replace(",", ".")
    try:
        valor = Decimal(bruto)
    except InvalidOperation:
        return None
    return valor.quantize(Decimal("0.01"))


def registrar(app):
    app.jinja_env.filters.update(
        data_br=data_br,
        data_iso=data_iso,
        moeda=moeda,
        cpf=cpf_formatado,
        situacao=lambda v: SITUACOES.get(v, v),
        tipo_participante=lambda v: TIPOS_PARTICIPANTE.get(v, v),
        tipo_producao=lambda v: TIPOS_PRODUCAO.get(v, v),
    )
    from .icones import icone

    app.jinja_env.globals.update(
        icone=icone,
        SITUACOES=SITUACOES,
        TIPOS_PARTICIPANTE=TIPOS_PARTICIPANTE,
        FUNCOES=FUNCOES,
        TIPOS_PRODUCAO=TIPOS_PRODUCAO,
    )
