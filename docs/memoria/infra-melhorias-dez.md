---
name: infra-melhorias-dez
description: Melhorias de 09-10/12/2026 — 2ª leitura (Claude), alarme de erro repetido, cartão único por tip, aba Hoje
metadata:
  type: project
---
O dono aprovou ("pode fazer tudo", 09/12/2026) a lista de melhorias:

- **segunda_leitura.py:** toda tip nova é lida também pelo Claude (Haiku, e o Sonnet se o Haiku discordar), sem ver a leitura das regras. Chamada em cupula._conferir_e_avisar antes dos avisos Ivibet/outras casas.
  - Se o Sonnet também discordar, a tip ganha "divergente" e esses avisos NÃO saem.
  - A lista fica em divergencias.json e no log "2ª leitura ... DIVERGENTE". Corrigir o leitor em lote; não mandar aviso ao dono.
  - Já pegou: "Mais de 2.5 gols e Sim" (combo), cartões da CopaWin "Mais/Menos Cartões - A vs B" (= total), handicap de games no tênis, time "1W".
  - O esquema do Claude não tem "set": o set não entra na comparação.
- **alarme.py:** o mesmo erro 5x em 10 min vira aviso no privado AUTOMAÇÃO (1x por hora). Bloqueio de site de fora (403/429/timeout/"bloqueado") é ignorado.
- **cartao.py:** os avisos Ivibet e "outras casas" da mesma tip ficam numa mensagem só (cartoes.json). A vigia da Ivibet edita só a parte dela. O 👍 no cartão planilha na casa de maior odd, com um botão por casa (track._curtir_outras).
- Aba "Hoje" no painel: feita e TIRADA em 10/12 ("não gostei"). Não oferecer de novo.
- O banco SQLite (banco.py) já existia desde 03/12: tips e Track.
- Separar o bot: 10/12 o Track virou o serviço `cupula-track` (track_servidor.py; cupula_servidor.TRACK_SEPARADO). Trava do Track entre processos (flock track.lock). Deploy: mudou só track_modelo.html/track_web.py -> reinicia só o cupula-track.
- Repetida ("mesma tip de novo") agora diferencia set/quarto: o Chimpa 29606, "1º set · Vencedor", tinha sido descartado como cópia da 29605.

- 10/12 (dono: "sim, só em últimos casos iguais a esse"): 2ª leitura TROCA a tip pela leitura do Claude quando Haiku e Sonnet leram a mesma coisa, diferente das regras (1 tip na msg, 1 aposta lida, jogo não começou, time do Claude é um dos dois). Só o mercado muda (odd/unidade/casa das regras; múltipla nova leva a odd do Claude). Marca `trocada_2a` + divergencias.json ("trocada": true): revisar esses e ensinar o leitor. Log: "2ª leitura … TROCADA".
