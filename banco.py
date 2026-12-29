"""Banco de dados (SQLite) no lugar de um arquivo JSON grande (03/12/2026).

Um JSON como cupula_tips.json ({"tips": {chave: tip}, ...outras chaves}) vira um banco com UMA LINHA POR TIP:
- gravar mexe só nas tips que mudaram (antes reescrevia o arquivo inteiro, 7,5 MB, a cada green/red);
- dois processos gravando juntos não apagam mais a mudança um do outro: cada gravação aplica só o que AQUELA leitura
  mudou (antes o último a gravar ganhava tudo);
- o JSON continua existindo: é exportado do banco (no máximo 1x/min quando mudou e sempre antes do backup), para o
  backup diário, a regressão e os scripts que leem o arquivo.

Uso (o módulo dono do arquivo decide se liga):
    col = Colecao(Path(".../cupula_tips.json"), "tips")
    d = col.ler()        # dict igual ao JSON (cópia independente, pode mexer)
    col.gravar(d)        # grava só a diferença para a leitura de onde o d veio

Ligar: com o serviço PARADO, mude a constante do módulo e suba. Na 1ª leitura o banco (mesmo nome, .db) é criado a partir
do JSON. Se o JSON for mudado por fora (banco desligado por um tempo, backup restaurado), o banco é refeito a partir
dele na próxima vez que um processo começar. Desligar: rode col.exportar_json(forcar=True) antes.
Pensado para trocar por Postgres no futuro: só esta classe fala com o banco.
"""
import json
import logging
import os
import pickle
import sqlite3
import threading
import time
from pathlib import Path

log = logging.getLogger("cupula")

_NADA = object()
_TODAS = []  # coleções abertas neste processo (exportar_todas)


def exportar_todas(forcar=False):
    """Mantém os JSON de todas as coleções ligadas em dia (o laço do painel chama a cada 2 s; no máx. 1x/min cada)."""
    for c in list(_TODAS):
        try:
            c.exportar_json(forcar=forcar)
        except Exception as ex:
            log.error(f"banco {c.db.name}: exportar JSON: {ex}")


ARQ_TRAVA = Path(__file__).with_name("trava_lenta.log")
TRAVA_LENTA_S = 5


def _vigia_trava(armar, nome=""):
    """06/12: a trava do banco ficava segurada até 27 s (o banco em si leva < 1 s): com a trava na mão, arma o relógio do
    faulthandler (roda em C, funciona mesmo com o GIL preso) que, passados TRAVA_LENTA_S, grava em trava_lenta.log onde
    TODAS as threads estavam — mostra quem prende. Só um dono da trava por processo por vez, então um relógio basta."""
    import faulthandler
    try:
        if armar:
            if getattr(_vigia_trava, "pid", None) != os.getpid():
                _vigia_trava.f, _vigia_trava.pid = open(ARQ_TRAVA, "a", encoding="utf-8"), os.getpid()
            _vigia_trava.inicio = (time.time(), nome, threading.get_ident())
            faulthandler.dump_traceback_later(TRAVA_LENTA_S, repeat=False, file=_vigia_trava.f)
        else:
            faulthandler.cancel_dump_traceback_later()
            ini, nm, th = getattr(_vigia_trava, "inicio", (None, "", None))
            if ini and time.time() - ini > TRAVA_LENTA_S:  # cabeçalho só das lentas (a pilha já foi escrita acima)
                _vigia_trava.f.write(f"=== {time.strftime('%d/%m %H:%M:%S')} pid {os.getpid()} segurou a trava de {nm} "
                                     f"{time.time() - ini:.1f} s (thread dona {th}: a pilha dela é a com 'banco.py')\n\n")
                _vigia_trava.f.flush()
                log.warning(f"banco {nm}: trava segurada {time.time() - ini:.1f} s (pilhas em {ARQ_TRAVA.name})")
            _vigia_trava.inicio = None
    except Exception:
        pass


class _Dados(dict):
    """dict normal (json/pickle tratam igual) que lembra de qual leitura veio, para gravar só a diferença."""


class Colecao:
    def __init__(self, arq_json, linhas, padrao=None, encolher_max=0.1):
        self.json = Path(arq_json)
        self.db = self.json.with_suffix(".db")
        self.linhas = linhas                      # a chave do JSON que vira uma linha por item ("tips", "apostas")
        self.padrao = padrao or {linhas: {}}      # o que ler devolve se não existir nada ainda
        self.encolher_max = encolher_max          # gravação que apaga mais que isso das linhas = leitura errada: recusa
        self._local = threading.local()
        self._trava = threading.Lock()
        self._cache = (None, None)                # (versão, bytes do pickle)
        self._conferido = False                   # já comparou o JSON com o banco neste processo
        self._ult_export = 0.0
        _TODAS.append(self)

    # ------------------------------------------------------------------ conexão
    def _con(self):
        if getattr(self, "_pid", None) != os.getpid():  # processo filho (fork): conexão e conferência próprias
            self._pid, self._local, self._conferido = os.getpid(), threading.local(), False
            self._cache = (None, None)
        con = getattr(self._local, "con", None)
        if con is None:
            con = sqlite3.connect(self.db, timeout=30, isolation_level=None, check_same_thread=False)
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("PRAGMA synchronous=NORMAL")
            con.execute("PRAGMA busy_timeout=30000")
            con.executescript("""
                CREATE TABLE IF NOT EXISTS linhas (chave TEXT PRIMARY KEY, dados TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, dados TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS controle (id INTEGER PRIMARY KEY CHECK (id = 1), versao INTEGER NOT NULL,
                    exportada INTEGER NOT NULL, json_sig TEXT);
            """)
            self._local.con = con
        if not self._conferido:
            self._conferir_json(con)
        return con

    def _sig_json(self):
        try:
            st = self.json.stat()
            return f"{st.st_mtime_ns}:{st.st_size}"
        except FileNotFoundError:
            return None

    def _conferir_json(self, con):
        """1x por processo: banco vazio ou JSON mudado por fora desde a última exportação -> (re)faz o banco do JSON."""
        self._begin(con)
        try:
            ctl = con.execute("SELECT versao, json_sig FROM controle").fetchone()
            sig = self._sig_json()
            if ctl is None or (sig is not None and sig != ctl[1]):
                d = json.loads(self.json.read_text(encoding="utf-8")) if sig else dict(self.padrao)
                antes = con.execute("SELECT COUNT(*) FROM linhas").fetchone()[0]
                con.execute("DELETE FROM linhas")
                con.execute("DELETE FROM meta")
                self._inserir(con, d, list((d.get(self.linhas) or {})), [k for k in d if k != self.linhas])
                v = (ctl[0] if ctl else 0) + 1
                con.execute("INSERT OR REPLACE INTO controle (id, versao, exportada, json_sig) VALUES (1, ?, ?, ?)",
                            (v, v, sig))
                if ctl is not None:
                    log.warning(f"banco {self.db.name}: o JSON mudou por fora; banco refeito a partir dele "
                                f"({antes} -> {len(d.get(self.linhas) or {})} {self.linhas})")
            self._fim(con)
        except BaseException:
            self._fim(con, ok=False)
            raise
        self._conferido = True

    def _inserir(self, con, d, chaves, chaves_meta):
        itens = d.get(self.linhas) or {}
        con.executemany("INSERT INTO linhas (chave, dados) VALUES (?, ?) ON CONFLICT(chave) DO UPDATE SET dados = excluded.dados",
                        [(k, json.dumps(itens[k], ensure_ascii=False)) for k in chaves])
        con.executemany("INSERT INTO meta (chave, dados) VALUES (?, ?) ON CONFLICT(chave) DO UPDATE SET dados = excluded.dados",
                        [(k, json.dumps(d[k], ensure_ascii=False)) for k in chaves_meta])

    # ------------------------------------------------------------------ leitura
    def versao(self):
        return self._con().execute("SELECT versao FROM controle").fetchone()[0]

    def _carregar(self, con):
        """(versão, dict) lidos numa transação só (consistente mesmo com outro processo gravando)."""
        con.execute("BEGIN")
        try:
            v = con.execute("SELECT versao FROM controle").fetchone()[0]
            d = {k: json.loads(s) for k, s in con.execute("SELECT chave, dados FROM meta ORDER BY rowid")}
            d[self.linhas] = {k: json.loads(s) for k, s in con.execute("SELECT chave, dados FROM linhas ORDER BY rowid")}
        finally:
            con.execute("COMMIT")
        return v, d

    def ler_consulta(self):
        """29/12 (dono: "o bot tá lento"; ler() custa ~230 ms de CPU com 17 mil apostas e o Ao vivo lia tips + Track a cada
        segundo): o MESMO objeto enquanto a versão do banco não muda. SÓ PARA LER: não mexa no que volta (é compartilhado)."""
        con = self._con()
        v = con.execute("SELECT versao FROM controle").fetchone()[0]
        ro = getattr(self, "_ro", (None, None))
        if ro[0] != v or ro[1] is None:
            d = self.ler()
            ro = (d._versao, d)
            self._ro = ro
        return ro[1]

    def ler(self):
        con = self._con()
        v = con.execute("SELECT versao FROM controle").fetchone()[0]
        with self._trava:
            cv, b = self._cache
        if cv != v:
            v, d = self._carregar(con)
            b = pickle.dumps(d, protocol=5)
            with self._trava:
                self._cache = (v, b)
        d = _Dados(pickle.loads(b))
        d._base, d._versao = b, v
        return d

    # ------------------------------------------------------------------ gravação
    def _begin(self, con):
        """BEGIN IMMEDIATE que não desiste fácil (06/12: 221 "database is locked" em 3 dias, 2 superodds não planilhadas):
        até 3 tentativas de 30 s; e, com a trava na mão, arma o relógio que registra quem segura demais."""
        for n in range(3):
            try:
                con.execute("BEGIN IMMEDIATE")
                _vigia_trava(True, self.db.name)
                return
            except sqlite3.OperationalError as ex:
                if "locked" not in str(ex) or n == 2:
                    raise
                log.warning(f"banco {self.db.name}: travado por outro, tentando de novo ({n + 1})")

    def _fim(self, con, ok=True):
        try:
            con.execute("COMMIT" if ok else "ROLLBACK")
        finally:
            _vigia_trava(False)

    def gravar(self, d):
        con = self._con()
        novas = d.get(self.linhas) or {}
        base = getattr(d, "_base", None)
        if base is not None:  # só o que ESTA leitura mudou — calculado FORA da trava (06/12)
            b = pickle.loads(base)
            bl = b.get(self.linhas) or {}
            mudadas = [k for k, t in novas.items() if bl.get(k, _NADA) != t]
            apagadas = [k for k in bl if k not in novas]
            meta_mud = [k for k in d if k != self.linhas and b.get(k, _NADA) != d[k]]
            meta_apag = [k for k in b if k != self.linhas and k not in d]
            del b, bl
            linhas_json = [(k, json.dumps(novas[k], ensure_ascii=False)) for k in mudadas]
            meta_json = [(k, json.dumps(d[k], ensure_ascii=False)) for k in meta_mud]
        self._begin(con)
        try:
            if base is None:  # dict montado à mão: compara com o banco inteiro (como antes: vira o conteúdo todo)
                atuais = dict(con.execute("SELECT chave, dados FROM linhas"))
                linhas_json = [(k, j) for k, t in novas.items() if atuais.get(k) != (j := json.dumps(t, ensure_ascii=False))]
                mudadas = [k for k, _ in linhas_json]
                apagadas = [k for k in atuais if k not in novas]
                meta_at = dict(con.execute("SELECT chave, dados FROM meta"))
                meta_json = [(k, j) for k in d if k != self.linhas and meta_at.get(k) != (j := json.dumps(d[k], ensure_ascii=False))]
                meta_mud = [k for k, _ in meta_json]
                meta_apag = [k for k in meta_at if k not in d]
            total = con.execute("SELECT COUNT(*) FROM linhas").fetchone()[0]
            if total > 50 and len(apagadas) > total * self.encolher_max + 20:
                log.error(f"banco {self.db.name}: NÃO gravei: ia apagar {len(apagadas)} de {total} (leitura incompleta?)")
                raise RuntimeError(f"gravação recusada: ia apagar muitas {self.linhas}")
            v_antes = con.execute("SELECT versao FROM controle").fetchone()[0]
            v = v_antes
            if mudadas or apagadas or meta_mud or meta_apag:
                con.executemany("INSERT INTO linhas (chave, dados) VALUES (?, ?) ON CONFLICT(chave) DO UPDATE SET dados = excluded.dados",
                                linhas_json)
                con.executemany("INSERT INTO meta (chave, dados) VALUES (?, ?) ON CONFLICT(chave) DO UPDATE SET dados = excluded.dados",
                                meta_json)
                con.executemany("DELETE FROM linhas WHERE chave = ?", [(k,) for k in apagadas])
                con.executemany("DELETE FROM meta WHERE chave = ?", [(k,) for k in meta_apag])
                v = v_antes + 1
                con.execute("UPDATE controle SET versao = ?", (v,))
            self._fim(con)
        except BaseException:
            self._fim(con, ok=False)
            raise
        # a mesma leitura pode ser gravada de novo depois de mais mudanças: a base passa a ser o que acabou de gravar.
        # Ninguém gravou entre a leitura e esta gravação = o banco ficou igual ao d: vira o cache (não relê tudo).
        if isinstance(d, _Dados):
            nb = pickle.dumps(dict(d), protocol=5)
            if getattr(d, "_versao", None) == v_antes:
                d._base, d._versao = nb, v
                with self._trava:
                    self._cache = (v, nb)
            else:
                d._base, d._versao = nb, None  # tem mudança de outro no banco que este d não viu
        return len(mudadas), len(apagadas)

    # ------------------------------------------------------------------ JSON (backup / scripts)
    def exportar_json(self, forcar=False, intervalo=60):
        """Regrava o JSON a partir do banco se mudou desde a última exportação (no máximo 1x por `intervalo` s)."""
        if not forcar and time.time() - self._ult_export < intervalo:
            return False
        con = self._con()
        v, exp = con.execute("SELECT versao, exportada FROM controle").fetchone()
        if v == exp and not forcar:
            return False
        self._ult_export = time.time()
        # 06/12: o texto do JSON é montado FORA da trava (leitura consistente); dentro, só confere que ninguém gravou
        # nesse meio tempo, grava o arquivo e anota. Se alguém gravou, fica para a próxima volta.
        v, d = self._carregar(con)
        texto = json.dumps(d, ensure_ascii=False)
        del d
        self._begin(con)  # ninguém grava nem confere o JSON enquanto ele é trocado
        try:
            if con.execute("SELECT versao FROM controle").fetchone()[0] != v:
                self._fim(con, ok=False)
                self._ult_export = 0.0
                return False
            tmp = self.json.with_name(f"{self.json.name}.{os.getpid()}.{threading.get_ident()}.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(texto)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.json)
            con.execute("UPDATE controle SET exportada = ?, json_sig = ?", (v, self._sig_json()))
            self._fim(con)
        except BaseException:
            self._fim(con, ok=False)
            raise
        return True

    def _carregar_sem_transacao(self, con):
        v = con.execute("SELECT versao FROM controle").fetchone()[0]
        d = {k: json.loads(s) for k, s in con.execute("SELECT chave, dados FROM meta ORDER BY rowid")}
        d[self.linhas] = {k: json.loads(s) for k, s in con.execute("SELECT chave, dados FROM linhas ORDER BY rowid")}
        return v, d
