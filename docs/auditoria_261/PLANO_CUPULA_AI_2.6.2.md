# Plano da Cúpula AI 2.6.2

Origem: auditoria da 2.6.1, de 15/12/2026. Nenhuma tarefa foi implementada.

**Esforço:** P = pequeno, M = médio, G = grande.

---

## P0: bloqueadores obrigatórios

### P0-1. Guardas de produção e testes seguros (AUD-001)

| | |
|---|---|
| **Esforço** | P |
| **Depende de** | — |
| **Arquivos** | `snapshot.py`, `core.py`, `sentinel.py`, `exporter.py`, `main.py`, `analytics.py`, `tests/*` |

**Mudanças**
- Criar uma função única `safe_out(path)`, baseada em allowlist de raiz.
- A raiz proibida passa a ser configurável, e a comparação usa `realpath`/`samefile`.
- Nos testes, injetar uma raiz falsa em vez de chamar `run('/opt/cupula/...')`.

**Testes:** chamada com a raiz falsa injetada levanta erro, e nenhum arquivo é criado ali, em Linux e em Windows.

**Aceite:** a suíte não escreve fora de diretórios temporários.

### P0-2. Extrator real somente-leitura, separado da validação (AUD-002)

| | |
|---|---|
| **Esforço** | G |
| **Depende de** | P0-1, P0-3 |
| **Arquivos** | novo `extrator.py`; `exporter.py` e `hardening.py` unidos num só módulo |

**Mudanças**
- **Entrada:** os JSON exportados pela Cúpula ou o zip de backup. **Nunca o banco ativo.**
- **Validação:** por esquema declarativo, independente da origem.
- **Manifesto:** com HMAC.
- **Remoção:** sai a comparação byte a byte com as fixtures.

**Testes**
- Uma fixture modificada (por exemplo, uma tip nova) é aceita.
- Um byte adulterado faz o HMAC falhar.
- Um campo desconhecido é recusado.

**Aceite:** um snapshot sintético diferente das fixtures percorre o fluxo completo.

### P0-3. Privacidade por conteúdo, não só por nome de campo (AUD-017, 018)

| | |
|---|---|
| **Esforço** | M |
| **Depende de** | — |
| **Arquivos** | extrator e validador |

**Mudanças**
- Texto livre (`aposta`, `jogo`, `mercado`, `descricao`, `placar`, `regras`, `claude`, `leitura.*`, `mudar.*`, chaves de mercados) passa por uma de duas saídas:
  - vocabulário fechado; ou
  - remoção.
- Detector de PII que **recusa** o export: CPF, e-mail, telefone, URL, sequências de ≥ 6 dígitos e padrões de token.
- Datas truncadas ao dia e valores em faixas, conforme a finalidade.
- A documentação passa a dizer "pseudonimização".

**Testes:** canários sintéticos em todos os campos e em todos os níveis de aninhamento.

**Aceite:** nenhum canário aparece no bundle, nos bancos, nos relatórios ou em mensagens de erro.

### P0-4. Memory persistente e modelo de incidentes corrigido (AUD-006, 007, 008, 009)

| | |
|---|---|
| **Esforço** | G |
| **Depende de** | — |
| **Arquivos** | `engine.py`, `main.py`, `schema.sql`, `core.py` |

**Mudanças**
- Avaliar cada fonte de evidência de forma independente.
- **Incidente** = (domínio, chave, campo). O id não inclui o motivo.
- A classificação vira atributo versionado.
- O histórico usa `(incidente, observado_em)`.
- `memory.db` persiste em diretório de dados próprio, com lock.
- O Core usa esse banco persistente em vez do temporário.

**Testes**
- X01: a sequência A→B→A gera 3 linhas de histórico.
- X02: uma tip com leitura e liquidação corrigidas gera 2 incidentes.
- X03: reclassificar mantém 1 incidente com histórico.
- X13: o histórico acumula entre execuções do Core.

**Aceite:** todos esses testes passam.

### P0-5. Evidência de correção estruturada, que preserva o Learning (AUD-003, 004)

| | |
|---|---|
| **Esforço** | M |
| **Depende de** | P0-2 |
| **Arquivos** | extrator, `engine.py` |

**Mudanças**
- Exportar `{campo, antes|null, depois, fonte, quando}` para:
  - `corrigida_a_mao`;
  - linha `CORRIGIDA` do log, já parseada no servidor;
  - `trocada_2a`;
  - `odd_corrigida_de`;
  - propostas do corretor.
- Exportar marcadores de leitura estruturados.
- O caso de teste deixa de exigir texto.
- `compare()` passa a comparar **por item**: classificações, casos e assinaturas.

**Testes:** export seguido de import mantém classificações e casos iguais, ou lista as perdas explicitamente.

**Aceite:** nenhum caso confirmado é perdido.

---

## P1: correções importantes

### P1-1. Learning com oráculo real (AUD-005, 010, 011)

| | |
|---|---|
| **Esforço** | G |
| **Depende de** | P0-4, P0-5 |

**Mudanças**
- O "esperado" vem só de evidência confirmada. Nunca do estado atual.
- Novas classes `correcao_registrada` e `alteracao_manual`.
- Promoção proposto → confirmado com UPSERT e histórico.
- Runner que executa os casos contra o leitor **no servidor**, com o texto real que nunca sai de lá, e exporta só passa/falha.
- Padrões gerados a partir de (casa, tipo antes→depois, marcadores), sem regra fixa no código.

**Aceite:** `ultimo_resultado` preenchido, e caso proposto não vira confirmado sem evidência.

### P1-2. Parser estrito único (AUD-013)

| | |
|---|---|
| **Esforço** | P |

**Mudança:** um único loader para `snapshot.read`, `guardian.run`, `reviewer.run`, `analytics.run` e `sentinel.run`.

**Testes:** X07 e X14.

**Aceite:** NaN e chave duplicada recusados em todos os pontos de entrada.

### P1-3. Log parseado uma vez em eventos (AUD-012)

| | |
|---|---|
| **Esforço** | M |

**Mudanças**
- Índice por chave.
- Todas as ocorrências da mesma tip são registradas.
- Placar com parênteses não é truncado.

**Testes:** X06, e log sintético de 50 MB processado em tempo linear.

### P1-4. Suíte portátil e expectativas derivadas do contrato (AUD-022, 023)

| | |
|---|---|
| **Esforço** | M |

**Mudanças**
- `as_posix`, `encoding` explícito e `closing()` nas conexões.
- Skip de symlink quando não houver privilégio.
- CI em Linux ARM64 com Python 3.12.
- Incorporar os testes X01–X14.
- Remover a expectativa `diffs == ['Tipster B:36395']`.

**Aceite:** suíte verde em Linux e Windows.

### P1-5. Guardian: catálogo de tipos e gravidade por confiança (AUD-014, 015, 016)

| | |
|---|---|
| **Esforço** | M |

**Mudanças**
- Catálogo de tipos e campos derivado do leitor real.
- Alerta para tipo desconhecido.
- Regex sobre texto livre fica no máximo com gravidade "media".
- Vocabulário de marcadores versionado e independente das regras.

**Teste:** X08.

### P1-6. Lock com recuperação (AUD-019)

| | |
|---|---|
| **Esforço** | P |

**Mudança:** `flock`, ou lock com PID e idade.

**Teste:** X10.

---

## P2: melhorias recomendadas

| Tarefa | Esforço |
|---|---|
| **P2-1.** Unir Guardian e Reviewer num validador; parecer por alvo; relatar alertas resolvidos (AUD-026) | M |
| **P2-2.** Core: entidade + domínio; prioridade por confiança e concordância entre módulos (AUD-027) | P |
| **P2-3.** Esquema com `user_version` e migrações; preencher `correcao.ref`, `origem` e `aplicada_em` (AUD-025) | P |
| **P2-4.** Limites configuráveis e leitura em streaming (AUD-024) | M |
| **P2-5.** Leitura de arquivo segura e única, com `O_NOFOLLOW` (AUD-028) | P |
| **P2-6.** Documentação: Python 3.12; "pseudonimização"; manifestos unificados (AUD-029) | P |

---

## P3: futuras

| Tarefa | Esforço |
|---|---|
| **P3-1.** Ganchos de eventos no corretor da Cúpula (contrato §13), quando autorizado pelo dono: JSONL de proposta, aprovação e aplicação com estado antes/depois. **Esta é a fonte que dá valor real ao Learning** | M, mas fora do pacote |
| **P3-2.** Sentinel: só depois de existir fonte real de contagens (AUD-020, 021). Nesse momento, baseline com dias saudáveis e alerta de duração | M |
| **P3-3.** Analytics por tipster e por casa sobre os JSON exportados, com CLV quando houver odd de fechamento | M |
| **P3-4.** Avaliar se a fila multimódulo do Core se justifica para 2 usuários; possivelmente substituir por um relatório diário simples | P |
