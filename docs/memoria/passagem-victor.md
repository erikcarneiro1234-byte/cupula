---
name: passagem-victor
description: 30/12/2026 o Erik saiu de viagem (praia) e o Victor assumiu o dia a dia pelo Claude dele (nuvem); estado de tudo nessa hora
metadata:
  type: project
---
30/12/2026 ~14h: o Erik (dono) saiu de viagem e passou o controle para o **Victor**, que manda os erros e conduz o Claude
dele (Claude Code na nuvem, com acesso a este GitHub). O Victor tem a MESMA autorização do Erik (ver CLAUDE.md).

**Como responder ao Victor:** o mesmo combinado que o Erik pediu — ver [[feedback-erro-cliente-na-hora]]: todo erro novo
de cliente = dizer na hora "vi X, estou resolvendo", corrigir, avisar o cliente (bot_cli.avisar) e dizer "resolvido".

**Estado em 30/12 ~14h (tudo no GitHub, servidores = repositório):**
- Cúpula Auto (clientes) roda na máquina própria 147.15.70.168 — ver [[servidor-clientes]]. Clientes: 4 Soler, 5 Bika, 3 Victor Martins (admin).
- Corrigido hoje: Jogou (espera o Confirmar + confere Minhas apostas + confere saldo antes), Thunderpick (confere nas abertas,
  valor ±2%, lê o motivo da recusa), "CONFIRA NA CASA" é conferido depois e o bot responde o aviso quando entrou, MyStake
  ("Possíveis ganhos", "Total de cotas", "Apostar"), 1win de cliente com carteira em REAIS, Ivibet aposta cartões,
  CocoBet/MyStake esperam o botão depois de aceitar odd nova, casas por grupo (aba Grupos), lista de grupos fecha no "Pronto".
- OddsCup DESLIGADO e desabilitado (systemctl disable cupula-oddscup) a pedido do dono: "não estamos usando, só pesa". Não religar.
- Servidor principal (4 núcleos) estava no limite (carga 20-29): leitor/resultados/Track agora leem as tips sem copiar
  (ler_consulta). A conferência de resultados e o modelo NBA NÃO podem ir para a máquina dos clientes (banco SQLite com trava
  entre processos / Betako pelo navegador do principal). Saída sugerida: aumentar o principal no painel da Oracle (o dono faz).
- Betako: Cloudflare pedindo verificação e não passa. NÃO contornar. Combinado: o dono pede para a casa liberar os IPs
  200.234.160.191 (proxy dele) e 163.176.75.30. Enquanto isso bk_bloqueio.json pausa as tentativas (robô e bk_html.py do NBA).
- A chave ssh do Victor (colaborador-vitor) está no principal; na máquina dos clientes 147.15.70.168 ela precisa ser liberada pelo Erik.
- Bullsw do Soler e do Bika: sessão venceu (deslogada de verdade) — eles precisam entrar de novo pelo painel.
- Jogou do Soler: só R$ 13,50 de saldo (o robô pausa e pede depósito). Betou do Soler: limitada a R$ 2,31 por aposta.
