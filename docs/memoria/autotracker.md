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

Ligado a [[oddscup]] e [[sistema-apostas]]. Props de futebol: ver também o plano do Oddschecker (bloqueado por Cloudflare).
