drop database if exists ensalamento_senai;
CREATE DATABASE ensalamento_senai;
USE ensalamento_senai;

CREATE TABLE cursos (
    id INT AUTO_INCREMENT PRIMARY KEY,
    nome VARCHAR(100) NOT NULL,
    carga INT NOT NULL,
    turno VARCHAR(20) NOT NULL,
    local_curso varchar(40) NOT NULL,
    data_inicio DATE NULL,
    data_fim DATE NULL,
    tem_ferias TINYINT(1) NOT NULL DEFAULT 0,
    ferias_inicio DATE NULL,
    ferias_fim DATE NULL
);

CREATE TABLE ucs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    nome VARCHAR(100) NOT NULL,
    carga INT NOT NULL,
    curso_id INT NOT NULL,
    data_inicio DATE NULL,
    data_fim DATE NULL,
    FOREIGN KEY (curso_id) REFERENCES cursos(id)
);

CREATE TABLE professores (
    id INT AUTO_INCREMENT PRIMARY KEY,
    nome VARCHAR(100) NOT NULL,
    area VARCHAR(100) NOT NULL,    
    categoria VARCHAR(80) NULL,
    uc_id INT NULL,                
    FOREIGN KEY (uc_id) REFERENCES ucs(id)
);

CREATE TABLE professor_ucs (
  professor_id INT NOT NULL,
  uc_id INT NOT NULL,
  PRIMARY KEY (professor_id, uc_id)
);

CREATE TABLE IF NOT EXISTS professor_cursos (
  professor_id INT NOT NULL,
  curso_id INT NOT NULL,
  PRIMARY KEY (professor_id, curso_id)
);
CREATE TABLE salas (
    id INT AUTO_INCREMENT PRIMARY KEY,
    nome VARCHAR(50) NOT NULL,
    capacidade INT NOT NULL
);

CREATE TABLE aulas (
    id INT AUTO_INCREMENT PRIMARY KEY,
    professor_id INT NULL,
    uc_id INT NOT NULL,
    sala_id INT NOT NULL,
    dias VARCHAR(50) NOT NULL,          
    inicio TIME NOT NULL,
    fim TIME NOT NULL,
    FOREIGN KEY (professor_id) REFERENCES professores(id) ON DELETE SET NULL,
    FOREIGN KEY (uc_id) REFERENCES ucs(id),
    FOREIGN KEY (sala_id) REFERENCES salas(id)
);

CREATE TABLE IF NOT EXISTS eventos_calendario (
    id INT AUTO_INCREMENT PRIMARY KEY,
    titulo VARCHAR(120) NOT NULL,
    tipo VARCHAR(30) NOT NULL DEFAULT 'Feriado',
    data_inicio DATE NOT NULL,
    data_fim DATE NOT NULL,
    curso_id INT NULL,
    FOREIGN KEY (curso_id) REFERENCES cursos(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS aulas_excecoes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    aula_id INT NOT NULL,
    tipo ENUM('cancelamento', 'remanejamento', 'avulsa') NOT NULL,
    data_original DATE NULL,
    data_nova DATE NULL,
    motivo VARCHAR(255) NULL,
    FOREIGN KEY (aula_id) REFERENCES aulas(id) ON DELETE CASCADE,
    UNIQUE KEY uq_aula_data_original (aula_id, data_original)
);