(function () {
    "use strict";

    // --- Tela 1: Novo Pedido ---
    const formPedido = document.getElementById("form-novo-pedido");
    if (formPedido) {
        const items = formPedido.querySelectorAll(".menu-item");
        const resumoItens = document.getElementById("resumo-itens");
        const totalDisplay = document.getElementById("valor-total-display");
        const btnConfirmar = document.getElementById("btn-confirmar");
        const fiadoWrapper = document.getElementById("fiado-wrapper");
        const fiadoInput = document.getElementById("nome_cliente_fiado");

        function formatBRL(value) {
            return "R$ " + value.toFixed(2).replace(".", ",");
        }

        function updateSummary() {
            let total = 0;
            const selecionados = [];

            items.forEach((item) => {
                const id = item.dataset.id;
                const preco = parseFloat(item.dataset.preco);
                const nome = item.dataset.nome;
                const input = document.getElementById("input-qtd-" + id);
                const badge = document.getElementById("badge-" + id);
                const controls = document.getElementById("controls-" + id);
                const qtd = parseInt(input.value, 10) || 0;

                if (qtd > 0) {
                    item.classList.add("selected");
                    badge.hidden = false;
                    badge.textContent = qtd + "x";
                    controls.hidden = false;
                    total += preco * qtd;
                    selecionados.push(qtd + "x " + nome);
                } else {
                    item.classList.remove("selected");
                    badge.hidden = true;
                    controls.hidden = true;
                }
            });

            resumoItens.textContent = selecionados.length
                ? "Itens selecionados: " + selecionados.join(", ")
                : "Nenhum item selecionado";
            const totalStr = formatBRL(total);
            totalDisplay.textContent = totalStr;
            btnConfirmar.textContent = "Confirmar Pedido (" + totalStr + ")";
        }

        items.forEach((item) => {
            const id = item.dataset.id;
            const input = document.getElementById("input-qtd-" + id);
            const btnSelect = item.querySelector(".btn-menu-select");
            const btnPlus = item.querySelector(".btn-plus");
            const btnMinus = item.querySelector(".btn-minus");

            btnSelect.addEventListener("click", () => {
                input.value = (parseInt(input.value, 10) || 0) + 1;
                updateSummary();
            });

            btnPlus.addEventListener("click", () => {
                input.value = (parseInt(input.value, 10) || 0) + 1;
                updateSummary();
            });

            btnMinus.addEventListener("click", () => {
                const atual = parseInt(input.value, 10) || 0;
                input.value = Math.max(0, atual - 1);
                updateSummary();
            });
        });

        const radios = formPedido.querySelectorAll('input[name="forma_pagamento"]');
        radios.forEach((radio) => {
            radio.addEventListener("change", () => {
                const isFiado = radio.value === "Fiado" && radio.checked;
                fiadoWrapper.hidden = !isFiado;
                fiadoInput.required = isFiado;
            });
        });

        const btnLimpar = document.getElementById("btn-limpar-pedido");
        if (btnLimpar) {
            btnLimpar.addEventListener("click", () => {
                items.forEach((item) => {
                    const input = document.getElementById("input-qtd-" + item.dataset.id);
                    input.value = "0";
                });
                const obsInput = document.getElementById("observacao");
                if (obsInput) obsInput.value = "";
                updateSummary();
            });
        }
    }

    // --- Tela 2: Fila da Cozinha ---
    const kitchenList = document.getElementById("kitchen-list");
    if (kitchenList) {
        const csrfToken = kitchenList.dataset.csrf;
        const countEl = document.getElementById("kitchen-count");

        function createOrderCard(p) {
            const article = document.createElement("article");
            article.className = "kitchen-card";
            article.dataset.id = p.id_pedido;

            const top = document.createElement("div");
            top.className = "kitchen-card-top";
            const idSpan = document.createElement("span");
            idSpan.className = "pedido-id";
            idSpan.textContent = "PEDIDO #" + p.id_pedido;
            const horaSpan = document.createElement("span");
            horaSpan.className = "pedido-hora";
            horaSpan.textContent = (p.data_hora || "").slice(11, 16);
            top.appendChild(idSpan);
            top.appendChild(horaSpan);

            const itemDiv = document.createElement("div");
            itemDiv.className = "pedido-item";
            itemDiv.textContent = p.quantidade + "x " + p.produto_nome;

            article.appendChild(top);
            article.appendChild(itemDiv);

            if (p.observacao) {
                const obsDiv = document.createElement("div");
                obsDiv.className = "pedido-obs";
                obsDiv.setAttribute("role", "note");
                obsDiv.textContent = "! OBSERVAÇÃO: " + p.observacao;
                article.appendChild(obsDiv);
            }

            const badge = document.createElement("div");
            badge.className = "status-badge";
            badge.textContent = "EM PREPARO";
            article.appendChild(badge);

            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "btn btn-success btn-block btn-pronto";
            btn.dataset.id = p.id_pedido;
            btn.textContent = "Marcar como Pronto";
            article.appendChild(btn);

            return article;
        }

        async function refreshQueue() {
            try {
                const res = await fetch("/api/cozinha");
                if (!res.ok) return;
                const pedidos = await res.json();
                countEl.textContent = String(pedidos.length);
                kitchenList.replaceChildren();

                if (pedidos.length === 0) {
                    const empty = document.createElement("p");
                    empty.className = "empty-state";
                    empty.textContent = "Nenhum pedido em preparo no momento.";
                    kitchenList.appendChild(empty);
                    return;
                }

                pedidos.forEach((p) => {
                    kitchenList.appendChild(createOrderCard(p));
                });
            } catch (_) {
                // Silencioso em caso de oscilação de Wi-Fi
            }
        }

        kitchenList.addEventListener("click", async (e) => {
            const btn = e.target.closest(".btn-pronto");
            if (!btn) return;
            const id = btn.dataset.id;
            btn.disabled = true;
            try {
                const res = await fetch("/api/cozinha/" + id + "/pronto", {
                    method: "POST",
                    headers: { "X-CSRF-Token": csrfToken },
                });
                if (res.ok) {
                    await refreshQueue();
                } else {
                    btn.disabled = false;
                }
            } catch (_) {
                btn.disabled = false;
            }
        });

        setInterval(refreshQueue, 4000);
    }
})();
