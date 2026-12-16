# Verificação direcionada: Cúpula AI 2.6.4 (Learning Engine)

**Data:** 15/12/2026.

**Pacote:** `CUPULA_264_COMPLETO.zip`
- 62 arquivos, 108.578 bytes.
- SHA-256: `d3d2cdce…8b85` (confere com o informado).

**Ambiente:** Windows 11 e Python 3.13.15. A execução usou uma cópia isolada do pacote e uma home fictícia.

**Mudanças em relação à 2.6.3.1:**
- **Novo:** `learning264.py` e `tests/test_learning264.py`.
- **Alterado:** `memory263.py`, só para a correção do V7.
- **Idênticos byte a byte:** `analytics.py`, `foundation.py`, `engine.py`, `main.py`, `core.py` e `schema.sql`.

**Hashes de integridade:**
- A lista completa está em `hashes_pacote_264.txt`. Os 62 hashes eram iguais antes e depois da execução.
- Principais arquivos:

| Arquivo | SHA-256 (início) |
|---|---|
| `learning264.py` | `11a0adeddc4b1cdb…` |
| `memory263.py` | `b80aa15d966f9916…` |
| `analytics.py` | `245da9420303c93e…` |
| `tests/test_learning264.py` | `0014cd994c9a26d1…` |

---

## 1. Escritas inspecionadas antes da execução

| Função | O que escreve |
|---|---|
| `learning264.registry()` | O banco do registro de revisões, criado com `safe_output`. Precisa estar dentro da pasta de trabalho, fora do pacote e fora de `/opt/cupula` |
| `read_memory()` | Nada: abre a memória **somente leitura** (`mode=ro`) e também exige caminho dentro da pasta de trabalho |
| `declare()` | Grava em `review` |
| `evaluate()` | Grava em `result`. **Toda avaliação escreve no registro** |
| CLI | Só imprime |
| `memory263.initialize` | Migração v1 → v2, com a integridade checada antes de começar e de novo antes do commit |

**Após a execução:**
- foi criada apenas a raiz de trabalho, na home fictícia, e ela terminou vazia;
- a home real, `C:\opt` e a cópia de execução não foram tocadas.

## 2. Testes

| Execução | Resultado |
|---|---|
| `python -B -m unittest discover -s tests -v` (Windows) | **108 testes OK, 2 pulados** (symlink, que exige privilégio no Windows); 5,7 s |
| Cenários próprios (`verif264.py` / `verif264.json`) | Detalhados na seção 3 |

Os cenários próprios usaram:
- uma importação normal pelo `main.run` com 7 tips sintéticas (Over/Under com e sem odd, basquete, mercado não suportado, odd malformada e linha enorme);
- um banco **real da 2.6.3**, gerado pelo código da 2.6.3 com `criar263.py`: 27 linhas de evidência, 9 de conteúdo distinto e uma confirmação antiga;
- bancos v1 corrompidos, para o V7.

**Como reproduzir:**
1. Com `USERPROFILE` e `HOME` apontando para uma pasta vazia, rode `python -B criar263.py <cópia 2.6.3>`.
2. Em seguida rode `python -B verif264.py <cópia 2.6.4> <saída>`.

---

## 3. Os 15 critérios

| # | Critério | Situação | Evidência |
|---|---|---|---|
| 1 | O importador não alimenta o registro | **ATENDIDO** | Depois do `main.run`, o `review.db` não existe e a memória não tem as tabelas `review`/`result`. O `engine` não tem caminho para o registro. Não há isolamento de sistema operacional entre o autor do rótulo e o importador (declarado) |
| 2 | Confirmações antigas ou autodeclaradas na memória não alimentam o Runner | **ATENDIDO** | Marquei todos os casos da memória como `confirmado`, inclusive um pela via `verify_case` + `revisao_sintetica`. Sem registro, os 7 resultados saíram `skipped: missing declared label`. O Runner ignora `esperado_status` |
| 3 | Rótulo tratado como expectativa, não como verdade | **ATENDIDO** | O relatório diz `mode: "synthetic declared labels, not truth"` e o campo se chama `expected_declared` |
| 4 | Identidade de caso, incidente e entrada | **ATENDIDO** | Revisões adulteradas direto no registro, com incidente trocado ou hash de entrada errado, foram **ignoradas** |
| 5 | Revisões conflitantes, inválidas ou desatualizadas | **ATENDIDO, com ressalvas** | Ver os detalhes logo abaixo da tabela |
| 6 | Banco migrado com 27 linhas e 9 canônicas retorna 9 | **ATENDIDO** | Banco real da 2.6.3 migrado: 27 linhas, `unique_evidence = 9` |
| 7 | Reimportações não inflam padrões nem recomendações | **ATENDIDO** | Depois de 20 reimportações com ruído: 5 padrões, 1 item na fila e 8 incidentes, iguais antes e depois. A evidência única passou de 9 para 10 por causa do **incidente novo** da tip de ruído (`nao_erro`), não por duplicação |
| 8 | Agrupamentos úteis e fundamentados | **PARCIAL** | Ver a seção 4 |
| 9 | Distingue passed, failed, skipped e error | **ATENDIDO** | Ver a lista abaixo da tabela |
| 10 | Entrada incompleta ou rótulo ausente | **ATENDIDO** | Sem rótulo: `skipped (missing declared label)`. Entrada não suportada: `skipped (unsupported input)` |
| 11 | Persistência entre processos sem duplicar | **ATENDIDO, com limitação** | Dois processos novos deram resultados idênticos, e as linhas de `result`/`review` ficaram iguais (13/9 → 13/9). **Limitação:** o resultado é gravado só pelo conteúdo, sem execução nem data. Uma sequência passed → failed → passed não é representável: o terceiro resultado é descartado como repetido, e não há como saber **quando** um teste regrediu. Isso é o equivalente, no Runner, ao A→B→A da Memory |
| 12 | Referências das recomendações existem | **ATENDIDO** | Todos os `incident_ids`, `evidence_ids` e `failed_tests` da fila existem nos bancos. O `pattern_id` é um hash recalculado e não fica persistido |
| 13 | V7: banco v1 inválido fica intacto | **CORRIGIDO** | Banco v1 com chave estrangeira quebrada, recusado direto e pelo `main.run`. O **hash do arquivo físico** é idêntico antes e depois, continua `user_version=1`, sem tabelas novas, e nenhum arquivo extra foi criado |
| 14 | Falha na validação antes do commit faz rollback total | **ATENDIDO** | Simulei a falha no 2º `quick_check`, depois de toda a migração e antes do commit. Resultado: versão 1, nenhuma das 4 tabelas novas, confirmação antiga intacta e **hash do arquivo idêntico** |
| 15 | Analytics e proteções anteriores intactos | **ATENDIDO** | Os arquivos estão idênticos. O registro e a memória recusam `/opt/cupula`, o pacote e caminhos fora da raiz de trabalho |

**Detalhes do critério 5:**
- **Recusados:** lado inválido, `odd 1`, NaN, `tipo handicap`, total negativo, campo fora da lista, rótulo vazio, linha como texto ou bool, referência vazia, rótulo conflitante e o mesmo arquivo escrito com maiúsculas no lugar do registro.
- **Repetições:** declarar a mesma revisão duas vezes não duplica.
- **Ressalvas:**
  - um caso inexistente dá `KeyError` cru, não uma recusa controlada;
  - um rótulo compatível mais curto (`{linha:2.5}` depois de `{linha:2.5, lado:over}`) é recusado como conflito, o que é estrito mas aceitável;
  - a referência é texto livre e não é ligada a nenhuma evidência (declarado).

**Detalhes do critério 9:**

| Entrada | Status |
|---|---|
| `Over 2.5 @1.9` | passed |
| `Under 3 @1.8` com rótulo de linha 3,5 | failed |
| `Flamengo vence` | skipped (entrada não suportada) |
| `Over 2.5 @1.2.3` | **error** (o leitor simulado falha) |
| Caso sem rótulo | skipped |

---

## 4. O Learning produz valor ou só reorganiza dados?

**Hoje, ele basicamente reorganiza dados.** É uma infraestrutura correta, mas ainda não aprende nada.

- **O Runner não testa o leitor da Cúpula.** Ele compara os rótulos com um **regex interno** (`simulated_reader`) que só entende "Over/Under N @odd". Um "passed" ou "failed" mede esse regex, não a leitura real das tips. Por isso a taxa de acerto não diz nada sobre o bot.
- **O Pattern Discovery é um GROUP BY** de (domínio, esporte, mercado, casa, motivo):
  - Os grupos são fundamentados, porque cada um lista os incidentes e as evidências canônicas.
  - Mas não são úteis para corrigir nada. "divergente / soccer / total / br365" juntou 4 tips com problemas diferentes: uma passou, uma falhou, uma deu erro e uma não tinha rótulo.
  - O conteúdo da divergência (qual campo, de quanto para quanto) não entra na assinatura.
  - A evidência da revisão sintética (`revisao_sintetica`) é misturada às evidências observadas do padrão.
- **A fila tem uma recomendação fixa** ("Review synthetic pattern; no automatic changes"). Não há hipótese, campo provável nem exemplo de correção.

**O que já tem valor:**
- a fronteira entre importador e rótulo;
- a identidade caso + incidente + entrada;
- a contagem canônica;
- a rastreabilidade das referências.

Essas peças são as que um Learning de verdade precisaria; o motor que aprende é que ainda não existe.

## 5. Bloqueios

**Para a 2.6.5 (Simplification):** **nenhum bloqueio.** Simplificar é trabalho offline e sintético e não depende de o Learning gerar valor.

**Para o Learning ter valor real, o que deveria vir antes de qualquer piloto:**
1. **Adaptador do leitor real**, rodando offline numa cópia: o Runner precisa testar o parser da Cúpula, não um regex próprio. Sem isso, os resultados não medem nada útil.
2. **Histórico de execuções** no `result` (execução e ordem), para detectar regressão (passed → failed).
3. **Assinatura de padrão com o campo divergente e a direção** (por exemplo, `linha: 2.5 → 3.5`), separando as evidências de revisão das observadas.
4. **Pequenos ajustes:** caso inexistente com erro controlado (`ValueError`); padrão persistido ou ao menos com a assinatura junto do ID.

Os itens herdados continuam valendo: autenticação de quem declara o rótulo, episódios não identificados na importação, raiz de trabalho dependente de HOME, e ARM64/Python 3.12 sem teste.

## 6. Parecer final

| Autorização | Parecer |
|---|---|
| Continuar offline | **APROVADO** |
| Learning 2.6.4 como infraestrutura sintética | **APROVADO COM RESSALVAS**. 13 dos 15 critérios estão atendidos (5 e 11 com ressalvas), o 8 é parcial e o 13 (V7) está corrigido |
| Avançar para a 2.6.5 Simplification | **RECOMENDADO**. Sugiro incluir no escopo os itens 1–3 da seção 5 ou planejá-los logo em seguida |
| Learning como fonte de decisão, dados reais e produção | **REPROVADO** |

## 7. Preservação

| Item | Situação |
|---|---|
| Originais | Intactos (62/62) |
| Zip | Hash inalterado |
| VPS, GitHub, dados reais, rede, deploy e instalações | Nenhum acesso |
| Escritas | Só na pasta de rascunho isolada, com home fictícia |
