# Auditoria técnica independente: Cúpula AI 2.6.1 (Snapshot Hardening)

| | |
|---|---|
| **Data** | 15/12/2026 |
| **Pacote** | `Cupula_AI_261_Auditoria.zip` (SHA-256 `11117c58…7dc0`, 45 arquivos) |
| **Modo** | Offline. Cópia isolada em diretório temporário. Só dados sintéticos |
| **Detalhes** | `ACHADOS_AUDITORIA.json` (32 achados), `RESULTADOS_TESTES.txt`, `EQUIVALENCIA_ANALITICA.json`, `INTEGRIDADE_ARQUIVOS.json`, `testes_adicionais/` |

> **Aviso de independência (AUD-032).** O `contrato_tecnico_cupula_ai.md` e as fixtures do pacote são idênticos (mesmo hash) aos que este mesmo assistente produziu numa sessão anterior. O código da 2.6.1 foi auditado de forma independente. Já as **premissas do contrato** (por exemplo, a classificação de `status_antes`) também foram questionadas aqui e merecem revisão humana.

---

## A. Resumo executivo

**Estado geral.** É um protótipo offline bem cercado e honesto na documentação: o README declara várias limitações. Porém:
- **não processa nem pode processar dados reais**: Exporter e Hardening aceitam apenas as fixtures empacotadas;
- o **Learning não aprende**: o único padrão está fixo no código e o "esperado" de um caso vem do estado atual da tip;
- o **Core descarta a memória histórica** a cada execução.

A "equivalência analítica" reproduz as contagens anunciadas, mas é **circular** e **esconde mudanças de conteúdo**.

**Pontos positivos**
- Só biblioteca padrão. Nenhuma rede. Nenhum import da Cúpula original. Nenhum efeito colateral no import.
- Leitura de SQLite por `deserialize` em memória, que nunca abre o banco de origem.
- Parser estrito (sem chaves duplicadas, sem NaN) em `engine.load` e `hardening.strict`.
- Saídas criadas com `open('x')` (sem sobrescrever) e publicação do bundle por `rename` atômico.
- HMAC com separação de domínios. Nenhum módulo tem permissão para executar correções (`autoriza_execucao: False` em toda parte).
- O Analytics confere matematicamente: recalculei à mão (AUD-031). Tips (u) e Track (R$) ficam separados, e o lucro do Track é rotulado como estimado.
- O Reviewer distingue campo ausente de `null` e não trata "aplicada" como sucesso.

**Principais problemas (7 ALTO, 17 MÉDIO)**
1. Exporter e Hardening são tautológicos: só aceitam um snapshot byte a byte igual ao que as fixtures produzem (AUD-002).
2. A equivalência anunciada esconde o rebaixamento de uma correção confirmada (AUD-003). O Learning perde 3 de 6 casos e degrada os outros 3; o único caso confirmado vira "desconhecido" (AUD-004).
3. O Learning não aprende (AUD-005). O Core joga fora a memória (AUD-006).
4. Campos de texto livre passam pela validação de privacidade com CPF, e-mail, telefone e tokens fictícios (AUD-017).
5. As guardas de produção dependem de comparação de texto. Os testes chamam as funções reais com `/opt/cupula`, e no Windows **a suíte gravou em `C:\opt\cupula`** (AUD-001).
6. O modelo do Memory tem várias falhas:
   - uma tip só tem uma classificação (AUD-007);
   - uma reclassificação duplica o incidente (AUD-008);
   - a sequência A→B→A se perde (AUD-009);
   - um caso de teste nunca é promovido (AUD-010).
7. A suíte "78 aprovados" **não foi reproduzida** neste ambiente (AUD-022). Além disso, os testes consagram a saída atual em vez da especificação (AUD-023).

**Bloqueadores** para dados reais: AUD-001, 002, 003, 004, 006 e 017.

**Parecer preliminar.**
- Pode continuar **offline**, com ressalvas.
- **Reprovado** para exportar ou usar dados reais, para modo observação e para produção.

---

## B. Inventário técnico

**Arquivos (45):**
- 10 módulos `.py`, 873 linhas no total;
- `schema.sql`;
- 3 manifestos JSON;
- 11 fixtures;
- 1 série do Sentinel;
- 8 arquivos de testes (78 testes);
- 8 exemplos;
- README, contrato e `testes.txt`.

**Pontos de entrada** (todos via `argparse` em `__main__`): `main.py`, `analytics.py`, `guardian.py`, `sentinel.py`, `reviewer.py`, `core.py`, `exporter.py`, `hardening.py` e `fixtures/gerar_sqlite.py`.

**Dependências internas**
```
snapshot ← engine ← main ← core ← exporter ← hardening
analytics ← guardian ← reviewer
core → main, analytics, guardian, sentinel, reviewer
hardening → exporter, core, sentinel
```

**Dependências externas:** nenhuma; só a biblioteca padrão.

**Python mínimo:** 3.11 na prática (`sqlite3.Connection.deserialize`). O README cita 3.10, 3.11 e 3.12 (AUD-029).

**Efeitos de import:** nenhum. A chave HMAC só é lida de `CUPULA_SNAPSHOT_KEY` dentro de `__main__`.

**Leitura e escrita**
- Leituras: fixtures e manifestos do pacote; em `main`/`analytics`, uma pasta de snapshots indicada.
- Escritas:
  - `--out` em diretório novo: `memory.db`, `core.db` e relatórios;
  - bundle do snapshot;
  - `TemporaryDirectory`.

**Fluxo de dados**
1. Fixtures (verificadas por SHA-256) entram no Core.
2. O Core chama `main.run` (Memory/Learning num banco **temporário**), depois Analytics, Guardian, Sentinel (série sintética mais o log) e Reviewer.
3. `consolidate` monta a fila por entidade, que vai para `core.db` e para os relatórios.
4. Na exportação, `hardening.build` usa `exporter.build` (projeção com HMAC), aplica sanitize e clean_logs e gera o bundle com manifesto HMAC.
5. Na importação, `hardening.load` reconstrói o snapshot das fixtures, compara byte a byte e chama `core.run(captured)`.

**Dados:** exclusivamente sintéticos. As fixtures são idênticas às de `docs/cupula_ai_fixtures/`.

**Ambiente de teste:** Windows 11, Python 3.13.15 e SQLite 3.50.4. Não havia Linux, WSL nem Docker, e o `coverage` não está instalado.

---

## C. Resultado dos testes

Detalhes em `RESULTADOS_TESTES.txt`.

| Execução | Testes | OK | Falhas | Erros |
|---|---|---|---|---|
| Suíte original, sem alterações | 78 | 53 | 2 | 23 |
| Com shim em memória (`as_posix` em `core.validate`) e `PYTHONUTF8=1` | 78 | 69 | 4 | 5 |

**Causas das falhas:**
- separador de caminho;
- encoding implícito;
- quebra de linha CRLF em `open('x')` no modo texto;
- conexões SQLite não fechadas (`with sqlite3.connect` não fecha a conexão);
- symlink sem privilégio;
- guarda de `/opt/cupula` dependente de plataforma.

Nenhuma dessas falhas indica erro de lógica analítica. **"78 aprovados" não foi verificado**; provavelmente passa em Linux, mas isso não foi verificado.

**Testes adicionais:** 14 grupos (X01–X14), em `testes_adicionais/`. Confirmaram AUD-001, 003, 004 e 006 a 020.

**Qualidade da suíte** (AUD-023):
- expectativas derivadas da própria saída (24, 9, 31, gravidades);
- `test_json` exige a divergência conhecida;
- faltam casos negativos para NaN em Guardian e Reviewer, PII em texto livre, A→B→A, incidentes múltiplos e equivalência por item;
- os testes de guarda executam a escrita real.

**Cobertura quantitativa:** não medida.

---

## D. Avaliação individual dos módulos

| Módulo | Funcionamento observado | Positivos | Problemas principais | Nota |
|---|---|---|---|---|
| **Memory** (`engine`, `main`, `schema`, `snapshot`) | Classifica cada tip numa cadeia de `if/elif` e persiste fonte, incidente, evidência, histórico e dedup | Evidência com "antes" nulo quando falta; dedup de fonte por hash; leitura SQLite segura | Uma classificação por tip (007); reclassificação duplica (008); A→B→A perdido (009); "aplicada" e `status_antes` tratados como confirmados (011); log frágil e O(tips×log) (012); sem migração (025) | **4** |
| **Learning** | Gera casos só para leitura com texto; padrão fixo "Total→jogador" | Separa confirmado, proposto e desconhecido | Não aprende (005); depende de texto livre (004); promoção bloqueada e colisão (010); casos nunca executados | **2** |
| **Analytics** | Métricas descritivas por base | Decimal, exclusões explícitas, drawdown só com datas completas, lucro do Track rotulado como estimado | Semântica de "contas" e cashout não modelada (não verificável) | **7** |
| **Guardian** | Regras determinísticas e algumas por texto | Dedup por identidade, fontes agregadas, ação apenas "revisão humana" | Baixa cobertura de tipos (014); gravidade alta a partir de regex (015); NaN derruba (013); acoplado à sanitização (016) | **5** |
| **Sentinel** | Classifica o log por marcador; série diária com mediana e MAD | Janelas incompletas tratadas; MAD com piso; contagens validadas | Falha persistente mascarada (020); série inexistente na Cúpula (021); tendência não usada | **3** |
| **Reviewer** | Valida a proposta, simula em memória e compara alertas do Guardian | Ausente ≠ null; "aplicada" ≠ sucesso; nunca executa; simulação não muda a entrada | Catálogo de campos curto (026); parecer só por proposta; NaN derruba (013) | **6** |
| **Core** | Orquestra os módulos sobre a mesma captura e monta a fila por entidade | Captura única verificada; execução idempotente por conteúdo | Memória temporária (006); gravidade máxima e fusão de domínios (027) | **4** |
| **Exporter** | Projeção por allowlist com HMAC | Domínios separados; chave ≥ 32 bytes | Só fixtures (002); texto livre (017); reidentificação (018) | **3** |
| **Hardening** | Sanitização por marcadores, logs reduzidos, manifesto HMAC e publicação atômica | Parser estrito; atomicidade; bundle fechado a arquivos inesperados | Tautológico (002); equivalência que esconde perdas (003, 004); lock sem recuperação (019) | **3** |

**Recomendações gerais por módulo:** ver o plano 2.6.2.

**Separação Tips × Track:**
- respeitada no Analytics;
- no Core, a entidade é `(base, chave)`, então não mistura bases;
- dentro de uma base, porém, a mesma entidade funde domínios diferentes (AUD-027).

---

## E. Registro de achados

Os 32 achados completos estão em `ACHADOS_AUDITORIA.json`. Cada um traz evidência, esperado, observado, impacto, reprodução, correção, teste e critério de aceitação.

| ID | Título | Gravidade | Confiança |
|---|---|---|---|
| AUD-001 | Guardas de produção por texto; testes escrevem em /opt/cupula se a guarda falhar | ALTO | Reproduzido |
| AUD-002 | Exporter e Hardening só aceitam fixtures: validação tautológica | ALTO | Reproduzido |
| AUD-003 | Equivalência esconde rebaixamento de `Tipster E:28000` | ALTO | Reproduzido |
| AUD-004 | Learning 6→3; restantes inúteis; confirmado→desconhecido | ALTO | Reproduzido |
| AUD-005 | Learning sem aprendizado real | ALTO | Inspeção |
| AUD-006 | Core descarta a memória histórica | ALTO | Reproduzido |
| AUD-017 | PII sintética aceita em campos de texto livre | ALTO | Reproduzido |
| AUD-007 a 016, 018 a 024 | Modelo do Memory, log, NaN, Guardian, sanitização, reidentificação, lock, Sentinel, testes, limites | MÉDIO | Ver JSON |
| AUD-025 a 029 | Esquema, Reviewer, Core, arquivos, versão do Python | BAIXO | Inspeção |
| AUD-030 a 032 | Token int/str, Analytics correto, independência | INFO | — |

**Respostas às premissas pedidas**

| Premissa | Respeitada? | Achado |
|---|---|---|
| Uma correção posterior não comprova o erro anterior | **Não**: `status_antes` vira confirmado_humano | AUD-011 |
| Uma alteração manual não é erro | **Sim** no Track (`mao`) e para "manual + web". `registrada_a_mao` fica inconclusivo | — |
| Marca de aplicação não comprova sucesso | **Sim** no Reviewer. **Não** no Memory (`corretor_aplicado` → confirmado_humano) | AUD-011 |
| Incidentes diferentes da mesma tip separados | **Não** | AUD-007 e AUD-027 |
| A→B→A preservado | **Não** | AUD-009 |

---

## F. Privacidade e integridade

**Testes sintéticos:** `x09b.py` e X09.

**O que funciona**
- **Sanitização de texto e OCR das tips:** remove CPF, e-mail e token, porque só sobrevivem marcadores.
- **Logs:** viram só timestamp e categoria.
- **IDs:** usuário, tipster, tip, aposta e referências do privado são pseudonimizados com HMAC-SHA256 e domínio separado.

**O que falha**
- **Vazam no validador** (`validate_rows` aceita), com CPF, telefone, e-mail, token, conta bancária e URL com `ref` fictícios:
  - no Track: `aposta`, `jogo`, `descricao`, `mercado`, `casa`, `leitura.*` e `outras.casa`;
  - nas divergências: `regras` e `claude`;
  - nas tips: `placar` e `jogador`;
  - em `cupula_mercados_novos`: chaves e exemplos;
  - no privado: `mudar.jogador`.

  Hoje só não vazam porque o Exporter lê apenas as fixtures (AUD-002). Com dados reais, os textos de OCR dos prints levariam nº de bilhete, nome de usuário e links (AUD-017).
- **Reidentificação:**
  - os dados mantêm a hora exata (`criada` e `inicio`), o valor exato, a odd, a casa e o jogo;
  - essa combinação identifica uma aposta específica;
  - a mesma chave HMAC liga snapshots diferentes;
  - portanto, é **pseudonimização, não anonimização**, e não há base para declarar conformidade com a LGPD (AUD-018).
- **Gestão da chave:** a chave vem de variável de ambiente em hexa, sem rotação e sem escopo por finalidade.

**Integridade**
- **Funciona (integridade):** SHA-256 por arquivo; rejeição de chaves duplicadas e NaN (exceto em `snapshot.read`, AUD-013); limites de profundidade e tamanho; rejeição de arquivos inesperados; bundle sem sobrescrita e com `rename` atômico.
- **Autenticidade:** o HMAC do manifesto existe, mas é redundante diante da comparação byte a byte (AUD-002).
- **Confidencialidade:** não há criptografia; o bundle fica em texto claro.
- **Consistência temporal:** não há verificação; o README admite isso.
- **Arquivos e locks:**
  - lock obsoleto trava a exportação (AUD-019);
  - há uma janela TOCTOU entre a checagem de symlink e a leitura (AUD-028);
  - guarda de caminho dependente da plataforma (AUD-001).

**Riscos residuais:** qualquer extrator real que reaproveite a allowlist atual vaza texto livre.

---

## G. Equivalência analítica

Detalhes em `EQUIVALENCIA_ANALITICA.json`.

| Métrica | Informado | Reproduzido |
|---|---|---|
| Investigações / multimódulo | 24 / 9 | 24 / 9 |
| Prioridade alta / média | 5 / 19 | 5 / 19 |
| Referências / resolvidas / sem alvo | 30 / 16 / 14 | 30 / 16 / 14 |
| Grupos equivalentes | 5/6 | 5/6 |
| Learning | 6 → 3 | 6 → 3 |

**As contagens são iguais, mas o conteúdo mudou:**
- **Memory:** `Tipster E:28000` passa de `confirmado_automatico/log_corrigida` para `inconclusivo`, sem alterar nenhuma contagem (AUD-003).
- **Learning:**
  - perde 36050 (proposto, 9 campos), 36395 (proposto) e 20001 (desconhecido);
  - 23775 cai de **confirmado** para desconhecido;
  - 23775 e 32298 passam a ter a mesma entrada ("1º tempo");
  - casos confirmados: **1 → 0**.
- **Padrões:** as assinaturas mudam de "P Mais de N" e "P mais N" para "P N" nos dois casos.
- **Guardian:** 9 = 9 alertas, idênticos por registro, regra, campo e gravidade. A igualdade é por construção (AUD-016).
- **Reviewer:** pareceres e achados idênticos.
- **Analytics:** métricas, vínculos e divergências idênticos. `por_usuario` só troca o identificador.
- **Fila:** as únicas diferenças de entidade são troca de identificador (memória documental vazia gera outro hash; a referência da proposta é pseudonimizada).

**Para preservar o Learning sem dados privados**, exportar, gerado na origem (gancho no corretor, §13 do contrato):
- **evidência estruturada de correção:** `{campo, valor_antes|null, valor_depois, fonte, verificada_por, quando}`;
- **marcadores de leitura:** `{periodo_citado, quarto_citado, stat_citado, jogador_citado: bool}`;
- **hash do texto**, para ligar cópias da mesma mensagem.

O caso de teste passa a guardar o hash da entrada e os campos esperados. A execução acontece **no servidor**, com o texto real que nunca sai de lá; só o resultado (passa/falha) é exportado.

---

## H. Compatibilidade futura

**Documentado (contrato):**
- formatos de tips, Track, divergências, mercados novos e privado;
- esquema `linhas/meta/controle` e WAL;
- snapshot por JSON exportado ou backup;
- campos manuais, vínculos e status.

**Testado aqui:**
- leitura de SQLite sintético no mesmo esquema via `deserialize`;
- rejeição de arquivos `-wal`, `-shm` e `-journal` ao lado do banco;
- campos e estruturas das fixtures.

**Desconhecido / a validar:**
- execução em Linux ARM64 com Python 3.12;
- volume real (11,8 mil tips, 10,4 mil apostas, log de 42 MB): limites de 20 mil registros e 64 MB, e regex O(n×m) (AUD-012, 024);
- formato real do log (nível, fuso);
- códigos de stat como `PR`, que não constam no contrato;
- os ~40 tipos de mercado;
- a semântica de `contas`;
- integração com systemd, Caddy e Telegram (inexistente no pacote).

**Isolamento:** o pacote **não importa** nenhum módulo da Cúpula original. Adequado.

**Pré-condição para dados reais:** snapshot pelos JSON exportados ou backups, nunca abrindo o banco ativo.

---

## I. Avaliação estratégica

1. **Agrega inteligência nova?** Ainda não. Hoje reproduz, sobre fixtures, classificações que o contrato já descreve. O valor potencial está em ter **histórico estruturado de correções** e casos de teste com oráculo, algo que a Cúpula não tem. Isso exige ganchos **na origem**, e não um exportador.
2. **Redundâncias:**
   - Guardian e Reviewer se sobrepõem (o Reviewer roda o Guardian);
   - Exporter e Hardening são duas camadas para a mesma função;
   - o Sentinel se sobrepõe aos alarmes existentes da Cúpula (não verificável pelo contrato).
3. **Complexidade excessiva:**
   - Core, Exporter e Hardening (manifestos, HMAC e locks) protegem um fluxo que hoje só transporta fixtures;
   - há 4 manifestos diferentes para os mesmos arquivos.
4. **Simplificar ou unir:**
   - Exporter + Hardening, num extrator real;
   - Guardian + Reviewer, num validador de leitura e de propostas;
   - Memory + Learning, sobre um único log de eventos.
5. **O Learning pode melhorar o sistema?** Sim, **se** os casos forem executados contra o leitor real e o esperado vier de correção confirmada. Do jeito atual, não.
6. **O Core é uma integração consistente?** Para fixtures, sim. Para uso contínuo, não: ele perde a memória.
7. **O Reviewer reduz correções inadequadas?** Potencialmente. Mas o volume real é baixo: só 3 correções pelo corretor até hoje.
8. **O Sentinel agrega ao raio-x?** Hoje não, porque falta fonte real de dados (AUD-021). Adiar.
9. **Custos:** não há chamada de API, então o custo é baixo. O custo real é de manutenção.
10. **Sustentável para uma equipe pequena?** Os 9 módulos são demais para 2 usuários. Recomendo reduzir a 4:
    - extrator;
    - memória e aprendizado;
    - validador;
    - análise financeira.
11. **Priorizar:**
    - (a) eventos estruturados de correção na origem;
    - (b) runner de casos de teste do leitor no servidor;
    - (c) Analytics sobre os JSON exportados.
12. **Adiar ou remover:** Sentinel, HMAC/lock elaborados, fila multimódulo do Core e a "equivalência" baseada em contagens.

---

## J. Plano 2.6.2

O plano está em `PLANO_CUPULA_AI_2.6.2.md`, organizado em P0 a P3.

---

## K. Parecer final

| Autorização | Parecer | Justificativa |
|---|---|---|
| 1. Continuidade do desenvolvimento offline | **APROVADO COM RESSALVAS** | Base segura e sem efeitos externos. Antes de evoluir, corrigir as guardas e os testes (AUD-001, 022) e redesenhar Memory e Learning |
| 2. Homologação com fixtures sintéticas | **APROVADO COM RESSALVAS** | Contagens reproduzidas. Mas a suíte não passa fora do Linux, e as expectativas consagram a implementação (AUD-023) |
| 3. Exportação de dados reais pseudonimizados | **REPROVADO** | Não existe caminho para dados reais (AUD-002), e a allowlist deixa passar texto livre com PII (AUD-017) |
| 4. Homologação com dados reais pseudonimizados | **REPROVADO** | Depende do item 3. Os limites e o desempenho com o volume real não foram avaliados (AUD-012, 024) |
| 5. Integração em modo observação | **REPROVADO** | O Core não guarda histórico (AUD-006) e o Learning não produz oráculo (AUD-005) |
| 6. Produção | **REPROVADO** | Todos os bloqueadores anteriores |

---

## L. Declaração de preservação

| Item | Situação |
|---|---|
| Arquivos originais intactos | **Sim**. 45/45 hashes idênticos antes e depois. O zip também manteve o mesmo hash (`INTEGRIDADE_ARQUIVOS.json`) |
| Acesso ao VPS / SSH | **Não** |
| Acesso a dados reais da Cúpula | **Não** |
| Acesso ao GitHub, commits ou push | **Não** |
| Chamadas externas de API ou rede | **Não** |
| Execução de correções ou liquidações | **Não** |
| Deploy ou reinício de serviços | **Não** |
| Instalação de dependências | **Não** |

**Ocorrência a registrar.** Ao executar a suíte original no Windows, os testes `test_output_guard` e `test_production`:
- **gravaram relatórios sintéticos** em `C:\opt\cupula`, porque a guarda falhou nesta plataforma (AUD-001);
- os arquivos foram **removidos**;
- a pasta vazia `C:\opt` permaneceu, porque a remoção foi bloqueada pela proteção do ambiente e precisa ser apagada manualmente.

Nenhum dado real foi envolvido.
