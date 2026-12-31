"""31/12 (Victor: "acabou o saldo na 99 conta 2: ele não vai saber qual é a conta 2; podia colocar o início do e-mail"): o começo do
e-mail de cada conta (só o pedaço antes do @), lido da própria página da casa já logada. Nunca lê o que se digita nem guarda o e-mail inteiro."""
import asyncio
import re

_FORA = re.compile(r"^(suporte|support|contato|contact|help|ajuda|no-?reply|info|admin|atendimento|marketing|exemplo|example|test|email|seu-?email)\b", re.I)
_RX = re.compile(r"""\\?["']?(?:user[_-]?|customer[_-]?|player[_-]?)?(?:e-?mail(?:[_-]?address)?|user_?name|login)\\?["']?\s*[:=]\s*\\?["']?([\w.+-]{2,64})(?:@|%40)[\w-]+\.[\w.-]+""", re.I)
_URL = re.compile(r"user|profile|account|/me\b|auth|session|customer|player|login|graphql", re.I)

# localStorage/sessionStorage e o miolo dos tokens (JWT) -> lista de textos que falam de e-mail, só dentro da página
JS = """() => { const out = [];
  for (const st of [window.localStorage, window.sessionStorage]) { try { for (let i = 0; i < st.length; i++) { const k = st.key(i), v = String(st.getItem(k) || '');
    if (v.length > 300000) continue;
    if (/@|%40/.test(v)) { const m = (k + '=' + v).match(/.{0,40}(?:e-?mail|user_?name|login).{0,120}/gi); if (m) out.push(...m.slice(0, 5)); }
    for (const j of (v.match(/eyJ[\\w-]+\\.(eyJ[\\w-]+)/g) || []).slice(0, 3)) { try { const t = atob(j.split('.')[1].replace(/-/g, '+').replace(/_/g, '/'));
      const m = t.match(/.{0,10}(?:e-?mail|user_?name|login).{0,120}/i); if (m) out.push(m[0]); } catch (e) {} }
  } } catch (e) {} } return out.slice(0, 20); }"""


def do_texto(txt):
    """'... "email":"joao.silva@x.com" ...' -> 'joao.silva' (no máximo 20 letras), ou None."""
    for m in _RX.finditer(str(txt or "")):
        if not _FORA.match(m.group(1)):
            return m.group(1).strip(".")[:20] or None
    return None


def escutar(ctx, achado):
    """respostas da casa enquanto a página abre ("quem sou eu"): anota em achado["mail"]."""
    async def ver(r):
        try:
            if achado.get("mail") or not _URL.search(r.url) or "json" not in (r.headers.get("content-type") or ""):
                return
            t = await asyncio.wait_for(r.text(), 10)
            if len(t) < 300000 and (m := do_texto(t)) and not achado.get("mail"):
                achado["mail"] = m
        except Exception:
            pass
    ctx.on("response", ver)


async def da_pagina(page, achado=None):
    if (achado or {}).get("mail"):
        return achado["mail"]
    try:
        for t in await asyncio.wait_for(page.evaluate(JS), 8):
            if m := do_texto(t):
                return m
    except Exception:
        pass
    return None


def limpo(txt):
    """nome que o cliente escreveu no painel (se colar o e-mail inteiro, fica só o começo)."""
    return re.sub(r"[<>&\"'\n\r]", "", str(txt or "")).split("@")[0].strip()[:20]


def nome_conta(padrao, base, r, varias):
    """padrao = "99play · conta 2"; r = linha da tabela casas -> "99play · joao.silva" (só quando o cliente tem mais de uma conta nela)."""
    ap = (r or {}).get("apelido_meu") or (r or {}).get("apelido")
    return f"{base} · {ap}" if ap and varias else padrao
