---
name: planilha-jogos-do-dia
description: Padrão da planilha Google "Jogos do Dia - DD/MM" (Win To Nil 1st Half na Pinnacle) que o usuário quer todo dia
metadata:
  type: project
---
Fluxo (28/11/2026): lista de jogos de futebol do dia seguinte tirada de https://wncopa.com/ (seção "CAMPEONATOS COM JOGOS AMANHÃ", pelo Claude in Chrome; ler texto e montar "HH:MM A x B") -> `conferir_nil/jogos.txt` -> o USUÁRIO roda `conferir_nil/CONFERIR.bat` (Pinnacle é bloqueada para o Claude) -> `planilha.csv` -> Google Planilhas.

Padrão da planilha (modelo: "Jogos do Dia - 28/11", id 15RHsMB8vg8T3i3ODwzWUnm9pSSgetlh9t9maefNgMBE, conectores Google Sheets/Drive):
- Um ARQUIVO por dia, título "Jogos do Dia - DD/MM", uma aba "planilha".
- Colunas: Hora | Jogo | Liga | Win To Nil 1st Half | Link Pinnacle. Larguras 100/274/266/177/739 px.
- Cabeçalho fundo amarelo claro (rgb 1, 0.898, 0.6), tudo centralizado; Hora com formato hh:mm; link clicável.
- Valores da coluna D: "Tem", "Não tem o mercado Pinna", "Não está na Pinnacle" (e "Só <time>").
- Ordem por horário; o usuário começou nos jogos das 10:00 (tirou os que já tinham passado quando montou).

**How to apply:** para um dia novo, copiar o arquivo modelo (Drive copy_file), renomear e trocar os valores; não mudar o layout. Ver [[relatorio-metodo-ht]].
