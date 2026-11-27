"""Códigos inteiros das listas fechadas (o banco guarda INT; o app valida e mostra o rótulo), rótulos e filtros."""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

# Códigos gravados no banco (colunas INT). A ordem dos códigos é a ordem de exibição.
DOCENTE, DISCENTE, TECNICO_ADMINISTRATIVO = 1, 2, 3
EM_ANDAMENTO, CONCLUIDO, CANCELADO = 1, 2, 3
COORDENADOR, BOLSISTA, COLABORADOR = 1, 2, 3
ARTIGO, CAPITULO_LIVRO, SOFTWARE, RELATORIO_TECNICO = 1, 2, 3, 4

TIPOS_PARTICIPANTE = {
    DOCENTE: "Docente",
    DISCENTE: "Discente",
    TECNICO_ADMINISTRATIVO: "Técnico-Administrativo",
}
SITUACOES = {
    EM_ANDAMENTO: "Em andamento",
    CONCLUIDO: "Concluído",
    CANCELADO: "Cancelado",
}
# classe CSS da barra colorida do card de resultado
CLASSES_SITUACAO = {EM_ANDAMENTO: "em-andamento", CONCLUIDO: "concluido", CANCELADO: "cancelado"}
FUNCOES = {
    COORDENADOR: "Coordenador",
    BOLSISTA: "Bolsista",
    COLABORADOR: "Colaborador",
}
TIPOS_PRODUCAO = {
    ARTIGO: "Artigo",
    CAPITULO_LIVRO: "Capítulo de livro",
    SOFTWARE: "Software",
    RELATORIO_TECNICO: "Relatório técnico",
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


def codigo(valor, lista):
    """Converte o valor recebido (form, JSON ou URL) no código inteiro, ou None se não for da lista."""
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        return None
    return numero if numero in lista else None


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
        classe_situacao=lambda v: CLASSES_SITUACAO.get(v, ""),
        tipo_participante=lambda v: TIPOS_PARTICIPANTE.get(v, v),
        funcao=lambda v: FUNCOES.get(v, v),
        tipo_producao=lambda v: TIPOS_PRODUCAO.get(v, v),
    )
    from .icones import icone

    app.jinja_env.globals.update(
        icone=icone,
        SITUACOES=SITUACOES,
        TIPOS_PARTICIPANTE=TIPOS_PARTICIPANTE,
        FUNCOES=FUNCOES,
        TIPOS_PRODUCAO=TIPOS_PRODUCAO,
        DOCENTE=DOCENTE,
        COORDENADOR=COORDENADOR,
        BOLSISTA=BOLSISTA,
    )
