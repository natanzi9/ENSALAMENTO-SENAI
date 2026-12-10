drop database if exists ensalamento_senai;
CREATE DATABASE ensalamento_senai;
USE ensalamento_senai;

CREATE TABLE cursos (
    id INT AUTO_INCREMENT PRIMARY KEY,
    nome VARCHAR(100) NOT NULL,
    carga INT NOT NULL,
    turno VARCHAR(20) NOT NULL,
    local_curso varchar(20) NOT NULL
);

CREATE TABLE ucs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    nome VARCHAR(100) NOT NULL,
    carga INT NOT NULL,
    curso_id INT NOT NULL,
    FOREIGN KEY (curso_id) REFERENCES cursos(id)
);

CREATE TABLE professores (
    id INT AUTO_INCREMENT PRIMARY KEY,
    nome VARCHAR(100) NOT NULL,
    area VARCHAR(100) NOT NULL,    
    categoria VARCHAR(50) NULL,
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
    professor_id INT NOT NULL,
    uc_id INT NOT NULL,
    sala_id INT NOT NULL,
    dias VARCHAR(50) NOT NULL,          
    inicio TIME NOT NULL,
    fim TIME NOT NULL,
    FOREIGN KEY (professor_id) REFERENCES professores(id),
    FOREIGN KEY (uc_id) REFERENCES ucs(id),
    FOREIGN KEY (sala_id) REFERENCES salas(id)
);  
