# Verificação direcionada: Cúpula AI 2.6.2 (Foundation Repair)

**Data:** 15/12/2026.

**Pacote:** `CUPULA_262_COMPLETO.zip`

| Item | Valor |
|---|---|
| Arquivos | 51 |
| Tamanho | 88.712 bytes |
| SHA-256 | `b193d463…1cbc0e` |

**Ambiente de execução:** Windows 11, Python 3.13.15, SQLite 3.50.4. Rodou numa cópia isolada; os originais tiveram o hash idêntico antes e depois.

**Escopo:** apenas os achados AUD-001, 002, 013, 017, 022 e 023, mais o código novo (`foundation.py`, `data262.py` e `tests/test_foundation.py`).

---

## 1. Inspeção das escritas, feita antes de rodar a suíte

Todas as funções que gravam passam a chamar `foundation.safe_output`:
- `main`, `core`, `analytics`, `guardian`, `reviewer` e `sentinel`;
- `exporter.safe_out` e `hardening.export`;
- `data262.export_synthetic`;
- `gerar_sqlite`, que agora recusa banco existente em vez de apagar.

A função `safe_output` aceita apenas subpastas da pasta temporária do sistema. Ela recusa:
- a própria raiz temporária;
- o pacote e qualquer pasta acima dele;
- `/opt/cupula`, depois de resolvido o caminho.

Os testes não chamam mais caminhos de produção: os testes de guarda usam o próprio pacote ou uma raiz falsa. As demais escritas são `TemporaryDirectory`.

**Conclusão: seguro para executar.** Depois da execução:
- `C:\opt` continua vazio;
- a cópia não ganhou nenhum arquivo;
- nada foi escrito fora da pasta temporária.

---

## 2. Testes

| Execução | Resultado |
|---|---|
| `python -B -m unittest discover -s tests -v` (Windows, sem shim nem `PYTHONUTF8`) | **84 testes, OK, 1 pulado**: `test_symlink`, porque o Windows exige privilégio para criar symlink. Tempo: 3,2 s |
| Testes próprios (`verif262.py`, resultados em `verif262.json`) | 27 verificações. Detalhes abaixo |

O resultado anunciado se confirma no Windows: 84 testes aprovados, com 1 pulado por falta de privilégio. Os problemas de portabilidade da 2.6.1 foram corrigidos: caminho POSIX, `encoding` explícito, `newline`, conexões SQLite fechadas e skip de symlink.

**ARM64 e Python 3.12 continuam sem teste.**

---

## 3. Situação dos seis achados

| Achado | Situação | Evidência |
|---|---|---|
| **AUD-001** Guardas de produção | **PARCIALMENTE RESOLVIDO** | A allowlist pela pasta temporária funciona: recusou a pasta do projeto, `/opt/cupula`, o pacote, a raiz temporária e um ancestral do pacote. Os testes não usam mais caminhos reais. **Resta:** a raiz permitida vem de `TEMP`/`TMPDIR`. Com `TEMP=C:\Users\PC`, a função **permitiu** `…\OneDrive\Documentos\Bot Nomade\x`. No servidor, um `TMPDIR` apontando para a home liberaria a pasta `~/cupula-dev`. Também não há teste do comportamento padrão com `/opt/cupula` |
| **AUD-002** Validação tautológica | **PARCIALMENTE RESOLVIDO** | O `data262` aceita dados novos, independentes das fixtures, com manifesto HMAC e SHA do conteúdo. A ida e volta funciona, e a chave errada ou o dado adulterado são recusados. **Resta:** cobre só os campos financeiros de Tips/Track, não tem integração com o Core, e o transporte legado continua tautológico. Além disso, **o esquema é incompatível com o formato real descrito no contrato**: recusa `status: cashout`, `excluida` como data ISO, `usd` como número, `esporte: esports` e `liquidada_em` sem fuso. Com dados reais, o export falharia por inteiro (deve falhar fechado, como faz, mas o esquema precisa ser alinhado ao contrato). Variações de nome de casa, como `br365` e `BR365`, viram tokens diferentes |
| **AUD-013** NaN e chaves duplicadas | **PARCIALMENTE RESOLVIDO** | `strict_loads` é usado em todas as entradas JSON e recusa chave duplicada, `NaN`, `Infinity`, `1e999` e inteiros gigantes. **Resta:** `guardian.audit` e `reviewer.review` com NaN em memória ainda levantam `ValueError` sem tratamento (N1, N2) |
| **AUD-017** Texto livre na privacidade | **PARCIALMENTE RESOLVIDO** | No `data262`, a projeção é fechada: enumerações de status e esporte, números finitos, datas com fuso e IDs em HMAC. Um export com canários de CPF, e-mail, telefone e token em todos os campos **não vazou nada**, e os campos descartados são contados no manifesto. **Resta:** o exportador legado ainda aceita PII em texto livre (L1). Valor exato, odd e data de liquidação ao segundo são preservados, então há risco de reidentificação |
| **AUD-022** Suíte não portátil | **RESOLVIDO** (no Windows) | 84 OK e 1 pulado, sem shim. ARM64 não testado |
| **AUD-023** Testes consagram a implementação | **PARCIALMENTE RESOLVIDO** | Há 6 testes novos com casos negativos de verdade (duplicata, não finito, campo desconhecido, enumeração, IDs tipados, canários). **Resta:** `test_json` ainda exige `Tipster B:36395 == 'suspeito'`, contra o esperado `confirmado_humano` da fixture: a divergência foi reescrita, não removida. Continuam as contagens fixas (24, 9, 31). O teste de guarda não cobre o padrão, nem a variável de ambiente, nem NaN em memória |

---

## 4. Problemas novos ou restantes nesta versão

| # | Gravidade | Problema |
|---|---|---|
| V1 | MÉDIO | `safe_output` depende de `TEMP`/`TMPDIR` (reproduzido). Correção sugerida: uma raiz de trabalho explícita e fixa no código ou configuração, e recusar quando ela for a home ou um ancestral do repositório |
| V2 | MÉDIO | O esquema do `data262` diverge do contrato real nos campos `cashout`, `excluida`, `usd`, `esports` e `liquidada_em` sem fuso. Deve ser alinhado antes de qualquer piloto |
| V3 | MÉDIO | `guardian.audit` e `reviewer.review` em memória ainda quebram com NaN |
| V4 | BAIXO | O teste de privacidade do `data262` cobre poucos campos. O canário em `liquidada_em` dentro do Track é descartado silenciosamente (o campo não é do Track), o que está correto, mas não é testado |
| V5 | BAIXO | `load_synthetic` exige que a pasta de **entrada** esteja dentro da pasta temporária, porque usa a guarda de saída. Funciona, mas mistura os dois conceitos |
| V6 | INFO | O `data262` importa `analyze` sem usar |

---

## 5. Parecer

| Autorização | Parecer |
|---|---|
| Continuidade do desenvolvimento offline | **APROVADO COM RESSALVAS** |
| Homologação com fixtures sintéticas | **APROVADO COM RESSALVAS**. A suíte passa no Windows |
| Exportação ou uso de dados reais, observação e produção | **REPROVADO**. Sem mudança em relação à 2.6.1 |

A versão é uma base mais sólida: guarda unificada, parser estrito, suíte portátil e um transporte novo, fechado e sem texto livre.

**Antes de avançar**, resolver:
- V1: raiz de trabalho fixa, sem depender de variável de ambiente;
- V2: esquema do `data262` alinhado ao contrato real;
- V3: NaN em memória no Guardian e no Reviewer;
- a expectativa de `test_json`, que ainda consagra a divergência.

Os itens pendentes da matriz (Memory persistente, Learning e equivalência por entidade) continuam sendo os bloqueadores para qualquer uso real.

---

## 6. Preservação

| Item | Situação |
|---|---|
| Originais | Intactos: 51/51 hashes iguais; o zip mantém o mesmo hash |
| VPS / SSH | Nenhum acesso |
| Dados reais da Cúpula | Nenhum acesso |
| GitHub / commits | Nenhum |
| Deploy | Nenhum |
| Rede | Nenhum acesso |
| Instalações | Nenhuma |
| Escritas fora da pasta temporária | Nenhuma nesta verificação |
