import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "lancheria.db")


def get_db_connection():
    """Retorna conexão SQLite com foreign keys e row_factory habilitados."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    """Cria as tabelas conforme DDL de referência e insere dados iniciais se vazio."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")

    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS Insumo (
            id_insumo INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL UNIQUE,
            quantidade_atual INTEGER NOT NULL CHECK (quantidade_atual >= 0),
            estoque_minimo INTEGER NOT NULL CHECK (estoque_minimo >= 0),
            unidade TEXT NOT NULL DEFAULT 'un'
        );

        CREATE TABLE IF NOT EXISTS Produto (
            id_produto INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL UNIQUE,
            preco REAL NOT NULL CHECK (preco > 0),
            categoria TEXT NOT NULL CHECK (categoria IN ('Lanche', 'Bebida')),
            id_insumo_principal INTEGER,
            ativo INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1)),
            FOREIGN KEY (id_insumo_principal) REFERENCES Insumo(id_insumo)
        );

        CREATE TABLE IF NOT EXISTS Pedido (
            id_pedido INTEGER PRIMARY KEY AUTOINCREMENT,
            id_produto INTEGER NOT NULL,
            quantidade INTEGER NOT NULL DEFAULT 1 CHECK (quantidade >= 1),
            observacao TEXT,
            valor_total REAL NOT NULL CHECK (valor_total > 0),
            forma_pagamento TEXT NOT NULL CHECK (forma_pagamento IN ('Dinheiro', 'Pix', 'Cartao', 'Fiado')),
            nome_cliente_fiado TEXT,
            status_cozinha TEXT NOT NULL DEFAULT 'Em Preparo' CHECK (status_cozinha IN ('Em Preparo', 'Pronto')),
            data_hora TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (id_produto) REFERENCES Produto(id_produto)
        );
        """
    )

    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM Insumo;")
    if cursor.fetchone()[0] == 0:
        insumos = [
            ("Pão de Xis", 18, 10, "un"),
            ("Hambúrguer Carne", 28, 20, "un"),
            ("Queijo Prato", 35, 15, "un"),
            ("Refrigerante Lata", 24, 20, "un"),
            ("Água Mineral", 30, 10, "un"),
            ("Suco Natural", 20, 8, "un"),
            ("Batata Frita", 15, 5, "pct"),
        ]
        cursor.executemany(
            "INSERT INTO Insumo (nome, quantidade_atual, estoque_minimo, unidade) VALUES (?, ?, ?, ?);",
            insumos,
        )

        # Mapeia nomes de insumos para vincular aos produtos
        cursor.execute("SELECT id_insumo, nome FROM Insumo;")
        insumo_map = {nome: id_insumo for id_insumo, nome in cursor.fetchall()}

        produtos = [
            ("X-Salada", 22.00, "Lanche", insumo_map["Pão de Xis"]),
            ("X-Bacon", 25.00, "Lanche", insumo_map["Pão de Xis"]),
            ("X-Frango", 24.00, "Lanche", insumo_map["Pão de Xis"]),
            ("Misto Quente", 12.00, "Lanche", insumo_map["Queijo Prato"]),
            ("Refrigerante Lata", 6.00, "Bebida", insumo_map["Refrigerante Lata"]),
            ("Suco Natural", 8.00, "Bebida", insumo_map["Suco Natural"]),
            ("Água Mineral", 4.00, "Bebida", insumo_map["Água Mineral"]),
            ("Porção de Batata", 15.00, "Lanche", insumo_map["Batata Frita"]),
        ]
        cursor.executemany(
            "INSERT INTO Produto (nome, preco, categoria, id_insumo_principal) VALUES (?, ?, ?, ?);",
            produtos,
        )

    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print(f"Banco inicializado em: {DB_PATH}")
