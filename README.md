# MVP Lancheria Cabral — Sistema Operacional Enxuto

Aplicação web responsiva leve para gestão operacional da **Lancheria Cabral** (Passo Fundo, RS), substituindo comandas de papel e controles manuais por um fluxo integrado de balcão, cozinha, estoque e caixa.

## Funcionalidades Principais (Escopo do MVP)
1. **Novo Pedido (Balcão):** Lançamento rápido com botões grandes, cálculo automático, observação de preparo e seleção de pagamento (`Dinheiro`, `Pix`, `Cartão`, `Fiado`).
2. **Fila da Cozinha:** Visualização cronológica de pedidos `Em Preparo` com atualização automática (`fetch`) e conclusão em um toque (`Marcar como Pronto`).
3. **Estoque e Caixa (Gestor):** Fechamento diário por forma de pagamento, caderneta nominal simplificada de fiado, baixa automática do insumo principal na venda com alerta visual de estoque mínimo e exportação CSV.

## Pilha Tecnológica
- **Back-end:** Python 3.12+ e Flask 3.0 (arquitetura MVT)
- **Banco de Dados:** SQLite 3 em modo WAL (`lancheria.db`)
- **Front-end:** HTML5, CSS3 e Vanilla JS (WCAG 2.1 AA)
- **Segurança:** `Werkzeug` (`PBKDF2-HMAC-SHA256`), consultas SQL parametrizadas, proteção CSRF e cabeçalhos CSP

## Como Executar Localmente
```bash
# 1. Instalar dependências
pip install -r requirements.txt

# 2. Configurar variáveis de ambiente (copie .env.example para .env)
cp .env.example .env

# 3. Iniciar a aplicação (cria o banco lancheria.db automaticamente)
python app.py
```
Acesse `http://localhost:5000`:
- **Operação (Balcão/Cozinha):** usuário `balcao` | senha `1234`
- **Gestor:** usuário `elson` | senha `cabral2026`
