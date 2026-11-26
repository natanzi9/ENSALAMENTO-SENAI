from flask import Flask, render_template

app = Flask(__name__)


@app.route("/")
def login():
    return render_template("login.html")


@app.route("/cursos")
def cursos():
    return render_template("cursos.html")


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
