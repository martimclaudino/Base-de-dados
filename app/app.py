#!/usr/bin/python3
# Copyright (c) BDist Development Team
# Distributed under the terms of the Modified BSD License.
import os
from logging.config import dictConfig
from datetime import datetime, timedelta

from flask import Flask, jsonify, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from psycopg_pool import ConnectionPool
from psycopg.rows import namedtuple_row
from psycopg.errors import UniqueViolation, CheckViolation

dictConfig(
    {
        "version": 1,
        "formatters": {
            "default": {
                "format": "[%(asctime)s] %(levelname)s in %(module)s:%(lineno)s - %(funcName)20s(): %(message)s",
            }
        },
        "handlers": {
            "wsgi": {
                "class": "logging.StreamHandler",
                "stream": "ext://flask.logging.wsgi_errors_stream",
                "formatter": "default",
            }
        },
        "root": {"level": "INFO", "handlers": ["wsgi"]},
    }
)

RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")

app = Flask(__name__)
app.config.from_prefixed_env()
log = app.logger
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["200 per day", "50 per hour"],
    storage_uri=RATELIMIT_STORAGE_URI,
)

# Use the DATABASE_URL environment variable if it exists, otherwise use the default.
# Use the format postgres://username:password@hostname/database_name to connect to the database.
DATABASE_URL = os.environ.get("DATABASE_URL", "postgres://aviacao:aviacao@postgres/aviacao")

pool = ConnectionPool(
    conninfo=DATABASE_URL,
    kwargs={
        "autocommit": True,  # If True don’t start transactions automatically.
        "row_factory": namedtuple_row,
    },
    min_size=4,
    max_size=10,
    open=True,
    # check=ConnectionPool.check_connection,
    name="postgres_pool",
    timeout=5,
)

@app.route("/", methods=["GET"])
def lista_aeroportos():
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT nome, cidade FROM aeroporto ORDER BY cidade, nome;")
            aeroportos = cur.fetchall()
    return jsonify([{"nome": a[0], "cidade": a[1]} for a in aeroportos]), 200

@app.route("/voos/<partida>/", methods=["GET"])
def lista_voos_partida(partida):
    now = datetime.now()
    later = now + timedelta(hours=12)
    with pool.connection() as conn:
        with conn.cursor(row_factory=namedtuple_row) as cur:
            cur.execute("""
                SELECT no_serie, hora_partida, chegada
                FROM voo
                WHERE partida = %(partida)s
                  AND hora_partida BETWEEN %(now)s AND %(later)s
                ORDER BY hora_partida
            """, {"partida": partida, "now": now, "later": later})
            voos = cur.fetchall()
    return jsonify([{"chegada": v[2], "numero de serie do aviao": v[0], "hora de partida": v[1]} for v in voos]), 200 

@app.route("/voos/<partida>/<chegada>/", methods=["GET"])
def lista_voos_disponiveis(partida, chegada):
    now = datetime.now()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT v.no_serie, v.hora_partida
                FROM voo v
                WHERE v.partida = %(partida)s AND v.chegada = %(chegada)s AND hora_partida >= %(now)s
                  AND EXISTS (
                    SELECT 1 FROM assento a
                    WHERE a.no_serie = v.no_serie
                    AND NOT EXISTS (
                        SELECT 1 FROM bilhete b
                        WHERE b.voo_id = v.id AND b.lugar = a.lugar AND b.no_serie = a.no_serie
                    )
                  )
                ORDER BY v.hora_partida
                LIMIT 3
            """, {"partida": partida, "chegada": chegada, "now": now})
            voos = cur.fetchall()
    return jsonify([{"numero de serie do aviao": v[0], "hora de partida": v[1]}  for v in voos]), 200

@app.route("/compra/<int:voo>/", methods=["POST"])
def compra_bilhetes(voo):
    """
    Espera JSON:
    {
        "nif_cliente": "123456789",
        "bilhetes": [
            {"nome": "João Silva", "prim_classe": true},
            {"nome": "Maria Costa", "prim_classe": false}
        ]
    }
    """
   
    data = request.get_json()
    if not data or "nif_cliente" not in data or "bilhetes" not in data:
        return jsonify({"message": "Dados em falta.", "status": "error"}), 400

    bilhetes = data["bilhetes"]
    if not isinstance(bilhetes, list) or not bilhetes:
        return jsonify({"message": "Lista de bilhetes inválida.", "status": "error"}), 400

    try:
        with pool.connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    # Verifica hora de partida do voo
                    cur.execute("SELECT hora_partida FROM voo WHERE id = %s", (voo,))
                    row = cur.fetchone()
                    hora_partida = row[0] if row else None
                    hora_sistema = datetime.now()
                    if not hora_partida or hora_partida <= hora_sistema:
                        return jsonify({
                            "message": "Não é possível comprar bilhetes para voos que já partiram.",
                            "status": "error",
                            "hora_sistema": str(hora_sistema),
                            "hora_partida_voo": str(hora_partida) if hora_partida else None
                        }), 400

                    # Cria a venda
                    now = datetime.now()
                    cur.execute(
                        "INSERT INTO venda (nif_cliente, hora) VALUES (%s, NOW()) RETURNING codigo_reserva;",
                        (data["nif_cliente"],)
                    )
                    codigo_reserva = cur.fetchone().codigo_reserva

                    # Para cada bilhete, tenta inserir
                    for b in bilhetes:
                        # Procura um assento livre da classe pedida
                        cur.execute("""
                            SELECT lugar, no_serie FROM assento
                            WHERE prim_classe = %s
                              AND no_serie = (SELECT no_serie FROM voo WHERE id = %s)
                              AND lugar NOT IN (
                                  SELECT lugar FROM bilhete WHERE voo_id = %s  AND LUGAR IS NOT NULL
                              )
                            LIMIT 1;
                        """, (b["prim_classe"], voo, voo))
                        assento = cur.fetchone()
                        if not assento:
                            raise Exception("Não há assentos disponíveis para a classe pedida.")

                        cur.execute("""
                            INSERT INTO bilhete (voo_id, codigo_reserva, nome_passegeiro, preco, prim_classe, no_serie)
                            VALUES (%s, %s, %s, %s, %s, %s)
                        """, (
                            voo, codigo_reserva, b["nome"], 100 if b["prim_classe"] else 50,
                            b["prim_classe"], assento.no_serie
                        ))
        return jsonify({"message": "Compra realizada com sucesso.", "código de reserva da venda": codigo_reserva, "status": "success"}), 201
    except Exception as e:
        return jsonify({
            "message": str(e),
            "status": "error",
            "hora_sistema": str(datetime.now()),
            "hora_partida_voo": str(hora_partida[0]) if 'hora_partida' in locals() and hora_partida else None
        }), 400

@app.route("/checkin/<int:bilhete>/", methods=["POST"])
def checkin_bilhete(bilhete):
    """
    Faz o check-in de um bilhete, atribuindo-lhe automaticamente um assento da classe correspondente.
    """
    try:
        with pool.connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    # Buscar info do bilhete
                    cur.execute("""
                        SELECT voo_id, prim_classe, no_serie FROM bilhete WHERE id = %s
                    """, (bilhete,))
                    b = cur.fetchone()
                    if not b:
                        return jsonify({"message": "Bilhete não encontrado.", "status": "error"}), 404

                    # Se já tem lugar, não faz nada
                    cur.execute("""
                        SELECT lugar FROM bilhete WHERE id = %s AND lugar IS NOT NULL
                    """, (bilhete,))
                    if cur.fetchone():
                        return jsonify({"message": "Bilhete já tem assento atribuído.", "status": "error"}), 400

                    # Procura assento livre da classe
                    cur.execute("""
                        SELECT lugar FROM assento
                        WHERE prim_classe = %s AND no_serie = %s
                        AND lugar NOT IN (
                            SELECT lugar FROM bilhete WHERE voo_id = %s AND no_serie = %s AND lugar IS NOT NULL
                        )
                        LIMIT 1;
                    """, (b.prim_classe, b.no_serie, b.voo_id, b.no_serie))
                    assento = cur.fetchone()
                    if not assento:
                        return jsonify({"message": "Não há assentos disponíveis para check-in.", "status": "error"}), 400

                    # Atualiza o bilhete com o assento
                    cur.execute("""
                        UPDATE bilhete SET lugar = %s WHERE id = %s
                    """, (assento.lugar, bilhete))
        return jsonify({"message": "Check-in realizado com sucesso.",
                        "assento": assento,
                        "status": "success"}), 200
    except Exception as e:
        return jsonify({"message": str(e), "status": "error"}), 400

@app.route("/ping", methods=("GET",))
@limiter.exempt
def ping():
    log.debug("ping!")
    return jsonify({"message": "pong!", "status": "success"})


if __name__ == "__main__":
    app.run()
