---
name: ivibet
description: Aviso Ivibet (08/12/2026) — tip da Cúpula que a Ivibet paga igual ou mais vai pro privado AUTOMAÇÃO (ivibet.py)
metadata:
  node_type: memory
  type: project
  originSessionId: f8987b76-c628-4521-9cd6-ebc03bd9c009
  modified: 2026-12-09T12:04:20.964Z
---

Desde 08/12/2026 o `ivibet.py` (chamado em `cupula._registrar_resultado`) procura cada tip nova no feed público
`platform.ivi-betwins.com/api/event/list` (Sportradar: vendorMarketId/vendorOutcomeId) e RESPONDE a tip no grupo (mesmo tópico, como a Cloudbet; desde 08/12 à tarde) só se a
Ivibet paga IGUAL ou MAIS que a odd da tip. Cobre props de jogador (NBA/NHL/futebol) e, a pedido do dono, qualquer mercado
(resultado, dupla, DNB, ambas, totais, handicap, escanteios, cartões; jogo todo e 1º tempo). Sem filtro dava ~40 avisos/dia.

**Why:** dono quer saber quando a Ivibet (clone da Stake) tem a mesma aposta com odd igual ou maior.
**How to apply:** avisos já enviados ficam em `ivibet_avisadas.json` no servidor; log "Ivibet <chave>: motivo" no journal.
Peixe Esperto (`ivibet_peixe.py`, 08/12): posts da STAKE nos canais Girino e Águas Profundas que a Ivibet paga igual ou
mais -> aviso COM SOM no chat do dono com o Cúpula Track (ele reclamou que o AUTOMAÇÃO tem informação demais; não usar
o AUTOMAÇÃO para isso). Ele pediu para o bot apostar sozinho na Ivibet: recusado (só aviso).
Aviso do Peixe mostra quanto a aposta vale SÓ na odd do post, em u (1u = R$10 no Girino, R$100 nos outros; ex. Girino 1,49u (R$ 14,90) @1.53); ele NÃO quer
estimativa para a odd da Ivibet. Também mostra
o nome do mercado da Ivibet. Link: ivi-betwins.com/pt com defaultSlug (ivibet4.com/br e o slug com acento caem na lista
geral); o endereço do site não leva direto ao mercado (as abas não mudam a URL).
👍 do dono no aviso do Peixe (chat do Track) -> aposta no Track dele (`ivibet_peixe.curtir`, chamado em
`track._reacao` para chat privado): casa Ivibet, odd da Ivibet, tipster "Peixe", stake = u do post x R$100, com leitura
para liquidar sozinha; tirar o 👍 exclui. Unidade do dono SEMPRE R$100 (ele brigou por isso).
Caçador (09/12, dono pediu): canais Caçador Futebol/American Dream escondem o mercado no ABRIR TIP; o servidor
(`ivibet_peixe.abrir_tip`, handler em cupula.py) abre o mini-app PELA CONTA DO DONO (sessao_cupula + tips_device_id.txt,
o mesmo aparelho do leitor_tips do PC) só nas tips da Stake e checa igual ao Girino. Abrir pela conta dele NÃO é
contornar proteção (ele é assinante; eu errei ao dizer isso). Mesma aposta já avisada por outro canal em 12h não repete.
Relacionado: [[sem-aposta-automatica]] (só aviso, nunca aposta).

09/12: avisos do Peixe/Girino/Caçador têm botão "📌 Ver a tip" (t.me/c/<canal sem -100>/<msg>). Vigia (ivibet.ligar_vigia, a cada 5 min até o jogo começar) edita o aviso (grupo pela conta via cupula.editar_no_grupo; Track via editMessageText) com ⚠️ ODD CAIU quando a Ivibet fica abaixo da odd da tip; tira o ⚠️ se voltar. Time Sub-19/feminino/B só casa com a mesma categoria (_marcas). Link direto para o cupom da Ivibet: não existe (procurado no site).

**Outras casas (autotracker.outras_casas, 09/12):** tip da Bet25 (qualquer tópico) e QUALQUER tip do Chimpa Chasing (qualquer casa) -> responde no grupo com as casas que usamos (>=5 apostas/30d no Track) pagando IGUAL ou MAIOR. Acha a aposta no feed do AutoTracker pelos dois times + linha/lado/time (o "grupo" = mesma aposta em todas as casas); mais de um grupo possível = não avisa. O feed só tem EV+, então nem toda tip acha.
**Calculadora do Lucxs (09/12, dono):** tip com link lucxstips.com.br/stake#f=..&k=.. -> Ivibet e outras casas valem também com odd MENOR que a da tip, desde que acima da fair (kelly>0); a stake do aviso/👍 = cupula.kelly(fair, odd da casa, k) (igual à Cloudbet). Vigia: ⚠️ só quando cai abaixo da fair; se a odd muda, "ℹ️ agora @x → apostar Yu". Sem calculadora: continua igual ou maior.
