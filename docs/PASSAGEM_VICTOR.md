# Passagem para o Victor (Erik viaja em 30/12/2026, volta em 2027)

O Victor toca tudo a partir de 30/12, com a mesma autorização do Erik (ver CLAUDE.md). Antes de mexer: `git pull` e leia
`docs/memoria/MEMORY.md` (memória completa do Claude do Erik, atualizada em 29/12).

## Onde está cada coisa
| O quê | No ar (servidor 163.176.75.30) | No git | Como subir |
|---|---|---|---|
| Cúpula / Track / OddsCup | `/opt/cupula` (serviços `cupula`, `cupula-track`, `cupula-oddscup`) | raiz do repositório | `./atualizar_servidor.sh` |
| Robô de apostas do Erik (superodds, EV+ AutoTracker, NBA) | `/opt/robo` (serviço `robo`) | `robo/` (cópia) | scp do arquivo + `sudo systemctl restart robo` **só com o robô parado** |
| Cúpula Auto (venda para clientes) | `/opt/clientes` (serviços `cupula-clientes` = painel, `cupula-clientes-robo`, `cupula-clientes-bot`, `clientes-vnc`) | `clientes/` | ver abaixo |

`robo/` e `clientes/` são CÓPIAS do que está no ar: rode `./sincronizar_robo.sh` (Git Bash) para trazer a versão atual do
servidor antes de editar — outra sessão às vezes mexe direto em `/opt/robo` (já perdemos uma mudança subindo arquivo velho).

## Cúpula Auto (o produto que estamos vendendo)
- Página de venda: https://150-230-229-46.sslip.io/cliente/assinar.html — Painel: https://150-230-229-46.sslip.io/cliente/
- Bot do cliente: @Cupulauto_bot. Suporte: privado do Erik (@Erikkkke) — trocar para o Victor enquanto o Erik viaja?
- Planos (painel.py `PLANOS`/`LIMITES`): Start R$49,90 (3 grupos, 7 casas) · Pro R$97 (7 grupos, todas as casas) ·
  Elite R$197 (grupos sem limite + **apostas EV+ automáticas**, aba ⚡ EV+) · Teste grátis 2 dias (7 grupos, 3 casas).
- Páginas são montadas: editar `clientes/venda_corpo.html`, `venda.css`, `venda_app.js` (venda) ou `web_corpo.html`,
  `web_app.js`, `tema.css` (painel) e rodar `python montar.py` (gera `web/assinar.html` e `web/index.html`). No PC do Erik a
  pasta de trabalho é `C:\bot_superodds_amigo\clientes` (montar.py lê o protótipo em `docs/design/painel_cliente/index.html`
  e os logos em `docs/design/cupula-auto/logos/`).
- Subir o painel/robô dos clientes: `scp arquivo ubuntu@163.176.75.30:/tmp/s/`, `sed -i 's/\r$//'`, conferir com
  `/opt/robo/venv/bin/python -c "compile(open('arq').read(),'arq','exec')"`, `sudo cp` para `/opt/clientes`, `chown ubuntu`,
  `sudo systemctl restart cupula-clientes` (painel) ou `cupula-clientes-robo`. Páginas (`web/*.html`) não precisam reiniciar.
  Antes de reiniciar o painel: `pgrep -fc "x11vnc -display :1[0-9][0-9]"` = 0 (senão fecha a janela de um cliente conectando casa).
- Proxies dos clientes: NÓS fornecemos. Estoque em Clientes → Estoque de proxies (host:porta:usuário:senha). **Está vazio** —
  cadastrar antes de vender.
- Modo real do cliente: quem liga é o cliente/dono, nunca o Claude.

## O que ficou pendente (29/12)
1. **EV+ do Elite**: pronto para Betou e 99play; falta testar o 1º bilhete (precisa de uma conta Elite em TESTE com Betou ou
   99play conectada). Próximas casas: BR365, Bota Ficha, Betako, Ivibet. Não ligar o EV+ no cliente 1 (Erik): dobraria o robô dele.
2. **Várias contas na mesma casa (cliente)**: pedido do Erik em 29/12 — em andamento (ver `docs/memoria/multi-contas-cliente.md`).
3. Stake: autorizada; fazer igual a Betako (o cliente passa o Cloudflare uma vez na janela do painel).
4. Cloudbet do cliente pela chave de API; Bullsw do Erik deslogada; Jogada7 em TESTE (mercado `tt_home_q1` não ensinado).
5. VPS separada para os clientes quando passar de ~10 clientes em modo real.

## Regras que não mudam
Ver CLAUDE.md ("Regras que já custaram caro"). Nada de mexer no `.env`, de mandar mensagem nova no grupo da Cúpula, de o
Claude apostar ou ligar aposta automática sozinho, de resolver captcha pelo robô.
