"""Gera cupula_tips.db e cupula_track.db SINTÉTICOS com o MESMO esquema do banco.py da Cúpula (linhas/meta/controle, WAL).
Uso: python gerar_sqlite.py [pasta_saida]   (padrão: ./saida). Não toca em nada fora da pasta de saída."""
import json
import sqlite3
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SAIDA = Path(sys.argv[1]) if len(sys.argv) > 1 else AQUI / "saida"
ESQUEMA = """
CREATE TABLE IF NOT EXISTS linhas (chave TEXT PRIMARY KEY, dados TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, dados TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS controle (id INTEGER PRIMARY KEY CHECK (id = 1), versao INTEGER NOT NULL,
    exportada INTEGER NOT NULL, json_sig TEXT);
"""


def gerar(arq_json, nome_db, campo_linhas):
    d = json.loads((AQUI / arq_json).read_text(encoding="utf-8"))
    db = SAIDA / nome_db
    if db.exists():
        db.unlink()
    con = sqlite3.connect(db, isolation_level=None)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(ESQUEMA)
    con.execute("BEGIN")
    con.executemany("INSERT INTO linhas (chave, dados) VALUES (?, ?)",
                    [(k, json.dumps(v, ensure_ascii=False)) for k, v in d[campo_linhas].items()])
    con.executemany("INSERT INTO meta (chave, dados) VALUES (?, ?)",
                    [(k, json.dumps(v, ensure_ascii=False)) for k, v in d.items() if k != campo_linhas])
    con.execute("INSERT INTO controle (id, versao, exportada, json_sig) VALUES (1, 1, 1, NULL)")
    con.execute("COMMIT")
    con.close()
    print(f"{db}: {len(d[campo_linhas])} linhas")


if __name__ == "__main__":
    SAIDA.mkdir(parents=True, exist_ok=True)
    gerar("tips.json", "cupula_tips.db", "tips")
    gerar("track.json", "cupula_track.db", "apostas")
