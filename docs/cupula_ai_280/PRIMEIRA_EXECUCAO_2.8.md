# Cúpula AI 2.8.1: instalação e 1ª execução com dados reais

- **Data:** 15/12/2026, entre 13:09 e 13:12 (BRT).
- **Autoria:** desenvolvedor (Claude). Não é auditoria independente.
- **Conteúdo:** só agregados, sem nomes, textos, IDs nem valores em reais.
- **Pedido cortado:** a mensagem terminou em "não reinicie seus serviços e não…". Mantive todas as proibições anteriores: sem apostas, sem correções automáticas e sem APIs pagas.

## 0. Antes de instalar: ajuste pedido

**Versão 2.8.1:** "uma correção registrada não prova erro em todos os campos da leitura original".

**Como fica agora:**
- Cada campo que diverge é comparado com o valor **atual** da tip:
  - igual à leitura do Claude e diferente das regras: **campo corrigido**;
  - igual às regras: **campo mantido**;
  - qualquer outra coisa: **inconclusivo**.
- A marca `corrigida_a_mao` sozinha, sem divergência, vira "correção registrada, campo não identificado" e **não conta como erro de leitura**.

**Testes:** novo teste cobrindo isso; total de **164 OK**.

**Pacote:** `CUPULA_281_LEARNING_REAL.zip`, SHA-256 `7382c1d3…c3b1eb`.

## 1. Backup e rollback

| Item | Estado |
|---|---|
| Local | `/var/backups/cupula-ai/2.7-20261215-130912`. Pasta 700 root, arquivos 600, 1,4 MB. Fica **invisível para o Shadow** (`InaccessiblePaths`) |
| Conteúdo | `codigo.tar` (`/opt/cupula-ai`), `memoria.tar` (`/var/lib/cupula-ai`, com donos e permissões), `config.tar` (unit, sysusers, tmpfiles), cópia SQLite consistente (`integrity_check ok`), `MANIFESTO.sha256`, `rollback.sh` (700) |
| Consistência | Feito com o serviço **parado** (oneshot inativo, sem timer) |
| Teste de restauração | Restaurado numa pasta separada: **código, memória e permissões idênticos** byte a byte; manifesto confere |
| Rollback rápido | O código anterior também ficou em `/opt/cupula-ai.prev-2.7` |

**Rollback completo:**

```
sudo /var/backups/cupula-ai/2.7-20261215-130912/rollback.sh
```

O script não apaga nada: o estado atual é renomeado para `*.rollback-<data>`.

## 2. Instalação

- Os arquivos 2.8.1 foram extraídos para `/opt/cupula-ai.new` (root, 644/755); os 131 hashes do `HASHES_2.8.1.txt` conferem.
- Depois houve a troca atômica de pastas.
- **Unit, usuário e permissões continuam os mesmos**: o arquivo do serviço é idêntico ao instalado.
- **Timer:** não existe. O serviço está `inactive` e `static`.

## 3. Divergências interpretadas

| | 2.7 | 2.8.1 |
|---|---|---|
| Divergências na fonte | 146 | 147 (1 nova durante as execuções) |
| **Interpretadas** | **0 (0%)** | **144 (98,0%)** |
| Não interpretadas | 146 | 2 (formato não reconhecido) + 1 (tip não existe mais) |
| Leituras múltiplas do Claude (" \| ") | — | 0 |

## 4. Classificação

| Categoria | Divergências | Motivo |
|---|---|---|
| **Suspeita** | **144** | 103 troca automática (Haiku e Sonnet concordaram); 28 pendentes (os dois modelos discordam das regras); 13 tip mudou para a leitura do Claude **sem marca de correção** |
| Comprovada | 0 | Nenhuma divergência tem marca de correção manual. Sem marca, nada vira "comprovada" |
| Legítima | 0 | — |
| Inconclusiva | 3 | 2 formato não reconhecido, 1 tip ausente |

- **Por campo:** 167 campos divergentes, sendo 166 suspeitos e 1 inconclusivo.
- **Distribuição:** mercado 62 · time/jogador 54 · `com_empate` 28 · linha 7 · estatística 7 · lado 5 · período 3 · pernas 1.

### Marcas das tips

| Marca | Quantidade | Classificação | Observação |
|---|---|---|---|
| Odd corrigida pelo 2º leitor | 21 | **Comprovada, só no campo odd** | 15 reduções e 6 aumentos; mediana absoluta 0,40 |
| Linha corrigida | 1 | Comprovada, só no campo linha | — |
| `corrigida_a_mao` | 188 | **Correção registrada, campo não identificado** | Não conta como erro de leitura |
| `reconferida` | 2.316 | Legítima | Checagem pós-jogo |
| `registrada_a_mao` | 36 | Legítima | — |
| `fonte_corrigida` | 1 | Inconclusiva | — |

**Erros de leitura comprovados por humano com campo identificado: 0.**

**Correções comprovadas com campo identificado: 22** (21 de odd e 1 de linha, pelo 2º leitor).

## 5. Padrões recorrentes (14)

| # | Mercado | Campo / direção | Casos | Tipsters | Categoria | Causa provável (hipótese) | Exemplos |
|---|---|---|---|---|---|---|---|
| 1 | chance_dupla | time/jogador trocado | 28 | 2 | suspeita | Time diferente | — |
| 2 | chance_dupla | `com_empate` ausente nas regras | 28 | 2 | suspeita | Regras sem "ou empate" | None → True |
| 3 | jogador | mercado trocado | 15 | 2 | 14 suspeitas, 1 inconclusiva | Mercado confundido | jogador → estat_time / total / combo |
| 4 | total | mercado trocado | 14 | 4 | suspeita | Mercado confundido | total → time_total / total_games / jogador |
| 5 | jogador | jogador trocado | 11 | 4 | suspeita | Outro nome | — |
| 6 | handicap | mercado trocado | 9 | 3 | suspeita | Mercado confundido | handicap → handicap_games / handicap_escanteios / dnb |
| 7 | vencedor | time trocado | 9 | 3 | suspeita | Adversário ou outro nome | — |
| 8 | combo | mercado trocado | 7 | 4 | suspeita | Mercado confundido | escanteios → handicap_escanteios; combo → jogador |
| 9 | vencedor | mercado trocado | 7 | 1 | suspeita | Mercado confundido | vencedor → vence_tempos / combo |
| 10 | jogador | estatística trocada | 5 | 2 | suspeita | Estatística confundida | PA → PRA; REB → PR |
| 11 | cartoes | time trocado | 4 | 2 | suspeita | — | — |
| 12 | handicap_escanteios | período ausente nas regras | 3 | 1 | suspeita | 1º tempo não detectado | None → 1t |
| 13 | jogador | linha menor | 3 | 2 | suspeita | Número errado virou a linha | 2,0→0,5; 3,5→2,5; 4,5→2,5 |
| 14 | time_total | mercado trocado | 3 | 2 | suspeita | Mercado confundido | time_total → total |

> Os padrões 1 e 2 são **os mesmos 28 casos** e indicam uma causa só: as regras leem "Chance dupla" sem o time e sem "ou empate", enquanto a 2ª leitura vê "<time> ou empate".
>
> Nos padrões de "time/jogador trocado" (1, 5, 7 e 11), parte pode ser só **grafia diferente** do mesmo nome. A comparação aceita palavras em comum, mas não resolve abreviações.

## 6. Mercados mais problemáticos

| Mercado | Divergências | Tips | Taxa | Vezes a média |
|---|---|---|---|---|
| **chance_dupla** | 28 | 107 | **26,2%** | **21,6×** |
| handicap_escanteios | 4 | 86 | 4,7% | 3,8× |
| time_total | 4 | 129 | 3,1% | 2,6× |
| escanteios | 4 | 132 | 3,0% | 2,5× |

Mercados novos ainda sem conferência automática: **122**, de 137 cadastrados.

| Família | Sem conferência | Ocorrências |
|---|---|---|
| outros | 45 | 148 |
| jogador | 21 | 38 |
| gols | 13 | 27 |
| total | 9 | 11 |
| vencedor | 8 | 15 |
| cartões | 7 | 16 |
| escanteios | 6 | 8 |
| handicap | 5 | 5 |
| estatísticas | 3 | 3 |
| ambas | 2 | 4 |
| criar aposta | 2 | 5 |
| tênis | 1 | 3 |

## 7. Recomendações (todas, ordem de prioridade do sistema)

"Confiança" é a força do sinal: número de casos, tipsters distintos e concordância entre os modelos. **Nenhuma** recomendação de leitura tem correção humana comprovada; são suspeitas consistentes, não erros provados.

| # | Confiança | Recomendação | Evidências |
|---|---|---|---|
| 1 | alta | Ensinar os mercados novos mais frequentes (122 sem conferência; família "outros" lidera com 45) | 122 mercados |
| 2 | alta | Conferir qual time é escolhido em chance_dupla | 28 suspeitas, 2 tipsters *(mesma causa da #3 e #12)* |
| 3 | alta | Conferir o "ou empate" em chance_dupla (regras sem; Claude com) | 28 suspeitas, 2 tipsters |
| 4 | alta | Ver se o OCR da 1ª leitura pega a odd certa (21 corrigidas pelo 2º leitor, 14 em props de jogador) | **21 comprovadas** (campo odd) |
| 5 | alta | Não ler "jogador" quando é outro mercado (→ estat_time / total / combo) | 15 casos: 14 suspeitas, 1 inconclusiva; 2 tipsters |
| 6 | alta | Não ler "total" quando é outro mercado (→ time_total / total_games / jogador) | 14 suspeitas, 4 tipsters |
| 7 | alta | Conferir qual jogador é escolhido nas props | 11 suspeitas, 4 tipsters *(pode incluir grafia)* |
| 8 | alta | Não ler "handicap" quando é handicap de games/escanteios ou DNB | 9 suspeitas, 3 tipsters |
| 9 | alta | Conferir qual time é escolhido em "vencedor" | 9 suspeitas, 3 tipsters *(pode incluir grafia)* |
| 10 | alta | Conferir a separação/mercado nas múltiplas (combo) | 7 suspeitas, 4 tipsters |
| 11 | alta | Conferir a estatística das props (PA→PRA, REB→PR) | 5 suspeitas, 2 tipsters |
| 12 | média | Priorizar testes de chance_dupla (21,6× a média) | 28 de 107 tips |
| 13 | média | Não ler "vencedor" quando é vence_tempos/combo | 7 suspeitas, **1 tipster** |
| 14 | média | Conferir qual time é escolhido em cartões | 4 suspeitas, 2 tipsters |
| 15 | média | Não ler "time_total" quando é total do jogo | 3 suspeitas, 2 tipsters |
| 16 | média | Conferir qual número vira a linha nas props | 3 suspeitas, 2 tipsters |
| 17 | média | Detectar "1º tempo" em handicap de escanteios | 3 suspeitas, 1 tipster |
| 18 | baixa | Priorizar testes de escanteios (2,5× a média) | 4 de 132 |
| 19 | baixa | Priorizar testes de handicap de escanteios (3,8×) | 4 de 86 |
| 20 | baixa | Priorizar testes de time_total (2,6×) | 4 de 129 |

**Minha leitura:** o ganho mais concreto é a **#2/#3/#12 (chance dupla)**, que é uma causa só, com 26% de divergência no mercado. Depois vêm a #5/#6/#8 (mercado confundido) e a #4 (odd nas props). Nada foi corrigido automaticamente.

## 8. Resultados financeiros: 2.7 × 2.8

**Mesmos dados, mesmo momento:** rodei as duas versões dentro de uma mesma unidade isolada, então leram exatamente o mesmo arquivo.

| | 2.7 | 2.8.1 |
|---|---|---|
| Tips: liquidadas / ROI | 10.248 / 6,2059% | 10.248 / 6,2059% |
| Tips: lucro / stake | +1.082,00 u / 17.435,11 u | igual |
| Track: liquidadas / ROI | 9.558 / 9,0787% | 9.558 / 9,0787% |

**Resultado: idêntico em todas as métricas.** Os valores em reais do Track são iguais ao centavo; ficam fora deste documento. A 2.8 não mudou nenhum cálculo financeiro.

**Novos registros** (execução das 12:35 × 13:09):

| | 12:35 (2.7) | 13:09 (2.8.1) | Diferença |
|---|---|---|---|
| Tips na fonte | 11.937 | 11.949 | **+12** |
| Tips liquidadas | 10.245 | 10.248 | +3 |
| Stake das tips | 17.429,31 u | 17.435,11 u | +5,80 u |
| Lucro das tips | +1.087,80 u | +1.082,00 u | −5,80 u |
| ROI das tips | 6,24% | 6,21% | −0,03 p.p. |
| Apostas do Track | 10.544 | 10.553 | +9 (nenhuma liquidada nova; ROI igual) |

As 3 tips liquidadas no intervalo somaram stake de 5,80 u e lucro de −5,80 u, ou seja, perderam o valor inteiro. **A diferença vem só dos registros novos.**

## 9. Preservação da memória da 2.7

| Verificação | Resultado |
|---|---|
| 146 evidências da 2.7 | **Todas presentes e idênticas** (hash igual antes e depois) |
| 146 registros de histórico da 2.7 | **Idênticos** (hash igual) |
| IDs dos 146 incidentes | **Mesmos IDs** (hash igual) |
| Classificação dos incidentes antigos | Atualizada (`inconclusivo` → `suspeito` etc.), com **nova linha no histórico**; o estado antigo continua registrado |
| Integridade SQLite | `ok` |
| Memória agora | 357 incidentes = 146 da 2.7 + 1 divergência nova + 210 marcas (188 + 21 + 1); 503 evidências; 503 históricos |

## 10. Deduplicação (duas execuções e mais um teste)

**Execuções pelo serviço (dados reais ao vivo):**
- 1ª: 356 incidentes e 502 evidências.
- 2ª: 357 e 503.
- A única diferença é **1 divergência nova** que a Cúpula registrou entre as duas execuções. Nenhum registro antigo foi duplicado.

**Teste com os dados congelados:** a 2.8.1 rodou 2 vezes sobre o mesmo arquivo, com memória nova.
- Contagens iguais nas duas: 357/357/357/357.
- **Relatório idêntico.**

## 11. Privacidade

| Verificação | Resultado |
|---|---|
| Arquivos de saída | Só `identity.key`, `profile.db`, `profile-report.json` e `shadow-report.json`, todos 0600, 869 KB no total |
| Busca de **46.453 trechos reais** nas saídas (textos, OCR, tipsters, times, jogadores, usuários, casas, chaves, mercados) | 3 coincidências, conferidas sem exibir o conteúdo: são **palavras genéricas do vocabulário do sistema**. Duas existem no código da Cúpula AI; a outra é parte de um rótulo fixo de 18 letras. **Nenhum dado real vazou** |
| Nomes de time e jogador | Só pseudônimos (`N_…`) |
| Arquivos fora de `/var/lib/cupula-ai` | 0 |
| Alterações em `/opt/cupula` | 0 |
| Rede | Sem rede (`PrivateNetwork` e `IPAddressDeny`) |

## 12. Recursos e saúde

| | 2.7 (12:35) | 2.8.1 (execução 1) | 2.8.1 (execução 2) |
|---|---|---|---|
| Tempo total | 11,3 s | 11,4 s | 11,3 s |
| CPU | 2,85 s | 2,86 s | 2,84 s |
| Memória máx. | — | 124 MB | 124 MB |

- **Capacidade:**
  - 11.949 de 250.000 registros;
  - ritmo de 7.451 tips liquidadas em 30 dias;
  - cerca de **32 meses até o teto**;
  - nenhum aviso;
  - arquivo de tips com 14,6 MB de 256 MB.
- **Serviços originais:**

| Serviço | Estado | Reinícios | PID | Memória |
|---|---|---|---|---|
| cupula | ativo | 0 | mesmo | 3.997 → 4.035 MB (oscilação normal) |
| cupula-track | ativo | 0 | mesmo | igual |
| cupula-oddscup | ativo | 0 | mesmo | igual |
| caddy | ativo | 0 | mesmo | igual |

- **Carga do servidor:** 1,11 → 1,20.
- **Erros nos logs:** 0.

## 13. Estado final

- **Instalado:** 2.8.1 em `/opt/cupula-ai`.
- **Backup:** completo, com rollback testado.
- **Serviço:** inativo, **sem timer**.
- **Limpeza:** todos os arquivos temporários do teste foram removidos.
- **Cúpula original:** não foi alterada, e nenhum serviço foi reiniciado.
