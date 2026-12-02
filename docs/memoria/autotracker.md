# AutoTracker — API de superodds (02/12/2026)

O AutoTracker (autotracker.app.br) é um painel parecido com o nosso OddsCup, só que mais completo:
manda superodds (odds turbinadas, aposta limitada ~R$50) de várias casas, inclusive a **99play**, que a
gente não consegue puxar direto (a 99play roda na Altenar, atrás de Cloudflare — bloqueia robô).

## Endpoint
- `GET https://api.autotracker.app.br/oportunidades/superodds`
- Header: `authorization: Bearer <AUTOTRACKER_TOKEN>` (+ origin/referer `https://www.autotracker.app.br`).
- Resposta (~540 KB): `{"disponivel": true, "ofertas": [ ... ]}`.
- Campos de cada oferta: `casa, tipo (simples|combo), odd, normal (odd normal), aumento (fração),
  ate, jogo, liga, esporte (futebol|basquete|hoquei), inicio, url, pernas[{texto, odd, justa}],
  justa, ev, modo, aviso, motivo, justa_produto, ev_produto`.
- Casas vistas: betbluff, campeonbet, froggybet, **99play**, oddsturbo, bingoemcasa (~848 ofertas no ar).
- O EV e a justa são cálculo DELES (não os nossos contra a Pinnacle).

## O token (JWT, vence a cada 24h)
- É a conta do Erik, criada com outro e-mail (ele confirmou em 02/12 que a conta é dele).
- Guardado em `/opt/cupula/.env` como `AUTOTRACKER_TOKEN`. Vence ~24h depois de pego.
- **Como pegar (foi MUITO difícil achar o jeito):** o Chrome e o terminal escondem/corrompem o token.
  Só funcionou assim:
  1. No Chrome logado no AutoTracker: F12 → Network → filtro Fetch/XHR → digitar `superodds` →
     botão direito na linha `superodds` → Copy → **Copy as cURL (bash)**.
  2. Colar no Bloco de Notas, salvar `token.txt`, e mandar por **scp** (não por cano do PowerShell, que
     corrompe a codificação; não colar no terminal, que também quebra):
     `scp -i ~/.ssh/vps_bot "...\token.txt" ubuntu@163.176.75.30:/tmp/token.txt`
  3. No servidor, pescar o JWT de dentro do curl e gravar:
     `JWT=$(tr -d "\000\r" < /tmp/token.txt | grep -oE "eyJ[A-Za-z0-9_-]+[.][A-Za-z0-9_-]+[.][A-Za-z0-9_-]+" | head -1)`
     e `./poe_token.sh AUTOTRACKER_TOKEN` (script em `~/poe_token.sh` que lê da entrada e pesca o JWT).
- NÃO adianta "Copy as cURL" do jeito que o Chrome mascara o header, nem copiar o `eyJhBGci••••` que
  aparece no chat/terminal (bolinhas = token escondido, bytes e2 80 a2).
- Quando vencer (401), o leitor deve avisar no privado para o Erik mandar um token novo pelo mesmo caminho.

## O que vai pra onde (02/12)
- **Telegram (tópico "Envios Cúpula", todos os membros):** só as superodds da **99play** de **odd baixa** (`ODD_MAX = 2.0`
  em `autotracker.py`) — são as boas (ex.: 1,50 turbinada de 1,18). Combo de odd alta (3+, tipo 13,00) NÃO vai (o Erik
  reclamou que "não se enquadra"). 1ª execução semeia as atuais como vistas sem postar; depois só posta as novas de
  jogo que ainda não começou. A mensagem mostra: aposta, odd (normal → turbinada, +%%), **"Vale 1u (R$50)"** (limite 50
  = 1u) e, se a mesma aposta já saiu num grupo da Cúpula na janela de repetida, **"🔁 Já saiu em outro grupo: <tipster>"**
  (usa `resultados.entender` + `_mesma_aposta` + `_na_janela_repetida`; se o leitor não entende o mercado, não avisa).
  O Lemos repassa muita superodd da 99play, então coincide bastante — por isso o aviso.
- **OddsCup (aba "super"):** TODAS as superodds das 6 casas (betbluff, campeonbet, froggybet, 99play, oddsturbo,
  bingoemcasa), com EV+ ou não, ordenadas por EV (`_supers_autotracker` em `oddscup.py`, justa/EV do AutoTracker).

Ligado a [[oddscup]] e [[sistema-apostas]]. Props de futebol: ver também o plano do Oddschecker (bloqueado por Cloudflare).
