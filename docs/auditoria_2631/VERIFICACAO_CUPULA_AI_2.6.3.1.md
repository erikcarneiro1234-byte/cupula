# Verificação direcionada: Cúpula AI 2.6.3.1 (Memory Patch)

**Data:** 15/12/2026.

**Pacote:** `CUPULA_2631_COMPLETO.zip`

| Item | Valor |
|---|---|
| Arquivos | 59 |
| Tamanho | 103.434 bytes |
| SHA-256 | `b56fb57f…a0bc` (confere) |

**Ambiente:** Windows 11 e Python 3.13.15, numa cópia isolada com home fictícia.

**Originais:** 59/59 hashes iguais antes e depois da verificação.

**Mudanças em relação à 2.6.3:**
- Código alterado: `memory263.py` e `main.py`.
- Testes: `tests/test_memory263.py` ajustado e `tests/test_patch2631.py` novo.
- Idênticos byte a byte: `analytics.py`, `foundation.py` e `engine.py`.

---

## 1. Escritas inspecionadas antes da execução

- O `main.run` continua com a mesma guarda.
- A memória cria 4 tabelas novas e faz a migração dentro do próprio `memory.db`.
- Os testes novos usam SQLite em memória ou `temporary_directory()`.

Resultado depois da execução:
- só foi criada a raiz `.cupula-ai-offline-2621`, dentro da home fictícia, e ela terminou vazia;
- nada foi gravado na home real, em `C:\opt` ou na cópia do pacote.

## 2. Testes

| Execução | Resultado |
|---|---|
| `python -B -m unittest discover -s tests -v` no Windows | **104 testes OK, 2 pulados** (symlink, que exige privilégio no Windows). Tempo: 5,8 s |
| Cenários próprios (`criar263.py` + `verif2631.py` / `verif2631.json`) | Banco **real da 2.6.3** gerado pelo código da 2.6.3 e migrado pela 2.6.3.1 |

O banco da 2.6.3 foi montado com: 5 importações, 27 linhas de evidência (só 9 de conteúdo distinto) e uma confirmação antiga sem vínculo.

Os testes novos do pacote cobrem: 100 fontes pela API interna, valores inválidos, esquema incompleto, migração de um banco **vazio** e episódio explícito. Os pontos que eles não cobrem foram verificados abaixo.

---

## 3. Verificação (15 itens)

| # | Item | Resultado |
|---|---|---|
| 1 | Deduplicação após 100 importações com mudança irrelevante | **OK.** Teste pelo `main.run` real, com uma tip de ruído trocada a cada importação: 107 fontes, **5 evidências** (canônicas = linhas) e 302 origens. A evidência `odd_corrigida_de` de t1 ficou com 1 linha e 100 origens. Na 2.6.3, esse cenário duplicaria a cada importação |
| 2 | Preservação das referências de origem | **OK.** Na migração, as 27 origens foram preservadas (uma por linha antiga), e toda fonte antiga continua referenciada. Distribuição: canônicas com 5, 5, 5, 4, 3, 2, 1, 1 e 1 origens |
| 3 | Valores sem sentido na confirmação | **OK.** Recusados: `linha:'abc'`, `odd:-5`, `odd:1`, `linha:True`, `quarto:0`, `quarto:1.0`, esporte, mercado e lado desconhecidos. **Ressalva:** `linha:1e300` e `total` com `linha:-7.5` só foram recusados porque não batiam com a evidência; a validação semântica em si aceitaria os dois |
| 4 | Referência inexistente, de outro incidente ou divergente | **OK.** Recusados: evidência inexistente, referência em formato livre, evidência de outro incidente, evidência que não é de revisão, valor diferente do da evidência, campos a mais que a evidência e `review_ref` igual a `source_ref` |
| 5 | Confirmação indevida por evidência sem procedência | **AINDA É POSSÍVEL.** O próprio chamador cria a evidência `revisao_sintetica` com `register_evidence`, ligada a **qualquer** fonte (no teste, o `snapshot_tips`), e em seguida confirma o caso. O relatório mostra "confirmado". O importador **não** consegue gerar esse tipo de evidência (o `engine` não produz `revisao_sintetica`), então o risco fica limitado à API interna. Isso foi declarado no release |
| 6 | Episódios e A→B→A | **Parcial.** A identidade explícita de episódio funciona no teste do pacote, mas o `engine` nunca preenche `episodio`. Com 2,5→2,0, 2,0→1,7 e 2,5→2,0, tudo continua em **1 incidente**; o histórico guarda os 3 estados (A→B→A preservado) |
| 7 | Ciclo sem encerramento automático | **OK.** A tip que sumiu ficou `nao_observado`, manteve a classificação `inconclusivo` e não foi encerrada. Ao voltar a aparecer, passa a `observado` |
| 8 | Migração de banco 2.6.3 completo | **OK.** Versão 1 → 2, integridade e `foreign_key_check` ok, e uma importação posterior manteve 9 evidências canônicas |
| 9 | Evidências e revisões anteriores | **OK.** As linhas de evidência, as revisões e o histórico ficaram **idênticos**, e as contagens das 7 tabelas são iguais antes e depois |
| 10 | Rebaixamento das confirmações antigas | **OK.** O caso antigo passou de `confirmado` para `proposto`, com `campos_verificados=[]` e os valores preservados. Uma reimportação não o promove de novo |
| 11 | Rollback na migração | **OK.** Simulei falha no meio do registro das evidências e falha no último passo (gravar a versão). Nos dois casos o banco continuou na versão 1, sem as tabelas novas, com contagens iguais e a confirmação intacta. Uma nova tentativa migrou normalmente. **Problema (V7):** a checagem de integridade roda **depois** de a migração ser gravada. Um banco v1 com chave estrangeira quebrada é migrado para v2 e **só então** recusado; fica gravado como v2 e inutilizável. Reproduzido |
| 12 | Bancos incompletos | **OK.** Todos recusados com mensagem controlada: v1 sem `caso_revisao`, v2 sem as tabelas novas, v2 com tabela a mais, v0 com tabela, v3 e chave estrangeira quebrada |
| 13 | Redundância no histórico | **OK.** As transições novas não carregam a lista de evidências; o estado médio tem cerca de 300 bytes. Os campos `antes`, `depois` e `notas` continuam no estado (declarado) |
| 14 | Analytics e proteções anteriores | **OK.** `analytics.py`, `foundation.py` e `engine.py` estão idênticos, e `main.run` recusa `/opt/cupula` e o pacote |
| 15 | Banco × relatório × contagem canônica | **OK.** O caso aparece igual no relatório e no banco. **Atenção:** depois da migração, a tabela `evidencia` mantém as 27 linhas antigas, das quais só 9 são canônicas. Quem contar direto em `evidencia` conta errado; contagens têm de usar `evidencia_identidade` (o release avisa) |

---

## 4. Situação de V1–V6

| Item | Situação | Base |
|---|---|---|
| **V1** Evidência duplicada por mudança de arquivo | **RESOLVIDO** | 100 importações geraram 1 evidência com 100 origens. A migração indexa as duplicatas antigas sem apagá-las. Resta a regra de contar pela tabela canônica |
| **V2** Confirmação com valores e referência soltos | **PARCIALMENTE RESOLVIDO** | Valida tipo, vocabulário e vínculo com uma evidência de revisão do mesmo incidente com valores iguais. Mas a evidência de revisão é criada pelo próprio chamador, sem procedência (item 5) |
| **V3** Episódios no mesmo campo | **PARCIALMENTE RESOLVIDO** | A API aceita episódio explícito, mas a importação não o gera. Na prática continua tudo num incidente só, com o histórico preservado |
| **V4** Incidente antigo com classificação velha | **PARCIALMENTE RESOLVIDO** | Agora há o estado observado / não observado. A classificação antiga continua lá, sem reconciliação (o que é aceitável, porque não fecha nada sozinho) |
| **V5** Esquema parcial com erro cru | **RESOLVIDO** | Comparação completa de esquema, `quick_check` e `foreign_key_check`, todos com mensagem controlada. Novo **V7**: a integridade é checada depois de gravar a migração |
| **V6** Histórico redundante | **RESOLVIDO** (para as transições novas) | O histórico antigo é preservado como estava |

## 5. Pendências: o que bloqueia o Learning e o que pode esperar

**Bloqueia a construção do Learning Engine (sintético):**
1. **Procedência da confirmação (V2 / item 5).** O Learning aprende com casos "confirmados". Se a mesma API cria a evidência e confirma, o oráculo é autodeclarado. **Mínimo necessário:** o Learning deve tratar "confirmado" como rótulo sintético atestado e **nunca** como verdade; deve também separar as fontes de revisão (por exemplo, uma tabela ou fonte do tipo `revisao` que o importador não consiga escrever). Não é preciso autenticação forte para o protótipo sintético, mas a fronteira tem de estar no código e nos testes.
2. **Contagem pela tabela canônica (item 15).** Qualquer métrica do Learning tem de usar `evidencia_identidade`, com um teste que falhe se alguém contar `evidencia` direto num banco migrado.

**Pode esperar (registrar e tratar depois, antes de dados reais):**
- **V3:** extração automática de episódio. O histórico preserva os estados, e o Learning sintético pode trabalhar por incidente.
- **V4:** reconciliação de classificação antiga.
- **V7:** checar a integridade **antes** de migrar. É simples de corrigir e só afeta banco já corrompido.
- Validação semântica de faixa (linha de total negativa, valores enormes).
- Itens herdados:
  - não há atomicidade entre `memory.db` e `core.db`;
  - a raiz de trabalho depende de HOME;
  - APIs legadas aceitam texto livre;
  - ARM64 e Python 3.12 não foram testados.

## 6. Parecer final

| Autorização | Parecer |
|---|---|
| Continuidade offline | **APROVADO** |
| Memory com dados sintéticos | **APROVADO COM RESSALVAS** |
| Iniciar a 2.6.4 Learning Engine (sintético) | **APROVADO COM CONDIÇÕES** (as duas do item 5: confirmação tratada como rótulo atestado, com fonte de revisão separada, e contagem pela tabela canônica, ambas com teste) |
| Dados reais, observação e produção | **REPROVADO** |

## 7. Preservação

| Item | Situação |
|---|---|
| Originais | Intactos |
| VPS, GitHub, dados reais, rede, deploy e instalações | Nenhum acesso |
| Escritas | Só na pasta de rascunho isolada, com home fictícia. O banco 2.6.3 de teste foi gerado pela cópia da 2.6.3, também em home fictícia |
