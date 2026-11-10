"""Acesso ao MySQL. O app NÃO cria tabelas!"""

import pymysql
from flask import current_app, g


def get_db():
    if "db" not in g:
        cfg = current_app.config
        g.db = pymysql.connect(
            host=cfg["DB_HOST"],
            port=cfg["DB_PORT"],
            user=cfg["DB_USER"],
            password=cfg["DB_PASSWORD"],
            database=cfg["DB_NAME"],
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False,
        )
    return g.db


def close_db(_erro=None):
    conexao = g.pop("db", None)
    if conexao is not None:
        conexao.close()


def consultar(sql, params=(), um=False):
    with get_db().cursor() as cur:
        cur.execute(sql, params)
        linhas = cur.fetchall()
    if um:
        return linhas[0] if linhas else None
    return linhas


def executar(sql, params=()):
    with get_db().cursor() as cur:
        cur.execute(sql, params)
        return cur.lastrowid


def commit():
    get_db().commit()


def rollback():
    get_db().rollback()
