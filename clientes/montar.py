"""Monta web/index.html = CSS e logos do protótipo (docs/design/painel_cliente) + web_corpo.html + web_app.js."""
import json, os, re
PROTO = r"C:/Users/PC/OneDrive/Documentos/Bot Nomade/docs/design/painel_cliente/index.html"
proto = open(PROTO, encoding="utf-8").read()
css = proto[proto.index("<style>"):proto.index("</style>") + 8]
css = css.replace("</style>", ".falso{min-height:44px;border-radius:10px;background:var(--card2);display:flex;align-items:center;padding:0 12px;color:var(--texto)}\n"
      "input[type=text],input[type=password],input[type=date],input[type=tel]{font:16px Inter;padding:11px 12px;border-radius:10px;border:1px solid var(--borda);background:var(--painel);color:var(--texto);min-height:44px}\n"
      "button[disabled]{opacity:.6;cursor:default}\n</style>")
css = css.replace('"Plus Jakarta Sans"', '"Bricolage Grotesque"').replace("Inter", "Manrope")
css = css.replace("</style>", open("tema.css", encoding="utf-8").read() + "\n</style>")   # 29/12: mesmo visual da página de venda
L = json.loads(re.search(r"const LOGOS=(\{.*?\});", proto, re.S).group(1))
FAV = open(__import__('os').path.join(__import__('os').path.dirname(__file__), 'favicon.txt')).read().strip()
import base64   # 29/12 (dono: "bota os emojis"): logos que faltavam no protótipo
_LG = r"C:/Users/PC/OneDrive/Documentos/Bot Nomade/docs/design/cupula-auto/logos/"
for _n, _f in (("BR365", "br365.webp"), ("99play", "99play.webp"), ("Velvet", "velvet.webp"), ("Betaro", "betaro.webp"), ("Trunfo", "trunfo.webp"), ("Jogou", "jogou.webp")):
    L.setdefault(_n, base64.b64encode(open(_LG + _f, "rb").read()).decode())
corpo = open("web_corpo.html", encoding="utf-8").read()
js = open("web_app.js", encoding="utf-8").read()
html = f'''<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cúpula Auto</title>
<link rel="icon" type="image/png" href="data:image/png;base64,{FAV}">
<meta name="robots" content="noindex">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,600;12..96,700;12..96,800&family=Manrope:wght@400;500;600;700;800&family=Geist+Mono:wght@400;500;600&display=swap" rel="stylesheet">
{css}
</head>
<body>
{corpo}
<script>const LOGOS={json.dumps(L)};</script>
<script>
{js}
</script>
</body>
</html>
'''
os.makedirs("web", exist_ok=True)
open("web/index.html", "w", encoding="utf-8").write(html)
print("web/index.html", len(html))

# 29/12 (dono: "faz a página de venda com os 3 planos"): web/assinar.html = mesmo CSS e logos + venda_corpo.html + venda_app.js
extra = """<style>
main.v{max-width:1080px;margin:0 auto;padding:22px max(4vw,16px) 60px;display:grid;gap:44px}
.hero{padding:34px 0 6px;display:grid;gap:16px;max-width:760px}
.hero h1{font-size:clamp(30px,5vw,48px)}
.lead{font-size:18px;max-width:640px}
.selo{display:inline-block;width:max-content;padding:5px 12px;border-radius:999px;background:var(--fverde);color:var(--verde);font-weight:600;font-size:14px}
.cta{display:flex;gap:10px;flex-wrap:wrap}
.cta .b,.quem .b{display:inline-flex;align-items:center;justify-content:center;text-decoration:none}
.grade3{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:14px}
.grade2{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}
.grade3 .card{display:grid;gap:8px;align-content:start}
.n{width:32px;height:32px;border-radius:9px;display:grid;place-items:center;background:var(--fverde);color:var(--verde);font:800 16px "Plus Jakarta Sans"}
.item{display:flex;gap:12px;font-size:22px;align-items:flex-start;padding:14px;border:1px solid var(--borda);border-radius:14px;background:var(--card)}
.item b{font-size:16px}.item p{font-size:14px}
.logos{display:flex;flex-wrap:wrap;gap:10px}
.lg2{display:flex;align-items:center;gap:8px;padding:8px 12px;border:1px solid var(--borda);border-radius:12px;background:var(--card);font-weight:600;font-size:14px}
.lg2 img{width:26px;height:26px;border-radius:7px}
.plano{gap:12px!important;position:relative}
.plano ul{margin:0;padding-left:18px;display:grid;gap:6px;color:var(--suave);font-size:15px;flex:1}
.plano .b{margin-top:6px;width:100%}
.preco{font:800 34px "Plus Jakarta Sans"}.preco small{font:500 15px Inter;color:var(--suave)}
.destaque{border:2px solid var(--verde)!important}
.destaque .tag{position:absolute;top:14px;right:14px}
details.card{margin-bottom:8px;cursor:pointer}details summary{font-weight:600}details p{margin-top:8px}
.rod{font-size:13px;text-align:center}
.fundo{position:fixed;inset:0;background:rgba(0,0,0,.55);display:grid;place-items:center;padding:16px;z-index:20}
.fundo[hidden]{display:none}
.modal{width:min(440px,100%);display:grid;gap:10px}
.modal label{display:grid;gap:6px;font-weight:600;font-size:14px}
.modal label.ok{display:flex;gap:8px;align-items:center;font-weight:500}
.erro{color:var(--vermelho);font-size:14px}
</style>"""
v_corpo = open("venda_corpo.html", encoding="utf-8").read()
v_js = open("venda_app.js", encoding="utf-8").read()
v_css = open("venda.css", encoding="utf-8").read()
# 29/12 (dono: "criar um visual totalmente do zero"): página de venda com CSS próprio (desenho em docs/design/cupula-auto)
venda = f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cúpula Auto · robô que aposta as tips dos seus grupos</title>
<link rel="icon" type="image/png" href="data:image/png;base64,{FAV}">
<meta name="description" content="O robô lê as tips dos grupos e aposta nas suas casas com a sua unidade. Modo teste, limites e avisos no Telegram.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,600;12..96,700;12..96,800&family=Manrope:wght@400;500;600;700;800&family=Geist+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<style>{v_css}</style></head>
<body>
{v_corpo}
<script>const LOGOS={json.dumps(L)};</script>
<script>
{v_js}
</script>
</body>
</html>
"""
open("web/assinar.html", "w", encoding="utf-8", newline="\n").write(venda)
print("web/assinar.html", len(venda))
