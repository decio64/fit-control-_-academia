import os
import sqlite3
from pathlib import Path
from datetime import date, datetime
from flask import Flask, render_template, request, redirect, url_for, flash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "chave-local-apenas-para-prototipo")
DB = Path(__file__).with_name("academia.db")

def conectar():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def inicializar_banco():
    with conectar() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS alunos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                cpf TEXT NOT NULL UNIQUE,
                telefone TEXT,
                plano TEXT NOT NULL,
                validade TEXT NOT NULL
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS acessos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                aluno_id INTEGER NOT NULL,
                data_hora TEXT NOT NULL,
                resultado TEXT NOT NULL,
                FOREIGN KEY (aluno_id) REFERENCES alunos(id)
            )
        """)

# Executado também quando o Gunicorn importa o módulo na hospedagem.
inicializar_banco()

@app.route("/")
def inicio():
    with conectar() as con:
        total = con.execute("SELECT COUNT(*) FROM alunos").fetchone()[0]
        ativos = con.execute("SELECT COUNT(*) FROM alunos WHERE validade >= ?",
                             (date.today().isoformat(),)).fetchone()[0]
        acessos_hoje = con.execute(
            "SELECT COUNT(*) FROM acessos WHERE date(data_hora) = date('now','localtime')"
        ).fetchone()[0]
        ultimos = con.execute("""
            SELECT a.data_hora, a.resultado, al.nome, al.cpf
            FROM acessos a JOIN alunos al ON al.id = a.aluno_id
            ORDER BY a.id DESC LIMIT 8
        """).fetchall()
    return render_template("index.html", total=total, ativos=ativos,
                           acessos_hoje=acessos_hoje, ultimos=ultimos)

@app.route("/alunos")
def listar_alunos():
    busca = request.args.get("busca", "").strip()
    with conectar() as con:
        alunos = con.execute("""
            SELECT *, CASE WHEN validade >= ? THEN 'Ativo' ELSE 'Vencido' END AS situacao
            FROM alunos WHERE nome LIKE ? OR cpf LIKE ? ORDER BY nome
        """, (date.today().isoformat(), f"%{busca}%", f"%{busca}%")).fetchall()
    return render_template("alunos.html", alunos=alunos, busca=busca)

@app.route("/alunos/novo", methods=["GET", "POST"])
def novo_aluno():
    if request.method == "POST":
        dados = (request.form["nome"].strip(), request.form["cpf"].strip(),
                 request.form.get("telefone", "").strip(), request.form["plano"],
                 request.form["validade"])
        if not dados[0] or not dados[1] or not dados[4]:
            flash("Preencha nome, CPF e validade do plano.", "erro")
            return redirect(url_for("novo_aluno"))
        try:
            with conectar() as con:
                con.execute("""INSERT INTO alunos (nome, cpf, telefone, plano, validade)
                               VALUES (?, ?, ?, ?, ?)""", dados)
            flash("Aluno cadastrado com sucesso.", "sucesso")
            return redirect(url_for("listar_alunos"))
        except sqlite3.IntegrityError:
            flash("Já existe um aluno cadastrado com esse CPF.", "erro")
    return render_template("novo_aluno.html")

@app.route("/acesso", methods=["GET", "POST"])
def registrar_acesso():
    resultado = None
    aluno = None
    if request.method == "POST":
        cpf = request.form["cpf"].strip()
        with conectar() as con:
            aluno = con.execute("SELECT * FROM alunos WHERE cpf = ?", (cpf,)).fetchone()
            if aluno:
                resultado = "LIBERADO" if aluno["validade"] >= date.today().isoformat() else "BLOQUEADO"
                con.execute("""INSERT INTO acessos (aluno_id, data_hora, resultado)
                               VALUES (?, ?, ?)""",
                            (aluno["id"], datetime.now().isoformat(timespec="seconds"), resultado))
            else:
                resultado = "NAO_ENCONTRADO"
    return render_template("acesso.html", resultado=resultado, aluno=aluno)

@app.route("/historico")
def historico():
    with conectar() as con:
        registros = con.execute("""
            SELECT a.data_hora, a.resultado, al.nome, al.cpf, al.plano
            FROM acessos a JOIN alunos al ON al.id = a.aluno_id
            ORDER BY a.id DESC LIMIT 100
        """).fetchall()
    return render_template("historico.html", registros=registros)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
