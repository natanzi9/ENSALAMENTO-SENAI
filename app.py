from io import BytesIO
from datetime import date, datetime
import os
import re

from flask import Flask, render_template, request, redirect, url_for, flash, send_file
import mysql.connector

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from calendar import monthrange
from xml.sax.saxutils import escape

DIAS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"]
TURNOS_PROFESSOR = [
    ("manhã/tarde", "07:00", "17:00"),
    ("tarde/noite", "13:00", "22:30"),
    ("integral", "08:00", "17:00"),
]

app = Flask(__name__)
app.secret_key = "ensalamento-senai"


def extrair_turno_professor(categoria):
    """Retorna (nome_turno, inicio, fim) a partir da categoria do professor."""
    if not categoria:
        return None

    texto = categoria.lower()
    for nome_turno, inicio, fim in TURNOS_PROFESSOR:
        nome_sem_acento = nome_turno.replace("ã", "a")
        if nome_turno in texto or nome_sem_acento in texto:
            return nome_turno, inicio, fim

    correspondencia = re.search(
        r"\((\d{2}:\d{2})\s*[àa]s\s*(\d{2}:\d{2})\)", texto
    )
    if correspondencia:
        return "personalizado", correspondencia.group(1), correspondencia.group(2)

    return None


def banco():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "ensalamento_senai")
    )

def calcular_horatividade(professores, aulas):
    """Retorna intervalos livres entre aulas e dentro do turno de cada professor e dia."""
    intervalos = []

    for professor in professores:
        professor_id = int(professor["id"])
        turno_info = extrair_turno_professor(professor.get("categoria"))
        turno_texto = (
            f"{turno_info[0]} ({turno_info[1]} às {turno_info[2]})"
            if turno_info
            else (professor.get("categoria") or "-")
        )
        turno_inicio = turno_info[1] if turno_info else None
        turno_fim = turno_info[2] if turno_info else None

        for dia in DIAS:
            aulas_do_dia = [
                aula for aula in aulas
                if int(aula["professor_id"]) == professor_id
                and dia in [item.strip() for item in aula["dias"].split(",")]
            ]
            aulas_do_dia.sort(key=lambda aula: (aula["inicio"], aula["fim"]))

            if not aulas_do_dia:
                continue

            primeira_aula = aulas_do_dia[0]
            if turno_inicio and turno_inicio < primeira_aula["inicio"]:
                intervalos.append({
                    "professor": professor["nome"],
                    "turno": turno_texto,
                    "dia": dia,
                    "inicio": turno_inicio,
                    "fim": primeira_aula["inicio"],
                    "entre": (
                        f'Início do turno ({turno_inicio}) até '
                        f'{primeira_aula["materia"]}'
                    )
                })

            aula_anterior = primeira_aula
            fim_anterior = aula_anterior["fim"]

            for aula_seguinte in aulas_do_dia[1:]:
                inicio_seguinte = aula_seguinte["inicio"]

                if fim_anterior < inicio_seguinte:
                    intervalos.append({
                        "professor": professor["nome"],
                        "turno": turno_texto,
                        "dia": dia,
                        "inicio": fim_anterior,
                        "fim": inicio_seguinte,
                        "entre": (
                            f'{aula_anterior["materia"]} e '
                            f'{aula_seguinte["materia"]}'
                        )
                    })

                if aula_seguinte["fim"] > fim_anterior:
                    aula_anterior = aula_seguinte
                    fim_anterior = aula_seguinte["fim"]

            if turno_fim and fim_anterior < turno_fim:
                intervalos.append({
                    "professor": professor["nome"],
                    "turno": turno_texto,
                    "dia": dia,
                    "inicio": fim_anterior,
                    "fim": turno_fim,
                    "entre": (
                        f'Após {aula_anterior["materia"]} até o fim do turno '
                        f'({turno_fim})'
                    )
                })

    return intervalos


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


@app.route("/cursos/excluir/<int:curso_id>", methods=["POST"])
def excluir_curso(curso_id):
    con = banco()
    cursor = con.cursor()

    try:
        # Remove aulas ligadas às UCs do curso antes de apagar as UCs.
        cursor.execute(
            "DELETE FROM aulas WHERE uc_id IN "
            "(SELECT id FROM ucs WHERE curso_id = %s)",
            (curso_id,)
        )

        cursor.execute(
            "SELECT COUNT(*) FROM information_schema.tables "
            "WHERE table_schema = DATABASE() AND table_name = 'professor_ucs'"
        )
        if cursor.fetchone()[0]:
            cursor.execute(
                "DELETE FROM professor_ucs WHERE uc_id IN "
                "(SELECT id FROM ucs WHERE curso_id = %s)",
                (curso_id,)
            )

        # Compatível com versões do banco que vinculam professor ao curso.
        cursor.execute(
            "SELECT COUNT(*) FROM information_schema.tables "
            "WHERE table_schema = DATABASE() AND table_name = 'professor_cursos'"
        )
        if cursor.fetchone()[0]:
            cursor.execute(
                "DELETE FROM professor_cursos WHERE curso_id = %s",
                (curso_id,)
            )

        cursor.execute(
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_schema = DATABASE() AND table_name = 'professores' "
            "AND column_name = 'curso_id'"
        )
        if cursor.fetchone()[0]:
            cursor.execute(
                "UPDATE professores SET curso_id = NULL WHERE curso_id = %s",
                (curso_id,)
            )

        cursor.execute(
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_schema = DATABASE() AND table_name = 'professores' "
            "AND column_name = 'uc_id'"
        )
        if cursor.fetchone()[0]:
            cursor.execute(
                "UPDATE professores SET uc_id = NULL WHERE uc_id IN "
                "(SELECT id FROM ucs WHERE curso_id = %s)",
                (curso_id,)
            )

        cursor.execute("DELETE FROM ucs WHERE curso_id = %s", (curso_id,))
        cursor.execute("DELETE FROM cursos WHERE id = %s", (curso_id,))
        con.commit()
        flash("Curso excluído.", "ok")
    except Exception:
        con.rollback()
        raise
    finally:
        cursor.close()
        con.close()

    return redirect(url_for("cursos"))


def mensagem_se_carga_estoura(curso_id, carga_nova, ignorar_uc_id=None):
    """Devolve um aviso se a soma das UCs passar da carga do curso; senão, None."""
    con = banco()
    cursor = con.cursor(dictionary=True)

    cursor.execute("SELECT nome, carga FROM cursos WHERE id = %s", (curso_id,))
    curso = cursor.fetchone()

    if curso is None:
        cursor.close()
        con.close()
        return None

    cursor.execute(
        "SELECT COALESCE(SUM(carga), 0) AS total FROM ucs "
        "WHERE curso_id = %s AND id <> %s",
        (curso_id, ignorar_uc_id or 0)
    )
    ja_cadastrado = int(cursor.fetchone()["total"])

    cursor.close()
    con.close()

    total = ja_cadastrado + int(carga_nova)

    if total > curso["carga"]:
        return (
            f'Não foi possível salvar: a soma das UCs ficaria em {total} h, '
            f'acima da carga do curso {curso["nome"]} ({curso["carga"]} h).'
        )

    return None


@app.route("/ucs/nova", methods=["POST"])
def nova_uc():
    erro = mensagem_se_carga_estoura(
        request.form["curso_id"], request.form["carga"]
    )
    if erro:
        flash(erro, "erro")
        return redirect(url_for("cursos"))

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
    erro = mensagem_se_carga_estoura(
        request.form["curso_id"], request.form["carga"],
        ignorar_uc_id=uc_id
    )
    if erro:
        flash(erro, "erro")
        return redirect(url_for("cursos"))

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
            GROUP_CONCAT(DISTINCT pc.curso_id ORDER BY pc.curso_id) AS curso_ids,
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
        professores_vinculo=professores_vinculo,
        turnos_professor=TURNOS_PROFESSOR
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

    cursor.execute("SELECT id, nome, categoria FROM professores ORDER BY nome")
    lista_professores = cursor.fetchall()
    for professor in lista_professores:
        turno_info = extrair_turno_professor(professor.get("categoria"))
        if turno_info:
            (
                professor["turno_nome"],
                professor["turno_inicio"],
                professor["turno_fim"]
            ) = turno_info
        else:
            professor["turno_nome"] = ""
            professor["turno_inicio"] = ""
            professor["turno_fim"] = ""

    cursor.execute("""
        SELECT ucs.id, ucs.nome, cursos.nome AS curso, cursos.turno AS curso_turno
        FROM ucs JOIN cursos ON cursos.id = ucs.curso_id
        ORDER BY cursos.nome, ucs.nome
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
    horatividade = calcular_horatividade(lista_professores, lista_aulas)

    cursor.close()
    con.close()

    return render_template(
        "salas.html",
        salas=lista_salas,
        professores=lista_professores,
        ucs=lista_ucs,
        aulas=lista_aulas,
        horatividade=horatividade,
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

@app.route("/salas/<int:sala_id>/editar", methods=["POST"])
def editar_sala(sala_id):
    nome = request.form.get("nome", "").strip()
    capacidade = request.form.get("capacidade", "").strip()

    if not nome or not capacidade.isdigit() or int(capacidade) < 1:
        flash("Informe o nome da sala e uma capacidade válida.", "erro")
        return redirect(url_for("salas"))

    con = banco()
    cursor = con.cursor()
    cursor.execute(
        "UPDATE salas SET nome = %s, capacidade = %s WHERE id = %s",
        (nome, int(capacidade), sala_id)
    )
    con.commit()
    cursor.close()
    con.close()

    flash("Sala atualizada.", "ok")
    return redirect(url_for("salas"))


@app.route("/salas/<int:sala_id>/excluir", methods=["POST"])
def excluir_sala(sala_id):
    con = banco()
    cursor = con.cursor()
    cursor.execute("SELECT COUNT(*) FROM aulas WHERE sala_id = %s", (sala_id,))
    quantidade_aulas = cursor.fetchone()[0]

    if quantidade_aulas:
        cursor.close()
        con.close()
        flash(
            "Essa sala tem aulas cadastradas. Troque ou exclua essas aulas antes de excluir a sala.",
            "erro"
        )
        return redirect(url_for("salas"))

    cursor.execute("DELETE FROM salas WHERE id = %s", (sala_id,))
    con.commit()
    cursor.close()
    con.close()

    flash("Sala excluída.", "ok")
    return redirect(url_for("salas"))



def verificar_aula(
    dias_marcados,
    sala_id,
    professor_id,
    inicio,
    fim,
    ignorar_aula_id=None
):
    """Valida horário, disponibilidade do professor e disponibilidade da sala."""
    if not dias_marcados:
        return "Marque pelo menos um dia da semana."

    if fim <= inicio:
        return "O horário final precisa ser depois do horário inicial."

    con = banco()
    cursor = con.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            aulas.id,
            aulas.professor_id,
            aulas.sala_id,
            aulas.dias,
            LEFT(aulas.inicio, 5) AS inicio,
            LEFT(aulas.fim, 5) AS fim,
            salas.nome AS sala,
            professores.nome AS professor,
            ucs.nome AS materia
        FROM aulas
        JOIN salas ON salas.id = aulas.sala_id
        JOIN professores ON professores.id = aulas.professor_id
        JOIN ucs ON ucs.id = aulas.uc_id
        WHERE aulas.sala_id = %s OR aulas.professor_id = %s
    """, (sala_id, professor_id))

    aulas_existentes = cursor.fetchall()
    cursor.close()
    con.close()

    dias_marcados = set(dias_marcados)

    for aula in aulas_existentes:
        if ignorar_aula_id is not None and int(aula["id"]) == int(ignorar_aula_id):
            continue

        dias_aula = set(dia.strip() for dia in aula["dias"].split(","))
        dias_em_comum = dias_marcados & dias_aula
        horarios_se_sobrepoem = inicio < aula["fim"] and aula["inicio"] < fim

        if not dias_em_comum or not horarios_se_sobrepoem:
            continue

        if int(aula["professor_id"]) == int(professor_id):
            return (
                f'{aula["professor"]} já tem aula nesse horário '
                f'em {", ".join(sorted(dias_em_comum))}: '
                f'{aula["inicio"]} às {aula["fim"]} '
                f'({aula["materia"]}).'
            )

        if int(aula["sala_id"]) == int(sala_id):
            return (
                f'A sala {aula["sala"]} já está ocupada nesse horário '
                f'em {", ".join(sorted(dias_em_comum))}: '
                f'{aula["inicio"]} às {aula["fim"]}.'
            )

    return None


def avisar_fora_do_turno(professor_id, inicio, fim):
    """Emite aviso se o horário da aula estiver fora do turno do professor."""
    con = banco()
    cursor = con.cursor(dictionary=True)
    cursor.execute(
        "SELECT nome, categoria FROM professores WHERE id = %s",
        (professor_id,)
    )
    professor = cursor.fetchone()
    cursor.close()
    con.close()

    if not professor:
        return

    turno_info = extrair_turno_professor(professor.get("categoria"))
    if not turno_info:
        return

    turno_nome, turno_inicio, turno_fim = turno_info
    if inicio < turno_inicio or fim > turno_fim:
        flash(
            f"Aviso: a aula de {professor['nome']} ({inicio} às {fim}) está fora do "
            f"turno {turno_nome} ({turno_inicio} às {turno_fim}). Caso não haja outra "
            f"aula, a horatividade será exibida até o fim do turno ({turno_fim}).",
            "aviso"
        )


@app.route("/aulas/nova", methods=["POST"])

def nova_aula():
    dias_marcados = request.form.getlist("dias")
    sala_id = request.form["sala_id"]
    professor_id = request.form["professor_id"]
    inicio = request.form["inicio"]
    fim = request.form["fim"]

    erro = verificar_aula(
        dias_marcados, sala_id, professor_id, inicio, fim
    )
    if erro:
        flash(erro, "erro")
        return redirect(url_for("salas"))

    con = banco()
    cursor = con.cursor()

    cursor.execute(
        """
        INSERT INTO aulas (professor_id, uc_id, sala_id, dias, inicio, fim)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            professor_id,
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
    avisar_fora_do_turno(professor_id, inicio, fim)
    return redirect(url_for("salas"))


@app.route("/aulas/<int:aula_id>/editar", methods=["GET", "POST"])
def editar_aula(aula_id):
    if request.method == "GET":
        con = banco()
        cursor = con.cursor(dictionary=True)
        cursor.execute("""
            SELECT id, professor_id, uc_id, sala_id, dias,
                   LEFT(inicio, 5) AS inicio, LEFT(fim, 5) AS fim
            FROM aulas
            WHERE id = %s
        """, (aula_id,))
        aula = cursor.fetchone()

        if aula is None:
            cursor.close()
            con.close()
            return "Aula não encontrada.", 404

        cursor.execute("SELECT id, nome, categoria FROM professores ORDER BY nome")
        professores = cursor.fetchall()
        cursor.execute("""
            SELECT ucs.id, ucs.nome, cursos.nome AS curso
            FROM ucs JOIN cursos ON cursos.id = ucs.curso_id
            ORDER BY cursos.nome, ucs.nome
        """)
        ucs = cursor.fetchall()
        cursor.execute("SELECT id, nome FROM salas ORDER BY nome")
        salas = cursor.fetchall()
        cursor.close()
        con.close()

        return render_template(
            "editar_aula.html",
            aula=aula,
            professores=professores,
            ucs=ucs,
            salas=salas,
            dias=DIAS
        )

    dias_marcados = request.form.getlist("dias")
    sala_id = request.form["sala_id"]
    professor_id = request.form["professor_id"]
    inicio = request.form["inicio"]
    fim = request.form["fim"]

    erro = verificar_aula(
        dias_marcados,
        sala_id,
        professor_id,
        inicio,
        fim,
        ignorar_aula_id=aula_id
    )
    if erro:
        flash(erro, "erro")
        return redirect(url_for("salas", editar_id=aula_id))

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
            professor_id,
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
    avisar_fora_do_turno(professor_id, inicio, fim)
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

    cursor.execute("SELECT id, nome, categoria FROM professores ORDER BY nome")
    lista_professores = cursor.fetchall()

    cursor.execute("""
        SELECT professores.id AS professor_id,
               professores.nome AS professor,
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
        ORDER BY cursos.nome, professores.nome, aulas.inicio
    """)

    lista_aulas = cursor.fetchall()
    horatividade = calcular_horatividade(lista_professores, lista_aulas)

    cursor.close()
    con.close()

    return render_template(
        "relatorio.html",
        aulas=lista_aulas,
        horatividade=horatividade,
        dias=DIAS
    )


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
        prof["horatividade"] = calcular_horatividade([prof], aulas)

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

    intervalos = calcular_horatividade([prof], prof["aulas"])
    elementos.extend([
        Spacer(1, 12),
        Paragraph("Horatividade semanal", estilos["Heading2"])
    ])

    if intervalos:
        linhas_intervalos = [[
            intervalo["dia"],
            f'{intervalo["inicio"]} às {intervalo["fim"]}',
            Paragraph(escape(intervalo["entre"]), celula),
        ] for intervalo in intervalos]
        elementos.append(tabela_pdf(
            ["Dia", "Horário livre", "Entre as aulas / Turno"],
            linhas_intervalos,
            [80, 110, 600]
        ))
    else:
        elementos.append(Paragraph(
            "Sem horatividade registrada para as aulas cadastradas.", estilos["Normal"]
        ))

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

        intervalos = calcular_horatividade([prof], prof["aulas"])
        elementos.append(Paragraph(
            "Horatividade semanal", estilos["Heading3"]
        ))
        if intervalos:
            linhas_intervalos = [[
                intervalo["dia"],
                f'{intervalo["inicio"]} às {intervalo["fim"]}',
                Paragraph(escape(intervalo["entre"]), celula),
            ] for intervalo in intervalos]
            elementos.append(tabela_pdf(
                ["Dia", "Horário livre", "Entre as aulas / Turno"],
                linhas_intervalos,
                [80, 110, 600]
            ))
        else:
            elementos.append(Paragraph(
                "Sem horatividade registrada para as aulas cadastradas.",
                estilos["Normal"]
            ))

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

@app.route("/ensalamento/pdf")
def ensalamento_pdf():
    aulas = buscar_aulas_pdf()
    estilos, celula = estilo_celula()

    linhas = []

    for aula in aulas:
        for dia in aula["dias"].split(", "):
            linhas.append([
                dia,
                f'{aula["inicio"]} às {aula["fim"]}',
                Paragraph(escape(aula["curso"]), celula),
                Paragraph(escape(aula["materia"]), celula),
                Paragraph(escape(aula["professor"]), celula),
                aula["sala"]
            ])

    linhas.sort(key=lambda linha: (DIAS.index(linha[0]), linha[1]))

    elementos = [
        Paragraph("Ensalamento SENAI", estilos["Title"]),
        Spacer(1, 12)
    ]

    if linhas:
        elementos.append(tabela_pdf(
            ["Dia", "Horário", "Curso", "UC", "Professor", "Sala"],
            linhas,
            [55, 90, 160, 160, 150, 80]
        ))
    else:
        elementos.append(Paragraph("Nenhuma aula cadastrada.", estilos["Normal"]))

    return enviar_pdf(elementos, "ensalamento.pdf")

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
