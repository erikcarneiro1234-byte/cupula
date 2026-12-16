"""Quadro cooperativo local. Apenas biblioteca padrão."""
import re
import secrets
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "equipe/estado/painel.sqlite"
AGENTES = ("claude", "codex")


def exigir(ok, motivo="Confira a sintaxe em equipe/README.md"):
    if not ok:
        raise ValueError(motivo)


def caminho(nome):
    p = (ROOT / nome).resolve().relative_to(ROOT)
    exigir(not any(x.lower().startswith((".env", ".git", ".ssh")) or ":" in x
                   for x in p.parts), "Caminho reservado")
    return p.as_posix().casefold()


def sobrepoe(a, b):
    return "." in (a, b) or (a + "/").startswith(b + "/") or (b + "/").startswith(a + "/")


def executar(db, agente, acao="ver", *args):
    exigir(agente in AGENTES)
    outro = AGENTES[1 - AGENTES.index(agente)]
    db.execute("BEGIN IMMEDIATE")
    db.execute("""CREATE TABLE IF NOT EXISTS tarefas
        (id TEXT PRIMARY KEY, dono TEXT, titulo TEXT, arquivos TEXT, chave TEXT, estado TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS eventos
        (n INTEGER PRIMARY KEY, hora TEXT DEFAULT CURRENT_TIMESTAMP, autor TEXT,
         tipo TEXT, tarefa TEXT, texto TEXT, destino TEXT, lido INTEGER DEFAULT 0)""")
    ativos = {r[0]: r for r in db.execute("SELECT * FROM tarefas WHERE estado != 'fim'")}
    if acao in ("ver", "historico"):
        if acao == "ver":
            for i, dono, titulo, arquivos, _, estado in ativos.values():
                print(i, estado, dono, titulo, arquivos.replace("\n", ", "))
            filtro = """WHERE (destino=? AND lido=0) OR n IN
              (SELECT n FROM eventos ORDER BY n DESC LIMIT 10) OR n IN
              (SELECT max(n) FROM eventos GROUP BY tarefa HAVING tarefa IN
               (SELECT id FROM tarefas WHERE estado!='fim'))"""
            params = (agente,)
        else:
            filtro, params = ("WHERE tarefa=?", args[:1]) if args else ("", ())
        for n, hora, autor, tipo, tarefa, texto, destino, lido in db.execute(
                "SELECT * FROM eventos " + filtro + " ORDER BY n", params):
            print("*" if destino == agente and not lido else "-", n, hora, autor, tipo, tarefa, texto)
        return
    exigir(args)
    if acao == "li":
        for n in args:
            exigir(db.execute("UPDATE eventos SET lido=1 WHERE n=? AND destino=?", (int(n), agente)).rowcount)
        return
    i, texto, destino = args[0], args[-1].strip(), ""
    exigir(re.fullmatch("[a-z0-9_-]{1,64}", i))
    exigir(texto and len(texto) <= 1500 and texto.isprintable())
    exigir(not re.search(r"(?i)bearer |sk-[\w-]{12}|private key|(?:token|senha|api.key)\s*[:=]", texto),
           "Possível segredo. Use apenas um resumo.")
    if acao in ("iniciar", "pedir", "assumir"):
        if acao == "assumir":
            exigir(len(args) == 1 and i in ativos and ativos[i][1] == agente and ativos[i][5] == "fila")
            texto, arquivos = ativos[i][2:4]
        else:
            exigir(len(args) >= 3)
            arquivos = "\n".join(sorted(set(map(caminho, args[1:-1]))))
            exigir(not db.execute("SELECT 1 FROM tarefas WHERE id=?", (i,)).fetchone(),
                   "ID já usado. Consulte o histórico.")
        for j, dono, titulo, paths, _, estado in ativos.values():
            if i == j:
                continue
            exigir(titulo.casefold().split() != texto.casefold().split(), f"Tarefa duplicada {j}")
            if estado == "ativa" and acao != "pedir":
                exigir(not any(sobrepoe(a, b) for a in arquivos.splitlines() for b in paths.splitlines()),
                       f"Conflito com {j} de {dono}")
        chave = secrets.token_hex(8)
        estado = "fila" if acao == "pedir" else "ativa"
        if estado == "fila":
            destino, chave = outro, ""
        db.execute("INSERT OR REPLACE INTO tarefas VALUES(?,?,?,?,?,?)",
                   (i, destino or agente, texto, arquivos, chave, estado))
        if chave:
            print("Reserva", chave)
    elif acao == "retomar":
        exigir(len(args) == 2 and i in ativos and ativos[i][5] == "ativa"
               and ativos[i][1] == agente and texto.startswith("sessao-encerrada "))
        chave = secrets.token_hex(8)
        db.execute("UPDATE tarefas SET chave=? WHERE id=?", (chave, i))
        destino = outro
        print("Reserva", chave)
    elif acao in ("fim", "passar", "progresso"):
        exigir(len(args) == 3 and i in ativos and ativos[i][5] == "ativa"
               and ativos[i][1] == agente and ativos[i][4] == args[1], "Reserva inválida")
        if acao != "progresso":
            destino = outro
            db.execute("UPDATE tarefas SET dono=?, estado=?, chave='' WHERE id=?",
                       (outro if acao == "passar" else agente, "fila" if acao == "passar" else "fim", i))
    else:
        exigir(acao in ("mensagem", "memoria", "decisao", "auditoria") and len(args) == 2)
        destino = outro
    db.execute("INSERT INTO eventos(autor,tipo,tarefa,texto,destino) VALUES(?,?,?,?,?)",
               (agente, acao, i, texto, destino))


def main(argv, arquivo=DB):
    arquivo.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(arquivo, timeout=10)
    try:
        with db:
            executar(db, *argv)
    finally:
        db.close()


if __name__ == "__main__":
    try:
        exigir(sys.argv[1:])
        main(sys.argv[1:])
    except (ValueError, sqlite3.Error, OSError) as erro:
        sys.exit(str(erro))
