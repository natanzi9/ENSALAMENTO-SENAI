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
    return render_template("index.html")


@app.route("/home")
def home():
    return render_template("home.html")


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

    return render_template(
        "cursos.html",
        cursos=lista_cursos,
        ucs=lista_ucs
    )
    
    
@app.route("/cursos/novo", methods=["POST"])
def novo_curso():
    con = banco()
    cursor = con.cursor()

    cursor.execute(
        """
        INSERT INTO cursos (nome, turno, carga, local_curso)
        VALUES (%s, %s, %s, %s)
        """,
        (
            request.form["nome"],
            request.form["turno"],
            request.form["carga"],
            request.form["local_curso"]
        )
    )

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

    cursor.execute("SELECT id, nome FROM cursos ORDER BY nome")
    cursos = cursor.fetchall()

    cursor.execute("SELECT id, nome, curso_id FROM ucs ORDER BY nome")
    ucs = cursor.fetchall()

    # Lista de cursos e UCs de cada professor para a tabela da página.
    cursor.execute("""
        SELECT
            p.id,
            p.nome,
            p.categoria,
            GROUP_CONCAT(DISTINCT c.nome ORDER BY c.nome SEPARATOR ', ') AS cursos,
            GROUP_CONCAT(DISTINCT u.nome ORDER BY u.nome SEPARATOR ', ') AS ucs
        FROM professores p
        LEFT JOIN professor_cursos pc ON pc.professor_id = p.id
        LEFT JOIN cursos c ON c.id = pc.curso_id
        LEFT JOIN professor_ucs pu ON pu.professor_id = p.id
        LEFT JOIN ucs u ON u.id = pu.uc_id
        GROUP BY p.id, p.nome, p.categoria
        ORDER BY p.nome
    """)
    lista_professores = cursor.fetchall()

    # Importante: busca os cursos pela tabela de associação,
    # pois cada professor pode estar em mais de um curso.
    cursor.execute("""
        SELECT
            p.id,
            p.nome,
            GROUP_CONCAT(DISTINCT pc.curso_id ORDER BY pc.curso_id) AS curso_ids
        FROM professores p
        JOIN professor_cursos pc ON pc.professor_id = p.id
        GROUP BY p.id, p.nome
        ORDER BY p.nome
    """)
    professores_vinculo = cursor.fetchall()

    cursor.close()
    con.close()

    return render_template(
        "professores.html",
        cursos=cursos,
        ucs=ucs,
        professores=lista_professores,
        professores_vinculo=professores_vinculo
    )

@app.route("/professores/novo", methods=["POST"])
def novo_professor():
    # getlist pega TODAS as caixinhas marcadas (o professor pode ter vários cursos)
    curso_ids = list(dict.fromkeys(
        int(valor) for valor in request.form.getlist("curso_ids")
    ))

    if not curso_ids:
        return "Marque pelo menos um curso.", 400

    con = banco()
    cursor = con.cursor()

    # Confirma que todos os cursos marcados existem e pega os nomes deles.
    marcadores = ", ".join(["%s"] * len(curso_ids))
    cursor.execute(
        f"SELECT id, nome FROM cursos WHERE id IN ({marcadores}) ORDER BY nome",
        tuple(curso_ids)
    )
    cursos_marcados = cursor.fetchall()

    if len(cursos_marcados) != len(curso_ids):
        cursor.close()
        con.close()
        return "Um ou mais cursos não foram encontrados.", 400

    # A coluna "area" continua existindo: guarda os nomes dos cursos juntos.
    area = ", ".join(nome for _, nome in cursos_marcados)

    cursor.execute(
        "INSERT INTO professores (nome, area, categoria) VALUES (%s, %s, %s)",
        (request.form["nome"], area, request.form["categoria"])
    )
    professor_id = cursor.lastrowid

    for curso_id, _ in cursos_marcados:
        cursor.execute(
            "INSERT INTO professor_cursos (professor_id, curso_id) VALUES (%s, %s)",
            (professor_id, curso_id)
        )

    con.commit()
    cursor.close()
    con.close()

    return redirect(url_for("professores"))

@app.route("/professores/ucs", methods=["POST"])
def salvar_ucs_professor():
    curso_id = int(request.form["curso_id"])
    professor_id = int(request.form["professor_id"])
    uc_ids = request.form.getlist("uc_ids")

    con = banco()
    cursor = con.cursor()

    # Confirma que o professor está associado ao curso.
    cursor.execute(
        """
        SELECT professor_id
        FROM professor_cursos
        WHERE professor_id = %s AND curso_id = %s
        """,
        (professor_id, curso_id)
    )

    if cursor.fetchone() is None:
        cursor.close()
        con.close()
        return "Esse professor não está associado ao curso selecionado.", 400

    # Remove as associações antigas desse professor somente para este curso.
    cursor.execute(
        """
        DELETE professor_ucs
        FROM professor_ucs
        JOIN ucs ON ucs.id = professor_ucs.uc_id
        WHERE professor_ucs.professor_id = %s
          AND ucs.curso_id = %s
        """,
        (professor_id, curso_id)
    )

    # Salva as UCs marcadas, desde que pertençam ao curso escolhido.
    for uc_id in uc_ids:
        cursor.execute(
            "SELECT id FROM ucs WHERE id = %s AND curso_id = %s",
            (uc_id, curso_id)
        )

        if cursor.fetchone():
            cursor.execute(
                """
                INSERT INTO professor_ucs (professor_id, uc_id)
                VALUES (%s, %s)
                """,
                (professor_id, uc_id)
            )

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
    app.run(host="0.0.0.0", port=5000, debug=True)