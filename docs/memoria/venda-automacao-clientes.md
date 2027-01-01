---
name: venda-automacao-clientes
description: "26/12 projeto de vender o robô por assinatura (painel estilo Evobo, tudo no servidor); autorizações de casas e tipsters dadas pelo dono"
metadata:
  node_type: memory
  type: project
  originSessionId: f8987b76-c628-4521-9cd6-ebc03bd9c009
  modified: 2026-12-26T22:08:52.270Z
---

26/12/2026: o dono quer vender a automação para amigos por assinatura mensal, no estilo do Evobo: o cliente compra,
recebe um painel, conecta as contas dele nas casas (janela do navegador do robô; guardar só a sessão, nunca a senha),
escolhe os grupos e os valores. Ele quer o MÍNIMO de trabalho para o cliente (nada instalado no PC do cliente).
O dono libera as casas por cliente; por enquanto só as que ele usa (Betou, Ivibet, Betako, CocoBet, Bota Ficha, LuckVolt,
1win, Bullsw, CopaWin, Cloudbet, Golazo, Kalshi).

Autorizações que o dono afirmou (26/12): todos os clientes que ele vender têm permissão dos donos das casas (ele trabalha
com eles) — pode rodar a automação para todos; quase todos os tipsters da área sabem e autorizaram o robô (ele avisa os
novos); cada cliente terá IP próprio (proxy por cliente), nenhuma conta ligada a outra. O proxy do dono continua só dele.

Protótipo do painel (visual do Track, logos das casas do LOGOS do track_modelo.html): docs/design/painel_cliente/index.html,
artifact https://claude.ai/artifact/EpwpFEyC3GVVXkzHs8qgLZ. Planos sugeridos: Básico 97, Pro 197, Completo 397.
NO AR (26/12, etapa 1-2): https://150-230-229-46.sslip.io/cliente/ — código em C:\bot_superodds_amigo\clientes (painel.py,
web_corpo.html + web_app.js -> web/index.html montado com o CSS/LOGOS do protótipo), no servidor /opt/clientes (sqlite
clientes.db; perfis c<ID>/perfis/<casa> + cookies_<casa>.json). Serviços cupula-clientes (porta 8390, Python do robô) e
clientes-vnc (websockify token 6090; Xvfb :101-103 + x11vnc por janela, máx 3, fecham em 15 min). Caddy: /cliente/api,
/cliente/vnc (strip), /cliente/* estático. Entrada por link pessoal ?k= (só o sha256 no banco); dono = cliente id 1 admin
(`painel.py novo-admin NOME`). Falta: robô por cliente (etapa 3), chave API Cloudbet/Golazo/Kalshi, login por bot próprio,
cobrança, servidor novo para escala.
Ideia do dono (26/12) para depois: combo robô + Cúpula Track (cada aposta do robô cai sozinha na planilha do cliente;
painel e Track com o mesmo login).
Ligado a [[casas-1win-bullsw]], [[bot-superodds-pc]], [[design-track-pen]].

## 26/12 noite — Telegram do cliente, Mercado Pago, proxy opcional
- Dono: grupos vêm do Telegram DO CLIENTE (login telefone→código→senha 2 etapas no painel, Telethon, sessão em
  /opt/clientes/c<ID>/telegram.session); ele escolhe os grupos dele; só os que o robô já lê (Águas, Caçador, Chasing, superodds)
  podem ser ligados. "Sinais da Cúpula" (Golazo, Modelo NBA) ficam como interruptor. Módulo `clientes/telegram_cli.py`.
- Pagamento SÓ Mercado Pago (dono não conhece Asaas): `clientes/pagamento.py`, Checkout Pro, aviso em /cliente/api/mp/aviso
  conferido na API, +30 dias; vencido = robô do cliente parado (MP.ativo).
- Chaves (Telegram api_id/hash e MP Access Token) o DONO cola na aba Clientes do painel (/adm/chaves -> telegram_app.json e
  mercadopago.json, 600). Não copiar do .env do robô.
- Proxy é OPCIONAL: só quem aposta por multilogin usa; sem proxy a janela sai pelo IP do servidor.
- Próximo: robô por cliente (lê os grupos escolhidos pela sessão do cliente, aposta nas casas conectadas, começa em TESTE).
- 26/12 23h: robô dos clientes no ar em TESTE (serviço `cupula-clientes-robo`, clientes/robo_cli.py): lê /opt/cupula/peixe_posts.json
  (canais Águas -1002455542600, Girino -1003939908146, Caçador -1003680547854, Caçador American Dream -1003859161625), valor =
  💰 u (ou 🛑 % do Peixe = u) x unidade do cliente, ALT do Peixe com odd/% próprias; anota em clientes.db `apostas`. Resultado
  = o da mesma tip no Track do dono (ev_id coco:/bota:/bulls:/1win:/copa:<canal:msg>, link_post, aguas_post).
- Dono: Início mostra "amostra do Cúpula Track" (dia/mês, acerto, ROI, 1 grupo); o resto borrado com "Quero o Cúpula Track"
  (vira evento ⭐ na Atividade). Mercado Pago em PRODUÇÃO (app AutoCup 1475394641317309, aviso cadastrado).
- Falta: modo REAL por cliente (apostar com a sessão do perfil dele nas casas), chaves API (Cloudbet/Golazo/Kalshi), aviso no Telegram do cliente.
- 27/12: Victor é SÓCIO do dono no projeto (criação até divulgação). Conta de cliente id 2 "Victor", plano teste, SEM admin
  (dono: "deixa visão de cliente, vamos testar assim"). Link pessoal entregue ao dono.

28/12: aba Grupos do painel tem "Casas dos seus grupos" (painel.py SITUACAO + casas_dos_grupos, lê 🏠 do peixe_posts.json 14 dias).
Situação testada do servidor 28/12: prontas Coco/Bota/Bullsw/Betou/CopaWin/1win/Ivibet/Betako/LuckVolt; em breve (chave) Cloudbet/4casters/Kalshi;
quase prontas 99play/Velvet/Betaro/Br365 (robô já faz superodds nelas; tip normal = plataforma Betou, falta ligar), Trunfo desativada;
dá para fazer (abre normal no robô) Jogou/Bingo em Casa/OddsTurbo/Finta/Betazo/Legendz/Magic Markets/Apexium;
não dá: Stake (bloqueia), MyStake/BetOnline/Captainsbet/Bet25 (verificação anti-robô), Thunderpick (captcha no login), Overtime/Polymarket (carteira).
Cliente precisa de proxy próprio antes de conectar casa que o dono também usa (mesmo IP do servidor = risco de multiconta).

Página de venda (29/12): https://150-230-229-46.sslip.io/cliente/assinar.html. Visual novo (azul-noite + cobalto; fontes Bricolage Grotesque/Manrope/Geist Mono), desenhado no Pencil em docs/design/cupula-auto/cupula-auto.pen. Código: clientes/venda_corpo.html + venda.css + venda_app.js, montado por montar.py. Tem seção de riscos bem explícita (dono pediu) e cadastro -> /cadastro -> Mercado Pago. Planos (29/12, dono): Start R$49,90 (5 grupos, 7 casas; chave "basico"), Pro R$97 (sem limite), Elite R$197 (+Track, prioridade na fila; chave "completo"); teste grátis 2 dias pelo site (1 por Telegram, até 3 casas, pago_ate=hoje+2; teste sem data = liberado pelo dono, sem limite). Site libera sozinho as casas "ok". Suporte = privado do dono @Erikkkke, 15h/dia. Não falar que o robô erra.
Regra do dono (29/12): NUNCA nomes reais dos grupos (Águas Profundas, Caçador, American Dream, Peixe...) no site/material de venda: cada cliente tem os seus grupos. Usar "Grupo de Tips 1, 2..." ou nomes fictícios.
Proxies (29/12, dono): NÓS fornecemos o proxy (custo embutido no preço). Estoque no painel (aba Clientes → "Estoque de proxies", tabela proxies): cliente novo (teste grátis ou pagamento confirmado) pega um livre sozinho; vencido há 3 dias devolve; aviso no AUTOMAÇÃO com ≤2 livres ou quando acabar.
Like (29/12, dono): aposta REAL do cliente feita = 👍 automático pela conta do Telegram do cliente no post da tip (telegram_cli.curtir, chamado em robo_cli._rodar; só quando o grupo do cliente é o mesmo canal do post). Falha vai para a Atividade do cliente.
Visual (29/12, dono: "todos o mesmo modelo do painel de venda"): painel do cliente/dono usa o visual da página de venda via clientes/tema.css (aplicado por montar.py por cima do CSS do protótipo). Qualquer tela nova da Cúpula Auto segue esse modelo.
Janela de conectar casa (29/12, dono: "PRECISA SER FLUIDO", todas as teclas): x11vnc com -xkb -skip_lockkeys (sem isso o Caps Lock vira minúscula) + -remap do teclado numérico + -defer/-wait 10; noVNC quality=6; cupula-clientes com CPUWeight/IOWeight=1000 (prioridade sobre robô/Cúpula). Servidor estava com carga ~15 em 4 núcleos: a VPS nova para clientes resolve de vez.
Cúpula Track fora dos planos (29/12, dono: "nela vamos pensar só depois"): Elite = Tudo do Pro + Prioridade na fila + Suporte no privado. Não oferecer o Track na venda.
EV+ automático do Elite (29/12, dono escolheu "só no Elite"; AutoTracker é de um parceiro, ler o painel para os clientes está liberado): robo_cli.volta_ev lê /opt/robo/ev_ultima_lista.json (a lista que o robô do dono já baixa; nada de 2ª leitura), regras do dono (EV>=2%, 2 sharps, Pinnacle MAX>=US$250, odd>=1,60 e >=justa, até 4h antes, 4u por jogo, ¼ Kelly até 3u); config do cliente ev/ev_de/ev_ate (aba Valores, só Elite/admin, começa desligado); apostador.executar_ev = link do bilhete do AutoTracker (como apostar_betou). Casas: Betou e 99play; faltam BR365, Bota Ficha, Betako, Ivibet. Não ligar o EV do cliente 1 (dono): duplicaria o robô dele.
EV+ do cliente (29/12, dono): aba própria "⚡ EV+" no painel; cliente configura EV mínimo, odd mín/máx, horas à frente (até 168), teto u por aposta e por jogo, horário. FIXO (não muda): liquidez Pinnacle >= US$250 e ¼ Kelly. Padrões = regras do robô do dono.
Sem fila entre clientes (29/12, dono: "a odd que vier no grupo precisa pegar pra todos... por DEMORA do nosso bot, não pode acontecer nunca"): apostador.LIMITE=8 bilhetes juntos (era 2), MAX_CHROME=12, aquecer() deixa aberto o Chrome das casas dos clientes em REAL; cupula-clientes-robo CPUWeight=1000. "Prioridade na fila" saiu do Elite. Com muitos clientes: VPS própria dos clientes.

Cúpula Track x Cúpula Auto (dono, 30/12): nenhum dos dois usa e-mail. A mesma pessoa = a mesma conta do Telegram (id numérico):
painel.py track_de() cruza tg_chat (@Cupulauto_bot) e telegram_ok com os usuários do Track (/opt/cupula/cupula_track.db, só leitura).
Quem já tem o Track (ex.: Bika) vê "✅ Você já tem o Cúpula Track" e não recebe outro; o acesso ao Track continua sendo ser membro do grupo da Cúpula.

Teste grátis (dono, 30/12): os 2 dias grátis têm TUDO do Elite (sem limite de casas/grupos, EV+ automático). LIMITES sem 'teste'; ev_pode e robo_cli aceitam plano teste.

Subir o painel (30/12): esperar SEM janela aberta (pgrep "x11vnc -display :1[0-9][0-9]" = 0) E sem /opt/clientes/.conferindo
(existe enquanto o Terminei confere o login, ~20-60 s depois de a janela fechar; reiniciar no meio deu "erro 502" ao Soler).
Robô dos clientes: esperar apostas status='fila' = 0.
- **MyStake "a odd mudou ... NÃO apostei" (30/12, Bika 13:10, Kalev x Riga)**: a odd "nova" era a mesma da tip e o saldo caiu R$ 50
  (220 -> 170): a aposta PODE ter entrado (conferir em Minhas Apostas). cocobet.apostar agora só conta o aviso de odd que aparece
  DEPOIS do clique, não clica de novo se o saldo já caiu e, sem conferir o saldo, diz CONFIRA NA CASA (o que também impede a ALT).
  Teste sem abrir a casa: testes/clientes_mystake_odd.py. Falta ver o texto real do bilhete da MyStake.
- **Thunderpick "please resolve errors" (30/12, Bika, "Max 27")**: valor acima do limite da casa -> o robô põe o máximo que ela escreve no
  bilhete e aposta uma vez (regra que já valia na Bota Ficha e na Betou); painel, Track e aviso ficam com o valor apostado
  (t["_valor_feito"]; antes a Bota Ficha também gravava o valor da tip). Teste: testes/clientes_thunderpick_max.py.
- **Casa que barra o login (30/12, Bika, 99play: Cloudflare "Verification failed" na janela)**: NÃO contornar. Botão "A casa não me deixa
  entrar" na janela (ou o Terminei achando a verificação) grava casas.bloqueada; o cartão explica que não é a senha e o robô manda a
  tip no Telegram com valor e link (robo_cli._na_mao). Conectar com sucesso zera. Teste: testes/clientes_casa_barrou.py.
- **Celular (30/12)**: janela de login em pé abre a casa com 500x680 (letra legível) e rola quando não cabe.
- **Superodd dos canais do Peixe (30/12, Soler, Betou, Towns duplo-duplo)**: post com "🚦 Limite da aposta" era descartado e o aviso dizia
  "ainda não aposta nessa casa". Agora, nas casas da plataforma da BR365, o link traz o número da superodd (peixe=a.BASE64 de [{"t": id}] = o
  "id" da API /promotions da casa) e o robô põe no bilhete a seleção pronta da API ("action"). Valor = 🛑 x unidade, até o 🚦; sem odd
  mínima; confere a odd do bilhete. Mesmo caminho quando a superodd do tópico não aparece nos cards da página. A mesma superodd pelo
  Águas e pelo tópico não repete (ja_tem_boost). betou.fun leva para bettou.com (mesma casa). Teste: testes/clientes_superodd_peixe.py.
- **Thunderpick com a linha trocada (30/12, tip +1 @1.68 virou -1 @6.20 na conta de um cliente)**: no link da tip o "b" do handicap é a linha do
  MANDANTE; no visitante o sinal vem invertido. Agora vale a linha escrita na tip, o bilhete é conferido (sinal contrário = não aposta) e, em
  todas as casas, odd mais de 40% acima da tip = "parece outra linha", não aposta (ODD_ACIMA). Teste: testes/clientes_thunderpick_max.py.
- **ALT quando a principal é casa que o robô não faz (30/12, Victor)**: Stake.com/Captainsbet com ALT CocoBet, MyStake ou Thunderpick -> `_alts` (apostador.py) monta a tip da ALT com a odd, o valor e o link dela. Opção do cliente na aba Valores (`alt_fora`, padrão DESLIGADO). Só se nenhum leitor achou a principal; APORTE não vai. Teste: testes/clientes_alt.py.
- **Apostou e não avisou (30/12, Bika)**: a tarefa do robô era jogada fora pelo Python depois da aposta ("Task was destroyed"). Toda tarefa nasce por
  `_tarefa()` (robo_cli.py) e o aviso sai ANTES do 👍. Não planilhou = ver servidor-clientes.md (banco pela rede). Teste: testes/clientes_aviso_antes.py.
- **Entrar por outro aparelho (30/12, Bika: "pra conectar no cel não chega")**: quem se cadastra no site só fica logado naquele aparelho e nunca recebe link. Agora a página de
  entrada manda para o @Cupulauto_bot (/entrar), que devolve um código de uso único (10 min, tabela `entradas`, só o sha256); cada aparelho ganha a sua chave
  (tabela `sessoes`, 90 dias). Gerar link novo no admin derruba todos os aparelhos do cliente.
- **Filtros por casa (30/12, Victor)**: aba 🎯 Filtros, cada cliente escolhe o seu e nada vem ligado: casa -> esportes -> odd mínima/máxima de cada esporte; opção de alerta no
  Telegram quando a odd passa da máxima e a tip vale mais de 1% (não aposta). Regras em clientes/filtros.py; `decidir` devolve status "filtro". NBA é separada do resto do
  basquete. A superodd não traz esporte (vale a liga; a bola ⚽ do post mente). "football" no leitor = futebol americano. Teste: testes/clientes_filtros.py.
- **Tips da pausa (01/01/2027, Victor; clientes/perdidas.py)**: com o robô pausado (bot /menu), cada tip vai para a tabela `perdidas`. Na volta, o robô
  manda a lista no bot (Pegar / Deixar passar) ou pega sozinho, como o cliente escolheu na aba Valores (`perdidas`, `perdidas_queda`, padrão perguntar e 5%).
  Só jogo que não começou (📆 do post, `vinculo.inicio` da tip da Cúpula ou a lista do AutoTracker; sem hora = fica de fora), até 12 h, até 10u por vez. A % só
  aperta a regra de sempre (nunca abaixo da justa; sem justa, 2%). 👍 no post = pegou na mão. Teste: testes/clientes_perdidas.py.
