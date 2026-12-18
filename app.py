from io import BytesIO
from datetime import date, datetime, timedelta, timezone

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

DIAS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom",]
TURNOS_PROFESSOR = [
    ("manhã/tarde", "07:00", "17:00"),
    ("tarde/noite", "13:00", "22:30"),
    ("integral", "08:00", "17:00"),
    ("noite", "18:30", "22:30"),
]

app = Flask(__name__)
app.secret_key = "ensalamento-senai"
_estrutura_verificada = False

BRASILIA = timezone(timedelta(hours=-3))

def agora_brasilia():
    return datetime.now(BRASILIA)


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


@app.before_request
def garantir_estrutura_banco():
    """Garante colunas e tabelas novas em bancos existentes sem perder dados."""
    global _estrutura_verificada
    if _estrutura_verificada:
        return

    try:
        con = banco()
    except Exception:
        return

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS aulas_excecoes (
                id INT AUTO_INCREMENT PRIMARY KEY,
                aula_id INT NOT NULL,
                tipo ENUM('cancelamento', 'remanejamento', 'avulsa') NOT NULL,
                data_original DATE NULL,
                data_nova DATE NULL,
                motivo VARCHAR(255) NULL,
                FOREIGN KEY (aula_id) REFERENCES aulas(id) ON DELETE CASCADE,
                UNIQUE KEY uq_aula_data_original (aula_id, data_original)
            )
            """
        )
    cursor = con.cursor()
    try:
        colunas_cursos = {
            "data_inicio": "DATE NULL",
            "data_fim": "DATE NULL",
            "tem_ferias": "TINYINT(1) NOT NULL DEFAULT 0",
            "ferias_inicio": "DATE NULL",
            "ferias_fim": "DATE NULL",
        }
        for coluna, definicao in colunas_cursos.items():
            cursor.execute(
                """
                SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE()
                  AND table_name = 'cursos'
                  AND column_name = %s
                """,
                (coluna,),
            )
            if cursor.fetchone()[0] == 0:
                cursor.execute(f"ALTER TABLE cursos ADD COLUMN {coluna} {definicao}")

        cursor.execute(
            """
            SELECT CHARACTER_MAXIMUM_LENGTH
            FROM information_schema.columns
            WHERE table_schema = DATABASE()
              AND table_name = 'cursos'
              AND column_name = 'local_curso'
            """
        )
        coluna_local = cursor.fetchone()
        if coluna_local and coluna_local[0] < 40:
            cursor.execute(
                "ALTER TABLE cursos MODIFY COLUMN local_curso VARCHAR(40) NOT NULL"
            )

        for coluna in ("data_inicio", "data_fim"):
            cursor.execute(
                """
                SELECT COUNT(*) FROM information_schema.columns
                WHERE table_schema = DATABASE()
                  AND table_name = 'ucs'
                  AND column_name = %s
                """,
                (coluna,),
            )
            if cursor.fetchone()[0] == 0:
                cursor.execute(f"ALTER TABLE ucs ADD COLUMN {coluna} DATE NULL")

        cursor.execute(
            """
            SELECT IS_NULLABLE FROM information_schema.columns
            WHERE table_schema = DATABASE()
              AND table_name = 'aulas'
              AND column_name = 'professor_id'
            """
        )
        linha = cursor.fetchone()
        if linha and linha[0] == "NO":
            cursor.execute("ALTER TABLE aulas MODIFY COLUMN professor_id INT NULL")

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS eventos_calendario (
                id INT AUTO_INCREMENT PRIMARY KEY,
                titulo VARCHAR(120) NOT NULL,
                tipo VARCHAR(30) NOT NULL DEFAULT 'Feriado',
                data_inicio DATE NOT NULL,
                data_fim DATE NOT NULL,
                curso_id INT NULL,
                FOREIGN KEY (curso_id) REFERENCES cursos(id) ON DELETE CASCADE
            )
            """
        )

        cursor.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = DATABASE()
              AND table_name = 'eventos_calendario'
            """
        )
        colunas_eventos = {row[0] for row in cursor.fetchall()}

        if "titulo" not in colunas_eventos:
            if "nome" in colunas_eventos:
                cursor.execute(
                    "ALTER TABLE eventos_calendario CHANGE COLUMN nome titulo VARCHAR(120) NOT NULL"
                )
            else:
                cursor.execute(
                    "ALTER TABLE eventos_calendario ADD COLUMN titulo VARCHAR(120) NOT NULL DEFAULT ''"
                )

        if "curso_id" not in colunas_eventos:
            cursor.execute(
                "ALTER TABLE eventos_calendario ADD COLUMN curso_id INT NULL"
            )

        con.commit()
        _estrutura_verificada = True
    finally:
        cursor.close()
        con.close()


def parse_data(valor):
    """Converte string YYYY-MM-DD ou date/datetime em date."""
    if not valor:
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    texto = str(valor).strip()
    if not texto:
        return None
    try:
        return datetime.strptime(texto[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def formatar_data_br(valor):
    dt = parse_data(valor)
    return dt.strftime("%d/%m/%Y") if dt else "-"


def formatar_data_iso(valor):
    dt = parse_data(valor)
    return dt.strftime("%Y-%m-%d") if dt else ""


app.jinja_env.filters["data_br"] = formatar_data_br
app.jinja_env.filters["data_iso"] = formatar_data_iso


def duracao_horas_aula(inicio, fim):
    """Calcula a duração em horas entre dois horários HH:MM."""
    try:
        hi, mi = (int(x) for x in str(inicio)[:5].split(":"))
        hf, mf = (int(x) for x in str(fim)[:5].split(":"))
        minutos = (hf * 60 + mf) - (hi * 60 + mi)
        return max(minutos / 60.0, 0.0)
    except (ValueError, TypeError):
        return 0.0


def buscar_eventos_calendario(cursor):
    cursor.execute(
        """
        SELECT e.id, e.titulo, e.tipo, e.data_inicio, e.data_fim, e.curso_id,
               c.nome AS curso_nome
        FROM eventos_calendario e
        LEFT JOIN cursos c ON c.id = e.curso_id
        ORDER BY e.data_inicio, e.titulo
        """
    )
    eventos = cursor.fetchall()
    for ev in eventos:
        ev["data_inicio"] = parse_data(ev["data_inicio"])
        ev["data_fim"] = parse_data(ev["data_fim"])
    return eventos


def calcular_limites_finais_cursos(cursor):
    """Retorna a data final máxima por curso (considerando a última UC ou fim do curso)."""
    cursor.execute(
        """
        SELECT c.id AS curso_id, c.data_fim AS curso_fim, MAX(u.data_fim) AS ultima_uc_fim
        FROM cursos c
        LEFT JOIN ucs u ON u.curso_id = c.id
        GROUP BY c.id, c.data_fim
        """
    )
    limites = {}
    for row in cursor.fetchall():
        ultima_uc = parse_data(row["ultima_uc_fim"])
        curso_fim = parse_data(row["curso_fim"])
        limites[int(row["curso_id"])] = ultima_uc or curso_fim
    return limites


def data_bloqueada_por_calendario(dia_ref, curso_id, tem_ferias, ferias_inicio, ferias_fim, eventos):
    """Verifica se a data cai em férias do curso ou feriado/evento."""
    if tem_ferias and ferias_inicio and ferias_fim:
        if ferias_inicio <= dia_ref <= ferias_fim:
            return True
    for ev in eventos:
        if ev["curso_id"] is not None and int(ev["curso_id"]) != int(curso_id):
            continue
        if ev["data_inicio"] and ev["data_fim"] and ev["data_inicio"] <= dia_ref <= ev["data_fim"]:
            return True
    return False


def calcular_datas_por_uc(aulas, eventos, limites_cursos):
    """
    Calcula as datas válidas de cada aula agrupadas por UC, respeitando:
    - data_inicio e data_fim da UC (ou do curso)
    - data final máxima do curso / última UC
    - período de férias e feriados/eventos
    - carga horária total da UC (para ao atingir a carga)
    Retorna dict {aula_id: set(dates)} apenas para aulas/UCs com datas configuradas.
    """
    por_uc = {}
    for aula in aulas:
        uc_id = int(aula["uc_id"])
        por_uc.setdefault(uc_id, []).append(aula)

    datas_por_aula = {}

    for uc_id, aulas_uc in por_uc.items():
        ref = aulas_uc[0]
        curso_id = int(ref["curso_id"])
        inicio_uc = parse_data(ref.get("uc_data_inicio")) or parse_data(ref.get("curso_data_inicio"))
        fim_uc = parse_data(ref.get("uc_data_fim")) or parse_data(ref.get("curso_data_fim"))
        limite_curso = limites_cursos.get(curso_id)

        if fim_uc and limite_curso:
            fim_efetivo = min(fim_uc, limite_curso)
        else:
            fim_efetivo = fim_uc or limite_curso

        if not inicio_uc and not fim_efetivo:
            continue

        if not inicio_uc and fim_efetivo:
            inicio_uc = fim_efetivo - timedelta(days=365)
        if inicio_uc and not fim_efetivo:
            fim_efetivo = inicio_uc + timedelta(days=730)

        for a in aulas_uc:
            datas_por_aula[int(a["id"])] = set()

        if fim_efetivo < inicio_uc:
            continue

        tem_ferias = bool(ref.get("tem_ferias"))
        ferias_ini = parse_data(ref.get("ferias_inicio"))
        ferias_fim = parse_data(ref.get("ferias_fim"))
        carga_uc = float(ref.get("uc_carga") or 0)
        horas_acumuladas = 0.0

        info_aulas = []
        for a in aulas_uc:
            dias_set = {d.strip() for d in (a.get("dias") or "").split(",") if d.strip()}
            duracao = duracao_horas_aula(a.get("inicio"), a.get("fim"))
            info_aulas.append((int(a["id"]), dias_set, duracao))

        dia_atual = inicio_uc
        while dia_atual <= fim_efetivo:
            indice = dia_atual.weekday()
            if indice < len(DIAS):
                sigla = DIAS[indice]
                if not data_bloqueada_por_calendario(
                    dia_atual, curso_id, tem_ferias, ferias_ini, ferias_fim, eventos
                ):
                    for aula_id, dias_set, duracao in info_aulas:
                        if sigla in dias_set:
                            datas_por_aula[aula_id].add(dia_atual)
                            horas_acumuladas += duracao
                            if carga_uc > 0 and horas_acumuladas >= carga_uc:
                                break
                    if carga_uc > 0 and horas_acumuladas >= carga_uc:
                        break
            dia_atual += timedelta(days=1)

    return datas_por_aula


def aplicar_excecoes_aulas(datas_por_aula, excecoes):
    """
    Remove a data original cancelada/remanejada e adiciona a data de reposição.
    Retorna o mesmo formato usado pelo monitor e pelo cronograma:
    {aula_id: set(datas)}.
    """
    for excecao in excecoes:
        aula_id = int(excecao["aula_id"])

        # Garante uma lista de datas para esta aula.
        datas_por_aula.setdefault(aula_id, set())

        data_original = parse_data(excecao.get("data_original"))
        data_nova = parse_data(excecao.get("data_nova"))
        tipo = excecao.get("tipo")

        # Cancelamento e remanejamento retiram a ocorrência da data original.
        if tipo in ("cancelamento", "remanejamento") and data_original:
            datas_por_aula[aula_id].discard(data_original)

        # Remanejamento e aula avulsa acrescentam a data efetiva.
        if tipo in ("remanejamento", "avulsa") and data_nova:
            datas_por_aula[aula_id].add(data_nova)

    return datas_por_aula


def aula_ocorre_na_data(aula, dia_ref, datas_por_aula, eventos, limites_cursos):
    """Determina se uma aula ocorre em uma data específica do calendário."""
    aula_id = int(aula["id"])
    if aula_id in datas_por_aula:
        return dia_ref in datas_por_aula[aula_id]

    indice = dia_ref.weekday()
    if indice >= len(DIAS):
        return False

    sigla = DIAS[indice]
    dias_set = {d.strip() for d in (aula.get("dias") or "").split(",") if d.strip()}
    if sigla not in dias_set:
        return False

    curso_id = int(aula["curso_id"])
    limite_curso = limites_cursos.get(curso_id)
    if limite_curso and dia_ref > limite_curso:
        return False

    if data_bloqueada_por_calendario(
        dia_ref,
        curso_id,
        bool(aula.get("tem_ferias")),
        parse_data(aula.get("ferias_inicio")),
        parse_data(aula.get("ferias_fim")),
        eventos,
    ):
        return False

    return True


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
                if aula.get("professor_id") is not None
                and int(aula["professor_id"]) == professor_id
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


def ler_datas_curso_form():
    """Lê e valida datas e férias enviadas pelo formulário de curso."""
    data_inicio = parse_data(request.form.get("data_inicio"))
    data_fim = parse_data(request.form.get("data_fim"))
    tem_ferias = 1 if request.form.get("tem_ferias") in ("1", "sim", "on", "true") else 0
    ferias_inicio = parse_data(request.form.get("ferias_inicio")) if tem_ferias else None
    ferias_fim = parse_data(request.form.get("ferias_fim")) if tem_ferias else None

    if data_inicio and data_fim and data_fim < data_inicio:
        return None, "A data final do curso não pode ser anterior à data inicial."

    if tem_ferias:
        if not ferias_inicio or not ferias_fim:
            return None, "Informe a data inicial e final do período de férias."
        if ferias_fim < ferias_inicio:
            return None, "A data final das férias não pode ser anterior à data inicial."

    return {
        "data_inicio": data_inicio,
        "data_fim": data_fim,
        "tem_ferias": tem_ferias,
        "ferias_inicio": ferias_inicio,
        "ferias_fim": ferias_fim,
    }, None


@app.route("/cursos")
def cursos():
    con = banco()
    cursor = con.cursor(dictionary=True)

    cursor.execute("SELECT * FROM cursos ORDER BY nome")
    lista_cursos = cursor.fetchall()

    cursor.execute("SELECT * FROM ucs ORDER BY data_inicio, nome")
    lista_ucs = cursor.fetchall()

    lista_eventos = buscar_eventos_calendario(cursor)

    cursor.close()
    con.close()

    return render_template(
        "cursos.html",
        cursos=lista_cursos,
        ucs=lista_ucs,
        eventos=lista_eventos
    )


@app.route("/cursos/novo", methods=["POST"])
def novo_curso():
    datas, erro = ler_datas_curso_form()
    if erro:
        flash(erro, "erro")
        return redirect(url_for("cursos"))

    con = banco()
    cursor = con.cursor()

    cursor.execute(
        """
        INSERT INTO cursos (
            nome, turno, carga, local_curso,
            data_inicio, data_fim, tem_ferias, ferias_inicio, ferias_fim
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            request.form["nome"],
            request.form["turno"],
            request.form["carga"],
            request.form["local_curso"],
            datas["data_inicio"],
            datas["data_fim"],
            datas["tem_ferias"],
            datas["ferias_inicio"],
            datas["ferias_fim"],
        )
    )

    con.commit()
    cursor.close()
    con.close()

    return redirect(url_for("cursos"))


@app.route("/cursos/editar/<int:curso_id>", methods=["POST"])
def editar_curso(curso_id):
    datas, erro = ler_datas_curso_form()
    if erro:
        flash(erro, "erro")
        return redirect(url_for("cursos"))

    con = banco()
    cursor = con.cursor()

    cursor.execute(
        """
        UPDATE cursos
        SET nome = %s, carga = %s, turno = %s, local_curso = %s,
            data_inicio = %s, data_fim = %s, tem_ferias = %s,
            ferias_inicio = %s, ferias_fim = %s
        WHERE id = %s
        """,
        (
            request.form["nome"],
            request.form["carga"],
            request.form["turno"],
            request.form["local_curso"],
            datas["data_inicio"],
            datas["data_fim"],
            datas["tem_ferias"],
            datas["ferias_inicio"],
            datas["ferias_fim"],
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

        cursor.execute("DELETE FROM eventos_calendario WHERE curso_id = %s", (curso_id,))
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

    data_inicio = parse_data(request.form.get("data_inicio"))
    data_fim = parse_data(request.form.get("data_fim"))
    if data_inicio and data_fim and data_fim < data_inicio:
        flash("A data final da UC não pode ser anterior à data inicial.", "erro")
        return redirect(url_for("cursos"))

    con = banco()
    cursor = con.cursor()

    cursor.execute(
        "INSERT INTO ucs (nome, carga, curso_id, data_inicio, data_fim) VALUES (%s, %s, %s, %s, %s)",
        (
            request.form["nome"],
            request.form["carga"],
            request.form["curso_id"],
            data_inicio,
            data_fim,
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

    data_inicio = parse_data(request.form.get("data_inicio"))
    data_fim = parse_data(request.form.get("data_fim"))
    if data_inicio and data_fim and data_fim < data_inicio:
        flash("A data final da UC não pode ser anterior à data inicial.", "erro")
        return redirect(url_for("cursos"))

    con = banco()
    cursor = con.cursor()

    cursor.execute("""
        UPDATE ucs
        SET nome = %s, carga = %s, curso_id = %s, data_inicio = %s, data_fim = %s
        WHERE id = %s
    """, (
        request.form["nome"],
        request.form["carga"],
        request.form["curso_id"],
        data_inicio,
        data_fim,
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


@app.route("/eventos/novo", methods=["POST"])
def novo_evento():
    titulo = request.form.get("titulo", "").strip()
    tipo = request.form.get("tipo", "Feriado").strip() or "Feriado"
    data_inicio = parse_data(request.form.get("data_inicio"))
    data_fim = parse_data(request.form.get("data_fim")) or data_inicio
    curso_id = request.form.get("curso_id", "").strip() or None

    if not titulo or not data_inicio:
        flash("Informe o título e a data inicial do feriado/evento.", "erro")
        return redirect(url_for("cursos"))

    if data_fim < data_inicio:
        flash("A data final do feriado/evento não pode ser anterior à data inicial.", "erro")
        return redirect(url_for("cursos"))

    con = banco()
    cursor = con.cursor()
    cursor.execute(
        """
        INSERT INTO eventos_calendario (titulo, tipo, data_inicio, data_fim, curso_id)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (titulo, tipo, data_inicio, data_fim, int(curso_id) if curso_id else None),
    )
    con.commit()
    cursor.close()
    con.close()
    flash("Feriado/evento cadastrado.", "ok")
    return redirect(url_for("cursos"))


@app.route("/eventos/<int:evento_id>/excluir", methods=["POST"])
def excluir_evento(evento_id):
    con = banco()
    cursor = con.cursor()
    cursor.execute("DELETE FROM eventos_calendario WHERE id = %s", (evento_id,))
    con.commit()
    cursor.close()
    con.close()
    flash("Feriado/evento excluído.", "ok")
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

    # libera aulas de cursos que o professor não atende mais (ficam órfãs no Organizador)
    cursor.execute(
        f"""
        UPDATE aulas
        JOIN ucs ON ucs.id = aulas.uc_id
        SET aulas.professor_id = NULL
        WHERE aulas.professor_id = %s
          AND ucs.curso_id NOT IN ({marcadores})
        """,
        (professor_id, *curso_ids)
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

    cursor.execute("UPDATE aulas SET professor_id = NULL WHERE professor_id = %s", (professor_id,))
    cursor.execute("DELETE FROM professor_ucs WHERE professor_id = %s", (professor_id,))
    cursor.execute("DELETE FROM professor_cursos WHERE professor_id = %s", (professor_id,))
    cursor.execute("UPDATE professores SET uc_id = NULL WHERE id = %s", (professor_id,))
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
       COALESCE(professores.nome, 'Sem professor') AS professor, aulas.dias,
       LEFT(aulas.inicio, 5) AS inicio, LEFT(aulas.fim, 5) AS fim
        FROM aulas
        JOIN salas            ON salas.id       = aulas.sala_id
        JOIN ucs              ON ucs.id         = aulas.uc_id
        JOIN cursos           ON cursos.id      = ucs.curso_id
        LEFT JOIN professores ON professores.id = aulas.professor_id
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



def periodos_se_sobrepoem(ini_a, fim_a, ini_b, fim_b):
    """Retorna True se dois períodos de datas se sobrepõem (ou se algum não tem datas)."""
    ini_a, fim_a = parse_data(ini_a), parse_data(fim_a)
    ini_b, fim_b = parse_data(ini_b), parse_data(fim_b)
    if (ini_a or fim_a) and (ini_b or fim_b):
        ef_ini_a = ini_a or date.min
        ef_fim_a = fim_a or date.max
        ef_ini_b = ini_b or date.min
        ef_fim_b = fim_b or date.max
        return ef_ini_a <= ef_fim_b and ef_ini_b <= ef_fim_a
    return True


def verificar_aula(
    dias_marcados,
    sala_id,
    professor_id,
    inicio,
    fim,
    ignorar_aula_id=None,
    uc_id=None
):
    """Valida horário, disponibilidade do professor e disponibilidade da sala."""
    if not dias_marcados:
        return "Marque pelo menos um dia da semana."

    if fim <= inicio:
        return "O horário final precisa ser depois do horário inicial."

    professor_id_int = int(professor_id) if professor_id else None

    con = banco()
    cursor = con.cursor(dictionary=True)

    alvo_ini, alvo_fim = None, None
    if uc_id:
        cursor.execute(
            """
            SELECT COALESCE(u.data_inicio, c.data_inicio) AS ini,
                   COALESCE(u.data_fim, c.data_fim) AS fim
            FROM ucs u
            JOIN cursos c ON c.id = u.curso_id
            WHERE u.id = %s
            """,
            (uc_id,),
        )
        uc_row = cursor.fetchone()
        if uc_row:
            alvo_ini, alvo_fim = uc_row["ini"], uc_row["fim"]

    if professor_id_int is not None:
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
                ucs.nome AS materia,
                COALESCE(ucs.data_inicio, cursos.data_inicio) AS periodo_inicio,
                COALESCE(ucs.data_fim, cursos.data_fim) AS periodo_fim
            FROM aulas
            JOIN salas ON salas.id = aulas.sala_id
            LEFT JOIN professores ON professores.id = aulas.professor_id
            JOIN ucs ON ucs.id = aulas.uc_id
            JOIN cursos ON cursos.id = ucs.curso_id
            WHERE aulas.sala_id = %s OR aulas.professor_id = %s
        """, (sala_id, professor_id_int))
    else:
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
                ucs.nome AS materia,
                COALESCE(ucs.data_inicio, cursos.data_inicio) AS periodo_inicio,
                COALESCE(ucs.data_fim, cursos.data_fim) AS periodo_fim
            FROM aulas
            JOIN salas ON salas.id = aulas.sala_id
            LEFT JOIN professores ON professores.id = aulas.professor_id
            JOIN ucs ON ucs.id = aulas.uc_id
            JOIN cursos ON cursos.id = ucs.curso_id
            WHERE aulas.sala_id = %s
        """, (sala_id,))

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

        if not periodos_se_sobrepoem(
            alvo_ini, alvo_fim, aula["periodo_inicio"], aula["periodo_fim"]
        ):
            continue

        if (
            professor_id_int is not None
            and aula["professor_id"] is not None
            and int(aula["professor_id"]) == professor_id_int
        ):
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
    if not professor_id:
        return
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
    professor_id = request.form.get("professor_id", "").strip() or None
    uc_id = request.form["uc_id"]
    inicio = request.form["inicio"]
    fim = request.form["fim"]

    erro = verificar_aula(
        dias_marcados, sala_id, professor_id, inicio, fim, uc_id=uc_id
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
            uc_id,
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
    professor_id = request.form.get("professor_id", "").strip() or None
    uc_id = request.form["uc_id"]
    inicio = request.form["inicio"]
    fim = request.form["fim"]

    erro = verificar_aula(
        dias_marcados,
        sala_id,
        professor_id,
        inicio,
        fim,
        ignorar_aula_id=aula_id,
        uc_id=uc_id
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
            uc_id,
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
               COALESCE(professores.nome, 'Sem professor') AS professor, aulas.dias,
               LEFT(aulas.inicio, 5) AS inicio, LEFT(aulas.fim, 5) AS fim
        FROM aulas
        JOIN ucs              ON ucs.id         = aulas.uc_id
        JOIN cursos           ON cursos.id      = ucs.curso_id
        LEFT JOIN professores ON professores.id = aulas.professor_id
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
               COALESCE(professores.nome, 'Sem professor') AS professor,
               cursos.nome      AS curso,
               ucs.nome         AS materia,
               salas.nome       AS sala,
               aulas.dias,
               LEFT(aulas.inicio, 5) AS inicio,
               LEFT(aulas.fim, 5)    AS fim
        FROM aulas
        LEFT JOIN professores ON professores.id = aulas.professor_id
        JOIN ucs              ON ucs.id         = aulas.uc_id
        JOIN cursos           ON cursos.id      = ucs.curso_id
        JOIN salas            ON salas.id       = aulas.sala_id
        ORDER BY cursos.nome, professor, aulas.inicio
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
        SELECT COALESCE(professores.nome, 'Sem professor') AS professor,
               cursos.nome      AS curso,
               ucs.nome         AS materia,
               salas.nome       AS sala,
               aulas.dias,
               LEFT(aulas.inicio, 5) AS inicio,
               LEFT(aulas.fim, 5)    AS fim
        FROM aulas
        LEFT JOIN professores ON professores.id = aulas.professor_id
        JOIN ucs              ON ucs.id         = aulas.uc_id
        JOIN cursos           ON cursos.id      = ucs.curso_id
        JOIN salas            ON salas.id       = aulas.sala_id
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
    agora = agora_brasilia().strftime("%d/%m/%Y %H:%M")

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
        hoje = agora_brasilia().weekday()
        dia = DIAS[hoje] if hoje < len(DIAS) else DIAS[0]

    estilos = getSampleStyleSheet()

    celula = estilos["BodyText"]
    celula.fontSize = 9
    celula.leading = 11

    aulas = [
        a for a in buscar_aulas_pdf()
        if dia in a["dias"].split(", ")
    ]

    agora = agora_brasilia().strftime("%d/%m/%Y %H:%M")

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
        SELECT aulas.id, aulas.professor_id, aulas.uc_id,
               ucs.nome AS materia, ucs.carga AS uc_carga,
               ucs.data_inicio AS uc_data_inicio, ucs.data_fim AS uc_data_fim,
               cursos.id AS curso_id, cursos.nome AS curso, cursos.turno,
               cursos.data_inicio AS curso_data_inicio, cursos.data_fim AS curso_data_fim,
               cursos.tem_ferias, cursos.ferias_inicio, cursos.ferias_fim,
               salas.nome AS sala, aulas.dias,
               LEFT(aulas.inicio, 5) AS inicio, LEFT(aulas.fim, 5) AS fim
        FROM aulas
        JOIN ucs    ON ucs.id    = aulas.uc_id
        JOIN cursos ON cursos.id = ucs.curso_id
        JOIN salas  ON salas.id  = aulas.sala_id
        WHERE aulas.professor_id IS NOT NULL
        ORDER BY aulas.inicio
    """)

    todas = cursor.fetchall()
    eventos = buscar_eventos_calendario(cursor)
    limites_cursos = calcular_limites_finais_cursos(cursor)

    cursor.close()
    con.close()

    datas_por_aula = calcular_datas_por_uc(todas, eventos, limites_cursos)

    for prof in professores:
        prof["aulas"] = [
            a for a in todas
            if a["professor_id"] == prof["id"]
        ]

    return professores, datas_por_aula, eventos, limites_cursos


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

    professores, _, _, _ = buscar_aulas_professores(professor_id)

    if not professores:
        return "Professor não encontrado.", 404

    prof = professores[0]

    estilos, celula = estilo_celula()
    agora = agora_brasilia().strftime("%d/%m/%Y %H:%M")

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


def gerar_pdf_horario_periodo(professores, datas_por_aula, eventos, limites_cursos, data_ini, data_fim, rotulo_periodo, nome_base):
    """Gera PDF de horários de professores filtrando pelo período exato e calendário."""
    estilos, celula = estilo_celula()
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")

    titulo = (
        "Todos os professores"
        if len(professores) > 1
        else professores[0]["nome"]
    )

    elementos = [
        Paragraph(
            f"SENAI - Horário de professor ({escape(rotulo_periodo)})",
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
        aulas_ativas_periodo = {}
        horas_totais = 0.0

        dia_atual = data_ini
        while dia_atual <= data_fim:
            indice = dia_atual.weekday()
            if indice < len(DIAS):
                sigla = DIAS[indice]
                for a in prof["aulas"]:
                    if aula_ocorre_na_data(a, dia_atual, datas_por_aula, eventos, limites_cursos):
                        linhas.append([
                            dia_atual.strftime("%d/%m/%Y"),
                            sigla,
                            f"{a['inicio']} às {a['fim']}",
                            Paragraph(escape(a["materia"]), celula),
                            Paragraph(escape(a["curso"]), celula),
                            a["turno"],
                            a["sala"],
                        ])
                        aulas_ativas_periodo[int(a["id"])] = a
                        horas_totais += duracao_horas_aula(a["inicio"], a["fim"])
            dia_atual += timedelta(days=1)

        if linhas:
            elementos.append(Paragraph(
                f"Total de aulas no período: {len(linhas)} | Carga horária prevista: {horas_totais:.1f} h",
                estilos["Normal"]
            ))
            elementos.append(Spacer(1, 6))
            elementos.append(tabela_pdf(
                ["Data", "Dia", "Horário", "UC", "Curso", "Turno", "Sala"],
                linhas,
                [70, 40, 90, 190, 190, 70, 90]
            ))
        else:
            elementos.append(
                Paragraph("Nenhuma aula neste período.", estilos["Normal"])
            )

        aulas_horatividade = list(aulas_ativas_periodo.values()) if aulas_ativas_periodo else []
        intervalos = calcular_horatividade([prof], aulas_horatividade)
        elementos.append(Spacer(1, 8))
        elementos.append(Paragraph("Horatividade semanal (aulas ativas no período)", estilos["Heading3"]))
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
                "Sem horatividade registrada para as aulas deste período.",
                estilos["Normal"]
            ))

        elementos.append(Spacer(1, 14))

    arquivo = nome_base
    if len(professores) == 1:
        arquivo += f"_{nome_arquivo(professores[0]['nome'])}"

    return enviar_pdf(elementos, arquivo + ".pdf")


@app.route("/horario-professores/pdf/mensal")
def horario_pdf_mensal():
    professor_id = request.args.get("professor_id", "")
    mes = request.args.get("mes", "")

    try:
        ano, numero_mes = (int(x) for x in mes.split("-"))
        date(ano, numero_mes, 1)
    except ValueError:
        hoje = agora_brasilia()
        ano, numero_mes = hoje.year, hoje.month

    professores, datas_por_aula, eventos, limites_cursos = buscar_aulas_professores(professor_id or None)

    if not professores:
        return "Professor não encontrado.", 404

    ultimo_dia = monthrange(ano, numero_mes)[1]
    data_ini = date(ano, numero_mes, 1)
    data_fim = date(ano, numero_mes, ultimo_dia)

    return gerar_pdf_horario_periodo(
        professores,
        datas_por_aula,
        eventos,
        limites_cursos,
        data_ini,
        data_fim,
        f"Mensal {numero_mes:02d}/{ano}",
        f"horario_mensal_{ano}-{numero_mes:02d}"
    )


def resolver_periodo_busca(args):
    """Resolve data inicial, data final e rótulo a partir da busca fixa ou personalizada."""
    tipo = args.get("tipo_periodo", "mes")
    hoje = agora_brasilia().date()

    if tipo == "dia":
        ref = parse_data(args.get("data_dia")) or hoje
        return ref, ref, f"Dia {ref.strftime('%d/%m/%Y')}", f"dia_{ref.strftime('%Y-%m-%d')}"

    if tipo == "semana":
        ref = parse_data(args.get("data_semana")) or hoje
        inicio_sem = ref - timedelta(days=ref.weekday())
        fim_sem = inicio_sem + timedelta(days=5)
        return (
            inicio_sem,
            fim_sem,
            f"Semana {inicio_sem.strftime('%d/%m/%Y')} a {fim_sem.strftime('%d/%m/%Y')}",
            f"semana_{inicio_sem.strftime('%Y-%m-%d')}"
        )

    if tipo == "ano":
        ano_str = args.get("ano", "")
        ano_val = int(ano_str) if ano_str.isdigit() else hoje.year
        return date(ano_val, 1, 1), date(ano_val, 12, 31), f"Ano {ano_val}", f"ano_{ano_val}"

    if tipo == "personalizado":
        ini = parse_data(args.get("data_inicio"))
        fim = parse_data(args.get("data_fim"))
        if not ini or not fim:
            return None, None, "Informe a data inicial e a data final do período.", None
        if fim < ini:
            return None, None, "A data final não pode ser anterior à data inicial.", None
        return (
            ini,
            fim,
            f"Período {ini.strftime('%d/%m/%Y')} a {fim.strftime('%d/%m/%Y')}",
            f"periodo_{ini.strftime('%Y-%m-%d')}_{fim.strftime('%Y-%m-%d')}"
        )

    mes = args.get("mes", "")
    try:
        ano, numero_mes = (int(x) for x in mes.split("-"))
        data_ini = date(ano, numero_mes, 1)
    except ValueError:
        ano, numero_mes = hoje.year, hoje.month
        data_ini = date(ano, numero_mes, 1)
    data_fim = date(ano, numero_mes, monthrange(ano, numero_mes)[1])
    return data_ini, data_fim, f"Mês {numero_mes:02d}/{ano}", f"mes_{ano}-{numero_mes:02d}"


@app.route("/horario-professores/pdf/periodo")
def horario_pdf_periodo():
    professor_id = request.args.get("professor_id", "")
    data_ini, data_fim, rotulo, sufixo = resolver_periodo_busca(request.args)

    if data_ini is None:
        return rotulo, 400

    professores, datas_por_aula, eventos, limites_cursos = buscar_aulas_professores(professor_id or None)
    if not professores:
        return "Professor não encontrado.", 404

    return gerar_pdf_horario_periodo(
        professores,
        datas_por_aula,
        eventos,
        limites_cursos,
        data_ini,
        data_fim,
        rotulo,
        f"horario_{sufixo}"
    )


# =====================================================
# INTERFACE 5: ORGANIZADOR DE GRADE E UCs
# =====================================================

def turno_professor_compativel(prof, inicio=None, fim=None, curso_turno=None):
    """Verifica se o turno do professor comporta o horário da aula ou turno do curso."""
    turno_info = extrair_turno_professor(prof.get("categoria"))
    if not turno_info:
        return True

    _, t_ini, t_fim = turno_info

    if inicio and fim:
        return t_ini <= inicio and fim <= t_fim

    if curso_turno:
        ct = curso_turno.strip().lower()
        if "manh" in ct:
            return t_ini <= "08:00" and t_fim >= "11:30"
        if "tarde" in ct:
            return t_ini <= "13:30" and t_fim >= "17:00"
        if "noite" in ct:
            return t_fim >= "21:30"
        if "integral" in ct:
            return t_ini <= "08:00" and t_fim >= "17:00"

    return True


def professor_esta_livre_para_aula(
    prof_id,
    aulas_por_professor,
    dias_alvo,
    inicio_alvo,
    fim_alvo,
    periodo_ini,
    periodo_fim,
    ignorar_aula_id=None
):
    """Verifica se o professor está livre nos dias, horário e período da UC."""
    dias_set = {d.strip() for d in dias_alvo if d.strip()}
    for aula in aulas_por_professor.get(int(prof_id), []):
        if ignorar_aula_id is not None and int(aula["id"]) == int(ignorar_aula_id):
            continue
        dias_aula = {d.strip() for d in (aula.get("dias") or "").split(",") if d.strip()}
        if not (dias_set & dias_aula):
            continue
        if not (inicio_alvo < aula["fim"] and aula["inicio"] < fim_alvo):
            continue
        if periodos_se_sobrepoem(
            periodo_ini, periodo_fim, aula.get("periodo_inicio"), aula.get("periodo_fim")
        ):
            return False
    return True


def vincular_professor_curso_e_uc(cursor, professor_id, curso_id, uc_id):
    """Atrela o professor ao curso e à UC, mantendo professor_cursos, professores.area e professor_ucs sincronizados."""
    cursor.execute(
        "INSERT IGNORE INTO professor_cursos (professor_id, curso_id) VALUES (%s, %s)",
        (professor_id, curso_id)
    )
    cursor.execute(
        """
        SELECT c.nome
        FROM professor_cursos pc
        JOIN cursos c ON c.id = pc.curso_id
        WHERE pc.professor_id = %s
        ORDER BY c.nome
        """,
        (professor_id,)
    )
    nomes_cursos = [row[0] for row in cursor.fetchall()]
    area = ", ".join(nomes_cursos)[:100]
    cursor.execute("UPDATE professores SET area = %s WHERE id = %s", (area, professor_id))
    cursor.execute(
        "INSERT IGNORE INTO professor_ucs (professor_id, uc_id) VALUES (%s, %s)",
        (professor_id, uc_id)
    )


@app.route("/organizador")
def organizador():
    mostrar_encerrados = request.args.get("mostrar_encerrados") == "1"
    curso_filtro = request.args.get("curso_id", "").strip()

    con = banco()
    cursor = con.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT id, nome, carga, turno, local_curso,
               data_inicio, data_fim, tem_ferias, ferias_inicio, ferias_fim
        FROM cursos
        ORDER BY nome
        """
    )
    todos_cursos = cursor.fetchall()

    hoje = agora_brasilia().date()
    cursos_ativos = []
    for c in todos_cursos:
        fim_c = parse_data(c["data_fim"])
        ativo = (fim_c is None) or (fim_c >= hoje)
        c["ativo"] = ativo
        if mostrar_encerrados or ativo:
            cursos_ativos.append(c)

    cursos_ativos_ids = {int(c["id"]) for c in cursos_ativos}

    cursor.execute(
        """
        SELECT p.id, p.nome, p.categoria,
               GROUP_CONCAT(DISTINCT c.nome ORDER BY c.nome SEPARATOR ', ') AS cursos_atuais
        FROM professores p
        LEFT JOIN professor_cursos pc ON pc.professor_id = p.id
        LEFT JOIN cursos c ON c.id = pc.curso_id
        GROUP BY p.id, p.nome, p.categoria
        ORDER BY p.nome
        """
    )
    todos_professores = cursor.fetchall()
    for p in todos_professores:
        turno_info = extrair_turno_professor(p.get("categoria"))
        p["turno_resumo"] = (
            f"{turno_info[0]} ({turno_info[1]} às {turno_info[2]})"
            if turno_info
            else (p.get("categoria") or "-")
        )

    cursor.execute(
        """
        SELECT a.id, a.professor_id, a.uc_id, a.sala_id, a.dias,
               LEFT(a.inicio, 5) AS inicio, LEFT(a.fim, 5) AS fim,
               s.nome AS sala,
               u.nome AS uc_nome, u.carga AS uc_carga,
               u.data_inicio AS uc_data_inicio, u.data_fim AS uc_data_fim,
               c.id AS curso_id, c.nome AS curso_nome, c.turno AS curso_turno,
               c.local_curso, c.data_inicio AS curso_data_inicio, c.data_fim AS curso_data_fim,
               COALESCE(u.data_inicio, c.data_inicio) AS periodo_inicio,
               COALESCE(u.data_fim, c.data_fim) AS periodo_fim,
               p.nome AS professor_nome
        FROM aulas a
        JOIN salas s ON s.id = a.sala_id
        JOIN ucs u ON u.id = a.uc_id
        JOIN cursos c ON c.id = u.curso_id
        LEFT JOIN professores p ON p.id = a.professor_id
        ORDER BY c.nome, COALESCE(u.data_inicio, c.data_inicio), u.nome, a.inicio
        """
    )
    todas_aulas = cursor.fetchall()

    cursor.execute(
        """
        SELECT u.id AS uc_id, u.nome AS uc_nome, u.carga AS uc_carga,
               u.data_inicio AS uc_data_inicio, u.data_fim AS uc_data_fim,
               c.id AS curso_id, c.nome AS curso_nome, c.turno AS curso_turno,
               c.local_curso, c.data_inicio AS curso_data_inicio, c.data_fim AS curso_data_fim
        FROM ucs u
        JOIN cursos c ON c.id = u.curso_id
        LEFT JOIN aulas a ON a.uc_id = u.id
        WHERE a.id IS NULL
        ORDER BY c.nome, u.data_inicio, u.nome
        """
    )
    ucs_sem_aula = cursor.fetchall()

    cursor.execute("SELECT id, nome, capacidade FROM salas ORDER BY nome")
    lista_salas = cursor.fetchall()

    cursor.close()
    con.close()

    aulas_por_professor = {}
    for a in todas_aulas:
        if a["professor_id"] is not None:
            aulas_por_professor.setdefault(int(a["professor_id"]), []).append(a)

    aulas_orfas = []
    aulas_atribuidas = []

    for a in todas_aulas:
        curso_id = int(a["curso_id"])
        if curso_id not in cursos_ativos_ids:
            continue
        if curso_filtro and str(curso_id) != curso_filtro:
            continue

        if a["professor_id"] is None:
            dias_lista = [d.strip() for d in (a["dias"] or "").split(",") if d.strip()]
            profs_livres = []
            for p in todos_professores:
                if not turno_professor_compativel(p, a["inicio"], a["fim"], a["curso_turno"]):
                    continue
                if professor_esta_livre_para_aula(
                    p["id"],
                    aulas_por_professor,
                    dias_lista,
                    a["inicio"],
                    a["fim"],
                    a["periodo_inicio"],
                    a["periodo_fim"],
                    ignorar_aula_id=a["id"]
                ):
                    profs_livres.append(p)
            a["professores_livres"] = profs_livres
            aulas_orfas.append(a)
        else:
            aulas_atribuidas.append(a)

    ucs_sem_professor_lista = []
    for u in ucs_sem_aula:
        curso_id = int(u["curso_id"])
        if curso_id not in cursos_ativos_ids:
            continue
        if curso_filtro and str(curso_id) != curso_filtro:
            continue
        u["professores_compativeis"] = [
            p for p in todos_professores
            if turno_professor_compativel(p, curso_turno=u["curso_turno"])
        ]
        ucs_sem_professor_lista.append(u)

    orfas_por_curso = {}
    for a in aulas_orfas:
        orfas_por_curso.setdefault(int(a["curso_id"]), []).append(a)

    cursos_com_orfas = []
    for c in cursos_ativos:
        cid = int(c["id"])
        if cid in orfas_por_curso:
            cursos_com_orfas.append({
                "curso": c,
                "aulas_orfas": orfas_por_curso[cid],
                "professores_todos": todos_professores,
            })

    return render_template(
        "organizador.html",
        cursos=cursos_ativos,
        curso_filtro=curso_filtro,
        mostrar_encerrados=mostrar_encerrados,
        aulas_orfas=aulas_orfas,
        cursos_com_orfas=cursos_com_orfas,
        ucs_sem_aula=ucs_sem_professor_lista,
        aulas_atribuidas=aulas_atribuidas,
        salas=lista_salas,
        dias=DIAS
    )


@app.route("/organizador/atribuir", methods=["POST"])
def organizador_atribuir():
    aula_id = int(request.form["aula_id"])
    professor_id = int(request.form["professor_id"])

    con = banco()
    cursor = con.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT a.id, a.uc_id, a.sala_id, a.dias,
               LEFT(a.inicio, 5) AS inicio, LEFT(a.fim, 5) AS fim,
               u.curso_id,
               COALESCE(u.data_inicio, c.data_inicio) AS periodo_inicio,
               COALESCE(u.data_fim, c.data_fim) AS periodo_fim
        FROM aulas a
        JOIN ucs u ON u.id = a.uc_id
        JOIN cursos c ON c.id = u.curso_id
        WHERE a.id = %s
        """,
        (aula_id,)
    )
    aula = cursor.fetchone()
    if not aula:
        cursor.close()
        con.close()
        flash("Aula não encontrada.", "erro")
        return redirect(url_for("organizador"))

    cursor.close()
    con.close()

    dias_lista = [d.strip() for d in aula["dias"].split(",") if d.strip()]
    erro = verificar_aula(
        dias_lista,
        aula["sala_id"],
        professor_id,
        aula["inicio"],
        aula["fim"],
        ignorar_aula_id=aula_id,
        uc_id=aula["uc_id"]
    )
    if erro:
        flash(erro, "erro")
        return redirect(url_for("organizador"))

    con = banco()
    cursor = con.cursor()
    cursor.execute(
        "UPDATE aulas SET professor_id = %s WHERE id = %s",
        (professor_id, aula_id)
    )
    vincular_professor_curso_e_uc(cursor, professor_id, aula["curso_id"], aula["uc_id"])
    con.commit()
    cursor.close()
    con.close()

    flash("Professor atribuído à UC e ao curso com sucesso.", "ok")
    avisar_fora_do_turno(professor_id, aula["inicio"], aula["fim"])
    return redirect(url_for("organizador"))


@app.route("/organizador/atribuir-lote", methods=["POST"])
def organizador_atribuir_lote():
    professor_id = request.form.get("professor_id", "").strip()
    aula_ids = [int(x) for x in request.form.getlist("aula_ids") if x.isdigit()]

    if not professor_id or not aula_ids:
        flash("Selecione ao menos uma UC/aula órfã e um professor.", "erro")
        return redirect(url_for("organizador"))

    professor_id_int = int(professor_id)
    atribuidas = 0
    conflitos = []

    con = banco()
    cursor = con.cursor(dictionary=True)

    for aula_id in aula_ids:
        cursor.execute(
            """
            SELECT a.id, a.uc_id, a.sala_id, a.dias,
                   LEFT(a.inicio, 5) AS inicio, LEFT(a.fim, 5) AS fim,
                   u.curso_id, u.nome AS uc_nome
            FROM aulas a
            JOIN ucs u ON u.id = a.uc_id
            WHERE a.id = %s
            """,
            (aula_id,)
        )
        aula = cursor.fetchone()
        if not aula:
            continue

        dias_lista = [d.strip() for d in aula["dias"].split(",") if d.strip()]
        erro = verificar_aula(
            dias_lista,
            aula["sala_id"],
            professor_id_int,
            aula["inicio"],
            aula["fim"],
            ignorar_aula_id=aula_id,
            uc_id=aula["uc_id"]
        )
        if erro:
            conflitos.append(f"{aula['uc_nome']}: {erro}")
            continue

        cursor_w = con.cursor()
        cursor_w.execute(
            "UPDATE aulas SET professor_id = %s WHERE id = %s",
            (professor_id_int, aula_id)
        )
        vincular_professor_curso_e_uc(cursor_w, professor_id_int, aula["curso_id"], aula["uc_id"])
        con.commit()
        cursor_w.close()
        atribuidas += 1

    cursor.close()
    con.close()

    if atribuidas:
        flash(f"{atribuidas} UC(s) atribuída(s) ao professor com sucesso.", "ok")
    for c in conflitos:
        flash(c, "erro")
    return redirect(url_for("organizador"))


@app.route("/organizador/criar-e-atribuir", methods=["POST"])
def organizador_criar_e_atribuir():
    uc_id = int(request.form["uc_id"])
    curso_id = int(request.form["curso_id"])
    professor_id = int(request.form["professor_id"])
    sala_id = int(request.form["sala_id"])
    dias_marcados = request.form.getlist("dias")
    inicio = request.form["inicio"]
    fim = request.form["fim"]

    erro = verificar_aula(
        dias_marcados, sala_id, professor_id, inicio, fim, uc_id=uc_id
    )
    if erro:
        flash(erro, "erro")
        return redirect(url_for("organizador"))

    con = banco()
    cursor = con.cursor()
    cursor.execute(
        """
        INSERT INTO aulas (professor_id, uc_id, sala_id, dias, inicio, fim)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (professor_id, uc_id, sala_id, ", ".join(dias_marcados), inicio, fim)
    )
    vincular_professor_curso_e_uc(cursor, professor_id, curso_id, uc_id)
    con.commit()
    cursor.close()
    con.close()

    flash("Aula criada e professor atribuído com sucesso.", "ok")
    avisar_fora_do_turno(professor_id, inicio, fim)
    return redirect(url_for("organizador"))


@app.route("/organizador/desvincular/<int:aula_id>", methods=["POST"])
def organizador_desvincular_aula(aula_id):
    con = banco()
    cursor = con.cursor(dictionary=True)
    cursor.execute("SELECT professor_id, uc_id FROM aulas WHERE id = %s", (aula_id,))
    aula = cursor.fetchone()

    if aula and aula["professor_id"] is not None:
        prof_id = aula["professor_id"]
        uc_id = aula["uc_id"]
        cursor.execute("UPDATE aulas SET professor_id = NULL WHERE id = %s", (aula_id,))
        cursor.execute(
            "SELECT COUNT(*) AS qtd FROM aulas WHERE professor_id = %s AND uc_id = %s",
            (prof_id, uc_id)
        )
        if cursor.fetchone()["qtd"] == 0:
            cursor.execute(
                "DELETE FROM professor_ucs WHERE professor_id = %s AND uc_id = %s",
                (prof_id, uc_id)
            )
        con.commit()
        flash("Professor desvinculado. A UC/aula agora aparece como órfã para substituição.", "ok")

    cursor.close()
    con.close()
    return redirect(url_for("organizador"))


# =====================================================
# INTERFACE 6: RELATÓRIO DE CRONOGRAMA DE CURSO
# =====================================================

def buscar_dados_cronograma_curso(curso_id):
    """Consulta ao vivo curso, UCs, aulas, professores, salas e eventos para cronograma."""
    con = banco()
    cursor = con.cursor(dictionary=True)

    cursor.execute("SELECT * FROM cursos WHERE id = %s", (curso_id,))
    curso = cursor.fetchone()
    if not curso:
        cursor.close()
        con.close()
        return None

    cursor.execute(
        """
        SELECT id, nome, carga, curso_id, data_inicio, data_fim
        FROM ucs
        WHERE curso_id = %s
        ORDER BY data_inicio, nome
        """,
        (curso_id,)
    )
    ucs = cursor.fetchall()

    cursor.execute(
        """
        SELECT a.id, a.professor_id, a.uc_id, a.sala_id, a.dias,
               LEFT(a.inicio, 5) AS inicio, LEFT(a.fim, 5) AS fim,
               s.nome AS sala,
               COALESCE(p.nome, 'Sem professor') AS professor,
               u.carga AS uc_carga, u.data_inicio AS uc_data_inicio, u.data_fim AS uc_data_fim,
               c.id AS curso_id, c.data_inicio AS curso_data_inicio, c.data_fim AS curso_data_fim,
               c.tem_ferias, c.ferias_inicio, c.ferias_fim
        FROM aulas a
        JOIN salas s ON s.id = a.sala_id
        JOIN ucs u ON u.id = a.uc_id
        JOIN cursos c ON c.id = u.curso_id
        LEFT JOIN professores p ON p.id = a.professor_id
        WHERE u.curso_id = %s
        ORDER BY a.inicio
        """,
        (curso_id,)
    )
    aulas = cursor.fetchall()

    cursor.execute(
        """
        SELECT pu.uc_id, p.nome
        FROM professor_ucs pu
        JOIN professores p ON p.id = pu.professor_id
        JOIN ucs u ON u.id = pu.uc_id
        WHERE u.curso_id = %s
        ORDER BY p.nome
        """,
        (curso_id,)
    )
    profs_uc_rows = cursor.fetchall()

    eventos = [
        ev for ev in buscar_eventos_calendario(cursor)
        if ev["curso_id"] is None or int(ev["curso_id"]) == int(curso_id)
    ]
    limites_cursos = calcular_limites_finais_cursos(cursor)

    cursor.close()
    con.close()

    datas_por_aula = calcular_datas_por_uc(aulas, eventos, limites_cursos)

    profs_por_uc = {}
    for row in profs_uc_rows:
        profs_por_uc.setdefault(int(row["uc_id"]), []).append(row["nome"])

    aulas_por_uc = {}
    for a in aulas:
        aulas_por_uc.setdefault(int(a["uc_id"]), []).append(a)

    linhas_ucs = []
    for u in ucs:
        uid = int(u["id"])
        aulas_u = aulas_por_uc.get(uid, [])
        if aulas_u:
            professores_nomes = sorted({a["professor"] for a in aulas_u})
            salas_nomes = sorted({a["sala"] for a in aulas_u})
            dias_texto = ", ".join(dict.fromkeys(a["dias"] for a in aulas_u))
            horarios_texto = ", ".join(
                dict.fromkeys(f"{a['inicio']} às {a['fim']}" for a in aulas_u)
            )
            datas_uc = set()
            for a in aulas_u:
                datas_uc |= datas_por_aula.get(int(a["id"]), set())
            qtd_encontros = len(datas_uc)
        else:
            vinculados = profs_por_uc.get(uid, [])
            professores_nomes = vinculados if vinculados else ["Sem professor"]
            salas_nomes = [curso["local_curso"] or "-"]
            dias_texto = "-"
            horarios_texto = "-"
            qtd_encontros = 0

        linhas_ucs.append({
            "id": uid,
            "nome": u["nome"],
            "carga": u["carga"],
            "data_inicio": u["data_inicio"] or curso["data_inicio"],
            "data_fim": u["data_fim"] or curso["data_fim"],
            "professores": ", ".join(professores_nomes),
            "salas": ", ".join(salas_nomes),
            "dias": dias_texto,
            "horarios": horarios_texto,
            "qtd_encontros": qtd_encontros,
        })

    return {
        "curso": curso,
        "ucs": linhas_ucs,
        "eventos": eventos,
    }


@app.route("/cronograma-curso")
def cronograma_curso():
    incluir_encerrados = request.args.get("incluir_encerrados") == "1"
    curso_id = request.args.get("curso_id", "").strip()

    con = banco()
    cursor = con.cursor(dictionary=True)
    cursor.execute("SELECT * FROM cursos ORDER BY nome")
    todos_cursos = cursor.fetchall()
    cursor.close()
    con.close()

    hoje = agora_brasilia().date()
    cursos_disponiveis = []
    for c in todos_cursos:
        fim_c = parse_data(c["data_fim"])
        c["ativo"] = (fim_c is None) or (fim_c >= hoje)
        if incluir_encerrados or c["ativo"]:
            cursos_disponiveis.append(c)

    dados = None
    if curso_id and curso_id.isdigit():
        dados = buscar_dados_cronograma_curso(int(curso_id))

    return render_template(
        "cronograma_curso.html",
        cursos=cursos_disponiveis,
        curso_id=curso_id,
        incluir_encerrados=incluir_encerrados,
        dados=dados
    )


@app.route("/cronograma-curso/pdf")
def cronograma_curso_pdf():
    curso_id = request.args.get("curso_id", "").strip()
    if not curso_id or not curso_id.isdigit():
        return "Selecione um curso válido.", 400

    dados = buscar_dados_cronograma_curso(int(curso_id))
    if not dados:
        return "Curso não encontrado.", 404

    curso = dados["curso"]
    estilos, celula = estilo_celula()
    agora = agora_brasilia().strftime("%d/%m/%Y %H:%M")

    ferias_txt = (
        f"Sim ({formatar_data_br(curso['ferias_inicio'])} a {formatar_data_br(curso['ferias_fim'])})"
        if curso.get("tem_ferias")
        else "Não"
    )

    elementos = [
        Paragraph(
            f"SENAI - Cronograma do curso: {escape(curso['nome'])}",
            estilos["Title"]
        ),
        Paragraph(
            f"Local: {escape(curso['local_curso'])} | Turno: {escape(curso['turno'])} | "
            f"Carga total: {curso['carga']} h | Gerado em {agora}",
            estilos["Normal"]
        ),
        Paragraph(
            f"Período do curso: {formatar_data_br(curso['data_inicio'])} até "
            f"{formatar_data_br(curso['data_fim'])} | Férias: {ferias_txt}",
            estilos["Normal"]
        ),
        Spacer(1, 12),
    ]

    if dados["ucs"]:
        linhas = []
        for u in dados["ucs"]:
            linhas.append([
                Paragraph(escape(u["nome"]), celula),
                f"{u['carga']} h",
                formatar_data_br(u["data_inicio"]),
                formatar_data_br(u["data_fim"]),
                Paragraph(escape(u["professores"]), celula),
                Paragraph(escape(u["salas"]), celula),
                u["dias"],
                u["horarios"],
            ])

        elementos.append(tabela_pdf(
            ["UC", "Carga", "Início", "Fim", "Professor(es)", "Local / Sala", "Dias", "Horário"],
            linhas,
            [155, 45, 65, 65, 130, 100, 80, 90]
        ))
    else:
        elementos.append(Paragraph("Nenhuma UC cadastrada para este curso.", estilos["Normal"]))

    if dados["eventos"]:
        elementos.extend([
            Spacer(1, 12),
            Paragraph("Feriados / Eventos considerados no calendário", estilos["Heading2"])
        ])
        linhas_ev = [[
            ev["tipo"],
            Paragraph(escape(ev["titulo"]), celula),
            formatar_data_br(ev["data_inicio"]),
            formatar_data_br(ev["data_fim"]),
        ] for ev in dados["eventos"]]
        elementos.append(tabela_pdf(
            ["Tipo", "Descrição", "Início", "Fim"],
            linhas_ev,
            [90, 400, 120, 120]
        ))

    return enviar_pdf(elementos, f"cronograma_{nome_arquivo(curso['nome'])}.pdf")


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
    agora = agora_brasilia()
    hoje = agora.date()

    indice = agora.weekday()
    dia = DIAS[indice] if indice < len(DIAS) else None

    aulas = []

    if dia:
        con = banco()
        cursor = con.cursor(dictionary=True)

        cursor.execute("""
            SELECT aulas.id, aulas.uc_id,
                   cursos.id AS curso_id, cursos.nome AS curso,
                   cursos.data_inicio AS curso_data_inicio, cursos.data_fim AS curso_data_fim,
                   cursos.tem_ferias, cursos.ferias_inicio, cursos.ferias_fim,
                   ucs.nome AS materia, ucs.carga AS uc_carga,
                   ucs.data_inicio AS uc_data_inicio, ucs.data_fim AS uc_data_fim,
                   salas.nome AS sala, aulas.dias,
                   LEFT(aulas.inicio, 5) AS inicio, LEFT(aulas.fim, 5) AS fim
            FROM aulas
            JOIN ucs    ON ucs.id    = aulas.uc_id
            JOIN cursos ON cursos.id = ucs.curso_id
            JOIN salas  ON salas.id  = aulas.sala_id
            WHERE COALESCE(LOWER(cursos.local_curso), '') NOT LIKE '%externo%'
            ORDER BY aulas.inicio, salas.nome
        """)

        todas = cursor.fetchall()
        eventos = buscar_eventos_calendario(cursor)
        limites_cursos = calcular_limites_finais_cursos(cursor)
        excecoes = buscar_excecoes_aulas(cursor)

        cursor.close()
        con.close()

        datas_por_aula = calcular_datas_por_uc(todas, eventos, limites_cursos)
        datas_por_aula = aplicar_excecoes_aulas(datas_por_aula, excecoes)
        aulas = [
            a for a in todas
            if aula_ocorre_na_data(a, hoje, datas_por_aula, eventos, limites_cursos)
        ]

    return render_template(
        "monitor.html",
        aulas=aulas,
        dia_nome=NOMES_DIAS[indice],
        data=agora.strftime("%d/%m/%Y"),
        hora=agora.strftime("%H:%M")
    )
def buscar_excecoes_aulas(cursor):
    cursor.execute(
        """
        SELECT aula_id, tipo, data_original, data_nova
        FROM aulas_excecoes
        """
    )

    excecoes = cursor.fetchall()

    for excecao in excecoes:
        excecao["data_original"] = parse_data(excecao["data_original"])
        excecao["data_nova"] = parse_data(excecao["data_nova"])

    return excecoes

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
