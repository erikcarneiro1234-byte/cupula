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
