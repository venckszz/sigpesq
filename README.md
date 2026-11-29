# SIGPesq - Interface (Flask + MySQL)

Programa desenvolvido na disciplina de Banco de Dados I para o case SIGPesq. O objetivo
foi automatizar o gerenciamento de projetos de uma Universidade fictícia (UFNES).

## Arquivos SQL

| Arquivo | Conteúdo |
|---|---|
| `script_sigpesq.sql` | Cria o banco `sigpesq` e as tabelas e insere os dados de exemplo em uma única transação |
| `consultas_sigpesq.sql` | Consultas apresentadas na Seção 6.3 do documento; executar depois do script principal |

Os dois começam com `SET NAMES utf8mb4;`, para os acentos não serem corrompidos quando o
cliente está configurado com outro conjunto de caracteres.

## Como rodar

Requisitos: Python 3 e MySQL 8.0.16 ou superior (versões anteriores ignoram as restrições
`CHECK`). Os scripts foram testados no MySQL 8.0.46.

1. Execute o `script_sigpesq.sql` no MySQL Workbench ou pelo terminal:
   ```bash
   mysql -u root -p < script_sigpesq.sql
   ```
   O script deve ser executado quando as tabelas ainda não existem. Se já existirem, ele para
   com o erro `Table 'participante' already exists`. Para recriar do zero, é preciso apagar
   antes o banco com `DROP DATABASE sigpesq;`. **Atenção:** isso apaga tudo o que foi
   cadastrado nele.
2. Na pasta `sigpesq/`:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate        # fish: source .venv/bin/activate.fish
   pip install -r requirements.txt
   cp .env.example .env             # ajuste usuário/senha do MySQL e a SIGPESQ_SECRET_KEY
   ```
3. Defina a senha de um administrador. Os dados de exemplo já trazem contas, mas só com o hash
   da senha; o comando abaixo redefine a senha de uma delas (a senha é pedida no terminal):
   ```bash
   flask --app app criar-admin --cpf 70853867119
   ```
   Nesse exemplo, o login é `thiago.lopes@ufnes.br`, e a conta já está designada a projetos
   (tabela `designacao`). O mesmo comando cria a conta de outro participante já cadastrado como
   **Técnico-Administrativo** (RN20). Uma conta nova só altera os projetos aos quais for
   designada; os projetos cadastrados por ela pela interface são designados automaticamente.
4. Suba o servidor e abra http://127.0.0.1:5000
   ```bash
   flask --app app run --debug
   ```

## Sobre os dados de exemplo

- Os 10 financiamentos estão com o valor total já distribuído entre os projetos. Para vincular
  outro projeto a um deles, aumente antes o valor total na tela de financiamentos, ou cadastre
  um novo financiamento (RN14).
- Todos os projetos de exemplo têm financiamento, embora ele seja opcional.
- As listas fechadas (tipo, situação, função e tipo de produção) são gravadas como códigos
  inteiros. O banco não limita os valores; a validação é feita pela aplicação.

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
| Relatório do projeto | `/projeto/<codigo>/relatorio` | todos (visitante só de projetos ativos) |
| *(extra)* Participantes | `/admin/participantes`, `/admin/participantes/novo` e `/admin/participantes/<cpf>/editar` | admin |
| *(extra)* Financiamentos (cadastro, edição e total por agência - RF13; também é possível cadastrar um novo na edição do projeto) | `/admin/financiamentos`, `/admin/financiamentos/novo` e `/admin/financiamentos/<id>/editar` | admin |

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
