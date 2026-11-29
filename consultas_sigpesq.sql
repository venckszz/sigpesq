-- Consultas SQL do SIGPesq

SET NAMES utf8mb4;

USE sigpesq;

-- 1. Projetos com seus coordenadores
SELECT p.codigo_projeto, p.titulo_projeto, c.nome AS coordenador
  FROM projeto p
  JOIN participante c ON c.cpf = p.cpf_coordenador
 ORDER BY p.codigo_projeto;

-- 2. Projetos coordenados por um determinado docente (RF10)
SELECT p.codigo_projeto, p.titulo_projeto
  FROM projeto p
  JOIN participante c ON c.cpf = p.cpf_coordenador
 WHERE c.email_institucional = 'henrique.teixeira@docente.ufnes.br'
 ORDER BY p.codigo_projeto;

-- 3. Participantes de um projeto (RF11)
SELECT pa.nome,
       CASE v.funcao WHEN 1 THEN 'Coordenador' WHEN 2 THEN 'Bolsista'
            ELSE 'Colaborador' END AS funcao,
       v.data_entrada, v.data_saida
  FROM vinculo v
  JOIN participante pa ON pa.cpf = v.cpf_participante
 WHERE v.codigo_projeto = 'PRJ00001'
 ORDER BY v.funcao, pa.nome;

-- 4. Produções vinculadas a um projeto, com os autores (RF12)
SELECT pc.codigo_producao, pc.titulo_producao,
       GROUP_CONCAT(pa.nome ORDER BY pa.nome SEPARATOR ', ') AS autores
  FROM producao_cientifica pc
  JOIN autoria a ON a.codigo_projeto = pc.codigo_projeto
                AND a.codigo_producao = pc.codigo_producao
  JOIN participante pa ON pa.cpf = a.cpf_autor
 WHERE pc.codigo_projeto = 'PRJ00001'
 GROUP BY pc.codigo_projeto, pc.codigo_producao, pc.titulo_producao
 ORDER BY pc.codigo_producao;

-- 5. Produções científicas de um determinado ano
SELECT pc.codigo_producao, pc.titulo_producao,
       CASE pc.tipo_producao WHEN 1 THEN 'Artigo' WHEN 2 THEN 'Capítulo de livro'
            WHEN 3 THEN 'Software' ELSE 'Relatório técnico' END AS tipo
  FROM producao_cientifica pc
 WHERE pc.ano_publicacao = 2024
 ORDER BY pc.codigo_producao;

-- 6. Quantidade de produções por tipo e ano
SELECT pc.ano_publicacao,
       CASE pc.tipo_producao WHEN 1 THEN 'Artigo' WHEN 2 THEN 'Capítulo de livro'
            WHEN 3 THEN 'Software' ELSE 'Relatório técnico' END AS tipo,
       COUNT(*) AS quantidade
  FROM producao_cientifica pc
 GROUP BY pc.ano_publicacao, pc.tipo_producao
 ORDER BY pc.ano_publicacao, pc.tipo_producao;

-- 7. Total de financiamento por agência
SELECT f.agencia,
       COUNT(*) AS financiamentos,
       SUM(f.valor_total) AS valor_total,
       SUM(COALESCE(d.destinado, 0)) AS valor_destinado
  FROM financiamento f
  LEFT JOIN (SELECT id_financiamento, SUM(valor_destinado) AS destinado
               FROM projeto
              GROUP BY id_financiamento) d
         ON d.id_financiamento = f.id_financiamento
 GROUP BY f.agencia
 ORDER BY valor_total DESC;

-- 8. Financiamentos de uma agência e projetos apoiados (RF13)
SELECT f.programa, f.tipo_fomento, f.valor_total,
       COUNT(p.codigo_projeto) AS projetos
  FROM financiamento f
  LEFT JOIN projeto p ON p.id_financiamento = f.id_financiamento
 WHERE f.agencia = 'CNPq'
 GROUP BY f.id_financiamento, f.programa, f.tipo_fomento, f.valor_total
 ORDER BY f.programa;

-- 9. Participantes que atuam em mais de um projeto
SELECT pa.nome, COUNT(*) AS projetos
  FROM vinculo v
  JOIN participante pa ON pa.cpf = v.cpf_participante
 GROUP BY pa.cpf, pa.nome
HAVING COUNT(*) > 1
 ORDER BY projetos DESC, pa.nome;
