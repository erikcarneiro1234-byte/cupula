---
name: sombra-clv
description: Medição "sombra" do robô AutoTracker (17/12) — CLV pela Pinnacle das linhas da Golazo que o robô NÃO pega
metadata:
  type: project
---

17/12/2026: dono viu o painel OddsHub de um amigo (bot que pega bem mais na Golazo, fair mais otimista) e pediu a
medição. `aposta_auto_at.py` `_sombra`/`_fechamento_sombra`/`resumo_sombra`: grava em
`/opt/cupula/aposta_auto_at_sombra.json` (sem apostar) cada linha Golazo do feed que ficou de fora, mede CLV pela
Pinnacle nos 10 min antes; resumo por faixa de EV no `autotracker status`. Roda dentro do `cupula-oddscup`
(o atualizar_servidor.sh NÃO reinicia esse serviço: reiniciar à mão após mexer no aposta_auto_at.py).

**How to apply:** com ~100 medidas, avisar o dono se alguma faixa (EV 0–2% ou barradas no filtro) tem CLV médio
> +1,5% e >55% positivas → sugerir afrouxar o filtro. Ver [[aposta-auto-chimpa]].
