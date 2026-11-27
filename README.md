# SIGPesq - Interface (Flask + MySQL)

Programa desenvolvido na disciplina de Banco de Dados I para o case SIGPesq. O objetivo
foi automatizar o gerenciamento de projetos de uma Universidade fictícia (UFNES).

## Como rodar

1. Execute o script no MySQL Workbench (cria o banco `sigpesq` e as tabelas).
2. Na pasta `sigpesq/`:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate        # fish: source .venv/bin/activate.fish
   pip install -r requirements.txt
   cp .env.example .env             # ajuste usuário/senha do MySQL e a SECRET_KEY
   ```
3. Crie a conta de um administrador (precisa já estar cadastrado como participante
   **Técnico-Administrativo**, RN20). A senha é pedida no terminal e salva com hash:
   ```bash
   flask --app app criar-admin --cpf 55555555555
   ```
4. Designe esse admin a projetos já existentes (pelo script, tabela `designacao`) ou
   cadastre projetos novos pela interface - quem cadastra é designado automaticamente.
5. Suba o servidor e abra http://127.0.0.1:5000
   ```bash
   flask --app app run --debug
   ```

## Telas

| Tela do Figma | Rota | Quem acessa |
|---|---|---|
| TELA_PESQUISA1 / 2 | `/` (botão expande no formulário) e `/pesquisa` | todos |
| pagina de resultados | `/resultados` | todos (visitante só vê projetos ativos) |
| Consulta_Projeto (4 abas) | `/projeto/<codigo>` | todos (CPF/e-mail só para admin - RNF04) |
| TELA_LOGIN | `/login` | - |
| TELA_INICIAL_ADM | `/admin/` | admin |
| MEUS_PROJETOS_ADM | `/admin/meus-projetos` | admin (projetos designados - RF19) |
| TELA_CADASTRAR_PROJETO + POPUP_CADASTRAR | `/admin/projetos/novo` | admin |
| TELA_EDITAR PROJETO + POPUP_ALTERAR | `/admin/projetos/<codigo>/editar` | admin designado (RN21) |
| *(extra)* Participantes | `/admin/participantes` | admin |
| *(extra)* Financiamentos (consulta e total por agência - RF13; o cadastro é feito no projeto) | `/admin/financiamentos` | admin |

## Imagem da tela de login

O Figma usa uma foto de biblioteca. Exporte-a do Figma e salve como
`sigpesq_app/static/img/login.jpg`. Sem o arquivo, a tela usa um degradê azul.

## Estrutura

```
app.py                  ponto de entrada (flask --app app ...)
sigpesq_app/
  __init__.py           configuração (.env) e tratamento de erros
  db.py                 conexão PyMySQL (não cria tabelas)
  auth.py               login, CSRF, RN21, comando criar-admin
  publico.py            pesquisa (RF18), resultados, consulta de projeto
  admin.py              painel, meus projetos, cadastro/edição de projeto + validações
  cadastros.py          participantes e consulta de financiamentos
  rotulos.py            códigos INT das listas fechadas (tipo, situação...), rótulos e formatação (datas, R$, CPF)
  templates/ static/    telas, CSS (cores/fonte do Figma) e animações
```
