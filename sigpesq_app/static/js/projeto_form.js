/* Formulário de cadastro/edição de projeto: equipe, produções, financiamentos e designação */
(function () {
  "use strict";
  const $ = (sel, raiz = document) => raiz.querySelector(sel);
  const $$ = (sel, raiz = document) => Array.from(raiz.querySelectorAll(sel));
  const form = $("#form-projeto");
  if (!form) return;

  // funcoes: códigos INT das funções no vínculo (ex.: {coordenador: 1, bolsista: 2}), enviados pelo servidor
  const { dados, opcoes, tipos, funcoes } = JSON.parse($("#dados-form").textContent);
  const novo = dados.modo === "novo";
  const pessoas = new Map(opcoes.participantes.map((p) => [p.cpf, p]));

  const corpoEquipe = $("#corpo-equipe");
  const listaProducoes = $("#lista-producoes");
  const listaFin = $("#lista-financiamentos");
  const selCoord = $("#cpf_coordenador");
  const dataInicio = $("#data_inicio");

  const clonar = (id) => $("#" + id).content.firstElementChild.cloneNode(true);
  const c = (raiz, nome) => raiz.querySelector(`[data-c="${nome}"]`);
  const formatarCpf = (cpf) => cpf ? cpf.replace(/(\d{3})(\d{3})(\d{3})(\d{2})/, "$1.$2.$3-$4") : "-";

  function remover(el, depois) {
    el.classList.remove("linha-nova");
    el.classList.add("linha-saindo");
    el.addEventListener("animationend", () => { el.remove(); depois?.(); }, { once: true });
  }

  function opcoesPessoas(select, selecionado, filtro = () => true, vazio = "Selecione...") {
    select.innerHTML = `<option value="">${vazio}</option>`;
    for (const p of opcoes.participantes) {
      if (!filtro(p) || (!p.ativo && p.cpf !== selecionado)) continue;
      const op = new Option(`${p.nome} (${tipos[p.tipo]})`, p.cpf, false, p.cpf === selecionado);
      select.add(op);
    }
  }

  /* ------------------------------------------------------------------ equipe */
  function preencherPessoa(tr) {
    const p = pessoas.get(c(tr, "cpf").value);
    c(tr, "tipo").textContent = p ? tipos[p.tipo] : "-";
    c(tr, "cpf_txt").textContent = p ? formatarCpf(p.cpf) : "-";
    c(tr, "email").textContent = p ? p.email_institucional : "-";
  }

  function adicionarMembro(m = {}, travado = false) {
    const tr = clonar("tpl-membro");
    const sel = c(tr, "cpf");
    opcoesPessoas(sel, m.cpf);
    c(tr, "funcao").value = String(m.funcao || funcoes.bolsista);
    c(tr, "data_entrada").value = m.data_entrada || dataInicio.value || "";
    c(tr, "data_saida").value = m.data_saida || "";
    if (travado) {
      tr.dataset.coordenador = "1";
      sel.disabled = true;
      c(tr, "funcao").disabled = true;
      c(tr, "funcao").value = String(funcoes.coordenador);
      $("[data-remover]", tr).hidden = true;
      corpoEquipe.prepend(tr);
    } else {
      // a função Coordenador é exclusiva do coordenador do projeto (RN05)
      $(`option[value="${funcoes.coordenador}"]`, c(tr, "funcao"))?.remove();
      corpoEquipe.append(tr);
    }
    sel.addEventListener("change", () => preencherPessoa(tr));
    $("[data-remover]", tr).addEventListener("click", () => remover(tr));
    preencherPessoa(tr);
    return tr;
  }

  function sincronizarCoordenador() {
    const cpf = selCoord.value;
    let travada = $('tr[data-coordenador="1"]', corpoEquipe);
    if (!cpf) { if (travada) remover(travada); return; }
    // se o novo coordenador já estava na equipe como membro comum, aproveita as datas
    const duplicada = $$("tr:not([data-coordenador])", corpoEquipe).find((tr) => c(tr, "cpf").value === cpf);
    const datas = duplicada ? { data_entrada: c(duplicada, "data_entrada").value, data_saida: c(duplicada, "data_saida").value } : {};
    if (duplicada) remover(duplicada);
    if (travada) {
      c(travada, "cpf").value = cpf;
      if (datas.data_entrada) c(travada, "data_entrada").value = datas.data_entrada;
      preencherPessoa(travada);
      travada.classList.remove("linha-nova"); void travada.offsetWidth; travada.classList.add("linha-nova");
    } else {
      adicionarMembro({ cpf, funcao: funcoes.coordenador, ...datas }, true);
    }
  }

  dados.equipe.forEach((m) => adicionarMembro(m, Number(m.funcao) === funcoes.coordenador && m.cpf === dados.projeto.cpf_coordenador));
  if (selCoord.value && !$('tr[data-coordenador="1"]', corpoEquipe)) sincronizarCoordenador();
  selCoord.addEventListener("change", sincronizarCoordenador);
  dataInicio.addEventListener("change", () => {
    const entrada = $('tr[data-coordenador="1"] [data-c="data_entrada"]', corpoEquipe);
    if (entrada && !entrada.value) entrada.value = dataInicio.value;
  });
  $("#add-membro").addEventListener("click", () => c(adicionarMembro(), "cpf").focus());

  /* ------------------------------------------------------------------ produções */
  let contadorProd = 0;
  function adicionarProducao(p = {}) {
    const bloco = clonar("tpl-producao");
    const existente = Boolean(p.codigo_producao);
    bloco.dataset.codigo = p.codigo_producao || "";
    contadorProd += 1;
    c(bloco, "titulo").value = p.titulo || "";
    c(bloco, "tipo").value = p.tipo || "";
    c(bloco, "ano").value = p.ano || "";
    c(bloco, "meio").value = p.meio || "";
    const rotulo = c(bloco, "rotulo");
    const atualizarRotulo = () => { rotulo.textContent = c(bloco, "titulo").value.trim() || (existente ? `Produção ${contadorProd}` : "Nova produção"); };
    c(bloco, "titulo").addEventListener("input", atualizarRotulo);
    atualizarRotulo();

    if (existente) {
      $("[data-so-existente]", bloco).hidden = false;
      $("[data-so-nova]", bloco).hidden = true;
      const ativo = c(bloco, "ativo");
      ativo.checked = p.ativo !== false;
      bloco.classList.toggle("inativa", !ativo.checked);
      ativo.addEventListener("change", () => bloco.classList.toggle("inativa", !ativo.checked));
    } else {
      $("[data-remover]", bloco).addEventListener("click", () => remover(bloco));
    }

    const autores = new Set(p.autores || []);
    const caixa = c(bloco, "autores");
    const sel = c(bloco, "novo_autor");
    function desenharAutores() {
      caixa.innerHTML = "";
      if (!autores.size) caixa.innerHTML = '<span class="ajuda">Nenhum autor ainda (RN16: pelo menos um).</span>';
      autores.forEach((cpf) => {
        const chip = document.createElement("span");
        chip.className = "chip";
        chip.textContent = pessoas.get(cpf)?.nome || cpf;
        const x = document.createElement("button");
        x.type = "button";
        x.setAttribute("aria-label", "Remover autor");
        x.innerHTML = "&times;";
        x.addEventListener("click", () => { autores.delete(cpf); desenharAutores(); });
        chip.append(x);
        caixa.append(chip);
      });
      opcoesPessoas(sel, "", (pp) => !autores.has(pp.cpf), "Adicionar autor...");
    }
    sel.addEventListener("change", () => { if (sel.value) { autores.add(sel.value); desenharAutores(); } });
    bloco._autores = autores;
    desenharAutores();
    listaProducoes.append(bloco);
    return bloco;
  }
  dados.producoes.forEach(adicionarProducao);
  $("#add-producao").addEventListener("click", () => {
    const bloco = adicionarProducao();
    bloco.scrollIntoView({ behavior: "smooth", block: "center" });
    setTimeout(() => c(bloco, "titulo").focus({ preventScroll: true }), 300);
  });

  /* ------------------------------------------------------------------ financiamentos (1:N) */
  function adicionarFin(f = {}) {
    const bloco = clonar("tpl-financiamento");
    const existente = Boolean(f.programa);
    bloco.dataset.existente = existente ? "1" : "";
    for (const campo of ["programa", "agencia", "tipo_fomento", "valor_total", "data_inicio", "data_fim"]) {
      c(bloco, campo).value = f[campo] || "";
    }
    const rotulo = c(bloco, "rotulo");
    const atualizarRotulo = () => {
      const partes = [c(bloco, "agencia").value.trim(), c(bloco, "programa").value.trim()].filter(Boolean);
      rotulo.textContent = partes.join(" - ") || "Novo financiamento";
    };
    ["programa", "agencia"].forEach((campo) => c(bloco, campo).addEventListener("input", atualizarRotulo));
    atualizarRotulo();

    if (existente) {
      // o programa faz parte da chave (codigo_projeto, programa): não muda depois de salvo
      c(bloco, "programa").readOnly = true;
      c(bloco, "programa").title = "O programa identifica o financiamento e não pode ser alterado.";
      $("[data-so-existente]", bloco).hidden = false;
      $("[data-so-nova]", bloco).hidden = true;
      const ativo = c(bloco, "ativo");
      ativo.checked = f.ativo !== false;
      bloco.classList.toggle("inativa", !ativo.checked);
      ativo.addEventListener("change", () => bloco.classList.toggle("inativa", !ativo.checked));
    } else {
      $("[data-remover]", bloco).addEventListener("click", () => remover(bloco));
    }
    listaFin.append(bloco);
    return bloco;
  }
  dados.financiamentos.forEach(adicionarFin);
  $("#add-financiamento").addEventListener("click", () => {
    const bloco = adicionarFin();
    bloco.scrollIntoView({ behavior: "smooth", block: "center" });
    setTimeout(() => c(bloco, "programa").focus({ preventScroll: true }), 300);
  });

  /* ------------------------------------------------------------------ cabeçalho ao vivo */
  const tituloCab = $("#titulo-cabecalho");
  const atualizarCabecalho = () => {
    const cod = $("#codigo_projeto").value.trim();
    const tit = $("#titulo_projeto").value.trim();
    tituloCab.textContent = cod || tit ? `Projeto ${cod || "..."} - ${tit || "..."}` : "Novo projeto";
  };
  if (novo) ["#codigo_projeto", "#titulo_projeto"].forEach((s) => $(s).addEventListener("input", atualizarCabecalho));

  /* ------------------------------------------------------------------ envio */
  function coletar() {
    const v = (id) => $("#" + id)?.value ?? "";
    return {
      modo: dados.modo,
      codigo_original: dados.projeto.codigo_projeto,
      projeto: {
        codigo_projeto: v("codigo_projeto").trim(), titulo_projeto: v("titulo_projeto"),
        cpf_coordenador: v("cpf_coordenador"), situacao: v("situacao"),
        data_inicio: v("data_inicio"), data_fim: v("data_fim"), descricao: v("descricao"),
        ativo: novo ? true : v("ativo") === "1",
      },
      equipe: $$("tr", corpoEquipe).filter((tr) => !tr.classList.contains("linha-saindo")).map((tr) => ({
        cpf: c(tr, "cpf").value, funcao: c(tr, "funcao").value,
        data_entrada: c(tr, "data_entrada").value, data_saida: c(tr, "data_saida").value,
      })),
      producoes: $$(".bloco-producao", listaProducoes).filter((b) => !b.classList.contains("linha-saindo")).map((b) => ({
        codigo_producao: b.dataset.codigo || null, titulo: c(b, "titulo").value, tipo: c(b, "tipo").value,
        ano: c(b, "ano").value, meio: c(b, "meio").value, autores: Array.from(b._autores),
        ativo: b.dataset.codigo ? c(b, "ativo").checked : true,
      })),
      financiamentos: $$(".bloco-producao", listaFin).filter((b) => !b.classList.contains("linha-saindo")).map((b) => ({
        existente: b.dataset.existente === "1", programa: c(b, "programa").value,
        agencia: c(b, "agencia").value, tipo_fomento: c(b, "tipo_fomento").value,
        valor_total: c(b, "valor_total").value, data_inicio: c(b, "data_inicio").value,
        data_fim: c(b, "data_fim").value,
        ativo: b.dataset.existente === "1" ? c(b, "ativo").checked : true,
      })),
      admins: $$('input[name="admins"]:checked').map((i) => i.value),
    };
  }

  const caixaErros = $("#caixa-erros");
  function mostrarErros(lista) {
    const ul = $("ul", caixaErros);
    ul.innerHTML = "";
    lista.forEach((msg) => { const li = document.createElement("li"); li.textContent = msg; ul.append(li); });
    caixaErros.hidden = false;
    caixaErros.style.animation = "none"; void caixaErros.offsetWidth; caixaErros.style.animation = "";
    caixaErros.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  const botaoSalvar = $("#botao-salvar");
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const ok = await window.SIGPesq.confirmar(
      novo ? "Deseja criar este projeto?" : "Deseja editar este projeto?",
      novo ? "Ao confirmar, o projeto será cadastrado. Certifique-se de que os dados estão corretos antes de prosseguir."
           : "Ao confirmar, os dados do projeto atual serão sobrescritos com as novas informações. Certifique-se de que os dados estão corretos antes de prosseguir.");
    if (!ok) return;
    botaoSalvar.disabled = true;
    const original = botaoSalvar.innerHTML;
    botaoSalvar.innerHTML = '<span class="giro"></span> Salvando...';
    try {
      const resp = await fetch(form.dataset.salvar, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": window.SIGPesq.csrf() },
        body: JSON.stringify(coletar()),
      });
      const corpo = await resp.json().catch(() => ({ erros: [`Erro inesperado (${resp.status}).`] }));
      if (resp.ok && corpo.ok) { location.href = corpo.redirect; return; }
      mostrarErros(corpo.erros || ["Não foi possível salvar."]);
    } catch (erro) {
      mostrarErros(["Falha de conexão com o servidor."]);
    }
    botaoSalvar.disabled = false;
    botaoSalvar.innerHTML = original;
  });
})();
