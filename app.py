from flask import Flask, render_template, request, redirect, url_for
import mysql.connector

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
    cursor.execute("INSERT INTO cursos (nome, turno) VALUES (%s, %s)",
                   (request.form["nome"], request.form["turno"]))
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
    return render_template("professores.html")


@app.route("/salas")
def salas():
    return render_template("salas.html")


@app.route("/relatorio")
def relatorio():
    return render_template("relatorio.html")


@app.route("/monitor")
def monitor():
    return render_template("monitor.html")


if __name__ == "__main__":
    app.run(debug=True)
