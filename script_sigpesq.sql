CREATE DATABASE IF NOT EXISTS sigpesq;

USE sigpesq;

CREATE TABLE participante (
	cpf char(11) PRIMARY KEY,
    nome varchar(100) NOT NULL,
    email_institucional varchar(100) NOT NULL UNIQUE,
    tipo ENUM('Docente','Discente','Tecnico_Administrativo') NOT NULL,
    ativo boolean NOT NULL DEFAULT 1
);

CREATE TABLE administrador (
	cpf char(11) PRIMARY KEY,
    senha_hash varchar(255) NOT NULL,
    ativo boolean NOT NULL DEFAULT 1,
    CONSTRAINT fk_cpf_admin FOREIGN KEY (cpf) REFERENCES participante(cpf)
);

CREATE TABLE projeto (
	codigo_projeto varchar(8) PRIMARY KEY,
    titulo_projeto varchar(255) NOT NULL,
    descricao text NOT NULL,
    data_inicio date NOT NULL,
    data_fim date NOT NULL,
    situacao ENUM('Em_andamento','Concluido','Cancelado') NOT NULL,
    cpf_coordenador char(11) NOT NULL,
    ativo boolean NOT NULL DEFAULT 1,
    CONSTRAINT fk_projeto_coordenador FOREIGN KEY (cpf_coordenador) REFERENCES participante(cpf),
    CHECK (data_fim > data_inicio)
);

CREATE TABLE vinculo (
	cpf_participante char(11),
    codigo_projeto varchar(8),
    funcao ENUM('Coordenador','Bolsista','Colaborador') NOT NULL,
    data_entrada date NOT NULL,
	data_saida date,
    PRIMARY KEY (cpf_participante, codigo_projeto),
	CONSTRAINT fk_vinculo_participante FOREIGN KEY (cpf_participante) REFERENCES participante(cpf),
    CONSTRAINT fk_vinculo_projeto FOREIGN KEY (codigo_projeto) REFERENCES projeto(codigo_projeto)
);

CREATE TABLE financiamento (
	codigo_projeto varchar(8),
    programa varchar(100),
    agencia varchar(100) NOT NULL,
    tipo_fomento varchar(50) NOT NULL,
    valor_total decimal(12,2) NOT NULL CHECK (valor_total > 0),
    data_inicio date NOT NULL,
    data_fim date NOT NULL,
    ativo boolean NOT NULL DEFAULT 1,
    PRIMARY KEY (codigo_projeto, programa),
    CONSTRAINT fk_financiamento_projeto FOREIGN KEY (codigo_projeto) REFERENCES projeto(codigo_projeto),
    CHECK (data_fim > data_inicio)
);

CREATE TABLE producao_cientifica (
	codigo_projeto varchar(8),
	codigo_producao varchar(8),
    titulo_producao varchar(255) NOT NULL,
    tipo_producao ENUM('Artigo','Capitulo_Livro','Software','Relatorio_Tecnico') NOT NULL,
    ano_publicacao year NOT NULL,
    meio_divulgacao varchar(150) NOT NULL,
    ativo boolean NOT NULL DEFAULT 1,
    PRIMARY KEY(codigo_projeto, codigo_producao),
	CONSTRAINT fk_producao_projeto FOREIGN KEY (codigo_projeto) REFERENCES projeto(codigo_projeto)
);

CREATE TABLE autoria (
	cpf_autor char(11),
    codigo_projeto varchar(8),
    codigo_producao varchar(8),
    PRIMARY KEY (cpf_autor, codigo_projeto, codigo_producao),
	CONSTRAINT fk_autoria_autor FOREIGN KEY (cpf_autor) REFERENCES participante(cpf),
	CONSTRAINT fk_autoria_producao FOREIGN KEY (codigo_projeto, codigo_producao) 
		REFERENCES producao_cientifica(codigo_projeto, codigo_producao)
);

CREATE TABLE designacao (
	cpf_admin char(11),
    codigo_projeto varchar(8),
    PRIMARY KEY (cpf_admin, codigo_projeto),
	CONSTRAINT fk_designacao_admin FOREIGN KEY (cpf_admin) REFERENCES administrador(cpf),
	CONSTRAINT fk_designacao_projeto FOREIGN KEY (codigo_projeto) REFERENCES projeto(codigo_projeto)
);





