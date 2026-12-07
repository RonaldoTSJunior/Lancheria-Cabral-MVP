import pytest

import app as app_module
import database


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """Cria um banco SQLite isolado para cada teste e retorna o test_client do Flask."""
    test_db = tmp_path / "test_lancheria.db"
    monkeypatch.setattr(database, "DB_PATH", str(test_db))
    database.init_db()

    app_module.app.config["TESTING"] = True
    app_module.LOGIN_ATTEMPTS.clear()
    with app_module.app.test_client() as test_client:
        yield test_client


def get_csrf_token(client):
    with client.session_transaction() as sess:
        return sess.get("csrf_token")


def login_as(client, username, password):
    client.get("/login")
    token = get_csrf_token(client)
    return client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": token},
        follow_redirects=False,
    )


# --- Testes Unitários ---


def test_init_db_cria_tabelas_e_seed(tmp_path, monkeypatch):
    test_db = tmp_path / "unit.db"
    monkeypatch.setattr(database, "DB_PATH", str(test_db))
    database.init_db()

    conn = database.get_db_connection()
    produtos = conn.execute("SELECT COUNT(*) FROM Produto;").fetchone()[0]
    insumos = conn.execute("SELECT COUNT(*) FROM Insumo;").fetchone()[0]
    conn.close()

    assert produtos == 8
    assert insumos == 7


def test_senhas_armazenadas_com_pbkdf2():
    for user in app_module.USERS.values():
        assert user["password_hash"].startswith("pbkdf2:sha256:")


# --- Testes de Integração ---


def test_acesso_sem_login_redireciona(client):
    res = client.get("/novo-pedido")
    assert res.status_code == 302
    assert "/login" in res.headers["Location"]


def test_login_invalido_retorna_401(client):
    res = login_as(client, "balcao", "senha_errada")
    assert res.status_code == 401


def test_controle_acesso_por_perfil(client):
    login_as(client, "balcao", "1234")
    res_operacao = client.get("/estoque-caixa")
    assert res_operacao.status_code == 403

    login_as(client, "elson", "cabral2026")
    res_gestor = client.get("/estoque-caixa")
    assert res_gestor.status_code == 200


def test_registro_pedido_e_baixa_atomica_estoque(client):
    login_as(client, "balcao", "1234")
    token = get_csrf_token(client)

    conn = database.get_db_connection()
    pao_antes = conn.execute("SELECT quantidade_atual FROM Insumo WHERE nome = 'Pão de Xis';").fetchone()[0]
    x_salada_id = conn.execute("SELECT id_produto FROM Produto WHERE nome = 'X-Salada';").fetchone()[0]
    conn.close()

    res = client.post(
        "/novo-pedido",
        data={
            "csrf_token": token,
            "forma_pagamento": "Pix",
            "observacao": "Sem cebola",
            f"qtd_{x_salada_id}": "2",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200

    conn = database.get_db_connection()
    pao_depois = conn.execute("SELECT quantidade_atual FROM Insumo WHERE nome = 'Pão de Xis';").fetchone()[0]
    pedido = conn.execute("SELECT valor_total, status_cozinha FROM Pedido ORDER BY id_pedido DESC LIMIT 1;").fetchone()
    conn.close()

    assert pao_depois == pao_antes - 2
    assert pedido["valor_total"] == 44.0
    assert pedido["status_cozinha"] == "Em Preparo"


def test_fiado_sem_nome_cliente_bloqueado(client):
    login_as(client, "balcao", "1234")
    token = get_csrf_token(client)

    res = client.post(
        "/novo-pedido",
        data={
            "csrf_token": token,
            "forma_pagamento": "Fiado",
            "nome_cliente_fiado": "",
            "qtd_1": "1",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200

    conn = database.get_db_connection()
    total_pedidos = conn.execute("SELECT COUNT(*) FROM Pedido;").fetchone()[0]
    conn.close()
    assert total_pedidos == 0


def test_bloqueia_saldo_negativo_insumo(client):
    login_as(client, "balcao", "1234")
    token = get_csrf_token(client)

    res = client.post(
        "/novo-pedido",
        data={
            "csrf_token": token,
            "forma_pagamento": "Dinheiro",
            "qtd_1": "999",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200

    conn = database.get_db_connection()
    total_pedidos = conn.execute("SELECT COUNT(*) FROM Pedido;").fetchone()[0]
    conn.close()
    assert total_pedidos == 0


def test_fila_cozinha_e_marcar_pronto(client):
    login_as(client, "balcao", "1234")
    token = get_csrf_token(client)

    client.post(
        "/novo-pedido",
        data={"csrf_token": token, "forma_pagamento": "Pix", "qtd_1": "1"},
    )

    fila = client.get("/api/cozinha").get_json()
    assert len(fila) == 1
    id_pedido = fila[0]["id_pedido"]

    res_pronto = client.post(
        f"/api/cozinha/{id_pedido}/pronto",
        headers={"X-CSRF-Token": token},
    )
    assert res_pronto.status_code == 200
    assert res_pronto.get_json()["ok"] is True

    fila_apos = client.get("/api/cozinha").get_json()
    assert len(fila_apos) == 0


def test_exportar_csv_gestor(client):
    login_as(client, "elson", "cabral2026")
    res = client.get("/estoque-caixa/exportar-csv")
    assert res.status_code == 200
    assert "text/csv" in res.content_type
