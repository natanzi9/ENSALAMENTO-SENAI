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

    curso_id = cursor.lastrowid
    professor_id = request.form.get("professor_id")

    if professor_id:
        cursor.execute(
            "UPDATE professores SET curso_id = %s WHERE id = %s",
            (curso_id, professor_id)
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

    cursor.execute("""
        SELECT id, nome, curso_id
        FROM ucs
        ORDER BY nome
    """)
    ucs = cursor.fetchall()

    cursor.execute("""
        SELECT
            p.id,
            p.nome,
            p.area,
            p.curso_id,
            p.categoria,
            GROUP_CONCAT(
                DISTINCT u.nome
                ORDER BY u.nome
                SEPARATOR ', '
            ) AS ucs
        FROM professores p
        LEFT JOIN professor_ucs pu ON pu.professor_id = p.id
        LEFT JOIN ucs u ON u.id = pu.uc_id
        GROUP BY p.id, p.nome, p.area, p.curso_id, p.categoria
        ORDER BY p.nome
    """)
    lista_professores = cursor.fetchall()

    cursor.execute("""
        SELECT id, nome, curso_id
        FROM professores
        WHERE curso_id IS NOT NULL
        ORDER BY nome
    """)
    professores_vinculo = cursor.fetchall()

    cursor.execute("SELECT professor_id, uc_id FROM professor_ucs")
    vinculos = cursor.fetchall()

    cursor.close()
    con.close()

    return render_template(
        "professores.html",
        cursos=cursos,
        ucs=ucs,
        professores=lista_professores,
        professores_vinculo=professores_vinculo,
        vinculos=vinculos
    )
    
    
    con = banco()
    cursor = con.cursor(dictionary=True)

    cursor.execute("SELECT id, nome FROM cursos ORDER BY nome")
    lista_cursos = cursor.fetchall()

    # Mantém os dados para o formulário de cadastro atual, se ele ainda usa UCs.
    cursor.execute("""
        SELECT ucs.id, ucs.nome, cursos.nome AS curso
        FROM ucs
        JOIN cursos ON cursos.id = ucs.curso_id
        ORDER BY cursos.nome, ucs.nome
    """)
    lista_ucs = cursor.fetchall()

    # Lista de professores, exibindo todas as UCs já associadas.
    cursor.execute("""
        SELECT p.id, p.nome, p.area,
               GROUP_CONCAT(DISTINCT u.nome ORDER BY u.nome SEPARATOR ', ') AS uc
        FROM professores p
        LEFT JOIN professor_ucs pu ON pu.professor_id = p.id
        LEFT JOIN ucs u ON u.id = pu.uc_id
        GROUP BY p.id, p.nome, p.area
        ORDER BY p.nome
    """)
    lista = cursor.fetchall()

    # Dados para os seletores dependentes: professor por curso e UC por curso.
    cursor.execute("""
        SELECT id, nome, curso_id
        FROM professores
        WHERE curso_id IS NOT NULL
        ORDER BY nome
    """)
    professores_vinculo = cursor.fetchall()

    cursor.execute("""
        SELECT id, nome, curso_id
        FROM ucs
        ORDER BY nome
    """)
    ucs_vinculo = cursor.fetchall()

    cursor.execute("SELECT professor_id, uc_id FROM professor_ucs")
    vinculos = cursor.fetchall()

    cursor.close()
    con.close()

    return render_template(
        "professores.html",
        professores=lista,
        cursos=lista_cursos,
        ucs=lista_ucs,
        professores_vinculo=professores_vinculo,
        ucs_vinculo=ucs_vinculo,
        vinculos=vinculos
    )


@app.route("/professores/novo", methods=["POST"])
def novo_professor():
    con = banco()
    cursor = con.cursor()

    cursor.execute(
        "SELECT nome FROM cursos WHERE id = %s",
        (request.form["curso_id"],)
    )
    curso = cursor.fetchone()

    if curso is None:
        cursor.close()
        con.close()
        return "Curso não encontrado.", 400

    cursor.execute(
        """
        INSERT INTO professores (nome, area, curso_id, categoria)
        VALUES (%s, %s, %s, %s)
        """,
        (
            request.form["nome"],
            curso[0],
            request.form["curso_id"],
            request.form["categoria"]
        )
    )

    con.commit()
    cursor.close()
    con.close()

    return redirect(url_for("professores"))


@app.route("/professores/ucs", methods=["POST"])
def salvar_ucs_professor():
    curso_id = int(request.form["curso_id"])
    professor_id = int(request.form["professor_id"])
    uc_ids = list(dict.fromkeys(
        int(valor) for valor in request.form.getlist("uc_ids")
    ))

    if not uc_ids:
        return "Marque pelo menos uma UC.", 400

    con = banco()
    cursor = con.cursor()

    # Confirma que o professor pertence ao curso selecionado.
    cursor.execute(
        "SELECT id FROM professores WHERE id = %s AND curso_id = %s",
        (professor_id, curso_id)
    )
    if cursor.fetchone() is None:
        cursor.close()
        con.close()
        return "O professor selecionado não pertence a esse curso.", 400

    # Confirma que todas as UCs marcadas pertencem ao curso selecionado.
    marcadores = ", ".join(["%s"] * len(uc_ids))
    cursor.execute(
        f"SELECT COUNT(*) FROM ucs WHERE curso_id = %s AND id IN ({marcadores})",
        (curso_id, *uc_ids)
    )
    quantidade_valida = cursor.fetchone()[0]

    if quantidade_valida != len(uc_ids):
        cursor.close()
        con.close()
        return "Uma ou mais UCs não pertencem ao curso selecionado.", 400

    # Substitui as associações anteriores pelas caixas marcadas agora.
    cursor.execute(
        "DELETE FROM professor_ucs WHERE professor_id = %s",
        (professor_id,)
    )

    for uc_id in uc_ids:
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
    app.run(host="0.0.0.0", port=5001, debug=True)
