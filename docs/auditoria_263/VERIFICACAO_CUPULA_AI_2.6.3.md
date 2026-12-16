# Verificação direcionada: Cúpula AI 2.6.3 (Memory Rebuild)

**Data:** 15/12/2026.

**Pacote:** `CUPULA_263_COMPLETO.zip`

| Item | Valor |
|---|---|
| Arquivos | 57 |
| Tamanho | 99.673 bytes |
| SHA-256 | `f6a1ae4c…d3ee747`, confere com o informado |

**Ambiente:** Windows 11 e Python 3.13.15. A execução usou uma cópia isolada e uma home fictícia.

**Originais:** 57/57 hashes iguais antes e depois da execução.

**O que mudou em relação à 2.6.2.1:**
- Arquivos novos: `memory263.py`, `tests/test_memory263.py` e `REFERENCIAS_263.json`.
- Arquivos alterados: `main`, `engine`, `core` e 3 arquivos de teste.
- Arquivos idênticos: `schema.sql`, `analytics.py` e `foundation.py`.

---

## 1. Escritas inspecionadas antes da execução

- **`main.run`:** chama `safe_output(out)` e grava `out/memory.db` e `out/relatorio-<hora>.json`. O relatório é aberto em modo `'x'`, que nunca sobrescreve um arquivo existente.
- **`core.run`:** grava em `out/memory` (ou em `out/memory_snapshot`), `out/core.db` e nos relatórios.
- **Proteções herdadas:** a raiz de trabalho é fixa em `~/.cupula-ai-offline-2621`; `/opt/cupula` e o pacote são bloqueados; links são recusados.
- **Testes:** todos usam `temporary_directory()`, dentro da raiz de trabalho.

**Resultado da execução:**
- só foi criada a pasta da raiz de trabalho, na home fictícia, e ela terminou vazia;
- a home real não foi tocada;
- `C:\opt` não foi tocado;
- a cópia de execução não ganhou arquivos.

## 2. Testes

| Execução | Resultado |
|---|---|
| `python -B -m unittest discover -s tests -v` no Windows | **99 testes OK, 2 pulados** (symlink, que exige privilégio no Windows). Tempo: 5,1 s |
| Cenários próprios (`verif263.py` / `verif263.json`) | 36 verificações com dados sintéticos novos (não os dos testes do pacote) |

Mudanças nos testes antigos:
- `test_core` trocou as contagens fixas 24 e 9 por `len(fila)`. O teste fica menos tautológico, mas agora não detecta variação na fila.
- `test_release` passou a exigir `id` único em vez de `key` única, porque agora uma tip pode ter mais de um incidente.

---

## 3. Verificação independente

| # | Item | Resultado |
|---|---|---|
| 1 | Persistência após reinício do Core | **OK.** O teste do pacote reinicia o Core em processo novo e confirma o mesmo banco. Snapshots diferentes também se acumulam no `main.run`, verificado nos cenários abaixo |
| 2 | Acúmulo com snapshots diferentes | **OK.** A memória cresce a cada importação, com histórico por incidente |
| 3 | A→B→A | **OK.** Odd 1,8 → 2,1 → 1,8 → 1,8 gerou `[1.8, 2.1, 1.8]`: três estados, e a repetição consecutiva não acrescentou transição. A classificação suspeito → inconclusivo → suspeito também ficou registrada nos três estados |
| 4 | Reimportação idêntica | **OK.** Todas as 7 tabelas ficaram com contagens idênticas depois da segunda importação. **Problema:** basta mudar **qualquer** coisa no `tips.json`, como acrescentar uma tip sem relação, para as evidências dos incidentes existentes serem **duplicadas**. O `t1` passou de 1 para 2 evidências `odd_corrigida_de`. A causa é que a deduplicação inclui o `fonte_id`, e cada versão do arquivo vira uma fonte nova. Com dados que mudam a cada coleta, as evidências cresceriam sem limite (detalhe em V1) |
| 5 | Vários incidentes por tip | **OK entre campos diferentes.** Uma tip com leitura, odd e status gerou 3 incidentes independentes. **Parcial no mesmo campo:** dois episódios de odd (2,5 → 2,0 e depois 2,0 → 1,7) ficam no **mesmo incidente**, com os dois estados no histórico. Isso foi declarado: o `engine` nunca preenche `episodio` |
| 6 | Reclassificação | **OK.** Suspeito → inconclusivo manteve 1 incidente, e as evidências passaram de 3 para 4 sem perder a evidência anterior. **Ressalva:** quando a mudança troca a categoria de campo (leitura → odd), o incidente antigo continua aberto com a classificação velha (declarado: ausência não encerra incidente) |
| 7 | Colisão por texto igual | **OK.** Três tips com o mesmo texto geraram 3 casos distintos, tanto no relatório quanto no banco |
| 8 | Promoção de casos | **Mecânica OK, evidência fraca.** O caso nasce `desconhecido`. `verify_case` recusa referências iguais ou vazias, campos fora da lista, valores `None` ou NaN, caso inexistente e revisões conflitantes, e o relatório bate com o banco. **Mas:** aceitou `{'linha':'abc','odd':-5}` como "confirmado", porque não valida tipo nem faixa dos valores. Também aceita referências que não apontam para nenhuma evidência ou fonte do banco: `source_ref` não precisa existir. Detalhe em V2 |
| 9 | Proposta aplicada e `status_antes` | **OK.** `corretor_aplicado`, `status_antes` e `corrigida_a_mao` saem como `inconclusivo`, não há nenhum `confirmado_humano` no banco, e os casos ficam `desconhecido`. Esses itens continuam gravados na tabela `correcao` (com origem corretor ou desconhecida), o que está correto como registro de mudança e não como prova de erro |
| 10 | Rollback, transações e versão | **OK.** Simulei uma falha no meio da importação, depois de incidentes já gravados: as contagens ficaram iguais às anteriores, a integridade deu `ok` e não saiu relatório novo. Banco legado sem versão e `user_version=99` foram recusados com mensagem clara. **Menor:** um banco com `user_version=1` e tabelas faltando é recusado com `OperationalError` cru, em vez da mensagem controlada. Não há migração (declarado) nem atomicidade entre `memory.db` e `core.db` (declarado) |
| 11 | Analytics e proteções anteriores | **OK.** `analytics.py` e `foundation.py` estão idênticos byte a byte. `main.run` recusa `/opt/cupula` e o pacote |
| 12 | Regressões | Nenhuma falha funcional. Pontos de atenção: a duplicação de evidência (V1), e o estado salvo no histórico inclui o registro inteiro, com o texto das evidências (divergências e privado), o que repete esse conteúdo a cada transição |

---

## 4. Situação dos achados

| Achado | Situação | Base |
|---|---|---|
| **AUD-006** Memória descartada a cada execução | **RESOLVIDO** | O banco persiste e acumula, e o reinício do Core foi testado. Resta a transação separada do `core.db` (declarado) |
| **AUD-007** Uma tip, uma classificação | **PARCIALMENTE RESOLVIDO** | Campos diferentes viram incidentes distintos. Episódios repetidos no mesmo campo continuam num incidente só, preservados apenas no histórico |
| **AUD-008** Reclassificação cria incidente novo | **RESOLVIDO** (mesma categoria de campo) | Um incidente só, com histórico e evidências preservados. Na troca de categoria, o incidente antigo fica com a classificação velha |
| **AUD-009** Histórico A→B→A perdido | **RESOLVIDO** | Reproduzido com odd e com classificação |
| **AUD-010** Casos não promovem e colidem por texto | **PARCIALMENTE RESOLVIDO** | Colisão resolvida, promoção explícita existe e o relatório vem do banco. Mas a promoção aceita valores sem sentido e referências não ligadas a evidência |
| **AUD-011** Aplicada e `status_antes` viram confirmação humana | **RESOLVIDO** | Nenhuma das três fontes confirma erro. A revisão humana só entra por `verify_case`, que ainda é atestação sem autenticação (declarado) |
| **AUD-025** Esquema sem versão nem migração | **PARCIALMENTE RESOLVIDO** | `user_version=1` e recusa de bancos legados ou desconhecidos. Sem migração; o esquema parcial dá erro cru |

---

## 5. Bloqueadores e problemas encontrados

| # | Gravidade | Problema |
|---|---|---|
| **V1** | **MÉDIO-ALTO** | Evidência duplicada sempre que o arquivo de origem muda: a deduplicação inclui `fonte_id`. Os dados reais mudam a cada coleta, então a contagem de evidências deixaria de significar algo, e o Learning depende dela. **Reproduzido** |
| **V2** | MÉDIO | `verify_case` aceita valores sem tipo ou faixa (`linha:'abc'`, `odd:-5`) e um `source_ref` que não existe no banco. Hoje é a única porta para "confirmado", ou seja, para o oráculo do Learning |
| V3 | MÉDIO | Episódios no mesmo campo não são separados (declarado). O Learning contaria dois erros distintos como um |
| V4 | BAIXO | O incidente antigo fica com a classificação velha quando a categoria de campo muda |
| V5 | BAIXO | O esquema parcial com `user_version=1` dá `OperationalError` em vez de erro controlado |
| V6 | BAIXO | O histórico salva o registro inteiro, inclusive o texto das evidências, a cada transição |
| — | — | Herdados: raiz depende de HOME, sem sandbox, APIs legadas com texto livre, ARM64 e Python 3.12 não testados |

## 6. Parecer

| Autorização | Parecer |
|---|---|
| Continuidade offline | **APROVADO** |
| Homologação sintética da Memory | **APROVADO COM RESSALVAS** |
| Dados reais, observação e produção | **REPROVADO**, sem mudança em relação às versões anteriores |

**Recomendação: fazer um Memory Patch curto (2.6.3.1) antes da 2.6.4 Learning Engine.** O motivo é que o Learning vai aprender com os casos "confirmados" e com a contagem de evidências, e hoje:
- **V1:** a contagem infla a cada mudança de arquivo;
- **V2:** a confirmação aceita valores inválidos e referências soltas.

Escopo sugerido para o patch:
1. deduplicar a evidência pelo conteúdo, ligando a fonte numa tabela à parte;
2. em `verify_case`, validar o tipo e a faixa de cada campo e exigir que `source_ref` aponte para uma evidência ou fonte existente do incidente;
3. dar identidade de episódio quando `antes` ou `depois` mudarem no mesmo campo;
4. dar erro controlado para esquema parcial.

O patch deve vir com testes de regressão para cada item. Depois disso, seguir para a 2.6.4.

## 7. Preservação

| Item | Situação |
|---|---|
| Originais | Intactos |
| VPS, GitHub, dados reais, rede, deploy e instalações | Nenhum acesso |
| Escritas | Só na pasta de rascunho isolada, com home fictícia |
