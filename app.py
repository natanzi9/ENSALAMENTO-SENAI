from io import BytesIO
from datetime import datetime

from flask import Flask, render_template, request, redirect, url_for, flash, send_file
import mysql.connector

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from pypdf import PdfWriter, PdfReader
from calendar import monthrange
from datetime import date
from xml.sax.saxutils import escape

DIAS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"]

app = Flask(__name__)
app.secret_key = "ensalamento-senai"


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

@app.route("/cursos/editar/<int:curso_id>", methods=["POST"])
def editar_curso(curso_id):
    con = banco()
    cursor = con.cursor()

    cursor.execute(
        """
        UPDATE cursos
        SET nome = %s, carga = %s, turno = %s, local_curso = %s
        WHERE id = %s
        """,
        (
            request.form["nome"],
            request.form["carga"],
            request.form["turno"],
            request.form["local_curso"],
            curso_id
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

    cursor.execute(
        "INSERT INTO ucs (nome, carga, curso_id) VALUES (%s, %s, %s)",
        (
            request.form["nome"],
            request.form["carga"],
            request.form["curso_id"]
        )
    )

    con.commit()
    cursor.close()
    con.close()

    return redirect(url_for("cursos"))


@app.route("/ucs/editar/<int:uc_id>", methods=["POST"])
def editar_uc(uc_id):
    con = banco()
    cursor = con.cursor()

    cursor.execute("""
        UPDATE ucs
        SET nome = %s, carga = %s, curso_id = %s
        WHERE id = %s
    """, (
        request.form["nome"],
        request.form["carga"],
        request.form["curso_id"],
        uc_id
    ))

    con.commit()
    cursor.close()
    con.close()

    return redirect(url_for("cursos"))


@app.route("/ucs/excluir/<int:uc_id>", methods=["POST"])
def excluir_uc(uc_id):
    con = banco()
    cursor = con.cursor()

    cursor.execute("DELETE FROM aulas WHERE uc_id = %s", (uc_id,))

    cursor.execute(
        "DELETE FROM professor_ucs WHERE uc_id = %s",
        (uc_id,)
    )

    cursor.execute(
        "DELETE FROM ucs WHERE id = %s",
        (uc_id,)
    )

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

    curso_ids = list(dict.fromkeys(
        int(valor) for valor in request.form.getlist("curso_ids")
    ))

    if not curso_ids:
        return "Marque pelo menos um curso.", 400

    con = banco()
    cursor = con.cursor()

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

    area = ", ".join(nome for _, nome in cursos_marcados)

    cursor.execute(
        "INSERT INTO professores (nome, area, categoria) VALUES (%s, %s, %s)",
        (
            request.form["nome"],
            area,
            request.form["categoria"]
        )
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

# EDITAR PROFESSOR
# =====================================================

@app.route("/professores/<int:professor_id>/editar", methods=["POST"])
def editar_professor(professor_id):
    curso_ids = list(dict.fromkeys(
        int(valor) for valor in request.form.getlist("curso_ids")
    ))

    if not curso_ids:
        return "Marque pelo menos um curso.", 400

    con = banco()
    cursor = con.cursor()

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

    # a coluna "area" é NOT NULL, então mantém igual ao cadastro novo
    area = ", ".join(nome for _, nome in cursos_marcados)

    cursor.execute(
        """
        UPDATE professores
        SET nome = %s, area = %s, categoria = %s
        WHERE id = %s
        """,
        (
            request.form["nome"],
            area,
            request.form["categoria"],
            professor_id
        )
    )

    # refaz o vínculo com os cursos
    cursor.execute(
        "DELETE FROM professor_cursos WHERE professor_id = %s",
        (professor_id,)
    )

    for curso_id, _ in cursos_marcados:
        cursor.execute(
            "INSERT INTO professor_cursos (professor_id, curso_id) VALUES (%s, %s)",
            (professor_id, curso_id)
        )

    # remove vínculos de UCs de cursos que o professor não atende mais
    cursor.execute(
        f"""
        DELETE professor_ucs
        FROM professor_ucs
        JOIN ucs ON ucs.id = professor_ucs.uc_id
        WHERE professor_ucs.professor_id = %s
          AND ucs.curso_id NOT IN ({marcadores})
        """,
        (professor_id, *curso_ids)
    )

    con.commit()
    cursor.close()
    con.close()

    return redirect(url_for("professores"))

@app.route("/professores/<int:professor_id>/excluir", methods=["POST"])
def excluir_professor(professor_id):
    con = banco()
    cursor = con.cursor()

    cursor.execute("DELETE FROM aulas WHERE professor_id = %s", (professor_id,))
    cursor.execute("DELETE FROM professor_ucs WHERE professor_id = %s", (professor_id,))
    cursor.execute("DELETE FROM professor_cursos WHERE professor_id = %s", (professor_id,))
    cursor.execute("DELETE FROM professores WHERE id = %s", (professor_id,))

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
        SELECT aulas.id, aulas.professor_id, aulas.uc_id, aulas.sala_id,
       salas.nome AS sala, cursos.nome AS curso, ucs.nome AS materia,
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

    return render_template(
        "salas.html",
        salas=lista_salas,
        professores=lista_professores,
        ucs=lista_ucs,
        aulas=lista_aulas,
        dias=DIAS
    )
@app.route("/salas/nova", methods=["POST"])
def nova_sala():
    con = banco()
    cursor = con.cursor()

    cursor.execute(
        "INSERT INTO salas (nome, capacidade) VALUES (%s, %s)",
        (request.form["nome"], request.form["capacidade"])
    )

    con.commit()
    cursor.close()
    con.close()

    return redirect(url_for("salas"))


def verificar_aula(dias_marcados, sala_id, inicio, fim, ignorar_aula_id=None):
    """Confere os dados da aula.
    Devolve a mensagem de erro, ou None se estiver tudo certo."""
    if not dias_marcados:
        return "Marque pelo menos um dia da semana."

    if fim <= inicio:
        return "O horário de fim precisa ser depois do início."

    con = banco()
    cursor = con.cursor(dictionary=True)

    # Aulas que já usam essa sala
    cursor.execute("""
        SELECT aulas.id, salas.nome AS sala, aulas.dias,
               LEFT(aulas.inicio, 5) AS inicio, LEFT(aulas.fim, 5) AS fim,
               ucs.nome AS materia, professores.nome AS professor
        FROM aulas
        JOIN salas       ON salas.id       = aulas.sala_id
        JOIN ucs         ON ucs.id         = aulas.uc_id
        JOIN professores ON professores.id = aulas.professor_id
        WHERE aulas.sala_id = %s
    """, (sala_id,))
    aulas_da_sala = cursor.fetchall()

    cursor.close()
    con.close()

    for aula in aulas_da_sala:
        # ao editar, a própria aula não conta como conflito
        if aula["id"] == ignorar_aula_id:
            continue

        # dias que as duas aulas têm em comum
        dias_em_comum = [
            d for d in DIAS
            if d in dias_marcados and d in aula["dias"].split(", ")
        ]

        # os horários se cruzam?
        horario_bate = inicio < aula["fim"] and aula["inicio"] < fim

        if dias_em_comum and horario_bate:
            return (
                f"A sala {aula['sala']} já está reservada em "
                f"{', '.join(dias_em_comum)} das {aula['inicio']} às {aula['fim']} "
                f"({aula['materia']} - prof. {aula['professor']})."
            )

    return None


@app.route("/aulas/nova", methods=["POST"])
def nova_aula():
    dias_marcados = request.form.getlist("dias")
    sala_id = request.form["sala_id"]
    inicio = request.form["inicio"]
    fim = request.form["fim"]

    erro = verificar_aula(dias_marcados, sala_id, inicio, fim)
    if erro:
        flash(erro)
        return redirect(url_for("salas"))

    con = banco()
    cursor = con.cursor()

    cursor.execute(
        """
        INSERT INTO aulas (professor_id, uc_id, sala_id, dias, inicio, fim)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            request.form["professor_id"],
            request.form["uc_id"],
            sala_id,
            ", ".join(dias_marcados),
            inicio,
            fim
        )
    )

    con.commit()
    cursor.close()
    con.close()

    flash("Aula cadastrada com sucesso.", "ok")
    return redirect(url_for("salas"))


@app.route("/aulas/<int:aula_id>/editar", methods=["POST"])
def editar_aula(aula_id):
    dias_marcados = request.form.getlist("dias")
    sala_id = request.form["sala_id"]
    inicio = request.form["inicio"]
    fim = request.form["fim"]

    erro = verificar_aula(dias_marcados, sala_id, inicio, fim,
                          ignorar_aula_id=aula_id)
    if erro:
        flash(erro)
        return redirect(url_for("salas"))

    con = banco()
    cursor = con.cursor()

    cursor.execute(
        """
        UPDATE aulas
        SET professor_id = %s, uc_id = %s, sala_id = %s,
            dias = %s, inicio = %s, fim = %s
        WHERE id = %s
        """,
        (
            request.form["professor_id"],
            request.form["uc_id"],
            sala_id,
            ", ".join(dias_marcados),
            inicio,
            fim,
            aula_id
        )
    )

    con.commit()
    cursor.close()
    con.close()

    flash("Aula atualizada com sucesso.", "ok")
    return redirect(url_for("salas"))


@app.route("/aulas/<int:aula_id>/excluir", methods=["POST"])
def excluir_aula(aula_id):
    con = banco()
    cursor = con.cursor()

    cursor.execute("DELETE FROM aulas WHERE id = %s", (aula_id,))

    con.commit()
    cursor.close()
    con.close()

    flash("Aula excluída.", "ok")
    return redirect(url_for("salas"))


@app.route("/ensalamento")
def ensalamento():
    dia = request.args.get("dia", "")

    con = banco()
    cursor = con.cursor(dictionary=True)

    cursor.execute("SELECT id, nome, capacidade FROM salas ORDER BY nome")
    lista_salas = cursor.fetchall()

    cursor.execute("""
        SELECT aulas.sala_id, cursos.nome AS curso, ucs.nome AS materia,
               professores.nome AS professor, aulas.dias,
               LEFT(aulas.inicio, 5) AS inicio, LEFT(aulas.fim, 5) AS fim
        FROM aulas
        JOIN ucs         ON ucs.id         = aulas.uc_id
        JOIN cursos      ON cursos.id      = ucs.curso_id
        JOIN professores ON professores.id = aulas.professor_id
        ORDER BY aulas.inicio
    """)

    todas_aulas = cursor.fetchall()

    cursor.close()
    con.close()

    for sala in lista_salas:
        aulas = [a for a in todas_aulas if a["sala_id"] == sala["id"]]

        if dia in DIAS:
            aulas = [a for a in aulas if dia in a["dias"].split(", ")]

        sala["aulas"] = aulas

    return render_template(
        "ensalamento.html",
        salas=lista_salas,
        dias=DIAS,
        dia=dia
    )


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

    return render_template("relatorio.html", aulas=lista_aulas, dias=DIAS)


def buscar_aulas_pdf():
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
        ORDER BY aulas.inicio
    """)

    aulas = cursor.fetchall()

    cursor.close()
    con.close()

    return aulas


def tabela_aulas(aulas, estilo):
    linhas = [["Horário", "Curso", "UC", "Professor", "Sala"]]

    for a in aulas:
        linhas.append([
            f"{a['inicio']} às {a['fim']}",
            Paragraph(escape(a["curso"]), estilo),
            Paragraph(escape(a["materia"]), estilo),
            Paragraph(escape(a["professor"]), estilo),
            a["sala"],
        ])

    tabela = Table(
        linhas,
        colWidths=[90, 190, 190, 150, 80],
        repeatRows=1
    )

    tabela.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0a4c9a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d9e1ec")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#f3f6fa")]),
    ]))

    return tabela


def enviar_pdf(elementos, nome_arquivo):
    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=30,
        rightMargin=30,
        topMargin=30,
        bottomMargin=30
    )

    doc.build(elementos)
    buffer.seek(0)

    return send_file(
        buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=nome_arquivo
    )


@app.route("/relatorio/pdf/semanal")
def relatorio_pdf_semanal():
    estilos = getSampleStyleSheet()

    celula = estilos["BodyText"]
    celula.fontSize = 9
    celula.leading = 11

    aulas = buscar_aulas_pdf()
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")

    elementos = [
        Paragraph("SENAI - Relatório semanal de ensalamento", estilos["Title"]),
        Paragraph(f"Gerado em {agora}", estilos["Normal"]),
        Spacer(1, 12),
    ]

    for dia in DIAS:
        aulas_do_dia = [a for a in aulas if dia in a["dias"].split(", ")]

        elementos.append(Paragraph(dia, estilos["Heading2"]))

        if aulas_do_dia:
            elementos.append(tabela_aulas(aulas_do_dia, celula))
        else:
            elementos.append(
                Paragraph("Nenhuma aula neste dia.", estilos["Normal"])
            )

        elementos.append(Spacer(1, 12))

    return enviar_pdf(elementos, "relatorio_semanal.pdf")


@app.route("/relatorio/pdf/diario")
def relatorio_pdf_diario():
    dia = request.args.get("dia", "")

    if dia not in DIAS:
        hoje = datetime.now().weekday()
        dia = DIAS[hoje] if hoje < len(DIAS) else DIAS[0]

    estilos = getSampleStyleSheet()

    celula = estilos["BodyText"]
    celula.fontSize = 9
    celula.leading = 11

    aulas = [
        a for a in buscar_aulas_pdf()
        if dia in a["dias"].split(", ")
    ]

    agora = datetime.now().strftime("%d/%m/%Y %H:%M")

    elementos = [
        Paragraph(
            f"SENAI - Relatório diário de ensalamento ({dia})",
            estilos["Title"]
        ),
        Paragraph(f"Gerado em {agora}", estilos["Normal"]),
        Spacer(1, 12),
    ]

    if aulas:
        elementos.append(tabela_aulas(aulas, celula))
    else:
        elementos.append(
            Paragraph("Nenhuma aula neste dia.", estilos["Normal"])
        )

    return enviar_pdf(elementos, f"relatorio_diario_{dia}.pdf")


@app.route("/horarios")
def horario_professores():
    dia = request.args.get("dia", "")

    con = banco()
    cursor = con.cursor(dictionary=True)

    cursor.execute(
        "SELECT id, nome, categoria FROM professores ORDER BY nome"
    )

    lista_professores = cursor.fetchall()

    cursor.execute("""
        SELECT aulas.professor_id, ucs.nome AS materia, cursos.nome AS curso,
               cursos.turno, salas.nome AS sala, aulas.dias,
               LEFT(aulas.inicio, 5) AS inicio, LEFT(aulas.fim, 5) AS fim
        FROM aulas
        JOIN ucs    ON ucs.id    = aulas.uc_id
        JOIN cursos ON cursos.id = ucs.curso_id
        JOIN salas  ON salas.id  = aulas.sala_id
        ORDER BY aulas.inicio
    """)

    todas_aulas = cursor.fetchall()

    cursor.close()
    con.close()

    for prof in lista_professores:
        aulas = [
            a for a in todas_aulas
            if a["professor_id"] == prof["id"]
        ]

        if dia in DIAS:
            aulas = [a for a in aulas if dia in a["dias"].split(", ")]

        prof["aulas"] = aulas

    return render_template(
        "horarios.html",
        professores=lista_professores,
        dias=DIAS,
        dia=dia
    )


def estilo_celula():
    estilos = getSampleStyleSheet()

    celula = estilos["BodyText"]
    celula.fontSize = 9
    celula.leading = 11

    return estilos, celula


def buscar_aulas_professores(professor_id=None):
    con = banco()
    cursor = con.cursor(dictionary=True)

    if professor_id:
        cursor.execute(
            "SELECT id, nome, categoria FROM professores WHERE id = %s",
            (professor_id,)
        )
    else:
        cursor.execute(
            "SELECT id, nome, categoria FROM professores ORDER BY nome"
        )

    professores = cursor.fetchall()

    cursor.execute("""
        SELECT aulas.professor_id, ucs.nome AS materia, cursos.nome AS curso,
               cursos.turno, salas.nome AS sala, aulas.dias,
               LEFT(aulas.inicio, 5) AS inicio, LEFT(aulas.fim, 5) AS fim
        FROM aulas
        JOIN ucs    ON ucs.id    = aulas.uc_id
        JOIN cursos ON cursos.id = ucs.curso_id
        JOIN salas  ON salas.id  = aulas.sala_id
        ORDER BY aulas.inicio
    """)

    todas = cursor.fetchall()

    cursor.close()
    con.close()

    for prof in professores:
        prof["aulas"] = [
            a for a in todas
            if a["professor_id"] == prof["id"]
        ]

    return professores


def tabela_pdf(cabecalho, linhas, larguras):
    tabela = Table(
        [cabecalho] + linhas,
        colWidths=larguras,
        repeatRows=1
    )

    tabela.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0a4c9a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d9e1ec")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#f3f6fa")]),
    ]))

    return tabela


def nome_arquivo(texto):
    return "".join(c if c.isalnum() else "_" for c in texto)



@app.route("/horario-professores/pdf/professor")
def horario_pdf_professor():
    professor_id = request.args.get("professor_id", "")

    if not professor_id:
        return "Escolha um professor.", 400

    professores = buscar_aulas_professores(professor_id)

    if not professores:
        return "Professor não encontrado.", 404

    prof = professores[0]

    estilos, celula = estilo_celula()
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")

    elementos = [
        Paragraph(
            f"SENAI - Horário do professor: {escape(prof['nome'])}",
            estilos["Title"]
        ),
        Paragraph(
            f"Categoria: {escape(prof['categoria'] or '-')} | Gerado em {agora}",
            estilos["Normal"]
        ),
        Spacer(1, 12),
    ]

    if prof["aulas"]:
        linhas = [[
            a["dias"],
            f"{a['inicio']} às {a['fim']}",
            Paragraph(escape(a["materia"]), celula),
            Paragraph(escape(a["curso"]), celula),
            a["turno"],
            a["sala"],
        ] for a in prof["aulas"]]

        elementos.append(tabela_pdf(
            ["Dias", "Horário", "UC", "Curso", "Turno", "Sala"],
            linhas,
            [90, 90, 200, 200, 70, 90]
        ))

    else:
        elementos.append(
            Paragraph("Nenhuma aula cadastrada.", estilos["Normal"])
        )

    return enviar_pdf(
        elementos,
        f"horario_{nome_arquivo(prof['nome'])}.pdf"
    )


@app.route("/horario-professores/pdf/mensal")
def horario_pdf_mensal():
    professor_id = request.args.get("professor_id", "")
    mes = request.args.get("mes", "")

    try:
        ano, numero_mes = (int(x) for x in mes.split("-"))
        date(ano, numero_mes, 1)

    except ValueError:
        hoje = datetime.now()
        ano, numero_mes = hoje.year, hoje.month

    professores = buscar_aulas_professores(professor_id or None)

    if not professores:
        return "Professor não encontrado.", 404

    estilos, celula = estilo_celula()

    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    ultimo_dia = monthrange(ano, numero_mes)[1]

    titulo = (
        "Todos os professores"
        if len(professores) > 1
        else professores[0]["nome"]
    )

    elementos = [
        Paragraph(
            f"SENAI - Horário mensal {numero_mes:02d}/{ano}",
            estilos["Title"]
        ),
        Paragraph(f"{escape(titulo)} | Gerado em {agora}", estilos["Normal"]),
        Spacer(1, 12),
    ]

    for prof in professores:
        elementos.append(Paragraph(
            f"{escape(prof['nome'])} ({escape(prof['categoria'] or '-')})",
            estilos["Heading2"]
        ))

        linhas = []

        for numero_dia in range(1, ultimo_dia + 1):
            indice = date(ano, numero_mes, numero_dia).weekday()

            if indice >= len(DIAS):
                continue

            sigla = DIAS[indice]

            for a in prof["aulas"]:
                if sigla in a["dias"].split(", "):
                    linhas.append([
                        f"{numero_dia:02d}/{numero_mes:02d}/{ano}",
                        sigla,
                        f"{a['inicio']} às {a['fim']}",
                        Paragraph(escape(a["materia"]), celula),
                        Paragraph(escape(a["curso"]), celula),
                        a["turno"],
                        a["sala"],
                    ])

        if linhas:
            elementos.append(tabela_pdf(
                ["Data", "Dia", "Horário", "UC", "Curso", "Turno", "Sala"],
                linhas,
                [70, 40, 90, 190, 190, 70, 90]
            ))

        else:
            elementos.append(
                Paragraph("Nenhuma aula neste mês.", estilos["Normal"])
            )

        elementos.append(Spacer(1, 14))

    arquivo = f"horario_mensal_{ano}-{numero_mes:02d}"

    if len(professores) == 1:
        arquivo += f"_{nome_arquivo(professores[0]['nome'])}"

    return enviar_pdf(elementos, arquivo + ".pdf")


NOMES_DIAS = [
    "Segunda-feira",
    "Terça-feira",
    "Quarta-feira",
    "Quinta-feira",
    "Sexta-feira",
    "Sábado",
    "Domingo"
]


@app.route("/monitor")
def monitor():
    agora = datetime.now()

    indice = agora.weekday()
    dia = DIAS[indice] if indice < len(DIAS) else None

    aulas = []

    if dia:
        con = banco()
        cursor = con.cursor(dictionary=True)

        cursor.execute("""
            SELECT cursos.nome AS curso, ucs.nome AS materia, salas.nome AS sala,
                   aulas.dias,
                   LEFT(aulas.inicio, 5) AS inicio, LEFT(aulas.fim, 5) AS fim
            FROM aulas
            JOIN ucs    ON ucs.id    = aulas.uc_id
            JOIN cursos ON cursos.id = ucs.curso_id
            JOIN salas  ON salas.id  = aulas.sala_id
            WHERE cursos.local_curso NOT LIKE '%externo%'
            ORDER BY aulas.inicio, salas.nome
        """)

        aulas = [
            a for a in cursor.fetchall()
            if dia in a["dias"].split(", ")
        ]

        cursor.close()
        con.close()

    return render_template(
        "monitor.html",
        aulas=aulas,
        dia_nome=NOMES_DIAS[indice],
        data=agora.strftime("%d/%m/%Y"),
        hora=agora.strftime("%H:%M")
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)