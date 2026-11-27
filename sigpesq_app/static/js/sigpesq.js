/* SIGPesq - interações globais e microanimações */
(function () {
  "use strict";
  const $ = (sel, raiz = document) => raiz.querySelector(sel);
  const $$ = (sel, raiz = document) => Array.from(raiz.querySelectorAll(sel));

  /* ---------- avisos (flash): somem sozinhos ---------- */
  function fecharAviso(aviso) {
    if (!aviso || aviso.classList.contains("saindo")) return;
    aviso.classList.add("saindo");
    aviso.addEventListener("animationend", () => aviso.remove(), { once: true });
  }
  $$(".aviso").forEach((aviso, i) => {
    aviso.querySelector("button")?.addEventListener("click", () => fecharAviso(aviso));
    setTimeout(() => fecharAviso(aviso), 4500 + i * 400);
  });

  /* ---------- modal de confirmação (POPUP_CADASTRAR / POPUP_ALTERAR) ---------- */
  const modal = $("#modal-confirmar");
  let resolverModal = null;
  let focoAnterior = null;

  function confirmar(titulo, texto) {
    $("#modal-titulo").textContent = titulo;
    $("#modal-texto").textContent = texto || "";
    focoAnterior = document.activeElement;
    modal.classList.add("aberto");
    modal.setAttribute("aria-hidden", "false");
    setTimeout(() => $('[data-modal="confirmar"]', modal).focus(), 60);
    return new Promise((resolve) => { resolverModal = resolve; });
  }
  function fecharModal(resposta) {
    modal.classList.remove("aberto");
    modal.setAttribute("aria-hidden", "true");
    if (resolverModal) resolverModal(resposta);
    resolverModal = null;
    focoAnterior?.focus?.();
  }
  if (modal) {
    modal.addEventListener("click", (e) => {
      if (e.target === modal || e.target.closest('[data-modal="cancelar"]')) fecharModal(false);
      if (e.target.closest('[data-modal="confirmar"]')) fecharModal(true);
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && modal.classList.contains("aberto")) fecharModal(false);
    });
  }
  window.SIGPesq = { confirmar, csrf: () => $('meta[name="csrf-token"]')?.content || "" };

  /* botões de envio com confirmação (formulários simples) */
  $$("[data-confirmar]").forEach((botao) => {
    botao.addEventListener("click", async (e) => {
      if (botao.dataset.confirmado) return;
      e.preventDefault();
      const form = botao.closest("form");
      if (!form.reportValidity()) return;
      if (await confirmar(botao.dataset.confirmar, botao.dataset.confirmarTexto)) {
        botao.dataset.confirmado = "1";
        botao.disabled = true;
        botao.innerHTML = '<span class="giro"></span> Salvando...';
        form.submit();
      }
    });
  });

  /* ---------- pesquisa: botão se expande no formulário (TELA_PESQUISA1 -> 2) ---------- */
  const wrap = $("#pesquisa-wrap");
  if (wrap) {
    const gatilho = $("[data-abrir-pesquisa]", wrap);
    gatilho.addEventListener("click", () => {
      wrap.classList.add("aberta");
      gatilho.setAttribute("aria-expanded", "true");
      setTimeout(() => $("input, select", wrap)?.focus(), 380);
    });
  }
  $$("[data-limpar]").forEach((botao) => botao.addEventListener("click", (e) => {
    e.preventDefault();
    const form = botao.closest("form");
    $$("input, select", form).forEach((c) => { c.value = ""; });
    $("input", form)?.focus();
  }));

  /* ---------- menu de ordenação (componente Filtros) ---------- */
  $$("[data-ordenar]").forEach((menu) => {
    const botao = $("button", menu);
    botao.addEventListener("click", (e) => {
      e.stopPropagation();
      const aberto = menu.classList.toggle("aberto");
      botao.setAttribute("aria-expanded", String(aberto));
    });
    document.addEventListener("click", () => { menu.classList.remove("aberto"); botao.setAttribute("aria-expanded", "false"); });
  });

  /* ---------- abas da consulta de projeto (slide na direção da navegação) ---------- */
  $$("[data-abas]").forEach((grupo) => {
    const abas = $$("[data-aba]", grupo);
    function ativar(aba, foco) {
      const atual = abas.find((a) => a.getAttribute("aria-selected") === "true");
      if (atual === aba) return;
      const reversa = abas.indexOf(aba) < abas.indexOf(atual);
      abas.forEach((a) => {
        const sel = a === aba;
        a.setAttribute("aria-selected", String(sel));
        a.tabIndex = sel ? 0 : -1;
        const painel = document.getElementById(a.getAttribute("aria-controls"));
        painel.hidden = !sel;
        if (sel) {
          painel.classList.remove("entrando", "reversa");
          void painel.offsetWidth; // reinicia a animação
          painel.classList.add("entrando");
          painel.classList.toggle("reversa", reversa);
        }
      });
      if (foco) aba.focus();
      const url = new URL(location.href);
      url.searchParams.set("aba", aba.dataset.aba);
      history.replaceState(null, "", url);
    }
    abas.forEach((aba, i) => {
      aba.addEventListener("click", () => ativar(aba));
      aba.addEventListener("keydown", (e) => {
        const passo = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
        if (passo) { e.preventDefault(); ativar(abas[(i + passo + abas.length) % abas.length], true); }
      });
    });
  });

  /* ---------- utilidades ---------- */
  $$("[data-imprimir]").forEach((botao) => botao.addEventListener("click", () => window.print()));

  /* campos de lista com "Outra...": mostra o campo de texto só quando essa opção é escolhida */
  $$("[data-campo-lista]").forEach((caixa) => {
    const lista = $("select", caixa);
    const outra = $(".campo-outra", caixa);
    const atualizar = (focar) => {
      const ativa = lista.value === "__outra__";
      outra.hidden = !ativa;
      outra.required = ativa;
      if (ativa && focar) outra.focus();
    };
    lista.addEventListener("change", () => atualizar(true));
    atualizar(false);
  });

  $$("[data-enviar-ao-mudar]").forEach((campo) => campo.addEventListener("change", () => campo.form.submit()));

  $$("[data-alternar]").forEach((botao) => botao.addEventListener("click", () => {
    const alvo = $(botao.dataset.alternar);
    const aberto = alvo.classList.toggle("aberta");
    botao.setAttribute("aria-expanded", String(aberto));
  }));

  $$("[data-mascara-cpf]").forEach((campo) => campo.addEventListener("input", () => {
    const d = campo.value.replace(/\D/g, "").slice(0, 11);
    campo.value = d.replace(/^(\d{3})(\d)/, "$1.$2").replace(/^(\d{3})\.(\d{3})(\d)/, "$1.$2.$3").replace(/\.(\d{3})(\d{1,2})$/, ".$1-$2");
  }));
})();
