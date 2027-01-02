---
name: multi-contas-cliente
description: Dono (29/12) — cliente pode ter várias contas na mesma casa (igual ele na 99play/Betaro/Velvet); permitido pelos donos das casas
metadata:
  type: project
---
29/12/2026 o dono: o cliente precisa poder conectar MAIS DE UMA CONTA na mesma casa ("quantas o cliente quiser"), na aba
Casas do painel, e o robô aposta em todas — igual o robô do dono faz na 99play, Betaro e Velvet. "Isso também está permitido
pelos donos das casas." Ver [[casas-autorizadas]], [[contas-casas]], [[venda-automacao-clientes]].
**How to apply:** cada conta = um perfil de navegador separado do cliente (mesmo proxy do cliente); valor da tip dividido
entre as contas como no robô do dono ([[bot-superodds-pc]]: divide arredondando PARA CIMA) ou cheio em cada — confirmar.
Proxy (dono, 29/12): o plano dá UM proxy por cliente (conta principal de cada casa). Cada conta a mais precisa de um proxy
próprio que o CLIENTE paga e manda; a gente cadastra o proxy naquela conta (conta 2, 3, 4...). "Aí vai do risco dela."
FEITO 30/12: conta a mais = chave "casa~N" (ex. betou~2) na tabela casas, com coluna proxy própria. Cliente toca "➕ Outra conta"
na aba Casas; fica "aguardando proxy" até o dono salvar o proxy dela (Admin, no cartão do cliente). Robô aposta a tip em todas as
contas ligadas da casa; Valores → "Valor cheio em cada conta" (padrão) ou "Dividir" (arredonda para cima, R$1). Limite do plano conta casas, não contas.

**MUDOU 30/12 à noite (Victor, depois de a tip de 0,65% do Bika entrar cheia em 10 contas da BR365 = R$ 610):** o valor da tip é o TOTAL.
O robô usa UMA conta até o limite da aposta (🚦 do post, ou o máximo que a casa aceitar no bilhete) e só passa para a próxima se faltar valor
("vale 1,20% = 120: uma conta 50, outra 50 e a outra 20"; "não faz sentido passar em todas nem picado"). Nunca passa do total; sobra < R$ 5 fica
de fora. Rodízio: começa pela conta há mais tempo parada. Conta sem saldo/deslogada = tenta a próxima com o mesmo valor; dúvida se entrou = para.
`contas_modo` = "partes" (padrão) ou "cheio" (só quem escolhe; a soma respeita o máximo por aposta). `contas_valor` antigo é ignorado, porque o
painel gravava "cheio" sozinho. Código: robo_cli.py repartir/valores_contas/rodizio/_proxima_conta; teste: testes/clientes_contas.py.
Odd (Victor): vale a odd JUSTA da tip (>= justa aposta, abaixo nao, nos dois sentidos); sem justa, ate 2% abaixo da odd da tip.
Filtro por limite (aba Filtros, `lim`): tip acima do limite ou sem limite escrito não é apostada. Motivos na tela: `texto_claro`.
Aporte (30/12 21:29, Bika: R$ 25 em cada conta): a diferença também é um total só, e conta tudo o que já está na linha em todas as contas (`ja_apostado`).

**31/12 (Victor): superodd, o que falta vai nas casas CLONES** ("se vale 9% e tinha 4 contas na BR365, ele deveria poder passar o resto nos clones").
Vale para o tópico Superodds e para os canais do Peixe (Águas etc.). `SO_CLONES` em robo_cli.py = ordem de tentativa. Lista do Victor: 99play + Trunfobet;
BR365 + Velvet + Betaro. Conferido nas listas públicas (31/12 10:40): BR365 = Trunfobet e Velvet = Betaro (20 de 20 números iguais), outros pares 0; por isso
a BR365 tenta a Trunfobet primeiro. Nunca passa do total da tip; filtro/grupo do cliente valem na clone; casa sem a superodd é pulada. A mesma superodd
postada depois pela clone não é apostada de novo.
**Sem recibo (Bika, Al Ittihad, conta 9 da BR365: faltaram R$ 50):** casas da plataforma da BR365 → lê o saldo 3x em ~1 min: caiu exatamente o valor =
entrou; 3 leituras iguais = não entrou e o valor vai para a próxima conta; qualquer outra coisa = "CONFIRA NA CASA", sem repetir (`_entrou_pelo_saldo`).
**Nome da conta nos avisos:** "99play · joao.silva" (só o que vem antes do @; clientes/apelido.py lê das respostas da casa logada; o cliente pode mudar no cartão da casa).
31/12 11:11: 3 superodds da 99play não existiam na Trunfo nem na BR365 e viraram 24+ tentativas (o Bika não tem a 99play conectada). Agora `ver_clones` olha a
lista pública das casas ANTES e só manda para a clone que tem a mesma superodd (se não der para ver, tenta como antes).
**Lista final dos clones (Victor, por escrito, 31/12 11:33): BR365 = Trunfobet; Velvet = Betaro; 99play sem clone** (`SO_CLONES`; vale no lugar do que está acima).
Jogou (31/12, Soler): o texto fixo "Odd mudou até 5%" do bilhete escondia a recusa da casa; agora só conta o texto que aparece depois do clique, vai para o log com o saldo, e tenta de novo UMA vez só com nº em aberto e saldo iguais. Teste: testes/clientes_jogou.py.
- 31/12 (Bika, Thunderpick): a verificação da casa aparecia na NOSSA conferência depois do "Terminei" (navegador sem tela), e o painel dizia "a casa não deixou entrar" sem saber. Agora pergunta se a pessoa viu o saldo: sim = conecta (`/janela_sim`; se não estiver logada o robô não aposta e avisa), não = casa barrou. Não se tenta passar pela verificação.
- 31/12 (Victor): a casa só aceita uma parte do valor -> o robô aposta a parte e avisa quanto faltou (`_aceita_menos`, `_max_da_casa`, `_digita_de_novo`); o que falta vai para a próxima conta/clone. Só repete quando está provado que a 1ª não entrou.
- 31/12 (Bika, BR365 50+50+50+10): R$ 10 não entraram em 2 contas (sem recibo, saldo igual) e deu erro na 3ª; a menor que já entrou no dia foi R$ 16 (mínimo da casa: suspeita, não provado). `junta_sobra`: a última conta leva pelo menos R$ 20 (50+50+40+20). Tip que não cabe nas contas: aviso de quanto falta (`_avisa_falta`).
- 31/12 (Bika, Betou): bilhete com 0 seleções -> põe a seleção de novo, uma vez, antes de desistir.
- 31/12 (Bika, BR365 conta 5, Spurs 1º tempo 12:59: 2 seleções no bilhete; as outras contas entraram): limpa, abre página nova e monta de novo uma vez; repetiu = o valor vai para a próxima conta. O registro agora mostra o que estava no bilhete (origem da 2ª seleção: não provada).
