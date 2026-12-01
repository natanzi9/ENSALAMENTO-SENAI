from flask import Flask, render_template, request, redirect, url_for
import mysql.connector

DIAS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"]
app = Flask(__name__)

def banco():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
        database="ensalamento_senai"
    )

@app.route("/")
def login():
    return render_template("login.html")


@app.route("/cursos")
def cursos():
    con = banco()
    cursor = con.cursor(dictionary=True)
    cursor.execute("SELECT * FROM cursos")
    lista_cursos = cursor.fetchall()
    cursor.execute("SELECT * FROM ucs")
    lista_ucs = cursor.fetchall()
    cursor.close()
    con.close()
    return render_template("cursos.html", cursos=lista_cursos, ucs=lista_ucs)


@app.route("/cursos/novo", methods=["POST"])
def novo_curso():
    con = banco()
    cursor = con.cursor()
    cursor.execute("INSERT INTO cursos (nome, turno, carga) VALUES (%s, %s, %s)",
                   (request.form["nome"], request.form["turno"],
                    request.form["carga"]))
    con.commit()
    cursor.close()
    con.close()
    return redirect(url_for("cursos"))


@app.route("/ucs/nova", methods=["POST"])
def nova_uc():
    con = banco()
    cursor = con.cursor()
    cursor.execute("INSERT INTO ucs (nome, carga, curso_id) VALUES (%s, %s, %s)",
                   (request.form["nome"], request.form["carga"], request.form["curso_id"]))
    con.commit()
    cursor.close()
    con.close()
    return redirect(url_for("cursos"))


@app.route("/professores")
def professores():
    con = banco()
    cursor = con.cursor(dictionary=True)

    cursor.execute("SELECT id, nome FROM cursos")
    lista_cursos = cursor.fetchall()

    cursor.execute("""
        SELECT ucs.id, ucs.nome, cursos.nome AS curso
        FROM ucs JOIN cursos ON cursos.id = ucs.curso_id
    """)
    lista_ucs = cursor.fetchall()

    cursor.execute("""
        SELECT professores.nome, professores.area, ucs.nome AS uc
        FROM professores
        LEFT JOIN ucs ON ucs.id = professores.uc_id
    """)
    lista = cursor.fetchall()

    cursor.close()
    con.close()
    return render_template("professores.html", professores=lista,
                           cursos=lista_cursos, ucs=lista_ucs)


@app.route("/professores/novo", methods=["POST"])
def novo_professor():
    con = banco()
    cursor = con.cursor()
    cursor.execute("INSERT INTO professores (nome, area, uc_id) VALUES (%s, %s, %s)",
                   (request.form["nome"], request.form["area"],
                    request.form.get("uc_id") or None))
    con.commit()
    cursor.close()
    con.close()
    return redirect(url_for("professores"))


@app.route("/salas")
def salas():
    con = banco()
    cursor = con.cursor(dictionary=True)

    cursor.execute("SELECT * FROM salas")
    lista_salas = cursor.fetchall()

    cursor.execute("SELECT id, nome FROM professores")
    lista_professores = cursor.fetchall()

    cursor.execute("""
        SELECT ucs.id, ucs.nome, cursos.nome AS curso
        FROM ucs JOIN cursos ON cursos.id = ucs.curso_id
    """)
    lista_ucs = cursor.fetchall()

    cursor.execute("""
        SELECT salas.nome AS sala, cursos.nome AS curso, ucs.nome AS materia,
               professores.nome AS professor, aulas.dias,
               LEFT(aulas.inicio, 5) AS inicio, LEFT(aulas.fim, 5) AS fim
        FROM aulas
        JOIN salas       ON salas.id       = aulas.sala_id
        JOIN ucs         ON ucs.id         = aulas.uc_id
        JOIN cursos      ON cursos.id      = ucs.curso_id
        JOIN professores ON professores.id = aulas.professor_id
    """)
    lista_aulas = cursor.fetchall()

    cursor.close()
    con.close()
    return render_template("salas.html", salas=lista_salas,
                           professores=lista_professores, ucs=lista_ucs,
                           aulas=lista_aulas, dias=DIAS)


@app.route("/salas/nova", methods=["POST"])
def nova_sala():
    con = banco()
    cursor = con.cursor()
    cursor.execute("INSERT INTO salas (nome, capacidade) VALUES (%s, %s)",
                   (request.form["nome"], request.form["capacidade"]))
    con.commit()
    cursor.close()
    con.close()
    return redirect(url_for("salas"))


@app.route("/aulas/nova", methods=["POST"])
def nova_aula():
    dias_marcados = request.form.getlist("dias")  # vários checkboxes
    if dias_marcados:  # só salva se marcou pelo menos um dia
        con = banco()
        cursor = con.cursor()
        cursor.execute(
            "INSERT INTO aulas (professor_id, uc_id, sala_id, dias, inicio, fim) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (request.form["professor_id"], request.form["uc_id"],
             request.form["sala_id"], ", ".join(dias_marcados),
             request.form["inicio"], request.form["fim"]))
        con.commit()
        cursor.close()
        con.close()
    return redirect(url_for("salas"))


@app.route("/relatorio")
def relatorio():
    con = banco()
    cursor = con.cursor(dictionary=True)
    cursor.execute("""
        SELECT professores.nome AS professor,
               cursos.nome      AS curso,
               ucs.nome         AS materia,
               salas.nome       AS sala,
               aulas.dias,
               LEFT(aulas.inicio, 5) AS inicio,
               LEFT(aulas.fim, 5)    AS fim
        FROM aulas
        JOIN professores ON professores.id = aulas.professor_id
        JOIN ucs         ON ucs.id         = aulas.uc_id
        JOIN cursos      ON cursos.id      = ucs.curso_id
        JOIN salas       ON salas.id       = aulas.sala_id
        ORDER BY cursos.nome
    """)
    lista_aulas = cursor.fetchall()
    cursor.close()
    con.close()
    return render_template("relatorio.html", aulas=lista_aulas)

@app.route("/monitor")
def monitor():
    return render_template("monitor.html")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
