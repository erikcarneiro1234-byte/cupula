# Cúpula AI 2.6.5 — Simplification

**Natureza:** protótipo offline, somente com dados sintéticos.

**Base:** pacote 2.6.4, com 62 arquivos de hash conferido.

**Autoria:** versão desenvolvida pelo Claude a partir da verificação da 2.6.4.
- Os testes abaixo foram rodados pelo próprio desenvolvedor. **Isto não é auditoria independente.**

## Arquitetura (4 blocos)

| Bloco | Fachada | Módulos | Função |
|---|---|---|---|
| Data Engine | `data_engine.py` | foundation, engine, snapshot, data262, exporter, hardening | Entrada, parser estrito, guardas, snapshot e transporte |
| Memory & Learning | `memory_learning.py` | main, memory263, learning264, **learning265** | Memória v2, registro de rótulos e Runner |
| Quality Engine | `quality_engine.py` | guardian, reviewer, core | Consistência, propostas e consolidação |
| Analytics | `analytics.py` | — | **Idêntico byte a byte** (sha256 `245da942…b62a58`, teste fixa o hash) |

As fachadas só reexportam código existente: nenhum comportamento antigo mudou e as APIs antigas continuam disponíveis.

**Sentinel arquivado:**
- o Core não roda mais `sentinel.analyze`;
- o relatório traz `sentinel.status = "arquivado"`, com `series = null`;
- `parse_logs` continua disponível, porque o Hardening o usa;
- `sentinel_fixtures` permanece no pacote, porque o manifesto do Core é fixado por hash;
- só deve ser reativado com uma fonte real de métricas, validada.

## Learning 2.6.5 (`learning265.py`)

### Histórico de execuções
- Cada chamada de `evaluate` grava uma linha nova na tabela `run`, com o leitor e a sua versão.
- A tabela `run_result` liga cada caso de cada execução ao seu resultado.
- O histórico de cada caso guarda as transições consecutivas, então **passed → failed → passed** fica preservado, e marca `regression` quando há passed → failed.
- A tabela `result` continua deduplicada por conteúdo, como antes.

### Evidências separadas
- `observed_evidence` e `review_evidence` são contados à parte.
- `revisao_sintetica` não entra nos padrões; aparece só como `review_evidence_ids` nas recomendações.
- Ambos são contados pela tabela canônica (`evidencia_identidade`).

### Assinatura de padrão

| Origem | Assinatura |
|---|---|
| Evidência observada | `[domínio, esporte, mercado, campo, direção, origem]`. Direção: `aumento`, `reducao` ou `troca`, calculada de `antes→depois` |
| Falha do Runner | Direção `leitor_acima`, `leitor_abaixo`, `troca` ou `ausente` |
| Sem valores comparáveis | `sem_valores` e o motivo |

**Nenhum valor é inventado:** se faltar um dos lados, não há direção.

### Recomendações
- Texto específico, com campo, direção, mercado, até 3 exemplos `de→para` (ou `esperado`/`lido`) e a ação sugerida.
- Cada uma traz os IDs de incidentes, de evidências observadas, de evidências de revisão e de testes que falharam.
- `automatic_change = false`.
- Só são geradas com 2 ou mais incidentes, ou com teste falhando.

### Adaptador de leitor
- Contrato: `name`, `version`, `simulated=True` e `read(text) -> dict | None`.
- Um adaptador com `simulated` diferente de `True` é **recusado**.
- O único adaptador fornecido é `SimulatedReaderAdapter`, o regex da 2.6.4.

### Mantidos da 2.6.4
- Registro separado da memória, que é lida em modo somente leitura.
- Confirmação gravada na memória é ignorada pelo Runner.
- Identidade caso + incidente + entrada.

## Testes

`python -B -m unittest discover -s tests -v`: **118 testes, OK, 2 pulados** (symlink no Windows).
- Windows 11, Python 3.13.15, home fictícia.
- Testes novos: `test_learning265.py` (7) e `test_arch265.py` (3).
- A demonstração ponta a ponta pelo importador normal está em `exemplos/demo265_saida.json`.

## Limitações e pendências

1. **Leitor real não integrado.** Por escopo, o adaptador é só simulado. "Passed" e "failed" medem o regex simulado, não o leitor da Cúpula.
2. **Divergência regras × claude é lida como `antes→depois`.** A direção ali significa "a segunda leitura ficou maior ou menor", não uma correção confirmada.
3. **Agrupamento por igualdade da assinatura.** Não há clustering, ranking estatístico nem estimativa de impacto. A prioridade é heurística: alta com 3 ou mais incidentes ou 2 ou mais falhas.
4. **A tabela `run` cresce a cada avaliação**, por desenho. Não há rotação.
5. **Itens herdados ainda abertos:**
   - autenticação do autor do rótulo;
   - episódios não identificados na importação;
   - HOME define a raiz de trabalho;
   - APIs legadas com texto livre;
   - ARM64 e Python 3.12 sem teste;
   - não há atomicidade entre `memory.db` e `core.db`.
6. **Por tempo, não foi feito:**
   - mover fisicamente os módulos para pacotes (só há fachadas);
   - remover `learning264` (mantido por compatibilidade);
   - documentação por bloco além deste arquivo.
7. **Precisa de verificação independente** antes de qualquer uso, e continua proibido usar dados reais.
