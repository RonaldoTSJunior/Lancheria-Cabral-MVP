import csv
import io
import os
import secrets
import time
from datetime import datetime
from functools import wraps

from dotenv import load_dotenv
from flask import (
    Flask,
    Response,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from database import get_db_connection, init_db

load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", secrets.token_hex(32))
app.config["DEBUG"] = os.getenv("FLASK_DEBUG", "False").lower() == "true"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.getenv("SESSION_COOKIE_SECURE", "False").lower() == "true"

# Usuários do MVP com hash PBKDF2-HMAC-SHA256 + salt
USERS = {
    "balcao": {
        "nome": "Balcão / Cozinha",
        "perfil": "operacao",
        "password_hash": generate_password_hash("1234", method="pbkdf2:sha256"),
    },
    "elson": {
        "nome": "Elson (Gestor)",
        "perfil": "gestor",
        "password_hash": generate_password_hash("cabral2026", method="pbkdf2:sha256"),
    },
}

# Controle simples de tentativas inválidas por IP
LOGIN_ATTEMPTS = {}
FORMAS_PAGAMENTO_VALIDAS = ("Dinheiro", "Pix", "Cartao", "Fiado")


@app.before_request
def ensure_csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)


@app.after_request
def add_security_headers(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; "
        "img-src 'self' data:;"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    return response


def validate_csrf():
    token = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
    if not token or token != session.get("csrf_token"):
        abort(403)


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)

    return decorated


def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if "user" not in session:
                return redirect(url_for("login"))
            if session["user"]["perfil"] not in roles:
                abort(403)
            return f(*args, **kwargs)

        return decorated

    return decorator


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        validate_csrf()
        client_ip = request.remote_addr or "local"
        attempts_info = LOGIN_ATTEMPTS.get(client_ip, {"count": 0, "blocked_until": 0})

        now = time.time()
        if attempts_info["blocked_until"] > now:
            wait_sec = int(attempts_info["blocked_until"] - now) + 1
            flash(f"Muitas tentativas inválidas. Aguarde {wait_sec}s.", "error")
            return render_template("login.html"), 429

        username = (request.form.get("username") or "").strip().lower()
        password = request.form.get("password") or ""

        user = USERS.get(username)
        if user and check_password_hash(user["password_hash"], password):
            LOGIN_ATTEMPTS.pop(client_ip, None)
            session["user"] = {
                "username": username,
                "nome": user["nome"],
                "perfil": user["perfil"],
            }
            return redirect(url_for("novo_pedido"))

        attempts_info["count"] += 1
        if attempts_info["count"] >= 5:
            delay = min(60, 2 ** (attempts_info["count"] - 4))
            attempts_info["blocked_until"] = now + delay
        LOGIN_ATTEMPTS[client_ip] = attempts_info
        flash("Usuário ou senha inválidos.", "error")
        return render_template("login.html"), 401

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.pop("user", None)
    return redirect(url_for("login"))


@app.route("/", methods=["GET"])
@app.route("/novo-pedido", methods=["GET", "POST"])
@login_required
def novo_pedido():
    conn = get_db_connection()
    if request.method == "POST":
        validate_csrf()
        forma_pagamento = (request.form.get("forma_pagamento") or "").strip()
        observacao = (request.form.get("observacao") or "").strip()
        nome_cliente_fiado = (request.form.get("nome_cliente_fiado") or "").strip()

        if forma_pagamento not in FORMAS_PAGAMENTO_VALIDAS:
            conn.close()
            flash("Selecione uma forma de pagamento válida.", "error")
            return redirect(url_for("novo_pedido"))

        if forma_pagamento == "Fiado" and not nome_cliente_fiado:
            conn.close()
            flash("Informe o nome ou apelido do cliente para pagamento Fiado.", "error")
            return redirect(url_for("novo_pedido"))

        # Coleta quantidades enviadas para cada produto (qtd_<id_produto>)
        itens_pedido = []
        for key, val in request.form.items():
            if key.startswith("qtd_"):
                try:
                    id_produto = int(key.split("_", 1)[1])
                    quantidade = int(val)
                    if quantidade >= 1:
                        itens_pedido.append((id_produto, quantidade))
                except ValueError:
                    continue

        if not itens_pedido:
            conn.close()
            flash("Selecione pelo menos 1 item do cardápio.", "error")
            return redirect(url_for("novo_pedido"))

        try:
            cursor = conn.cursor()
            for id_produto, quantidade in itens_pedido:
                cursor.execute(
                    "SELECT id_produto, nome, preco, id_insumo_principal FROM Produto WHERE id_produto = ? AND ativo = 1;",
                    (id_produto,),
                )
                produto = cursor.fetchone()
                if not produto:
                    raise ValueError("Produto inválido ou inativo.")

                if produto["id_insumo_principal"] is not None:
                    cursor.execute(
                        "SELECT nome, quantidade_atual FROM Insumo WHERE id_insumo = ?;",
                        (produto["id_insumo_principal"],),
                    )
                    insumo = cursor.fetchone()
                    if not insumo or insumo["quantidade_atual"] < quantidade:
                        nome_insumo = insumo["nome"] if insumo else "Insumo"
                        raise ValueError(f"Estoque insuficiente para {nome_insumo}.")

                    cursor.execute(
                        "UPDATE Insumo SET quantidade_atual = quantidade_atual - ? WHERE id_insumo = ? AND quantidade_atual >= ?;",
                        (quantidade, produto["id_insumo_principal"], quantidade),
                    )
                    if cursor.rowcount == 0:
                        raise ValueError(f"Estoque insuficiente para {insumo['nome']}.")

                valor_total = round(produto["preco"] * quantidade, 2)
                cursor.execute(
                    """
                    INSERT INTO Pedido (
                        id_produto, quantidade, observacao, valor_total,
                        forma_pagamento, nome_cliente_fiado, status_cozinha
                    ) VALUES (?, ?, ?, ?, ?, ?, 'Em Preparo');
                    """,
                    (
                        id_produto,
                        quantidade,
                        observacao if observacao else None,
                        valor_total,
                        forma_pagamento,
                        nome_cliente_fiado if forma_pagamento == "Fiado" else None,
                    ),
                )

            conn.commit()
            flash("Pedido registrado e enviado para a cozinha!", "success")
        except ValueError as err:
            conn.rollback()
            flash(str(err), "error")
        finally:
            conn.close()

        return redirect(url_for("novo_pedido"))

    produtos = conn.execute(
        """
        SELECT p.id_produto, p.nome, p.preco, p.categoria,
               i.quantidade_atual AS estoque_insumo
        FROM Produto p
        LEFT JOIN Insumo i ON p.id_insumo_principal = i.id_insumo
        WHERE p.ativo = 1
        ORDER BY p.categoria DESC, p.nome ASC;
        """
    ).fetchall()
    conn.close()
    return render_template("novo_pedido.html", produtos=produtos)


@app.route("/cozinha", methods=["GET"])
@login_required
def cozinha():
    conn = get_db_connection()
    pedidos = conn.execute(
        """
        SELECT pe.id_pedido, pr.nome AS produto_nome, pe.quantidade,
               pe.observacao, pe.status_cozinha, pe.data_hora
        FROM Pedido pe
        JOIN Produto pr ON pe.id_produto = pr.id_produto
        WHERE pe.status_cozinha = 'Em Preparo'
        ORDER BY pe.data_hora ASC, pe.id_pedido ASC;
        """
    ).fetchall()
    conn.close()
    return render_template("cozinha.html", pedidos=pedidos)


@app.route("/api/cozinha", methods=["GET"])
@login_required
def api_cozinha():
    conn = get_db_connection()
    pedidos = conn.execute(
        """
        SELECT pe.id_pedido, pr.nome AS produto_nome, pe.quantidade,
               pe.observacao, pe.status_cozinha, pe.data_hora
        FROM Pedido pe
        JOIN Produto pr ON pe.id_produto = pr.id_produto
        WHERE pe.status_cozinha = 'Em Preparo'
        ORDER BY pe.data_hora ASC, pe.id_pedido ASC;
        """
    ).fetchall()
    conn.close()
    return jsonify([dict(row) for row in pedidos])


@app.route("/api/cozinha/<int:id_pedido>/pronto", methods=["POST"])
@login_required
def marcar_pronto(id_pedido):
    validate_csrf()
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE Pedido SET status_cozinha = 'Pronto' WHERE id_pedido = ? AND status_cozinha = 'Em Preparo';",
        (id_pedido,),
    )
    conn.commit()
    updated = cursor.rowcount > 0
    conn.close()
    if not updated:
        return jsonify({"ok": False, "error": "Pedido não encontrado ou já concluído."}), 404
    return jsonify({"ok": True})


@app.route("/estoque-caixa", methods=["GET"])
@login_required
@role_required("gestor")
def estoque_caixa():
    conn = get_db_connection()

    totais_rows = conn.execute(
        """
        SELECT forma_pagamento, COALESCE(SUM(valor_total), 0) AS total
        FROM Pedido
        WHERE date(data_hora) = date('now', 'localtime')
        GROUP BY forma_pagamento;
        """
    ).fetchall()

    totais = {fp: 0.0 for fp in FORMAS_PAGAMENTO_VALIDAS}
    for row in totais_rows:
        totais[row["forma_pagamento"]] = float(row["total"])
    total_geral = sum(totais.values())

    fiados = conn.execute(
        """
        SELECT nome_cliente_fiado, date(data_hora) AS data_pedido,
               SUM(valor_total) AS total_pendente
        FROM Pedido
        WHERE forma_pagamento = 'Fiado'
        GROUP BY nome_cliente_fiado, date(data_hora)
        ORDER BY data_pedido DESC, nome_cliente_fiado ASC;
        """
    ).fetchall()
    total_fiado_pendente = sum(float(r["total_pendente"]) for r in fiados)

    insumos = conn.execute(
        """
        SELECT id_insumo, nome, quantidade_atual, estoque_minimo, unidade
        FROM Insumo
        ORDER BY (quantidade_atual <= estoque_minimo) DESC, nome ASC;
        """
    ).fetchall()

    conn.close()
    return render_template(
        "estoque_caixa.html",
        totais=totais,
        total_geral=total_geral,
        fiados=fiados,
        total_fiado_pendente=total_fiado_pendente,
        insumos=insumos,
    )


@app.route("/estoque/entrada", methods=["POST"])
@login_required
@role_required("gestor")
def entrada_estoque():
    validate_csrf()
    try:
        id_insumo = int(request.form.get("id_insumo", "0"))
        quantidade = int(request.form.get("quantidade", "0"))
    except ValueError:
        flash("Valores inválidos para entrada de estoque.", "error")
        return redirect(url_for("estoque_caixa"))

    if quantidade <= 0:
        flash("A quantidade de entrada deve ser maior que zero.", "error")
        return redirect(url_for("estoque_caixa"))

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE Insumo SET quantidade_atual = quantidade_atual + ? WHERE id_insumo = ?;",
        (quantidade, id_insumo),
    )
    conn.commit()
    conn.close()
    flash("Estoque atualizado com sucesso.", "success")
    return redirect(url_for("estoque_caixa"))


@app.route("/fiado/receber", methods=["POST"])
@login_required
@role_required("gestor")
def receber_fiado():
    validate_csrf()
    nome_cliente = (request.form.get("nome_cliente") or "").strip()
    data_pedido = (request.form.get("data_pedido") or "").strip()
    if not nome_cliente or not data_pedido:
        flash("Dados inválidos para baixa de fiado.", "error")
        return redirect(url_for("estoque_caixa"))

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        UPDATE Pedido
        SET forma_pagamento = 'Dinheiro', nome_cliente_fiado = NULL
        WHERE forma_pagamento = 'Fiado'
          AND nome_cliente_fiado = ?
          AND date(data_hora) = ?;
        """,
        (nome_cliente, data_pedido),
    )
    conn.commit()
    conn.close()
    flash(f"Pagamento de {nome_cliente} recebido e baixado da caderneta!", "success")
    return redirect(url_for("estoque_caixa"))


@app.route("/estoque-caixa/exportar-csv", methods=["GET"])
@login_required
@role_required("gestor")
def exportar_csv():
    conn = get_db_connection()
    pedidos = conn.execute(
        """
        SELECT pe.id_pedido, pe.data_hora, pr.nome AS produto, pe.quantidade,
               pe.valor_total, pe.forma_pagamento, pe.nome_cliente_fiado, pe.status_cozinha
        FROM Pedido pe
        JOIN Produto pr ON pe.id_produto = pr.id_produto
        WHERE date(pe.data_hora) = date('now', 'localtime')
        ORDER BY pe.data_hora ASC;
        """
    ).fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(
        ["ID", "Data/Hora", "Produto", "Qtd", "Valor Total", "Pagamento", "Cliente Fiado", "Status Cozinha"]
    )
    for p in pedidos:
        writer.writerow(
            [
                p["id_pedido"],
                p["data_hora"],
                p["produto"],
                p["quantidade"],
                f"{p['valor_total']:.2f}",
                p["forma_pagamento"],
                p["nome_cliente_fiado"] or "",
                p["status_cozinha"],
            ]
        )

    hoje = datetime.now().strftime("%Y-%m-%d")
    return Response(
        output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=resumo_lancheria_{hoje}.csv"},
    )


# Garante que o banco e tabelas existam mesmo ao iniciar via Gunicorn
init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=app.config["DEBUG"])
