"""Protótipo local do Despachante Multi-Conta da Cúpula ("Central de Apostas / Slots").

SEGURANÇA (deliberada):
- NÃO pede, NÃO armazena e NÃO usa email/senha de casas de apostas.
- Casas com API oficial (Golazo, Kalshi) -> modo "API oficial".
- Casas sem API oficial (99play, Betaro, Betou, Br365, Trunfobet, Velvetspin, CopaWin) ->
  modo "Extensão local" (integra com o perfil já aberto no Chrome/Edge via abrir5).
- NÃO aposta com dinheiro real e NÃO toca em .env / produção.
"""
from __future__ import annotations

import ast
import json
import re
import sqlite3
import threading
import unicodedata
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

PASTA = Path(__file__).resolve().parent
RAIZ = PASTA.parent
HTML = PASTA / "painel.html"
PORTA_PADRAO = 8787
DONO = "1358662817"

CASAS_MAPA = {
    "99": "99play",
    "99play": "99play",
    "velvet": "Velvetspin",
    "velvetspin": "Velvetspin",
    "velbet": "Velvetspin",
    "betaro": "Betaro",
    "betarobet": "Betaro",
    "betou": "Betou",
    "br365": "Br365",
    "trunfo": "Trunfobet",
    "trunfobet": "Trunfobet",
    "trunfopt": "Trunfobet",
    "copawin": "CopaWin",
    "golazo": "Golazo",
    "golazo44": "Golazo",
    "kalshi": "Kalshi",
}

CASAS_ROTULO = {
    "99play": "99play",
    "Velvetspin": "Velvet",
    "Betaro": "Betaro",
    "Betou": "Betou",
    "Br365": "BR365",
    "Trunfobet": "Trunfo",
    "CopaWin": "CopaWin",
    "Golazo": "Golazo",
    "Kalshi": "Kalshi",
}

CASAS_INFO = {
    "Golazo": {"modo": "api_oficial", "cor": "#10b981", "sigla": "GZ", "desc": "API oficial (4casters)"},
    "99play": {"modo": "extensao_local", "cor": "#f59e0b", "sigla": "99", "desc": "Perfil Chrome/Edge (abrir5)"},
    "Betaro": {"modo": "extensao_local", "cor": "#8b5cf6", "sigla": "B", "desc": "Perfil Chrome/Edge (abrir5)"},
    "Betou": {"modo": "extensao_local", "cor": "#f97316", "sigla": "Bt", "desc": "Perfil Chrome/Edge (abrir5)"},
    "Br365": {"modo": "extensao_local", "cor": "#22c55e", "sigla": "365", "desc": "Perfil Chrome/Edge (abrir5)"},
    "Trunfobet": {"modo": "extensao_local", "cor": "#94a3b8", "sigla": "T", "desc": "Perfil Chrome/Edge (abrir5)"},
    "Velvetspin": {"modo": "extensao_local", "cor": "#ec4899", "sigla": "V", "desc": "Perfil Chrome/Edge (abrir5)"},
    "CopaWin": {"modo": "extensao_local", "cor": "#eab308", "sigla": "CW", "desc": "Perfil Chrome/Edge (abrir5)"},
}

# Baseado em track.CONTAS_CASAS e docs/memoria/contas-casas.md (apenas demonstração, sem credenciais)
CONTAS_PADRAO = [
    {
        "id": "erik",
        "nome": "Erik",
        "perfil": "Chrome · Erik",
        "carteira": "Dezembro 50u",
        "casas": {"99play": 50.0, "Betou": 50.0, "Betaro": 50.0, "Br365": 50.0, "Trunfobet": 50.0, "Golazo": 50.0},
    },
    {
        "id": "bianca",
        "nome": "Bianca",
        "perfil": "Chrome · Bianca",
        "carteira": "Dezembro 50u",
        "casas": {"99play": 50.0, "Velvetspin": 50.0, "Betou": 50.0, "Betaro": 50.0, "Br365": 50.0, "Trunfobet": 50.0},
    },
    {
        "id": "debora_nexell",
        "nome": "Débora (nexell)",
        "perfil": "Chrome · nexell",
        "carteira": "Dezembro 50u",
        "casas": {"99play": 50.0, "Velvetspin": 50.0, "Betaro": 50.0, "Br365": 50.0, "Trunfobet": 50.0},
    },
    {
        "id": "debora_pedro",
        "nome": "Débora (pedro)",
        "perfil": "Chrome · pedro",
        "carteira": "Dezembro 50u",
        "casas": {"99play": 50.0, "Velvetspin": 50.0, "Betaro": 50.0, "Trunfobet": 50.0},
    },
    {
        "id": "rafael",
        "nome": "Rafael",
        "perfil": "Edge · Rafael",
        "carteira": "Dezembro 50u",
        "casas": {"99play": 50.0, "Velvetspin": 50.0, "Betaro": 50.0, "Trunfobet": 50.0},
    },
    {
        "id": "perfil_6",
        "nome": "Perfil 6",
        "perfil": "Chrome · Perfil 6",
        "carteira": "Dezembro 50u",
        "casas": {"99play": 50.0, "Velvetspin": 50.0, "Betaro": 50.0, "Trunfobet": 50.0},
    },
]


def ler_contas_track_py(raiz: Path = RAIZ) -> dict[str, tuple[int, float]]:
    """Lê CONTAS_CASAS diretamente de track.py via AST (zero import lateral, zero escrita)."""
    arq = raiz / "track.py"
    if not arq.exists():
        return {}
    try:
        tree = ast.parse(arq.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name) and tgt.id == "CONTAS_CASAS":
                        val = ast.literal_eval(node.value)
                        raw = val.get(DONO) or (next(iter(val.values())) if val else {})
                        return {casa_padrao(k): (int(v[0]), float(v[1])) for k, v in raw.items()}
    except Exception:
        pass
    return {}


def ler_track_readonly(raiz: Path = RAIZ) -> dict:
    """Lê Cúpula Track em modo ESTRITAMENTE somente leitura (cupula_track.db ?mode=ro ou cupula_track.json)."""
    contas_cfg = ler_contas_track_py(raiz)
    info = {
        "fonte": "track.py (limites)" if contas_cfg else "demo",
        "db_conectado": False,
        "contas_casas": {k: {"contas": v[0], "limite": v[1]} for k, v in contas_cfg.items()},
        "bancas": {},
        "total_apostas": 0,
        "pendentes": 0,
        "lido_em": _agora(),
    }
    db_path = raiz / "cupula_track.db"
    json_path = raiz / "cupula_track.json"
    if db_path.exists():
        try:
            con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=3)
            try:
                cur = con.cursor()
                tabs = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
                if "meta" in tabs:
                    row = cur.execute("SELECT valor FROM meta WHERE chave='usuarios'").fetchone()
                    if row:
                        us = (json.loads(row[0]) or {}).get(DONO) or {}
                        info["bancas"] = us.get("bancas") or {}
                if "apostas" in tabs:
                    rows = cur.execute("SELECT dados FROM apostas").fetchall()
                    info["total_apostas"] = len(rows)
                    info["pendentes"] = sum(
                        1 for (d,) in rows
                        if (obj := json.loads(d)) and obj.get("usuario") == DONO
                        and not obj.get("excluida") and obj.get("status") == "pendente"
                    )
                info["fonte"] = "cupula_track.db (somente leitura)"
                info["db_conectado"] = True
            finally:
                con.close()
        except Exception as ex:
            info["erro"] = str(ex)
    elif json_path.exists():
        try:
            dados = json.loads(json_path.read_text(encoding="utf-8"))
            us = (dados.get("usuarios") or {}).get(DONO) or {}
            apostas = (dados.get("apostas") or {}).values()
            info["bancas"] = us.get("bancas") or {}
            info["total_apostas"] = len(dados.get("apostas") or {})
            info["pendentes"] = sum(
                1 for b in apostas if b.get("usuario") == DONO and not b.get("excluida") and b.get("status") == "pendente"
            )
            info["fonte"] = "cupula_track.json (somente leitura)"
            info["db_conectado"] = True
        except Exception as ex:
            info["erro"] = str(ex)
    return info

STATS_NORM = {
    "rebotes": "REB",
    "rebote": "REB",
    "reb": "REB",
    "pontos": "PTS",
    "ponto": "PTS",
    "pts": "PTS",
    "assistencias": "AST",
    "assistencia": "AST",
    "ast": "AST",
    "triplos": "3PM",
    "3pt": "3PM",
    "3pm": "3PM",
    "roubos": "STL",
    "tocos": "BLK",
    "pra": "PRA",
}

CENARIOS_DEMO = [
    {
        "id": "flagg_reb",
        "titulo": "Cooper Flagg mais 5,5 Rebotes",
        "jogo": "Dallas Mavericks x Chicago Bulls",
        "esporte": "🏀 NBA",
        "mercado": "Cooper Flagg mais 5,5 Rebotes",
        "odd": 1.50,
        "casas": ["Br365", "Trunfobet"],
        "tipo": "Super Odd",
        "link": "https://br365.io/sports#/event/99887711",
    },
    {
        "id": "jokic_10plus",
        "titulo": "Jokic 10+ Rebotes (1º envio)",
        "jogo": "Denver Nuggets x LA Lakers",
        "esporte": "🏀 NBA",
        "mercado": "Jokic 10+ Rebotes",
        "odd": 1.50,
        "casas": ["Br365", "Trunfobet"],
        "tipo": "Tip",
        "link": "https://trunfopt.com/sports#/event/55443322",
    },
    {
        "id": "jokic_95",
        "titulo": "Nikola Jokic mais 9,5 Rebotes (equivalente!)",
        "jogo": "Denver Nuggets x LA Lakers",
        "esporte": "🏀 NBA",
        "mercado": "Nikola Jokic mais 9,5 Rebotes",
        "odd": 1.50,
        "casas": ["Br365", "Trunfobet"],
        "tipo": "Tip",
        "link": "https://br365.io/sports#/event/55443322",
    },
    {
        "id": "castle_so",
        "titulo": "Super Odd Multi-Casa (todas as contas)",
        "jogo": "San Antonio Spurs x Phoenix Suns",
        "esporte": "🏀 NBA",
        "mercado": "Stephon Castle mais 5,5 Assistências",
        "odd": 1.75,
        "casas": ["99play", "Velvetspin", "Betaro", "Betou", "Trunfobet"],
        "tipo": "Super Odd",
        "link": "https://99play.io/sports#/event/77665544",
    },
]


def _sem_acento(txt: str) -> str:
    t = unicodedata.normalize("NFKD", str(txt or "")).encode("ascii", "ignore").decode("ascii").lower()
    return " ".join(re.findall(r"[a-z0-9.,+/]+", t))


def casa_padrao(nome: str) -> str:
    k = re.sub(r"[^a-z0-9]", "", _sem_acento(nome))
    return CASAS_MAPA.get(k, str(nome or "").strip())


def normalizar_jogo(jogo: str) -> str:
    partes = [p.strip() for p in re.split(r"\s+(?:x|vs\.?|@)\s+", _sem_acento(jogo)) if p.strip()]
    if len(partes) == 2:
        toks = sorted(p.split()[-1] for p in partes)
        return "|".join(toks)
    return _sem_acento(jogo)


def normalizar_mercado(mercado: str) -> str:
    """Normaliza redações equivalentes: 'Jokic 10+ Rebotes' == 'Nikola Jokic mais 9,5 Rebotes'."""
    raw = _sem_acento(mercado).replace(",", ".")
    if re.search(r"\b10/10/10\b|triplo.?duplo|triple.?double", raw):
        nome = raw.split()[0]
        return f"prop:{nome}:TD:over:0.5"
    if re.search(r"\b10/10\b|duplo.?duplo|double.?double", raw):
        nome = raw.split()[0]
        return f"prop:{nome}:DD:over:0.5"

    m_plus = re.search(r"^(.*?)\s+(\d+(?:\.\d+)?)\+\s*([a-z0-9]+)", raw)
    if m_plus:
        pessoa, num_s, st_raw = m_plus.groups()
        stat = STATS_NORM.get(st_raw, st_raw.upper())
        linha = round(float(num_s) - 0.5, 2) if float(num_s).is_integer() else float(num_s)
        ult = pessoa.split()[-1] if pessoa.split() else pessoa
        return f"prop:{ult}:{stat}:over:{linha:g}"

    m_ou = re.search(r"^(.*?)\s+(mais|over|acima|menos|under|abaixo)\s+(?:de\s+)?(\d+(?:\.\d+)?)\s*([a-z0-9]+)", raw)
    if m_ou:
        pessoa, lado_raw, num_s, st_raw = m_ou.groups()
        lado = "over" if lado_raw in ("mais", "over", "acima") else "under"
        stat = STATS_NORM.get(st_raw, st_raw.upper())
        linha = round(float(num_s), 2)
        ult = pessoa.split()[-1] if pessoa.split() else pessoa
        return f"prop:{ult}:{stat}:{lado}:{linha:g}"

    return "raw:" + re.sub(r"\s+", " ", raw).strip()


def chave_selecao(jogo: str, mercado: str) -> str:
    return f"{normalizar_jogo(jogo)}::{normalizar_mercado(mercado)}"


def _rs(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _agora() -> str:
    return datetime.now().strftime("%H:%M")


class DespachanteEstado:
    def __init__(self, contas=None):
        self._lock = threading.Lock()
        self.contas = json.loads(json.dumps(contas or CONTAS_PADRAO))
        self.ativas: dict[str, dict[str, bool]] = {
            c["id"]: {casa: True for casa in c["casas"]} for c in self.contas
        }
        self.atualizado: dict[str, dict[str, str]] = {
            c["id"]: {casa: _agora() for casa in c["casas"]} for c in self.contas
        }
        self.alertas: list[dict] = []
        self.atividade: list[dict] = []
        self.apostadas: dict[tuple[str, str, str], dict] = {}
        self.auto_bilhete = True
        self.modo = "assistida"  # desligada | conferir | assistida
        self.track = ler_track_readonly()
        self._aplicar_limites_track()

    def _aplicar_limites_track(self):
        cfg = self.track.get("contas_casas") or {}
        if not cfg:
            return
        for c in self.contas:
            for casa in list(c["casas"]):
                if casa in cfg:
                    c["casas"][casa] = float(cfg[casa]["limite"])

    def sincronizar_track(self) -> dict:
        with self._lock:
            self.track = ler_track_readonly()
            self._aplicar_limites_track()
            self._log(f"Track sincronizado ({self.track['fonte']})", "ok" if self.track["db_conectado"] else "info")
            return self.track

    def _log(self, texto: str, tipo: str = "info"):
        self.atividade.insert(0, {"quando": _agora(), "texto": texto, "tipo": tipo})
        del self.atividade[80:]

    def resetar(self):
        with self._lock:
            self.alertas.clear()
            self.apostadas.clear()
            self.atividade.clear()
            self._log("Simulação limpa.")

    def criar_slot(self, nome: str, perfil: str, carteira: str = "Dezembro 50u") -> dict:
        nome = str(nome or "").strip()
        if not nome:
            raise ValueError("Informe o nome do slot.")
        sid = re.sub(r"[^a-z0-9_]", "_", _sem_acento(nome)).strip("_") or uuid.uuid4().hex[:6]
        with self._lock:
            if any(c["id"] == sid for c in self.contas):
                sid = f"{sid}_{uuid.uuid4().hex[:4]}"
            slot = {"id": sid, "nome": nome, "perfil": str(perfil or f"Chrome · {nome}").strip(), "carteira": carteira, "casas": {}}
            self.contas.append(slot)
            self.ativas[sid] = {}
            self.atualizado[sid] = {}
            self._log(f"Slot criado: {nome} ({slot['perfil']})", "ok")
            return slot

    def excluir_slot(self, conta_id: str):
        with self._lock:
            antes = len(self.contas)
            self.contas = [c for c in self.contas if c["id"] != conta_id]
            if len(self.contas) == antes:
                raise KeyError("Slot não encontrado.")
            self.ativas.pop(conta_id, None)
            self.atualizado.pop(conta_id, None)
            self._log(f"Slot removido: {conta_id}", "warn")

    def conectar_casa(self, conta_id: str, casa: str, limite: float = 50.0):
        casa = casa_padrao(casa)
        if casa not in CASAS_INFO:
            raise ValueError(f"Casa não suportada: {casa}")
        with self._lock:
            slot = next((c for c in self.contas if c["id"] == conta_id), None)
            if not slot:
                raise KeyError("Slot não encontrado.")
            slot["casas"][casa] = float(limite)
            self.ativas.setdefault(conta_id, {})[casa] = True
            self.atualizado.setdefault(conta_id, {})[casa] = _agora()
            modo = "API oficial" if CASAS_INFO[casa]["modo"] == "api_oficial" else "Extensão local (sem senha)"
            self._log(f"{slot['nome']} · {casa} conectada ({modo}, limite {_rs(float(limite))})", "ok")

    def remover_casa(self, conta_id: str, casa: str):
        casa = casa_padrao(casa)
        with self._lock:
            slot = next((c for c in self.contas if c["id"] == conta_id), None)
            if not slot:
                raise KeyError("Slot não encontrado.")
            slot["casas"].pop(casa, None)
            self.ativas.get(conta_id, {}).pop(casa, None)
            self.atualizado.get(conta_id, {}).pop(casa, None)
            self._log(f"{slot['nome']} · {casa} desconectada", "warn")

    def toggle_casa(self, conta_id: str, casa: str, ativo: bool):
        casa = casa_padrao(casa)
        with self._lock:
            slot = next((c for c in self.contas if c["id"] == conta_id), None)
            if not slot or casa not in slot["casas"]:
                raise KeyError("Casa não encontrada neste slot.")
            self.ativas.setdefault(conta_id, {})[casa] = bool(ativo)
            self.atualizado.setdefault(conta_id, {})[casa] = _agora()
            self._log(f"{slot['nome']} · {casa} {'ligada' if ativo else 'pausada'}")

    def parar_slot(self, conta_id: str):
        with self._lock:
            slot = next((c for c in self.contas if c["id"] == conta_id), None)
            if not slot:
                raise KeyError("Slot não encontrado.")
            for casa in slot["casas"]:
                self.ativas.setdefault(conta_id, {})[casa] = False
                self.atualizado.setdefault(conta_id, {})[casa] = _agora()
            self._log(f"Todas as casas pausadas no slot {slot['nome']}", "warn")

    def criar_alerta(self, payload: dict) -> dict:
        jogo = str(payload.get("jogo") or "").strip()
        mercado = str(payload.get("mercado") or "").strip()
        if not jogo or not mercado:
            raise ValueError("Informe jogo e mercado.")
        odd = float(str(payload.get("odd") or 1.50).replace(",", "."))
        casas = [casa_padrao(c) for c in (payload.get("casas") or []) if str(c).strip()]
        if not casas:
            raise ValueError("Selecione pelo menos uma casa.")
        chave = chave_selecao(jogo, mercado)
        alerta_id = uuid.uuid4().hex[:8]
        agora = _agora()

        with self._lock:
            itens = []
            dups = 0
            for conta in self.contas:
                for casa in casas:
                    if casa not in conta["casas"]:
                        continue
                    if not self.ativas.get(conta["id"], {}).get(casa, True):
                        continue
                    limite = float(conta["casas"][casa])
                    k = (conta["id"], casa, chave)
                    if k in self.apostadas:
                        dups += 1
                        itens.append({
                            "conta_id": conta["id"],
                            "conta": conta["nome"],
                            "perfil": conta["perfil"],
                            "casa": casa,
                            "stake": self.apostadas[k]["stake"],
                            "status": "ja_tinha",
                            "origem_alerta": self.apostadas[k]["alerta_id"],
                        })
                    else:
                        itens.append({
                            "conta_id": conta["id"],
                            "conta": conta["nome"],
                            "perfil": conta["perfil"],
                            "casa": casa,
                            "stake": limite,
                            "status": "pendente",
                        })
            alerta = {
                "id": alerta_id,
                "quando": agora,
                "tipo": str(payload.get("tipo") or "Super Odd"),
                "esporte": str(payload.get("esporte") or "🏀 NBA"),
                "jogo": jogo,
                "mercado": mercado,
                "odd": odd,
                "casas": casas,
                "chave": chave,
                "link": str(payload.get("link") or ""),
                "itens": itens,
            }
            self.alertas.insert(0, alerta)
            self._log(
                f"Alerta: {jogo} · {mercado} @{odd:.2f} ({len(itens)} conta(s)"
                + (f", {dups} duplicata(s) bloqueada(s)" if dups else "") + ")",
                "ok" if itens else "warn",
            )
            return self._serializar_alerta(alerta)

    def atualizar_item(self, alerta_id: str, conta_id: str, casa: str, status: str) -> dict:
        if status not in ("pendente", "no_bilhete", "apostada", "pulada"):
            raise ValueError(f"Status inválido: {status}")
        casa = casa_padrao(casa)
        with self._lock:
            alerta = next((a for a in self.alertas if a["id"] == alerta_id), None)
            if not alerta:
                raise KeyError("Alerta não encontrado.")
            item = next((i for i in alerta["itens"] if i["conta_id"] == conta_id and i["casa"] == casa), None)
            if not item:
                raise KeyError("Combinação conta/casa não encontrada.")
            if item["status"] == "ja_tinha":
                return self._serializar_alerta(alerta)
            item["status"] = status
            k = (conta_id, casa, alerta["chave"])
            if status == "apostada":
                self.apostadas[k] = {
                    "stake": item["stake"],
                    "odd": alerta["odd"],
                    "alerta_id": alerta_id,
                    "quando": _agora(),
                }
                self._log(f"✅ {item['conta']} · {casa} confirmada ({_rs(item['stake'])} @{alerta['odd']:.2f})", "ok")
            elif self.apostadas.get(k, {}).get("alerta_id") == alerta_id:
                self.apostadas.pop(k, None)
            return self._serializar_alerta(alerta)

    def acao_lote(self, alerta_id: str, acao: str) -> dict:
        with self._lock:
            alerta = next((a for a in self.alertas if a["id"] == alerta_id), None)
            if not alerta:
                raise KeyError("Alerta não encontrado.")
            n = 0
            for item in alerta["itens"]:
                if acao == "preparar" and item["status"] == "pendente":
                    item["status"] = "no_bilhete" if self.auto_bilhete else "pendente"
                    n += 1
                elif acao == "confirmar" and item["status"] in ("pendente", "no_bilhete"):
                    item["status"] = "apostada"
                    k = (item["conta_id"], item["casa"], alerta["chave"])
                    self.apostadas[k] = {
                        "stake": item["stake"],
                        "odd": alerta["odd"],
                        "alerta_id": alerta_id,
                        "quando": _agora(),
                    }
                    n += 1
            if n:
                self._log(
                    f"Lote '{acao}' aplicado em {n} aposta(s) de {alerta['jogo']}",
                    "ok" if acao == "confirmar" else "info",
                )
            return self._serializar_alerta(alerta)

    def card_telegram(self, alerta: dict) -> dict:
        por_conta_ok: dict[str, dict] = {}
        por_conta_ja: dict[str, list[str]] = {}
        por_conta_pend: dict[str, list[str]] = {}
        total_rs = 0.0
        total_n = 0
        for item in alerta["itens"]:
            rot = CASAS_ROTULO.get(item["casa"], item["casa"])
            if item["status"] == "apostada":
                b = por_conta_ok.setdefault(item["conta"], {"casas": [], "total": 0.0})
                b["casas"].append(rot)
                b["total"] += float(item["stake"])
                total_rs += float(item["stake"])
                total_n += 1
            elif item["status"] == "ja_tinha":
                por_conta_ja.setdefault(item["conta"], []).append(rot)
            elif item["status"] in ("pendente", "no_bilhete"):
                por_conta_pend.setdefault(item["conta"], []).append(rot)

        linhas = [f"{alerta['esporte']} {alerta['jogo']}", f"🎯 {alerta['mercado']} · @{alerta['odd']:.2f}"]
        ok_linhas = [f"✅ {c} · {' + '.join(v['casas'])} · {_rs(v['total'])}" for c, v in por_conta_ok.items()]
        ja_linhas = [f"☑️ {c} ({' + '.join(v)}): já tinha apostado" for c, v in por_conta_ja.items()]
        pend_linhas = [f"⏳ {c} ({' + '.join(v)}): aguardando confirmação" for c, v in por_conta_pend.items()]
        resumo = (
            f"💰 {_rs(total_rs)} em {total_n} aposta{'s' if total_n != 1 else ''}"
            if total_n else "❌ Nenhuma aposta feita"
        )
        return {
            "cabecalho": linhas,
            "ok": ok_linhas,
            "ja": ja_linhas,
            "pendentes": pend_linhas,
            "resumo": resumo,
            "texto": "\n".join(linhas + [""] + ok_linhas + ja_linhas + pend_linhas + [""] + [resumo]),
        }

    def _serializar_alerta(self, alerta: dict) -> dict:
        return dict(alerta, card=self.card_telegram(alerta))

    def snapshot(self) -> dict:
        with self._lock:
            contas_out = []
            for c in self.contas:
                cid = c["id"]
                contas_out.append({
                    **c,
                    "ativas": self.ativas.get(cid, {}),
                    "atualizado": self.atualizado.get(cid, {}),
                })
            return {
                "modo": self.modo,
                "auto_bilhete": self.auto_bilhete,
                "casas_info": CASAS_INFO,
                "contas": contas_out,
                "cenarios": CENARIOS_DEMO,
                "alertas": [self._serializar_alerta(a) for a in self.alertas],
                "atividade": self.atividade[:40],
                "total_registros": len(self.apostadas),
                "track": self.track,
            }


ESTADO = DespachanteEstado()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def _json(self, obj, status=200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n).decode("utf-8")) if n > 0 else {}

    def do_GET(self):
        p = urlparse(self.path)
        if p.path in ("/", "/index.html"):
            raw = HTML.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if p.path == "/api/estado":
            return self._json(ESTADO.snapshot())
        self._json({"erro": "rota não encontrada"}, 404)

    def do_POST(self):
        p = urlparse(self.path)
        try:
            body = self._body()
            if p.path == "/api/alerta":
                return self._json({"alerta": ESTADO.criar_alerta(body), "estado": ESTADO.snapshot()})
            if p.path == "/api/item":
                alerta = ESTADO.atualizar_item(body["alerta_id"], body["conta_id"], body["casa"], body["status"])
                return self._json({"alerta": alerta, "estado": ESTADO.snapshot()})
            if p.path == "/api/lote":
                alerta = ESTADO.acao_lote(body["alerta_id"], body["acao"])
                return self._json({"alerta": alerta, "estado": ESTADO.snapshot()})
            if p.path == "/api/slot":
                ESTADO.criar_slot(body.get("nome"), body.get("perfil"), body.get("carteira", "Dezembro 50u"))
                return self._json(ESTADO.snapshot())
            if p.path == "/api/slot/excluir":
                ESTADO.excluir_slot(body["conta_id"])
                return self._json(ESTADO.snapshot())
            if p.path == "/api/slot/parar":
                ESTADO.parar_slot(body["conta_id"])
                return self._json(ESTADO.snapshot())
            if p.path == "/api/casa/conectar":
                ESTADO.conectar_casa(body["conta_id"], body["casa"], float(body.get("limite") or 50.0))
                return self._json(ESTADO.snapshot())
            if p.path == "/api/casa/remover":
                ESTADO.remover_casa(body["conta_id"], body["casa"])
                return self._json(ESTADO.snapshot())
            if p.path == "/api/casa/toggle":
                ESTADO.toggle_casa(body["conta_id"], body["casa"], bool(body["ativo"]))
                return self._json(ESTADO.snapshot())
            if p.path == "/api/config":
                if "auto_bilhete" in body:
                    ESTADO.auto_bilhete = bool(body["auto_bilhete"])
                if body.get("modo") in ("desligada", "conferir", "assistida"):
                    ESTADO.modo = body["modo"]
                    ESTADO._log(f"Modo alterado para: {ESTADO.modo}")
                return self._json(ESTADO.snapshot())
            if p.path == "/api/reset":
                ESTADO.resetar()
                return self._json(ESTADO.snapshot())
            if p.path == "/api/track/sincronizar":
                ESTADO.sincronizar_track()
                return self._json(ESTADO.snapshot())
            self._json({"erro": "rota não encontrada"}, 404)
        except (KeyError, ValueError, json.JSONDecodeError) as ex:
            self._json({"erro": str(ex)}, 400)


def iniciar(porta: int = PORTA_PADRAO):
    srv = ThreadingHTTPServer(("127.0.0.1", porta), Handler)
    print(f"Central de Apostas / Despachante (protótipo) rodando em http://127.0.0.1:{porta}")
    print("Ctrl+C para encerrar.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    import sys
    iniciar(int(sys.argv[1]) if len(sys.argv) > 1 else PORTA_PADRAO)
