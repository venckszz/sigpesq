import os

import pymysql
from dotenv import load_dotenv
from flask import Flask, render_template

from . import admin, auth, cadastros, db, publico, rotulos


def create_app():
    load_dotenv()
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.getenv("SIGPESQ_SECRET_KEY", "dev-somente-local"),
        DB_HOST=os.getenv("SIGPESQ_DB_HOST", "127.0.0.1"),
        DB_PORT=int(os.getenv("SIGPESQ_DB_PORT", "3306")),
        DB_USER=os.getenv("SIGPESQ_DB_USER", "root"),
        DB_PASSWORD=os.getenv("SIGPESQ_DB_PASSWORD", ""),
        DB_NAME=os.getenv("SIGPESQ_DB_NAME", "sigpesq"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )

    app.teardown_appcontext(db.close_db)
    rotulos.registrar(app)
    auth.registrar(app)

    app.register_blueprint(publico.bp)
    app.register_blueprint(auth.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(cadastros.bp)

    @app.errorhandler(pymysql.err.OperationalError)
    def banco_indisponivel(erro):
        app.logger.error("Falha no banco: %s", erro)
        return render_template(
            "erro.html",
            titulo="Banco de dados indisponível",
            mensagem="Não foi possível conectar ao MySQL. Verifique o arquivo .env "
            "e se o script de criação do banco foi executado.",
        ), 503

    @app.errorhandler(403)
    def proibido(_):
        return render_template(
            "erro.html",
            titulo="Acesso negado",
            mensagem="Você não está designado para alterar este projeto.",
        ), 403

    @app.errorhandler(404)
    def nao_encontrado(_):
        return render_template(
            "erro.html",
            titulo="Página não encontrada",
            mensagem="O endereço ou registro procurado não existe.",
        ), 404

    return app
