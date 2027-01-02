---
name: vigia-clientes
description: Cúpula Auto: vigia que resolve sozinho a aposta que não saiu (clientes/vigia.py), nova tentativa, dúvida e defeitos
---
31/12/2026, pedido do Victor ("vc não tem um vigia? pra ver o erro, ensinar a corrigir sozinho?").
- `clientes/vigia.py` separa cada erro (`tipo`): dúvida, passageiro, cliente, mercado, defeito. Quem repete é `robo_cli._de_novo`.
- **Marca do clique** (`apostador.CLIQUE`/`clicou()`): TODO clique em apostar tem `clicou()` na linha de cima (o teste confere). Depois dela,
  qualquer erro vira "CONFIRA NA CASA": sem nova tentativa, sem ALT, sem próxima conta. Antes, página que caía depois do clique virava
  "erro abrindo a casa... Não apostei" e podia ir para a ALT.
- Passageiro (não abriu, não leu odd/saldo, bilhete vazio): fecha o Chrome se a página caiu e tenta de novo em 30 s e +90 s, relendo pausa,
  filtro, limites, hora do jogo, aposta igual por outra tip e 👍 do cliente. Só no modo real e só se não foi para outra casa/conta.
- Cliente (saldo/login): espera até 20 min ele resolver no painel e tenta uma vez.
- Linha em dúvida conta como "já tem" (`em_duvida`): a mesma tip em outro grupo não aposta por cima.
- Defeitos: tabela `defeitos` + foto em /opt/clientes/vigia_fotos (só no servidor; pode mostrar saldo). Painel: Problemas > Mais repetidos.
  Lista: `/opt/robo/venv/bin/python /opt/clientes/vigia.py`; consertado: `vigia.py resolvido N`.
- Mudança de código só com o ok do Victor. EV+ automático só ganhou a marca do clique (a lista já volta sozinha).
- 31/12 (Victor: "sempre que recarregar ele tem que tentar de novo"): página caiu DEPOIS do clique -> `apostador.conferir_erro` abre a casa de novo e lê o saldo 3 vezes. Caiu o valor = feita; igual = tenta mais uma vez só (`_recarregou`); dúvida (outra tip usou a conta, saldo de antes velho, Thunderpick/Jogou/Ivibet) = CONFIRA, sem repetir.
- 31/12 (Bika, 1win 12:28 e 13:41): o proxy dele recusava a 1win por minutos (CONNECT 424) com o resto normal. `clientes/px_saude.py` confere de 5 em 5 min se o proxy chega nas casas ligadas (4 falhas seguidas = avisa, 1 vez a cada 6 h). Clique na odd travado na 1win: repete na mesma página (`_ja_aberta`). Proxy fora: 5 idas em vez de 9. `pode_reiniciar.sh` espera quem tem nova tentativa marcada. Teste: testes/clientes_proxy.py.

## 01/01/2027 (Bika e Victor: Thunderpick calada, bilhete limpo, saldo zero falso)
- Tip de casa ligada que o robô não leva (múltipla, link que não veio, valor ilegível) agora tem linha e aviso (`_avisa_nao_pegou`). A Thunderpick não
  estava em `CASA_RX`: 5 de 17 tips do Girino sumiam sem linha. Casa nova tem que entrar em `CASA_RX`. Link que não veio: `_busca_link` lê o post
  pela conta de um cliente aos 60 s e aos 240 s. Ainda não se sabe por que o link não chega no peixe_posts.json.
- Depois do clique, com certeza de que não entrou (2 conferências na conta), Thunderpick e 1win tentam mais uma vez só (`REPETE`, `_repetiu`).
- "Sem saldo" com zero lido, ou com o saldo anterior dando de sobra, não pausa na 1ª leitura (`saldo_estranho`); a 1win espera o saldo carregar até 16 s.

## Conta deslogada percebida antes da tip (31/12, pedido do Victor; clientes/sessao.py)
- `_laco_sessao` (robo_cli) confere UMA conta por vez, cada uma a cada ~40 min (até 30% a mais), só modo real, casa ligada e nenhuma aposta
  andando ou na fila. Saldo lido numa aposta ou login no painel contam como prova e adiam a conferência. Abre a página inicial da casa e olha só o
  topo: botão Entrar x saldo/Depositar. Se uma aposta (trava da conta) ou a janela do painel esperar, larga na hora e deixa a página em branco
  (sem isso a aposta pegava ERR_ABORTED da ida cancelada).
- "deslogada" só com duas aberturas seguidas dizendo o mesmo e só na casa em que a conferência já reconheceu alguma conta logada (`casas.sessao_ok`):
  se a casa mudar a página, ela não pausa ninguém. "?" e "nao_abriu" não avisam (proxy = px_saude). Com login salvo, tenta entrar antes de avisar.
- `_deslogou` = pausa + UM aviso por queda; `desl_aviso` guarda quando avisou. Pausa vencida (2 h) e ainda fora = renova calado.
- `_tip_espera`: tip que chega com a casa pausada (🔑 ou 💸) espera até 20 min; resolveu, passa por `decidir` inteiro de novo (repetida, limite, 👍, jogo começado).
- Casa nova: acrescentar o endereço em `sessao.URL`. Ensaio sem conta: testes/ensaio_sessao.py. Testes: testes/clientes_sessao.py.
- 1ª leitura de verdade (31/12, 14:15-15:42): "logada" reconhecida em 11 casas. CocoBet, MyStake e Thunderpick davam sempre "?" (o "R$" fica separado do número; na
  Thunderpick o botão é "Wallet"): `JS` passou a ler pedaços pequenos inteiros. Quando der "?", `casas.sessao` e o registro trazem a `pista` (o que havia no topo, números = 9).
- `_mesmo_jogo` (robo_cli): "USC" x "USC Trojans" passava como outro jogo na trava do EV+ (Soler, Ole Miss -6.5 na Ivibet e de novo na 1win). Siglas de 3 letras contam.

## Proxy por casa (31/12, Victor: proxy novo do Bika só na 1win e na 99play)
- `casas.proxy` agora vale também na conta principal: próprio da casa > principal do cliente (`px_da` no painel, `px_texto` no robô; têm que dar o mesmo).
  Conta a mais sem proxy próprio segue a rede da conta principal daquela casa. Salvar proxy próprio liga o proxy da casa (`sem_proxy=0`).
- Painel, cartão do cliente: "Salvar como proxy principal", ou marcar as casas e "Salvar nas marcadas" / "Tirar das marcadas". Responde se conectou. Clicar fora não salva mais.
- O robô reabre só os navegadores que mudaram (`.fechar`). O proxy trocado fica em `px_antigos` (clientes.db). Teste: testes/clientes_salvar_proxy.py.
- 31/12 17:35: o proxy antigo do Bika dizia 200 no CONNECT e derrubava a conexão logo depois (o aviso não pegava). `px_saude.chega` agora só dá certo se o aperto de mão TLS do site completar
  com o certificado certo (o proxy das 17:59 tem filtro Cisco Umbrella, que troca o site por uma página dele). Certificado recusado também sem proxy = defeito do site, não avisa.
- Painel: "Marcar todas" pula as casas com o proxy desligado (31/12 18:02: salvar em todas religou o proxy na Bota Ficha, CocoBet, Jogou e Velvet do Bika).
- 31/12 (Soler, MyStake 20:22/22:42/23:34): "não consegui limpar" era uma janela de promoção ("Presente Recebido 20 freespins") por cima da página.
  `_fecha_promo` fecha no × antes de limpar, de escrever o valor e de apostar (CocoBet/MyStake, só na cópia dos clientes). Outras janelas ficam como estão. Teste: clientes_janela_promo.py.
- 31/12 (Bika, Thunderpick 18:16): seleção certa no bilhete e cartão cinza ainda carregando: espera até 12 s antes de desistir.
- 01/01 (Soler e Bika, Ivibet "erro abrindo a casa: ERR_FAILED", 8 vezes num dia): a conexão com a casa cai por ~30 s e o service worker da Ivibet troca o erro real por ERR_FAILED. 7 das 8 foram no `page.reload` do montar(), que só tentava uma vez, e a EV+ não tem nova tentativa. `_goto_teimoso` agora repete também o reload; na Ivibet insiste ~37 s (3, 7, 12, 15). Quem derruba (casa, proxy ou servidor) ficou sem prova. ERR_FAILED nela não diz se foi o proxy.
- 01/01 (Soler, MyStake 05:43/08:00/10:58): a casa trocou a promoção ("Sport Reload Bonus 35%") e a CopaWin abre a roleta "Giro Grátis Diário" -> `_fecha_promo` vale para qualquer janela de promoção
  solta por cima da página, também na CopaWin/Bullsw. Código, senha, limite, confirmação: não toca. Janela que não conhece sai no registro: "janela por cima da página que não conheço: ...".
- 01/01 (Victor: "ele tem que aprender a fechar os bagulho"): `vigia_janelas` roda junto com toda aposta, em TODAS as casas (ligado em executar, executar_so, executar_ev e executar_ivi), de 1,5 em 1,5 s.
  Fecha pelo JS (não mexe no mouse da aposta), só no ×, nunca aceita bônus. Para no clique em apostar. Janela com botão de odd (superodd) ou recibo: não toca.
- 01/01 (CocoBet 15:04 e 20:20): "Odds Changed" com a odd velha no bilhete, ou o botão vira "Aceitar Alterações" antes do clique -> `_sem_promo._apostar` avisa e o `_coco` confere o saldo; se NÃO entrou,
  monta de novo 1 vez (como já era na MyStake). Saldo que não abre = não repete.
- 02/01 (Bika: "Ivibet não aceita proxy, mas pegou bet"): dois dos proxies dele recusam ivibet.com (CONNECT 424) e o terceiro leva ~30 s até montar a página. O robô e o painel vão direto em ivi-betwins.com (apostador._ivi_direto; sempre no /pt: no /br o bilhete se chama "BILHETE DE APOSTAS", o robô só conhece "BOLETIM", e isso derrubou duas tips em 02/01 10:34); jogo espera os mercados até 20 s a mais (_ivi_montou); conferência de sessão da Ivibet lê até 40 s (sessao.DEMORA). Se a casa trocar de endereço, a última ida ainda usa o da tip.
- 02/01 (Bika, Ivibet 12:03, R$ 114,50): cliquei em APOSTA e a aposta não apareceu em AS MINHAS APOSTAS em 30 s -> o robô marcava como feita (e ia para o Track) pedindo
  para o cliente olhar; em 01/01 21:36 uma dessas não entrou. Agora fica em dúvida e `conferir_depois` olha Conta > Histórico de apostas (valor, odd e hora do clique, `_ivi_no_historico`):
  entrou = feita; não está lá 2 min depois do clique, em 2 leituras = não entrou; resto = pede para olhar. Teste: testes/clientes_ivibet_confere.py.

## Dois robôs do Erik (02/01/2027)
- O Erik usa o robô próprio (/opt/robo) e o painel (perfil 1, Thunderpick). `clientes/outro_robo.py` evita a mesma tip nos dois: se o robô próprio pega aquele post
  (grupo ligado em CANAIS, casa em real, robo_saude.json com menos de 5 min), o painel deixa para ele; e antes de apostar olha o Track dele (48 h): mesma linha só completa,
  outra linha do mesmo lado não vai. Só vale para quem tem o Telegram do config.TRACK_USUARIO. O Track chega com até 1 min de atraso. Teste: testes/clientes_outro_robo.py.
- 02/01 (Bika: "Ivibet não aceita proxy, mas pegou bet"): dois dos proxies dele recusam ivibet.com (CONNECT 424) e o terceiro leva ~30 s até montar a página. O robô e o painel vão direto em ivi-betwins.com (apostador._ivi_direto; sempre no /pt: no /br o bilhete se chama "BILHETE DE APOSTAS", o robô só conhece "BOLETIM", e isso derrubou duas tips em 02/01 10:34); jogo espera os mercados até 20 s a mais (_ivi_montou); conferência de sessão da Ivibet lê até 40 s (sessao.DEMORA). Se a casa trocar de endereço, a última ida ainda usa o da tip.
- 02/01 (Soler, CocoBet 10:33 e 11:26; recusada 11:37): com o proxy lento a página ficava em branco, o `limpar` contava branco como vazio e a aposta
  ANTERIOR (mesmo nº de seleções) passava como se fosse a tip. Agora CocoBet/MyStake só montam depois de VER "Nenhuma aposta selecionada", recusam
  bilhete com os jogos da aposta anterior (`BIL_ANT`), escrevem no registro os jogos antes do clique ("vou clicar") e esperam o saldo por até 30 s
  depois do clique. Teste: `testes/clientes_bilhete_antigo.py`. O robô do dono (robo/casas/cocobet.py) tem o mesmo defeito e NÃO foi mexido.
- 02/01 12:10: a MyStake vazia escreve "Nenhuma cota selecionada" (a CocoBet, "Nenhuma aposta selecionada"): `_ve_bilhete` aceita as duas.
- 02/01 (Erik, Thunderpick "a casa não deixou conectar" com a conta logada): a conferência do Terminei é invisível (headless) e a casa pede verificação nela; o painel então pergunta se a pessoa viu o saldo. Era um `confirm` do navegador, que respondeu "Cancelar" em 0-1 s três vezes = casa barrada. Agora são dois botões na tela (`pergunta`). A janela da Thunderpick não tem porta de leitura de propósito, então "na janela=None" é normal nela.
