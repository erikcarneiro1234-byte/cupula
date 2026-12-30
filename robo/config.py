# =====================================================================
#  CONFIGURAÇÃO DO BOT DE SUPER ODDS — edite só este arquivo
# =====================================================================

# --- MODO -------------------------------------------------------------
# "teste"  -> acha a super odd, adiciona ao bilhete, confere, e NÃO aposta
# "real"   -> aposta de verdade
MODO = "teste"

# Mostrar a janela do navegador? (True no começo, para acompanhar; False depois)
MOSTRAR_NAVEGADOR = False   # 21/12 (dono): tudo em segundo plano, sem abrir janela (o login.py continua com janela)

# --- STAKE ------------------------------------------------------------
# Valor apostado = o MENOR entre STAKE e o "Limite R$" da mensagem.
STAKE = 50.0   # 29/12 (dono: "padronizar tudo em 50")
# Trava de segurança: nunca aposta acima disso, aconteça o que acontecer.
STAKE_TETO = 500.0
# Na fase de teste real (apostas pequenas), coloque por ex. 1.0. None = desligado.
STAKE_FORCADA = None

# --- CONTAS ----------------------------------------------------------
# Uma linha por conta (cada uma tem o próprio navegador e login).
#   nome  : sem espaço nem acento (ex.: "joao", "cliente_ana")
#   casas : "todas" ou lista, ex.: ["99play", "betou"]
#   stake : opcional — valor por super odd só desta conta (senão usa STAKE)
#   modo  : opcional — "teste" para testar só esta conta
#   ativa : False para desligar a conta sem apagar
# "track": qual conta do Cúpula Track é a deste navegador em cada casa (id da conta lá).
CONTAS = [
    {"nome": "principal", "track": {"99play": "a64632", "velvetspin": "8e8c87", "betaro": "ac0f0e",
                                    "betou": "14be64", "br365": "3d14e8", "trunfobet": "8abae4"}},   # as contas com estrela no Track
    {"nome": "bianca", "track": {"99play": "d9793a", "betaro": "acf3ff", "betou": "2319a9", "trunfobet": "22136c"}},
    {"nome": "debora", "track": {"velvetspin": "75c964", "betou": "ac131e", "trunfobet": "a11fbe"}},
    {"nome": "pedro", "track": {"99play": "0a3f8e", "velvetspin": "eaae00", "betaro": "d65e3d",
                                "betou": "14be64", "br365": "54489c", "trunfobet": "23bde4"}},
    {"nome": "rafael", "track": {"99play": "90539c", "velvetspin": "24683f", "betaro": "d2601a",
                                 "betou": "880044", "br365": "f36159", "trunfobet": "2c65d7"}},
    {"nome": "viviane", "track": {"99play": "ef830f", "velvetspin": "f6f2bc"}},   # 22/12 Velvet da Viviane
]
for _c in CONTAS:
    _c["casas"] = list(_c["track"])

# --- CÚPULA TRACK -----------------------------------------------------
# Quantas contas por superodd = "Vale X%" do post x UNIDADE, em contas cheias de POR_CONTA, menos o que já foi pego
# da mesma aposta (no Track, em qualquer casa). Nunca passa da %.
UNIDADE = 50.0   # 23/12 (dono: "a unidade agora é 50")
POR_CONTA = 50.0
TRACK_USUARIO = "1358662817"
TRACK_SERVIDOR = "ubuntu@163.176.75.30" if __import__("os").name == "nt" else "ubuntu@127.0.0.1"   # 22/12: no servidor, fala com ele mesmo

# --- LIMITES DIÁRIOS (por casa) --------------------------------------
MAX_APOSTAS_DIA = 30
MAX_VALOR_DIA = 2000.0

# --- FILTROS ----------------------------------------------------------
# Só aposta se a odd turbinada for maior que a "Justa" da mensagem por pelo menos isso (0.01 = 1%).
# Coloque None para não checar.
MARGEM_MIN_SOBRE_JUSTA = 0.0
# Diferença máxima aceita entre a odd da mensagem e a do site (super odd não muda; 0.005 cobre arredondamento)
TOLERANCIA_ODD = 0.005

# --- TELEGRAM ---------------------------------------------------------
# Grupos/canais onde chegam as super odds. Use o ID numérico (rode listar_grupos.py para ver).
# Ex.: GRUPOS = [-1001234567890, -1009876543210]
GRUPOS = [-1004331145790]   # grupo das super odds (você precisa ser membro)

# Só aceita mensagens destes remetentes (o bot que manda as super odds).
# Pode usar o @ do bot (ex.: "bot_capuia") ou o ID numérico. Lista vazia = aceita qualquer um do grupo.
REMETENTES = ["CupulaTips_Bot", 9055337908]

# Ao ligar o bot, processar as últimas N super odds de cada grupo (0 = não).
# Também dá para pedir a qualquer momento mandando "/ultimas 15" nas Mensagens Salvas.
PROCESSAR_ULTIMAS_AO_INICIAR = 0

# Avisos e comandos (/parar, /iniciar, /status) ficam nas suas "Mensagens Salvas".
CHAT_AVISOS = "me"

# --- CASAS ------------------------------------------------------------
# Nome exatamente como aparece na 1ª linha da mensagem ("Super Odd · 99play"), em minúsculas.
CASAS = {
    "99play":     {"url_base": "https://99play.io/sports",      "ativa": True},
    "velvetspin": {"url_base": "https://velvetspin.fun/sports", "ativa": True},
    "betou":      {"url_base": "https://betou.fun/sports",      "ativa": True},
    "betaro":     {"url_base": "https://betarobet.com/sports",  "ativa": True},
    "trunfobet":  {"url_base": "https://trunfopt.com/sports",   "ativa": False},   # 23/12 (dono): DESATIVADA, não usar mais a casa
    # BR365 começa em teste: quando vier 🧪 certinho, apague o "modo": "teste"
    "br365":      {"url_base": "https://br365.io/sports",       "ativa": True},
}

# Tempo máximo (segundos) esperando cada etapa no site
TIMEOUT_PAGINA = 20
TIMEOUT_CONFIRMACAO = 20


# ---- 21/12: aba "Apostas EV+" do AutoTracker (só conta principal; filtros = os da conta dele no site) ----
EV_LIGADO = True
EV_MODO = "teste"      # "teste" = monta o bilhete e NÃO aposta; o dono troca para "real" quando quiser
EV_UNIDADE = 50.0      # 1u = 1% = R$50
