---
name: painel-amigo-nba
description: "PENDENTE — painel do amigo (apostas NBA dele na Bota Ficha) a ligar dentro do Track, aba abaixo do Ao vivo, com som"
metadata:
  node_type: memory
  type: project
  originSessionId: f8987b76-c628-4521-9cd6-ebc03bd9c009
  modified: 2026-12-24T04:04:06.338Z
---

24/12/2026: um amigo do dono (entende de NBA, método próprio validado, usa Bota Ficha) vai montar um site/painel que
mostra na hora as apostas que ele faz (vigia lê o "Minhas apostas" da conta dele e publica; Telegram opcional). Passei
ao dono um prompt para o Claude do amigo (painel web em tempo real, link "Abrir na Bota Ficha", odd mínima, peguei/não
peguei, sem aposta automática, sem contornar proteção).

Quando o site existir, o dono quer: uma aba/entrada no menu do Cúpula Track logo ABAIXO de "Ao vivo" com as apostas
dele chegando direto, e um APITO sonoro no computador a cada aposta nova. Ainda não começar ("depois a gente
conversa"). Ideia minha que ofereci: entrar também como tipster no Track para ver ROI/CLV dele.

**How to apply:** esperar o dono trazer o link/formato do site; aí ligar (CSP do track_modelo.html precisa liberar o
domínio dele em connect-src/frame-src, como fiz com o 365scores). Ver [[design-track-pen]], [[bot-superodds-pc]].

26/12 23h40: painel do Victor ligado (robô /opt/robo/victor_ponte.py copia as props NBA dele na Bota Ficha, tipster "Victor").
Stake vem em u do painel (unidade do Victor: R$150, depois ele passa para R$100). Dono: "Deixa como padrão pra mim também a
unidade de 100" -> victor_ponte UNIDADE = 100 (só para as apostas do Victor; as outras props do robô seguem R$50).
