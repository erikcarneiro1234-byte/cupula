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
