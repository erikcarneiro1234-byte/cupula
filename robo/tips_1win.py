"""29/12 (dono: "pode pegar as bets da 1win do padovan e do lemos também! unidade de 100").

Lê as tips do Padovan All Sports e do Lemos que a Cúpula registrou (cupula_tips.json, só leitura) com casa 1win. Para cada tip
NOVA (até 20 min): acha o link do cupom (?sharebet=) — no texto (Lemos) ou nos links escondidos da mensagem no grupo da Cúpula
("🔗 1wiksm", Padovan) — e manda pelo caminho da 1win do Águas/Caçador (onewin_ponte._tratar): abre o cupom compartilhado,
confere a odd (>= odd da tip -2% e >= 1,60), stake = u da tip x R$100, trava de duplicada, Track com o tipster da tip.
Sem link de cupom = avisa e NÃO aposta. Modo próprio (tips_1win_modo.txt), começa em TESTE; o DONO liga com /p1win real."""
import asyncio
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import config
import onewin_ponte as OW

PASTA = Path(__file__).resolve().parent
TIPS = Path("/opt/cupula/cupula_tips.json")
ESTADO = PASTA / "tips_1win_estado.json"
ARQ_MODO = PASTA / "tips_1win_modo.txt"
TIPSTERS = {"Padovan All Sports": "Padovan All Sports", "Lemos": "Lemos"}
UNIDADE = 50.0   # 29/12 (dono: "padronizar tudo em 50"); era 100
FRESCA = 20 * 60
GRUPO = config.GRUPOS[0]   # grupo da Cúpula (as tips chegam lá encaminhadas)


def modo():
    try:
        m = ARQ_MODO.read_text(encoding="utf-8").strip()
        return m if m in ("real", "teste") else "teste"
    except Exception:
        return "teste"


def trocar_modo(m):
    ARQ_MODO.write_text(m, encoding="utf-8")


def _estado():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:
        return None


def _gravar(e):
    ESTADO.write_text(json.dumps(e), encoding="utf-8")


def _tips():
    try:
        return json.loads(TIPS.read_text(encoding="utf-8")).get("tips") or {}
    except Exception:
        return {}


def _pick(t):
    """1ª linha da tip sem o emoji: "Lincoln City FC total, Abaixo De 2.5 cartões amarelos"."""
    tx = str(t.get("texto") or "")
    tx = re.split(r"\s(?:Futebol|Basquete|Tênis|Hóquei|Vôlei)\s·|💰|🔗", tx)[0]
    # 29/12 (dono: "olha o jeito que ta vindo o texto kkk"): a tip do Lemos vem com o link e a leitura do print
    # ("... 1u https://1win.com/betting?sharebet=X ODD_BOTAO 2.27 | e Simples 2.27 | ...") -> corta no link e tira a unidade
    tx = re.split(r"\s*https?://|\s*ODD_BOTAO\b|\s*\|", tx)[0]
    tx = re.sub(r"\s+\d+(?:[.,]\d+)?\s*u\s*$", "", tx.strip())
    return re.sub(r"^[^\wÀ-ú]+", "", tx).strip()[:150] or "?"


async def _links_msg(bot, mid):
    """URLs da mensagem no grupo da Cúpula (texto, links escondidos e botões)."""
    try:
        m = await bot.client.get_messages(GRUPO, ids=int(mid))
    except Exception as e:
        print("tips_1win get_messages:", repr(e)[:150])
        return []
    if not m:
        return []
    us = re.findall(r"https?://\S+", m.message or "")
    for ent, _txt in (m.get_entities_text() or []):
        u = getattr(ent, "url", None)
        if u:
            us.append(u)
    for linha in (getattr(m.reply_markup, "rows", None) or []):
        for b in linha.buttons:
            if getattr(b, "url", None):
                us.append(b.url)
    return us


async def tratar(bot, k, t, so_teste=False):
    nome = TIPSTERS[k.split(":")[0]]
    mid = str(t.get("msg_id") or k.split(":")[-1]).split("#")[0]
    jogo = " x ".join(t.get("times") or []) or "?"
    pick = _pick(t)
    link_post = f"https://t.me/c/{str(GRUPO)[4:]}/{mid}"
    us = re.findall(r"https?://\S+", str(t.get("texto") or "")) + await _links_msg(bot, mid)
    # 29/12: "https://1wiksm.life/betting?p=w3gq&sharebet=7shHUv8d" (Padovan) / "https://1win.com/betting?sharebet=r50jNy73"
    # (Lemos): só o código do cupom importa -> https://1win.com/betting/?sharebet=X (formato que a casas/onewin abre)
    sbs = [re.search(r"sharebet=([\w-]+)", u) for u in us if re.search(r"1\w*\.\w+/(?:\w{2}/)?betting", u)]
    ls = list(dict.fromkeys(f"https://1win.com/betting/?sharebet={m.group(1)}" for m in sbs if m))
    n = int(k.split("#")[1]) if "#" in k and k.split("#")[1].isdigit() else 1   # "#M" (múltipla) = o 1º link   # ESCADA #1/#2: um cupom por parte
    link = ls[n - 1] if len(ls) >= n else (ls[0] if len(ls) == 1 and n == 1 else None)
    if not link:
        return await bot.avisar(f"🏠 <b>1win</b> · tip do {nome}\n🆚 {jogo}\n📌 {pick}\n🔗 {link_post}\n"
                                "❌ não achei o link do cupom da 1win (sharebet) na tip — NÃO apostei", html=True)
    try:
        u = float(t.get("unidades") or 0)
        odd = float(t.get("odd") or 0)
    except (TypeError, ValueError):
        u, odd = 0, 0
    m_n = re.search(r"M[ÚU]LTIPLA de (\d+)", str(t.get("texto") or ""), re.I)
    n_sel = int(m_n.group(1)) if m_n else (2 if k.endswith("#M") else 1)
    pernas = t.get("pernas") or []
    if t.get("tipo") == "combo" and len(pernas) > 1 and not m_n:   # 29/12 (Lemos "Quadra Cards" @24,73): múltipla pelas pernas
        n_sel = len(pernas)
        def _perna(p):
            q = "cartões" if p.get("tipo") == "cartoes" else (p.get("tipo") or "")
            lado = {"over": "mais de", "under": "menos de"}.get(p.get("lado"), p.get("lado") or "")
            return f"{p.get('time') or 'total'} {lado} {p.get('linha'):g} {q}".strip() if p.get("linha") is not None else str(p.get("selecao") or q)
        jogo = " / ".join(" x ".join(p.get("times") or []) for p in pernas)
        pick = " / ".join(_perna(p) for p in pernas)
    if n_sel > 1:   # "1️⃣ Southampton x West Ham United • Southampton total, Acima De 1.5 2️⃣ Birmingham x Cardiff City • ..."
        ps = re.findall(r"\d\ufe0f?\u20e3\s*(.+?)\s*•\s*(.+?)(?=\s*\d\ufe0f?\u20e3|\s*💰|$)", str(t.get("texto") or ""))
        if len(ps) == n_sel:
            jogo, pick = " / ".join(j for j, _ in ps), " / ".join(x for _, x in ps)
    tt = {"n_sel": n_sel, "link": link, "odd": odd or None, "justa": None, "u": u, "jogo": jogo, "pick": pick, "aporte": False,
          "sb": OW._link_1win(link), "nome": nome, "un": UNIDADE, "modo": "teste" if so_teste else modo(), "link_post": link_post,
          # 29/12 (dono: "começa a dar LIKE nas tips do lemos e do padovan que voce pegar as bets (dentro da cupula)"):
          # curte o post da tip no grupo; a aposta do Track fica ligada à tip (o 👍 não cria outra)
          "tip_cupula": k.split("#")[0] if "#M" in k else k}
    await OW.tratar(bot, k, GRUPO, {"id": mid, "texto": t.get("texto") or ""}, tt)


async def laco(bot):
    await asyncio.sleep(45)
    while True:
        try:
            e = _estado()
            ts = {k: t for k, t in _tips().items() if k.split(":")[0] in TIPSTERS
                  and re.search(r"1\s*win", str(t.get("casa") or ""), re.I)}
            if e is None:   # 1ª vez: as que já existem não são novas
                _gravar({"vistas": sorted(ts)})
            else:
                vistas = set(e.get("vistas") or [])
                agora = datetime.now(timezone.utc)
                for k, t in sorted(ts.items()):
                    if k in vistas:
                        continue
                    vistas.add(k)
                    _gravar({"vistas": sorted(vistas)[-5000:]})   # antes de apostar: nunca tenta duas vezes
                    try:
                        rec = datetime.fromisoformat(str(t.get("recebida")).replace("Z", "+00:00"))
                    except Exception:
                        rec = agora
                    if t.get("repetida_de") and (agora - rec).total_seconds() <= FRESCA:
                        try:   # 29/12 (dono: "verifique sempre se nao é repetida"): registra por que não apostou
                            with open(Path(__file__).resolve().parent / "ev_log.txt", "a", encoding="utf-8") as f:
                                f.write(f"{time.strftime('%d/%m %H:%M')} | 1WIN | {k} | {' x '.join(t.get('times') or [])} | "
                                        f"odd {t.get('odd')} | 🔁 repetida de {', '.join(t['repetida_de'])} — NÃO repeti\n")
                        except Exception:
                            pass
                    if (agora - rec).total_seconds() > FRESCA or t.get("repetida_de") or t.get("status") not in (None, "aberta"):
                        continue
                    if not bot.ligado:
                        continue
                    try:
                        await tratar(bot, k, t)
                    except Exception as ex:
                        await bot.avisar(f"❌ 🏠 1win · {k}: erro {ex!r}"[:300])
        except Exception as ex:
            print("tips_1win:", repr(ex))
        await asyncio.sleep(15)


async def teste(bot, k):
    """gancho coco_checar.json {"p1win_teste": "Padovan All Sports:53248"}: monta o cupom e LIMPA (sempre TESTE, nunca aposta)."""
    t = _tips().get(k)
    if not t:
        return {"erro": "tip não encontrada"}
    await tratar(bot, k, t, so_teste=True)
    return {"ok": True, "links": await _links_msg(bot, str(t.get("msg_id") or k.split(":")[-1]).split("#")[0])}
