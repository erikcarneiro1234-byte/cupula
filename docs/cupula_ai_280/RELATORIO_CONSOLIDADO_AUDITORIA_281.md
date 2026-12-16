# Cúpula AI 2.8.1: pacote de auditoria, chance dupla e timer

- **Data:** 15/12/2026.
- **Autoria:** Claude, o mesmo desenvolvedor. **Isto não é auditoria independente.** O pacote existe para que um auditor externo a faça.
- **Conteúdo:** só agregados. Nenhum nome, texto, ID ou valor em reais.

**Restrições cumpridas:**
- nenhuma versão nova;
- Cúpula original sem alteração e sem reinício;
- nenhum dado real transmitido;
- nenhuma API paga;
- timer **não** ativado.

## 1. Pacote de auditoria (`CUPULA_AI_281_AUDITORIA.zip`)

| Pasta | Conteúdo | Como foi verificado |
|---|---|---|
| `codigo/` | Cópia exata de `/opt/cupula-ai`, tirada do servidor por `tar` | Os 131 hashes do `HASHES_2.8.1.txt` conferem no servidor e na cópia. Em produção: root, arquivos 644, pastas 755, sem `__pycache__` |
| `MANIFESTO_SHA256.txt` | Hash de **todos** os arquivos do pacote | Gerado no fim da montagem |
| `testes/` | Saída de `python3 -m unittest discover -s tests -v` no servidor (Python 3.12.3), isolado e sem rede | **164 testes OK, 0 pulados** |
| `configuracao/` | Unit `cupula-ai-shadow.service`, sysusers, tmpfiles (cópias de `/etc`) e `systemd-analyze security` | Cópias idênticas às de `/etc` (byte a byte); exposição **0,6 SAFE** |
| `memoria/` | Esquema real do `profile.db` (16 objetos), `schema.sql` de referência e contagem de linhas por tabela | Só estrutura e contagens, **sem conteúdo** |
| `fixtures_sinteticas/` | Fixtures dos testes (315 descrições geradas pela função original a partir de tips inventadas, mais as dos testes anteriores) e a reprodução sintética da chance dupla | Varridas contra os trechos reais (item 4) |
| `chance_dupla/` | Scripts da verificação (item 2), o executor isolado e a saída sintética | Os scripts imprimem só indicadores |
| `timer/` | Timer, ativar, desligar, acompanhar e plano de 7 dias | Ver item 3 |

**Para o auditor:**
1. Confira `sha256sum -c MANIFESTO_SHA256.txt`.
2. Dentro de `codigo/`, confira `sha256sum -c HASHES_2.8.1.txt`.
3. Rode `python3 -m unittest discover -s tests -v`.

## 2. Os 28 casos de chance dupla × leitor original

**Método:** o leitor original (`/opt/cupula/resultados.py`) foi importado **sem nenhuma alteração** numa unidade isolada do systemd:
- sem rede;
- só leitura;
- usuário descartável;
- `.env`, sessões e banco de dados fora do alcance.

Em cada caso, rodei `entender()` sobre o mesmo texto e acompanhei a execução linha a linha (`sys.settrace`), **sem alterar o código**. Nenhum texto saiu da máquina, só indicadores.

### Resultado

| | Casos |
|---|---|
| O leitor original **de hoje** ainda produz exatamente a leitura das regras | **27** |
| O leitor de hoje vai por outro caminho (lê como mercado "empate") | 1 |
| Os 27 passam pelo mesmo ramo do código (`_entender_geral`, linhas 3640–3647) | 27 |
| Nesses 27, o lado capturado termina com a palavra "Empate", mas vem com palavras anteriores grudadas | **27 de 27** |
| A função original `_time_citado`, aplicada ao outro lado, dá **o mesmo time da leitura do Claude** | **27 de 27** |

### Causa (comprovada no código)

1. A tip chega com a seleção em linha própria: "… Chance Dupla↵Empate ou <Time>".
2. O leitor junta as linhas com espaço (`t = " ".join(bruto.split())`).
3. A expressão do ramo chance dupla, `(empate|[A-ZÀ-Ú][\wÀ-ú.' -]{2,40}?)\s+ou\s+(…)`, começa na primeira palavra com maiúscula que vem antes. O lado capturado vira "Chance Dupla Empate", e não "Empate".
4. O teste `x.lower() == "empate"` falha, e o resultado sai `com_empate=False` e `time=None`. A aposta "Empate ou Time B" (X2) vira "Time A ou Time B" (12).

**Reprodução com textos inventados** (`fixtures_sinteticas/chance_dupla_sintetico_saida.json`):

| Texto inventado | Leitura do original | Correto? |
|---|---|---|
| "Alfa FC vs Beta FC↵Chance Dupla↵Empate ou Beta FC↵Odd 1.50" | sem empate | ❌ |
| Mesmo formato, "Beta FC ou Empate" | sem empate | ❌ |
| "Alfa FC x Beta FC \| Chance dupla \| Empate ou Beta FC \| 1.50" | Beta ou empate | ✅ |
| "Futebol · Alfa FC - Beta FC↵Beta FC ou Empate 1,50 \| Chance dupla" | **Alfa** ou empate | ❌ (time errado) |

O último caso é um **segundo defeito** (time errado), também comprovado com texto inventado. Ele **não apareceu** nos 28 reais: nos 27, o time bate com o do Claude.

### Comprovado × suspeita

| Classificação | Casos | Por quê |
|---|---|---|
| **Comprovado no código: "ou empate" perdido** | **27** | O caminho exato foi reproduzido. O texto contém "Empate ou <time>" e o próprio leitor descarta o empate. A leitura correta sai das funções do próprio leitor |
| **Comprovado: divergência de time** | 27 (os mesmos) | **Não é um erro à parte.** É consequência do anterior: sem empate, o leitor não guarda time |
| Suspeita | 1 | Outro caminho do código (mercado "empate"). O texto tem "Empate ou", mas a causa não foi reproduzida |
| Erro de time em casos reais | 0 | O 2º defeito só existe no teste sintético |

**Limite:** "comprovado" significa comprovado na lógica do leitor diante do texto publicado. Ninguém confirmou à mão cada aposta.

### Situação atual dessas tips e efeito no resultado

**25 tips já estão com a leitura corrigida** (24 comprovadas + a suspeita), trocadas pela 2ª leitura automática que já existe na Cúpula:
- em 21 dá para recalcular pelo placar, e **o status gravado bate nos 21**;
- 4 não têm placar legível.

**3 tips comprovadas continuam com a leitura errada** e foram liquidadas por ela:

| | Valor |
|---|---|
| Mudanças de resultado | 2 green → red e 1 red → green |
| Lucro gravado | **+1,94 u** |
| Lucro pela leitura correta | **−0,64 u** |
| **Diferença** | **2,58 u a mais** no lucro das tips, cerca de 0,24% do lucro total |
| Stake das 3 | 5,3 u |

**Nada foi corrigido.** Pelas suas regras, só com a sua decisão.

### O que eu recomendaria (não aplicado)

1. **Prioridade 1:** no ramo chance dupla (`resultados.py`, linha 3644), aceitar um lado que **termina** em "empate", e não só um lado igual a "empate". Assim, "Chance Dupla Empate" passa a contar como empate. Vale pegar o time do outro lado (o que `_time_citado` já faz certo) e incluir os textos inventados acima nos testes do leitor.
2. **Prioridade 2:** reliquidar as **3 tips** depois de conferir. Hoje o lucro está 2,58 u maior do que deveria.
3. **Prioridade 3:** limitar o lado capturado ao trecho depois do nome do mercado, para evitar o 2º defeito (time errado quando os nomes dos dois times vêm grudados antes da seleção).

## 3. Timer de 30 minutos (preparado, **desligado**)

| Item | Estado |
|---|---|
| Arquivo do timer | `/opt/cupula-ai/deploy/cupula-ai-shadow.timer`, coberto pelo manifesto: 10 min depois do boot, a cada 30 min, atraso aleatório de até 2 min, execuções perdidas não são repetidas. `systemd-analyze verify` sem erros |
| Scripts | Em `/home/ubuntu/cupula-ai-timer/` (pasta 700): `ativar_timer.sh`, `desligar_timer.sh`, `acompanhar.sh`, sintaxe conferida. Também no ZIP |
| Proteções do `ativar_timer.sh` | Só liga se o código bater com o manifesto, a última execução não tiver falhado e os 4 serviços da Cúpula estiverem ativos |
| Timer instalado no systemd | **Nenhum** (`list-timers`: 0) |
| `acompanhar.sh` testado agora | Execuções ok 3, falhas 0, CPU máxima 2,86 s, 124 MB, integridade ok, 0 arquivos fora da pasta, 4 serviços ativos com 0 reinícios |
| Leitura segura | A Cúpula grava os JSON de forma atômica (arquivo temporário + rename), e cada execução monta o arquivo atual só para leitura. Não há risco de ler arquivo pela metade |
| Custo previsto | Cerca de 48 execuções por dia × 2,9 s de CPU = **~2,3 min de CPU por dia**, com limite de 25% de um núcleo e 1 GB de memória |

**Plano de 7 dias** (`timer/PLANO_7_DIAS.md`):
- uma verificação diária com `acompanhar.sh`;
- tabela para anotar os números;
- dedup diária: incidentes novos = divergências novas + marcas novas;
- privacidade e comparação financeira no dia 1 e no dia 7;
- **8 critérios de parada**: falhas, tempo acima de 60 s, memória acima de 400 MB, qualquer problema nos serviços da Cúpula, integridade, código diferente do manifesto, duplicação, trecho real nas saídas, ação automática;
- decisão no dia 7: manter, espaçar o intervalo ou desligar.

**Para ativar, quando você autorizar:**

```
sudo sh /home/ubuntu/cupula-ai-timer/ativar_timer.sh
```

## 4. Privacidade do pacote

| Verificação | Resultado |
|---|---|
| Base da varredura | 46.383 trechos reais procurados em todos os arquivos do pacote, no servidor |
| Tipsters reais | 4 coincidências. Todas são palavras genéricas de 5–6 letras que também existem no código da Cúpula original |
| Usuários | 0 |
| Chaves/IDs reais | 3 de 15.676. Todas são palavras genéricas de 6 letras |
| Mensagens do privado | 0 |
| Valores em reais, tokens, `.env`, sessões | Nenhum |
| Fixtures novas da 2.8 | Só nomes inventados. Coincidências apenas em descrições genéricas ("Total Over 2.5") |
| **Aviso: fixtures herdadas da 2.6.x** (dentro de `codigo/`) | 3 textos de tip começam igual a 3 tips reais (casa, jogo e jogador; sem números, @ ou links), com o tipster trocado por "Tipster A/B". Ficaram porque fazem parte do código instalado coberto pelos hashes. Se o pacote for para fora, faço uma cópia com esses 3 textos trocados |
| Saídas da verificação da chance dupla | Só indicadores (sim/não, contagens, tamanhos). Nenhum texto |
| Banco da memória | Só o esquema e as contagens, sem linhas |

## 5. O que não foi feito

- Nenhuma correção no leitor nem nas tips.
- Nenhum reinício.
- Nenhum timer ligado.
- Nenhuma versão nova.
- Nenhuma mensagem no grupo.
