"""02/01/2027 (Erik: Thunderpick no painel + robô próprio): a mesma tip não pode ir nos dois. Nada de rede nem de casa de verdade.
Uso: python testes/clientes_outro_robo.py"""
import ast, json, re, sys, tempfile, time, types
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp())
sys.path[:0] = [str(RAIZ / "clientes"), str(RAIZ / "robo")]
import outro_robo as OR

CFG = types.SimpleNamespace(TRACK_USUARIO="77")
sys.modules["config"] = CFG
import dupla
OR.ROBO = OR.CUPULA = TMP
dupla.ARQ = TMP / "cupula_track.json"


def pega(arq, quer, ns):
    arv = ast.parse((RAIZ / arq).read_text(encoding="utf-8"))
    arv.body = [n for n in arv.body if getattr(n, "name", None) in quer or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) in quer)]
    exec(compile(arv, arq, "exec"), ns)
    return ns


MODO = {"cocobet": "real", "botaficha": "real"}
BF = types.SimpleNamespace(selecoes=lambda u: [("1", "2")])
CP = pega("robo/coco_ponte.py", {"_num", "unidades", "_unid_canal", "u_da_alt", "ler", "_total_aporte", "NOME_CASA", "CASAS_PRINCIPAIS"}, {"re": re, "BF": BF, "CB": BF})
CP = types.SimpleNamespace(**{k: CP[k] for k in ("ler", "unidades", "_total_aporte")}, modo=lambda c="cocobet": MODO[c], config=CFG)
NADA = types.SimpleNamespace(ler=lambda t: None, modo=lambda: "real")
GIRINO, AGUAS = -1003939908146, -1002455542600
DB_TEM = []
NS = pega("clientes/robo_cli.py", {"decidir", "_chave_linha", "CANAL_TIPSTER", "PECA_MIN", "unidade_de"}, {
    "re": re, "OR": OR, "CP": CP, "TG": types.SimpleNamespace(quem=lambda c: {"id": 77 if c == 1 else 5}),
    "MP": types.SimpleNamespace(ativo=lambda c: True), "clones_com": lambda c, x: [], "_filtrar": lambda cf, c: (c, None, None),
    "A": types.SimpleNamespace(base=lambda k: k, NOME={"thunderpick": "Thunderpick"}, OP=NADA, BP=NADA, WP=NADA, RP=NADA),
    "ja_tem": lambda *a, **k: False, "em_duvida": lambda *a: False, "ja_tem_boost": lambda *a: False, "no_stop": lambda c: False,
    "ja_apostado": lambda *a: 0, "valores_contas": lambda cli, casa, v, lim: {casa: v}, "_lim_tip": lambda t: None, "contas_de": lambda *a: ["thunderpick"],
    "rodizio": lambda c, x: x, "nas_clones": lambda c, k, t, tk: t, "sem_limite_dia": lambda c: True})
CFC = {"unidade": 50, "teto": 200, "lim_dia": 1000, "alt_fora": True}


def cli(i):
    return {"id": i, "cfg": CFC, "casas_ok": ["thunderpick"], "casas_off": []}


def post(casa="Thunderpick", jogo="Pistons x Magic", pick="Magic vence", alts=""):
    return f"🏠 {casa}\n🆚 {jogo}\n🏀 Basquete\n📌 {pick}\n🏷 1.90\n🛑 1,20%\n💰 US$2 (R$12,00)\n{alts}Odd justa: 1.80\n"


def track(*aps):
    ag = datetime.now(timezone.utc)
    (TMP / "cupula_track.json").write_text(json.dumps({"apostas": {str(n): {"usuario": u, "jogo": j, "aposta": p, "valor": v, "status": "pendente", "casa": "Ivibet",
                                           "criada": (ag - timedelta(hours=h)).isoformat()} for n, (u, j, p, v, h) in enumerate(aps)}}), encoding="utf-8")


def prepara(canais=(AGUAS, GIRINO), vivo=True):
    (TMP / "coco_ponte.py").write_text("CANAIS = {" + ", ".join(f'{c}: "x"' for c in canais) + "}\n")
    (TMP / "robo_saude.json").write_text(json.dumps({"t": time.time() - (0 if vivo else 900)}))


def roda(i, texto, tk="girino", jogo="Pistons x Magic", pick="Magic vence", **k):
    return NS["decidir"](cli(i), [("thunderpick", {"jogo": jogo, "pick": pick, "odd": 1.9, "u": 1.2, "_texto": texto, **k})], {"casa": "thunderpick"}, tk)


N = [0, 0]


def ver(nome, certo, extra=""):
    N[0] += 1; N[1] += not certo
    print("ok  " if certo else "ERRO", nome, "" if certo else extra)


ALTB = "ALTS: BotaFicha\n"
prepara(); track()
r = roda(1, post()); ver("só Thunderpick: aposta", r[0] == "fila" and r[1] == 60, r)
r = roda(1, post(alts=ALTB)); ver("com ALT Bota Ficha: fica para o outro robô", r[0] == "repetida" and "Bota Ficha" in r[3], r)
r = roda(1, post(alts=ALTB), aporte=True); ver("aporte que o outro robô pega: não vai", r[0] == "repetida", r)
r = roda(1, post("Captainsbet", alts=ALTB), tk="aguas"); ver("Águas (ALT): fica para o outro robô", r[0] == "repetida", r)
r = roda(5, post(alts=ALTB)); ver("outro cliente: nada muda", r[0] == "fila" and r[1] == 60, r)
MODO["botaficha"] = "teste"; r = roda(1, post(alts=ALTB)); ver("Bota Ficha em teste lá: aposta aqui", r[0] == "fila", r); MODO["botaficha"] = "real"
prepara(canais=(AGUAS,)); r = roda(1, post(alts=ALTB)); ver("Girino desligado lá: aposta aqui", r[0] == "fila", r)
prepara(vivo=False); r = roda(1, post(alts=ALTB)); ver("outro robô fora do ar: aposta aqui", r[0] == "fila", r)
prepara()
track(("77", "Pistons x Magic", "Magic vence", "R$ 60,00", 3)); r = roda(1, post()); ver("já está no Track: não repete", r[0] == "repetida", r)
r = roda(5, post()); ver("Track do Erik não trava outro cliente", r[0] == "fila", r)
r = roda(1, post(), aporte=True); ver("aporte segue a regra dele", r[0] == "fila", r)
track(("77", "Pistons x Magic", "Magic vence", 25, 3)); r = roda(1, post()); ver("tinha só R$ 25: completa R$ 35", r[0] == "fila" and r[1] == 35 and "25" in r[4]["nota"], r)
track(("5", "Pistons x Magic", "Magic vence", 60, 3)); r = roda(1, post()); ver("aposta de outra pessoa não conta", r[0] == "fila" and r[1] == 60, r)
track(("77", "Pistons x Magic", "Magic vence", 60, 60)); r = roda(1, post()); ver("aposta de 60 h atrás não conta", r[0] == "fila", r)
J = "Birmingham x Portsmouth"
track(("77", J, "Ambas marcam: Sim", 56, 1)); r = roda(1, post(), jogo=J, pick="Ambas marcam: Sim"); ver("ambas marcam igual: não repete", r[0] == "repetida", r)
track(("77", J, "Mais de 2,5 gols", 60, 1)); r = roda(1, post(), jogo=J, pick="Mais de 3,5 gols"); ver("outra linha do mesmo lado: não vai", r[0] == "repetida", r)
r = roda(1, post(), jogo=J, pick="Menos de 2,5 gols"); ver("lado contrário não é repetida", r[0] == "fila", r)
r = roda(1, post(), jogo=J + " / Leeds x Everton", pick="Mais de 2,5 gols / Leeds vence"); ver("múltipla com um jogo em comum: vai", r[0] == "fila", r)
(TMP / "cupula_track.json").write_text("{quebrado"); r = roda(1, post()); ver("Track ilegível: não trava o robô", r[0] == "fila", r)
track(("77", "Pistons x Magic", "Magic vence", 60, 3)); r = roda(1, post(), _so={"casa": "x"}); ver("superodd segue a regra dela", r[0] == "fila", r)
print(f"{N[0] - N[1]} de {N[0]} passaram"); sys.exit(bool(N[1]))
