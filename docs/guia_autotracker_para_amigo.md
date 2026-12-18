# Robô AutoTracker → Golazo: como a gente montou

Guia para montar um robô que lê as oportunidades do AutoTracker com a sua própria conta. Não tem nenhuma senha nem
endereço nosso aqui: cada um usa a sua conta, o seu servidor e a sua senha.

---

## 1. Achar a API (F12)

1. Entre no **autotracker.app.br** logado, na tela de **Oportunidades**.
2. Aperte **F12**, vá na aba **Network (Rede)** e marque o filtro **Fetch/XHR**.
3. Recarregue a página (F5). Na lista aparece uma chamada chamada **`oportunidades`**. Clique nela:
   - **URL:** `https://api.autotracker.app.br/oportunidades`
   - **Cabeçalho que importa:** `authorization: Bearer eyJ...` → esse `eyJ...` é o **token** (um JWT).
   - A resposta é um JSON grande (uns 20 MB, ~5 mil itens): `{"versao", "gerado", "itens": [...]}`.

Outras rotas que aparecem no mesmo lugar:
- `GET /oportunidades/superodds` → superodds (odds turbinadas) das casas.
- `GET /oportunidades/casas` → lista das casas (slugs).
- Logo de cada casa: `https://www.autotracker.app.br/casas/<slug>.png`.

### O que vem em cada item do feed
`casa` (ex.: `golazo44` = Golazo), `url` (link direto da aposta na casa), `jogo`, `liga`, `esporte`, `inicio`, `mercado`,
`odd`, `justa` (a odd justa calculada por eles), `ev`, `kelly_1_4`, `n_sharps`,
`sharps: [{nome, odd, justa, limite, alt}]` (casas afiadas de referência; `limite` = o MAX da Pinnacle em US$),
`tendencia`, `confianca` (0 a 3), `suspeito`, `desde`, `t_soft`, `retencao`.

### Como chamar pelo código (Python)
```python
import requests
TOKEN = "eyJ..."
r = requests.get("https://api.autotracker.app.br/oportunidades", timeout=60, headers={
    "accept": "application/json",
    "authorization": f"Bearer {TOKEN}",
    "origin": "https://www.autotracker.app.br",
    "referer": "https://www.autotracker.app.br/",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0"})
if r.status_code in (401, 403):
    print("token vencido: pegar outro")
itens = r.json()["itens"]
golazo = [i for i in itens if i.get("casa") == "golazo44"]
```
Dica: o feed é grande, então guarde em cache por uns 10 a 15 s e não chame toda hora.

---

## 2. O token vence (~24 h) → favorito que renova com 1 toque

O AutoTracker **não tem rota de renovar token**: o token só sai quando você está logado no site. E copiar pelo F12
quebra fácil (o Chrome esconde parte do token, e o terminal estraga os caracteres).

A solução foi um **favorito do Chrome (bookmarklet)**. Com o AutoTracker aberto, você toca no favorito. Ele lê o token
que o próprio site guarda no navegador e manda para o seu servidor.

### 2a. Onde o site guarda o token
No F12, aba **Application (Aplicativo) → Local Storage → https://www.autotracker.app.br**: a chave é **`jwt_token`**
(em algumas versões, `auth_token`).

### 2b. O favorito
Crie um favorito novo no Chrome. Em "Nome", ponha `Token AutoTracker`. Em "URL", cole o código abaixo **numa linha só**,
trocando `SEU-SERVIDOR` e `SUA-SENHA`:

```
javascript:(()=>{const t=localStorage.getItem('jwt_token')||localStorage.getItem('auth_token');if(!t){alert('Entre no AutoTracker primeiro');return}window.open('https://SEU-SERVIDOR/autotracker-token.html#SUA-SENHA.'+encodeURIComponent(t),'_blank')})()
```

- O token vai depois do `#`. Essa parte o navegador **não manda** para nenhum servidor, então não fica em log.
- `SUA-SENHA` é uma senha longa que você inventa (ex.: 32 letras e números aleatórios). Ela impede que outra pessoa
  mande um token falso para o seu robô.

### 2c. A página que recebe (no seu servidor)
Uma página HTML simples (`autotracker-token.html`) que:
1. lê o que veio depois do `#` (`senha.token`);
2. apaga isso da barra de endereço (`history.replaceState`);
3. faz `POST` para uma rota sua (ex.: `/api/autotracker-token`) com `{chave, token}`.

```html
<script>
var h = location.hash.slice(1); history.replaceState(null, '', location.pathname);
var i = h.indexOf('.');
fetch('/api/autotracker-token', {method: 'POST', headers: {'Content-Type': 'application/json'},
  body: JSON.stringify({chave: h.slice(0, i), token: decodeURIComponent(h.slice(i + 1))})})
 .then(r => r.json()).then(j => document.body.textContent = j.ok ? 'Token ok, vale até ' + j.vale_ate : 'Erro: ' + j.erro);
</script>
```

### 2d. A rota no servidor (Python)
1. Confere a senha com `hmac.compare_digest` (se errar, espera 2 s antes de responder).
2. Confere se tem cara de JWT: `eyJ...` com 3 partes separadas por ponto.
3. **Testa o token** chamando `GET https://api.autotracker.app.br/oportunidades/superodds`, que é leve. Se não der 200,
   recusa.
4. Grava num arquivo (ex.: `autotracker_token.txt`, permissão 600). O robô lê o token desse arquivo a cada chamada.

A validade está dentro do próprio token, no campo `exp` (base64 da parte do meio):
```python
import base64, json, datetime
meio = token.split(".")[1]
exp = json.loads(base64.urlsafe_b64decode(meio + "=" * (-len(meio) % 4)))["exp"]
vence = datetime.datetime.fromtimestamp(exp, datetime.timezone.utc)
```
A gente avisa no Telegram 1 h antes de vencer e, se vencer, a cada 1 h, até alguém tocar no favorito de novo.

---

## 3. Do feed para a aposta na Golazo

A Golazo é a 4casters. A API é `https://api.4casters.io` e a chave é a **API key da conta na Golazo**, gerada na
própria conta e mandada no cabeçalho `Authorization`.

1. **Achar o jogo:** o `url` do item do AutoTracker já traz tudo nos parâmetros: `game` (gameID da Golazo), `market`, `side` e `line`.
2. **Conferir o livro antes:** `GET /exchange/getSingleOrderbook?gameID=...`. Vem o jogo e os `propGames` (props dos
   jogadores e total de cada time, cada um com o seu `id`). Para cada linha tem uma lista de ofertas com `odds`
   (americana) e `sumUntaken` (quanto ainda dá para ganhar naquela oferta).
3. **Recalcular o EV na odd REAL do livro** (o feed atrasa). A Golazo cobra 1% sobre o risco e 1% sobre o ganho, então a odd que você recebe de verdade é `1 + (odd − 1) × 0,99 / 1,01`. EV = `odd_líquida / justa − 1`.
4. **Apostar:** `POST /session/v3/place` com
   `{"orders": [{"gameID", "type": "total"|"spread"|"moneyline", "side", "number", "odds": <americana mínima>, "bet": <US$>, "orderType": "fillAndKill", "userReference": "<id seu>"}]}`.
   O `fillAndKill` pega só o que já está no livro naquela odd ou melhor, e o resto é cancelado. Assim nunca fica ordem
   aberta.
   - total/props: `side` = `"over"`/`"under"`, `number` = a linha;
   - handicap: `side` = id do time, `number` = a linha do time;
   - vencedor (2 vias): `side` = id do time, sem `number`.
   - No 1x2 do futebol a ordem é de outro tipo (`moneyline1x2`); essa a gente ainda não usa.

---

## 4. A régua que a gente usa (depois de levar um red grande no 1º dia)

- **EV líquido ≥ 2%** (já sem a comissão de 1%+1% da Golazo), calculado na odd real do livro, não na do feed.
- **Odd ≥ 1.60.**
- **Pinnacle com MAX ≥ US$500** no `sharps[].limite`. MAX baixo = linha sem liquidez, justa pouco confiável.
- **Pelo menos 2 sharps de verdade** confirmando o preço. Mercado de previsão (Polymarket, Kalshi, Prophet, Novig)
  **não conta** como sharp, porque a linha fina infla o EV.
- **Jogador dúvida/fora** no relatório oficial de lesões da NBA: não pega.
- **Até 3 min antes do jogo** (antes disso as odds mexem rápido e o feed fica velho).
- **Até 2 apostas por mercado em cada jogo** (linhas diferentes), para não empilhar a mesma ideia em várias linhas (Under 160, 160.5, 161…).
- **Stake:** ¼ de Kelly.
- **Medir o CLV:** nos 10 min antes do jogo, comparar a odd que pegou com a justa da Pinnacle no fechamento. É o que
  diz se a régua está boa, muito antes do resultado (green/red tem muita variância).
