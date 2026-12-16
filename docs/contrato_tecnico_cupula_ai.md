# Contrato técnico de integração: Cúpula AI (Memory + Learning)

- **Versão:** 1.0 (15/12/2026).
- **Base:** código real do repositório e dados de produção, inspecionados só por leitura.
- **Exemplos:** todos sintéticos ou anonimizados. Tipsters viraram "Tipster A/B…", usuários viraram `U1…`, nenhuma credencial.
- **Fixtures:** `docs/cupula_ai_fixtures/` (ver seção 16).

> **Convenções deste documento**
> - **[CÓDIGO]** = comportamento confirmado lendo o código, com arquivo:linha aproximada.
> - **[DADOS]** = confirmado nos dados de produção em 15/12/2026.
> - **[INFERIDO]** = dedução sem garantia. Tratar como hipótese.
> - **[INDISPONÍVEL]** = a informação não existe; não reconstruir por suposição.

---

## 1. `divergencias.json`

**Quem grava:** `segunda_leitura.py`. Funções `_marcar()` (só divergência) e `_trocar()` (troca a leitura) [CÓDIGO].

**Gravação:** reescrita inteira, atômica (`.tmp` + `replace`), sob uma trava do processo `cupula`.

**Formato:** objeto `{chave_da_tip: registro}`, **um registro por tip**. Uma tip reavaliada sobrescreve o registro anterior: não há histórico. Volume: 133 registros, 92 com `trocada` [DADOS]. Não há expurgo automático [CÓDIGO].

| Campo | Tipo | Obrigatório | Significado |
|---|---|---|---|
| `regras` | string | sim | `resultados.descricao(tip)` da leitura das **regras** no momento (texto legível, **não estruturado**). `"?"` se a tip não existia |
| `claude` | string | sim | Descrição do que o Claude leu (Haiku e Sonnet de acordo). Também **texto**, não JSON |
| `quando` | string ISO-8601 UTC (`+00:00`) | sim | Momento da marcação ou troca |
| `texto` | string ≤ 600 caracteres | sim | Texto original da tip, cortado |
| `ocr` | string ≤ 600 caracteres | sim | OCR guardado na tip (frequentemente `""`) |
| `trocada` | `true` | não | Presente só quando a leitura do Claude **substituiu** a das regras |

**Exemplo** (anonimizado):

```json
{
  "Tipster A:36050": {
    "regras": "Total Over 9.5",
    "claude": "Saddiq Bey – Pontos Over 9.5",
    "trocada": true,
    "quando": "2026-12-14T22:16:25+00:00",
    "texto": "🏠 Girocerto 🏀 Los Angeles Lakers x New Orleans Pelicans ⏰ Aberto até 15/12 às 00:00 Saddiq Bey Mais de 9.5 Pontos ...",
    "ocr": ""
  },
  "Tipster A:36061": {
    "regras": "Saddiq Bey – Rebotes Over 12.5",
    "claude": "Saddiq Bey – Pontos + Rebotes Over 12.5",
    "quando": "2026-12-14T22:23:13+00:00",
    "texto": "🏠 Futamina · Girocerto 🏀 ... Saddiq Bey Mais de 12.5 ...",
    "ocr": ""
  }
}
```

**Interpretação:**
- **Sem `trocada`:** a tip recebeu `divergente` e os avisos que dependem da leitura (Ivibet, outras casas, superodd) foram bloqueados. Não se sabe quem estava certo.
- **Com `trocada`:** a tip foi reescrita com a leitura do Claude. O "antes" é só a descrição textual em `regras`.

---

## 2. `cupula_mercados_novos.json`

**Quem grava:** `track_print.py::_mercado_novo()` [CÓDIGO]. Origem: **apostas de print do Track** cujo mercado o liquidador ainda não confere. Não vem de tips do grupo.

**Formato:** objeto `{chave_normalizada: registro}`. A chave é `resultados._norm(mercado)` com números trocados por `N` e no máximo 60 caracteres. Volume: 131 registros, 15 resolvidos [DADOS].

| Campo | Tipo | Significado |
|---|---|---|
| `primeira` | ISO-8601 UTC | Primeira ocorrência |
| `ultima` | ISO-8601 UTC | Última ocorrência |
| `vezes` | int | Ocorrências contadas (todas, mesmo além dos exemplos) |
| `exemplos` | lista (≤ 8) | `{aposta_id: str, esporte, jogo, mercado, aposta, inicio, selecoes: [leitura parcial]}` |
| `resolvido` | bool | `true` quando o Claude Code ensinou o mercado (marcado à mão ou por script) |
| `como` | string (opcional) | Nota de como foi resolvido (texto livre, com data e autor) |

**Exemplo:**

```json
{
  "vencedor  com ot": {
    "primeira": "2026-12-14T18:25:19+00:00", "ultima": "2026-12-14T18:25:19+00:00", "vezes": 1, "resolvido": false,
    "exemplos": [{"aposta_id": "10264", "esporte": "football", "jogo": "Jacksonville Jaguars x Pittsburgh Steelers",
      "mercado": "Vencedor · Com OT", "aposta": "Jaguars", "inicio": "2026-12-14T22:15:00",
      "selecoes": [{"tipo": "vencedor", "esporte": "football", "times": ["Jacksonville Jaguars", "Pittsburgh Steelers"],
                    "time": "Jaguars", "periodo": "ft"}]}]
  },
  "total de pontos do time da casa   no quarto": {
    "primeira": "2026-11-27T21:49:01+00:00", "ultima": "2026-11-27T21:49:01+00:00", "vezes": 1, "resolvido": true,
    "como": "time_total com quarto (Flashscore, so com 4 quartos) - 29/11 Victor",
    "exemplos": [{"aposta_id": "5397", "esporte": "basketball", "jogo": "Utah Jazz x Denver Nuggets",
      "mercado": "Total de pontos do time da casa - 1º quarto", "aposta": "Utah Jazz - Mais de 27.5", "inicio": null,
      "selecoes": [{"tipo": "time_total", "time": "Utah Jazz", "lado": "over", "linha": 27.5, "periodo": "ft", "quarto": 1}]}]
  }
}
```

**Atenção:**
- `aposta_id` é o id do Track, sempre **string**.
- `inicio` pode vir sem fuso (hora de Brasília implícita).

---

## 3. Esquema SQLite das tips e do Track

**Modelo de armazenamento:** os dois bancos usam a classe `banco.Colecao` [CÓDIGO, banco.py]. **Não há colunas por campo**: cada item é um JSON numa linha.

```sql
CREATE TABLE linhas   (chave TEXT PRIMARY KEY, dados TEXT NOT NULL);   -- 1 linha por tip / aposta (JSON)
CREATE TABLE meta     (chave TEXT PRIMARY KEY, dados TEXT NOT NULL);   -- demais chaves do JSON original (JSON)
CREATE TABLE controle (id INTEGER PRIMARY KEY CHECK (id = 1), versao INTEGER NOT NULL,
                       exportada INTEGER NOT NULL, json_sig TEXT);    -- versão monotônica / última exportação
```

**Pragmas:**
- `journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=30000`;
- transações `BEGIN IMMEDIATE` na gravação;
- trava entre processos por `flock` (Track).

**Arquivos e conteúdo:**

| Banco | Arquivo | `linhas.chave` | `meta` |
|---|---|---|---|
| Tips | `/opt/cupula/cupula_tips.db` (+ `-wal`, `-shm`) | `"<Tipster>:<msg_id>[#sufixo]"` | `topico`, `curtos`, `relatorio_dia`, `descartadas` |
| Track | `/opt/cupula/cupula_track.db` (+ `-wal`, `-shm`) | id sequencial em **string** (`"1"` … `"10433"`) | `usuarios`, `espera`, `seq`, `sessoes`, `rascunhos`, `resumo_enviado` |

**Sufixo da chave da tip** [DADOS]:
- `""`: 10.892 tips;
- `#1`…`#4`: várias apostas na mesma mensagem (715);
- `#M`: múltipla montada a partir de várias simples (222).

**Espelho JSON:** `cupula_tips.json` e `cupula_track.json` são exportados do banco **no máximo 1×/min** e sempre antes do backup. A troca é atômica (`.tmp` + `fsync` + `os.replace`) e o conteúdo vem de **uma única transação** (consistente).

### 3.1 Tip (valor de `linhas.dados` em `cupula_tips.db`)

**Identidade e origem**

| Campo | Tipo | Notas |
|---|---|---|
| `tipster` | str | Nome do tópico (ex.: "Tipster A"). `"print"` nunca aparece aqui (só no Track) |
| `msg_id` | int ou str | Id da mensagem no grupo; str quando tem sufixo `#` |
| `recebida` | ISO UTC | Hora em que o bot recebeu |
| `texto` | str ≤ 600 | Texto e/ou OCR achatado (espaços normalizados) |
| `lido_por` / `fonte_leitura` | str | Quem leu (regras, auto, visão…) |

**Mercado lido**

| Campo | Tipo | Notas |
|---|---|---|
| `tipo` | str | vencedor, total, time_total, handicap, jogador, combo, cartoes, escanteios, estat_time, ambas, dnb, chance_dupla, empate, primeiro_gol… (≈ 40 valores) |
| `esporte` | str/null | soccer, basketball, hockey, football, tennis, volleyball, mma, baseball, esports… |
| `times` | [str, str] | Casa e fora (pode faltar em props sem jogo) |
| `time` | str | Time da aposta (vencedor, handicap, time_total) |
| `periodo` | str | `ft`, `1t`, `2t`, `5inn` |
| `quarto` | int | Quarto (basquete/NFL) ou **período** (hóquei, 1–3) |
| `set` | int | Set (tênis/vôlei) |
| `lado` | `over`/`under` | |
| `linha` | float | |
| `handicap` | float | |
| `jogador`, `stat`, `candidatos` | str, str, [str] | Props. `stat`: PTS, REB, AST, STL, BLK, 3PM, PRA, DD, TD, G, SOT, SH… |
| `pernas` | [tip parcial] | Combo: cada perna no mesmo formato |
| `odd` | float/null | Odd da tip |
| `unidades` | float/null | Stake em u |
| `casa` | str/null | Nome da casa. **Variações não normalizadas existem** ("br365"/"BR365") |
| `alternativas` | [{casa, odd, unidades, hora?}] | Outras casas |

**Vínculo com o jogo**

| Campo | Tipo | Notas |
|---|---|---|
| `vinculo` | {`365`: int, `fs`: str, `inicio`: ISO-03:00} | Ids do jogo no 365scores e no Flashscore |
| `vinculo_tentado` | ISO | Última tentativa de vínculo |
| `inicio`, `jogo_inicio` | ISO (com ou sem fuso) | Sem fuso = Brasília |

**Ciclo de vida**

| Campo | Tipo | Notas |
|---|---|---|
| `status` | str | aberta, green, red, devolvida, meio_green, meio_red, nao_encontrada, descartada |
| `placar` | str | Texto do resultado. Ex.: "Lakers 110 x 101 Pelicans", "8", "conferido manualmente" |
| `pl_u` | float | Lucro em u |
| `fonte` | str | 365scores, ESPN, "365scores + Flashscore", NHL, "web (Claude)", manual, "correção"… |
| `liquidada_em`, `conferida_em` | ISO UTC | |
| `msg_resultado` | int/true | Id da mensagem no tópico Resultados |

**Marcas de revisão e correção:** ver a seção 4.

**Outros:** `repetida_de` ([chaves]), `msg_repetida`, `copias`, `superodd`, `lesao_avisada`, `msg_lesao`, `gol_ht_avisado`, `motivo_descarte`, `motivo_conferir`, `pedido_conferir`, `conferido_web` ({placar, dados, fontes}).

São cerca de 80 campos distintos no total [DADOS]. **Campos que começam com `_` são temporários e nunca persistem** [CÓDIGO].

### 3.2 Aposta do Track (valor de `linhas.dados` em `cupula_track.db`)

**Identidade e ligação**

| Campo | Tipo | Notas |
|---|---|---|
| `usuario` | str (id Telegram) | **Dado pessoal.** Pseudonimizar na exportação |
| `tip` | str/null | Chave da tip ligada (o resultado vem dela) |
| `tip_origem` | str | Quando a aposta veio de uma **cópia** de aviso ou mensagem repetida |
| `origem` | str/null | `print`, `sharktrack`, `peixe`, `null` (like/tip/manual) |
| `criada` | ISO UTC | |
| `msg` | int | Id do recibo no bot do Track |

**A aposta**

| Campo | Tipo | Notas |
|---|---|---|
| `jogo`, `mercado`, `aposta`, `descricao`, `tipster`, `esporte`, `inicio` | str | Exibição |
| `casa`, `odd`, `valor` | str, float, float | Valor em **R$** |
| `unidade` | float | Valor da u do usuário **no momento** (50 ou 100) |
| `contas` | int | Número de contas na casa |
| `usd`, `cotacao`, `usd_auto` | | Casas em US$ |

**Resultado**

| Campo | Tipo | Notas |
|---|---|---|
| `status` | str | pendente, green, red, devolvida, meio_green, meio_red, cashout |
| `liquidada`, `liq_status` | | Liquidação automática |
| `placar` | str | |

**Leitura de print**

| Campo | Tipo | Notas |
|---|---|---|
| `leitura` | tip parcial | **Leitura original do print**, no formato de tip (3.771 apostas) |
| `print` | str | Referência do arquivo do print |

**Controle**

| Campo | Tipo | Notas |
|---|---|---|
| `mao` | [str] | Campos que **não** são mais sincronizados automaticamente (ver 4.6) |
| `excluida` | ISO | Exclusão lógica |
| `obs` | str | Observação |
| `shark` | | SharkTrack |
| `outras` | [{casa, odd, u}] | |
| `ivibet_aviso`, `outras_aviso`, `aguas_post`, `peixe_ivibet` | | Ligações com avisos e canais |

---

## 4. Significado exato das marcas

### 4.1 `manual` (tip)

**Quem grava:**
- `corretor.py::_aplicar_tip()`, quando o dono confirma um `status` explícito: `fonte="manual"`, `manual=True`, `reconferida=True`, `placar="conferido manualmente"` (se o status mudou ou não havia placar).
- `privado.py:411`: botões ou comandos g/r/d/mg/mr no AUTOMAÇÃO, com o mesmo efeito.
- Scripts antigos do Claude Code: `manual="rotina 07/11"` (9 casos).

**Significado:** o **resultado** foi decidido por um humano. **Não diz** se a leitura estava errada: pode ser falta de fonte (jogo obscuro, prop sem estatística).

**Valores** [DADOS]: `true` (156), `"rotina 07/11"` (9).

**Atenção:** 99 tips com `manual` têm `fonte = "web (Claude)"`. São liquidações por busca web (`autolidas.py`), **não decisões humanas**.

**Antes:** [INDISPONÍVEL] não guarda o status anterior.

### 4.2 `corrigida_a_mao` (tip)

**Quem grava:** **nenhum código do repositório** [CÓDIGO]. Só scripts avulsos do Claude Code.

**Valores** [DADOS]:
- `true` (101), sem descrição;
- string com data e motivo (87). Ex.: `"02/12: OCR quebrou 57.5 em '575'/'28'; linha correta 57.5"`.

**Significado:** a **leitura** (mercado, linha, casa, odd…) foi corrigida por intervenção humana ou do Claude Code. É a **evidência mais forte de erro de leitura confirmado**.

**Antes:** [INDISPONÍVEL] no registro. Às vezes a string descreve o valor errado (ex.: "575").

### 4.3 `reconferida` / `reconferida_em` (tip)

**Quem grava:**
- `resultados.py::reconferir_ao_vivo()`: a tip foi decidida **ao vivo** (placar com "(ao vivo)", "excluído", "substituído"…) e, com o jogo acabado, foi conferida de novo. Se o status mudou, o log registra `"Resultados: <chave> CORRIGIDA <antes> -> <depois> (<placar antes> -> <placar depois>)"`.
- `corretor.py` e `privado.py`: setam `True` junto com `manual`, para impedir a reconferência automática.

**Valores:** sempre `True` (2.179).

**Significado:** "não reconferir mais". **Não indica erro**: a maioria confirmou o resultado ao vivo.

**Antes:** só no **log** quando mudou [CÓDIGO]. Ver 5.3.

### 4.4 `trocada_2a` (tip)

**Quem grava:** `segunda_leitura.py::_trocar()`. Haiku e Sonnet leram igual entre si e diferente das regras, sob condições seguras:
- 1 tip na mensagem;
- jogo não começou;
- o time do Claude é um dos dois do jogo.

**Formato:** `{"regras": "<descrição antes>", "quando": ISO}`.

**Significado:** a leitura das regras foi **substituída** pela do Claude. **Erro provável das regras**, mas confirmado só por IA. O `divergencias.json` correspondente tem `trocada: true`.

**Antes:** a descrição textual em `regras`. **Os campos estruturados anteriores não são guardados** [INDISPONÍVEL].

### 4.5 `divergente` (tip)

**Quem grava:** `segunda_leitura.py::_marcar()`. Some quando a tip é trocada.

**Formato:** `{"claude": "<descrição do Claude>", "quando": ISO}`.

**Significado:** regras × Claude discordam e não houve troca. **Leitura em dúvida.**
- Efeito: bloqueia os avisos Ivibet, outras casas e superodd.
- **Não bloqueia a liquidação** [CÓDIGO].

### 4.6 `mao` (aposta do Track)

**Quem grava:**
- `track.py::_mudar()` e `track_web.py`: edição pelo usuário (bot ou painel);
- **e também pelo próprio sistema**:
  - `track.py:708`, cópia de aviso: `casa` e `odd` da cópia;
  - `track.py:741/769`, escolha de outra casa pelo botão: `casa`, `odd`, `valor`;
  - `track.py:526`, superodd com contas: `valor`;
  - `track.py:1212–1236`, conferência do print.

**Formato:** lista ordenada de nomes de campo.

**Significado:** "estes campos não são mais sobrescritos pela tip ligada". **NÃO significa erro.**

**Distribuição** [DADOS]:
- `[]` 6.908;
- `["valor"]` 1.231: stake escolhida, normal;
- `["status"]` 1.027: resultado marcado à mão (cashout, casa sem fonte, SharkTrack);
- `["valor","status"]` 350;
- `["casa","odd","valor"]` 75: escolha de outra casa ou cópia.

**Antes:** para apostas com `leitura` (prints), o valor **original** lido está em `leitura.<campo>` (`casa`, `odd`, `unidades`). Ver 5.4.

### 4.7 Outras marcas úteis

| Marca | Origem | Significado | Antes? |
|---|---|---|---|
| `odd_corrigida_de` | `leitor2.py:152` (2ª leitura do OCR do print) | A odd lida foi trocada pela 2ª leitura | **Sim**: valor anterior da odd |
| `status_antes` | Scripts avulsos (1 caso) | Status anterior a um descarte | **Sim** |
| `registrada_a_mao` | Scripts avulsos (36) | Tip criada por humano ou Claude Code (não lida pelo bot) | Não se aplica |
| `manual_rotina` | Scripts avulsos (16) | Data de uma rotina de revisão manual | Não |
| `liquidada_silenciosa` | Scripts avulsos | Liquidada sem postar (motivo em texto) | Não |
| `motivo_descarte` | Leitor/reações | Ex.: `"1 👎 x 0 👍"` | Não |
| `pedido_conferir`, `motivo_conferir` | `resultados.py:8840` | Pendência enviada ao dono (motivo em texto) | Não se aplica |
| `conferido_web` | `autolidas.py:602` | Resultado obtido por busca web (Claude) com fontes | Não se aplica |

---

## 5. Recuperar o estado anterior e posterior de uma correção

| Fonte | Antes | Depois | Granularidade | Confiabilidade |
|---|---|---|---|---|
| `trocada_2a.regras` + tip atual | Descrição textual | Campos atuais | Por tip | Alta (o "antes" é só texto) |
| `divergencias.json` | `regras` (texto) | `claude` (texto) | Por tip (sobrescreve) | Alta para o que diz; sem histórico |
| `odd_corrigida_de` | Odd anterior | `odd` atual | Por tip | Alta |
| `status_antes` | Status anterior | `status` atual | 1 caso | Alta |
| Log `cupula_servidor.log`, linha `CORRIGIDA a -> b (p1 -> p2)` | Status e placar | Status e placar | Por evento | Alta, mas o log tem 42 MB sem rotação, então reter cedo |
| Log `2ª leitura … TROCADA — regras: X · agora: Y` | Texto | Texto | Por evento | Alta |
| Privado AUTOMAÇÃO `msgs[ref]` (tipo `correcao`) | [INDISPONÍVEL] | `mudancas` (o delta proposto) + `aplicada` (ISO) | Por proposta | Alta, mas **só 3 correções existem até hoje** |
| `corretor_conversas/<id>.json` (3 dias) | Saídas da ferramenta `ver` na conversa | Idem | Por conversa | Média: expira em 3 dias; inclui blocos de raciocínio assinados (não exportar) |
| Track `leitura` × campos atuais + `mao` | `leitura.casa/odd/unidades` (OCR) | `casa/odd/valor` atuais | Por aposta de print | Alta **só** para casa e odd. `valor` × `unidades` depende da u |
| **Backups diários** `backups/cupula_AAAA-MM-DD.zip` (30 dias; contêm `cupula_tips.json`, `cupula_track.json`, `cupula_privado.json`…) | Estado do dia anterior | Estado do dia | Diária | **Melhor fonte para diffs reais**; perde mudanças intradia |
| `git log` (commits "Servidor atualizado: X.py") | Código antes | Código depois | Por deploy | Liga as correções de **código** às datas |
| `corrigida_a_mao` (string) | Às vezes descrito no texto | Campos atuais | Por tip | Texto livre; `true` sem detalhe em 101 casos |

**Regra:** quando nenhuma fonte acima tem o "antes", registrar `estado_anterior = null` e `evidencia_antes = "indisponivel"`. **Nunca deduzir.**

---

## 6. Os 22 documentos de memória técnica

**Local:** `docs/memoria/` (cópia de 28/11 da memória do Claude do dono, atualizada desde então).

**Estrutura de cada arquivo:**

```markdown
---
name: <slug-kebab>
description: "<uma linha>"
metadata:
  type: project | feedback | reference | user
  (opcionais: node_type, originSessionId, modified)
---
<corpo em markdown livre; feedback/project costumam ter **Why:** e **How to apply:**; links [[outro-slug]]>
```

**Exceções:**
- `MEMORY.md` é só o **índice** (`- [Título](arquivo.md) — gancho`), sem frontmatter;
- `autotracker.md` **não tem frontmatter** (começa com `# AutoTracker`).

**Inventário:**

| Arquivo | Assunto | KB |
|---|---|---|
| resultados-cupula.md | Liquidação: fontes, travas, histórico de incidentes (o maior) | 57 |
| autotracker.md | API de superodds, token, posts | 14 |
| servidor-cupula.md | Servidor, deploy, incidente de perda de dados de 03/11 | 12 |
| planilha-winnil.md | Win To Nil | 6 |
| oddscup.md | OddsCup | 6 |
| sem-aposta-automatica.md | Política de aposta | 5 |
| sistema-apostas.md, sharktrack.md | Visão antiga, SharkTrack | 5 / 5 |
| liquidacao-automatica-planilha.md | Prints do Track | 3 |
| privado-automacao.md, relatorio-metodo-ht.md, infra-melhorias-dez.md | AUTOMAÇÃO, HT, melhorias | 2–3 |
| feedback-*.md (4), golazo-ev, odd-multipla, reacoes-nas-tips, planilha-jogos-do-dia, taxas-valor-exato, tipsters-cruzamento, vigia-victor | Regras do dono e componentes | 1–2 |

**Para o Memory:** são **documentos narrativos**, sem ids de incidente. Incidentes aparecem como parágrafos datados ("03/11 19:10 PERDA DO cupula_tips.json…"). Importação sugerida: um documento = uma fonte de evidência, com trechos citados. **Não converter em incidentes estruturados sem revisão humana.**

---

## 7. Formato dos casos de teste existentes

**Não há casos de teste unitários com resultado esperado.** Existem três coisas:

1. **`testes/regressao.py`** (roda no servidor): relê **todas** as tips guardadas com um diretório de código e grava `{rótulo: saída}`.
   - Rótulo `"<chave> [texto]"`: `entender(texto, "")` → `[descricao, odd]` ou `null`.
   - Rótulo `"<chave> [print]"`: para tips sem `#` com `cupula_prints/<msg_id>.jpg.txt`, `entender(legenda, ocr)` → `[descricao, odd, times, casa]` ou `null`.
   - Exceção → `"ERRO <mensagem>"`.
2. **`testes/comparar.py`**: compara duas saídas, lista as diferenças e **sai com código 1 se algo mudou**.
3. **`testes/nao_lidas.py`**: lista as não lidas do AUTOMAÇÃO (`privado.msgs[*].tipo == "nao_entendi"`, não ignoradas, sem tip) e, com `--registrar`, registra as que o leitor atual entende.

**Saída da regressão (exemplo):**

```json
{
  "Tipster B:36395 [texto]": ["Total Over 2.5", null],
  "Tipster C:15740 [print]": ["Total de gols Over 1.5 (1º período)", 2.15, ["Time X", "Time Y"], "Futamina"],
  "Tipster D:12000 [texto]": null,
  "Tipster E:13000 [texto]": "ERRO list index out of range"
}
```

**Arquivos de print:** `cupula_prints/<msg_id>.jpg` (imagem), `.jpg.txt` (OCR principal), `.jpg.alt.txt` (2ª passada), `.jpg.visao.json` (visão do Claude, raro).

---

## 8. Regressão: funcionamento e critérios de aprovação

Etapas do `atualizar_servidor.sh` (`atualizar.sh` no servidor é equivalente):
1. Sintaxe (`py_compile`) dos arquivos alterados.
2. Detecta mudança feita por fora no servidor (md5 em `.ultima_atualizacao.md5`). Se houver, para e baixa a versão do servidor em `.servidor_conflito/`. `--forcar` ignora.
3. Copia o código novo para uma pasta temporária no servidor.
4. **Regressão:** `regressao.py` roda em paralelo com o código **atual** (`/opt/cupula`) e o **novo**, com `nice 19`. `comparar.py` mostra as diferenças.
5. **Critério:**
   - **zero diferenças** → segue sozinho;
   - **qualquer diferença** → pergunta "Estão certas? [s/N]". A aprovação é **humana** (o Claude Code lê e decide junto com o dono).
   - **Não existe resultado esperado.** A regressão detecta **mudança**, não **acerto**.
6. Guarda a versão anterior em `/opt/cupula/versoes/<timestamp>` (mantém as 20 últimas), copia e reinicia os serviços afetados.
7. **Rollback automático** se o serviço não estiver ativo ou houver `Traceback` no log nos primeiros ~40 s.
8. Commit no git ("Servidor atualizado: <arquivos>").

**Limitações relevantes para o Learning:**
- A regressão **só cobre leitura** (`entender`), não liquidação.
- Ela não tem oráculo: uma tip lida errado hoje continua "certa" até alguém mudar.
- Casos marcados por humanos como corretos não existem.

---

## 9. Separar erro confirmado de edição legítima

**Classificação proposta** (aplicar na ordem; vale o primeiro nível que casar):

| Nível | Evidência | Exemplos de fonte |
|---|---|---|
| **confirmado_humano** | Humano corrigiu a **leitura** | `corrigida_a_mao` (string ou `true`); correção do corretor **aplicada** com `mudancas` em campos de mercado (`tipo`, `linha`, `lado`, `jogador`, `stat`, `time`, `casa`, `odd`, `periodo`, `quarto`…); `cupula_mercados_novos.json` com `resolvido=true` (o leitor não sabia) |
| **confirmado_automatico** | Mecanismo determinístico com "antes" | `odd_corrigida_de` (2ª leitura do OCR); log `CORRIGIDA a -> b` de `reconferir_ao_vivo` (erro de **liquidação ao vivo**, não de leitura) |
| **suspeito** | IA ou heurística, sem confirmação humana | `trocada_2a` (Claude substituiu: erro provável das regras); `divergente`; diferença em `regressao` aceita num deploy; Track de print com `leitura.casa != casa` ou `leitura.odd != odd` **e** `origem == "print"` **e** o campo em `mao` |
| **inconclusivo** | Intervenção sem prova de erro de leitura | `manual=True` só com `status` (pode ser falta de fonte); `mao` com `status`/`valor` (decisão do usuário); `reconferida=True` sem linha `CORRIGIDA` no log; `registrada_a_mao` |
| **não é erro** | Edição legítima | `mao=["valor"]` (stake); `mao` com casa/odd vindos de **cópia** (`tip_origem` presente) ou da escolha de outra casa pelo botão (`outras` presente); `fonte="web (Claude)"` com `manual` |

**Regras de desambiguação:**
- `manual` + `fonte="web (Claude)"` → liquidação por web: **não** é decisão humana.
- Track `mao` com `casa`/`odd`:
  - se existe `tip_origem` ou `outras`, é **escolha legítima**;
  - só é suspeita de OCR quando `origem=="print"` e os valores divergem de `leitura`.
- Divergência **resolvida** mais tarde (a tip perdeu `divergente` e ganhou `trocada_2a`) → é o **mesmo incidente**, que muda de "suspeito" para "suspeito (trocado)".
- Correção posterior (`corrigida_a_mao`) sobre uma `trocada_2a` → **o Claude errou** na troca. Registrar como incidente de *troca errada*.

---

## 10. Relacionar divergências, tips, apostas e casos de regressão

```
divergencias.json[<chave_tip>]          ─┐
tips[<chave_tip>]  (linhas.chave)        ├─ chave_tip = "<Tipster>:<msg_id>[#sufixo]"
privado.msgs[ref].chave (pendente)       │
privado.msgs[ref].mudancas[].id (tip)   ─┘
privado.msgs[ref] (nao_entendi): tipster + msg_id  -> chave_tip SEM sufixo (pode virar várias #n)

track.apostas[<id>].tip          -> chave_tip  (aposta ligada)
track.apostas[<id>].tip_origem   -> chave_tip  (mensagem copiada / repetida)
privado.msgs[ref].mudancas[].id (onde="aposta") -> id do Track
cupula_mercados_novos.json[*].exemplos[].aposta_id -> id do Track

regressao "<chave_tip> [texto]" / "<chave_tip> [print]"  -> chave_tip
cupula_prints/<msg_id>.jpg(.txt)  -> msg_id (sem tipster: o id é único no supergrupo)
tips[k].repetida_de[]   -> outras chave_tip
```

**Cuidados:**
- `msg_id` pode ser int ou str.
- Compare `str(msg_id).split("#")[0]` para achar o print.
- Não há chave estrangeira no banco: as ligações podem apontar para registros apagados (tip descartada, aposta `excluida`).

---

## 11. Identificadores para deduplicar incidentes

**Unidade básica de evidência:** `(fonte, chave_tip | aposta_id, campo, valor_antes, valor_depois)`.

**Incidente** = um erro em **um** registro:
- `incidente_id = sha1("leitura|" + chave_tip)` para erros de leitura de tip;
- `sha1("liquidacao|" + chave_tip)` para resultado;
- `sha1("print|" + aposta_id + "|" + campo)` para o Track.

Várias evidências (divergência, troca, correção humana, linha de log) → o **mesmo** incidente.

**Padrão de erro** = assinatura estável que agrupa incidentes:
- `assinatura = norm(casa) + "|" + tipo_antes + "→" + tipo_depois + "|" + traço_textual`.
- `traço_textual`: o trecho do texto que explica o erro, normalizado (números → `N`, nomes próprios → `P`).
- Ex.: `trunfopt|total→jogador|"P mais N"`; `luckvolt|time_total(ft)→time_total(quarto)|"N º | periodo"`.

**Mercado novo:** a própria chave de `cupula_mercados_novos.json` já é uma assinatura.

**Dedup por mensagem:** a mesma tip copiada por vários tópicos tem chaves diferentes, mas o mesmo texto. Usar `sha1(texto_normalizado)` como `texto_hash` para ligar.

---

## 12. Snapshots consistentes dos bancos WAL sem tocar nos originais

**Opção A (recomendada): usar os JSON exportados ou os backups.**
- `cupula_tips.json` e `cupula_track.json` são exportados de **uma transação** e trocados atomicamente (`os.replace`). Ler o arquivo é consistente e não toca no banco.
- Defasagem de até ~1 min.
- Ou usar `backups/cupula_AAAA-MM-DD.zip`, diário, que garante uma exportação forçada antes.

**Opção B: API de backup do SQLite, conexão só de leitura.**

```python
import sqlite3
src = sqlite3.connect("file:/opt/cupula/cupula_tips.db?mode=ro", uri=True, timeout=5)
dst = sqlite3.connect("/var/lib/cupula-ai/snap/cupula_tips.db")
src.backup(dst)   # cópia consistente página a página, incluindo o conteúdo ainda no WAL
dst.close(); src.close()
```

Cuidados:
- `mode=ro` ainda precisa **ler** o `-wal` e acessar o `-shm`. O processo precisa de permissão de leitura nos 3 arquivos, e o `-shm` precisa existir (existe, os serviços mantêm). Se o usuário não puder escrever no `-shm`, o SQLite pode falhar em ler o WAL: teste no servidor antes.
- **Nunca** `immutable=1` em banco ativo.
- **Nunca** copiar `.db` sem o `-wal` com `cp`.
- **Nunca** abrir sem `mode=ro` (a classe `Colecao` cria tabelas e pode **refazer o banco a partir do JSON**; jamais importar `banco.py` para observar).

**Opção C: `sqlite3 .backup` pela linha de comando**, como usuário com leitura. Mesmas ressalvas da B.

**Não usar:**
- `resultados._ler()` / `track._ler()`: importam os módulos de produção, que abrem o banco em modo de escrita e podem disparar lógica de inicialização;
- os `.tmp` órfãos (54 arquivos, 136 MB): gravações interrompidas.

---

## 13. Pontos de integração no corretor (futuro)

**Hoje** (`corretor.py`):
- **`_mandar_final()`:** cria `conversa` (uuid8), grava as mensagens em `corretor_conversas/<conv>.json` (3 dias) e manda a proposta ao privado com `item={"tipo":"correcao","conversa":conv,"mudancas":[...]}`, guardado em `cupula_privado.json → msgs[ref]`.
- **`continuar(ref, item, texto)`:** com "sim", marca `msgs[ref]["aplicada"] = ISO` e chama `aplicar(mudancas)`.
- **`aplicar()` → `_aplicar_tip()` / `_aplicar_aposta()`:** mudam o registro sob a trava e reconferem.
- **`anotar_para_claude()`:** grava `cupula_pedidos_claude.jsonl` (o arquivo **não existe** hoje: nunca usado ou já consumido).

**Ganchos necessários** (eventos, sem mudar a lógica):

| Ponto | Evento a emitir | Conteúdo |
|---|---|---|
| `_mandar_final()` | `correcao_proposta` | ref, conversa, resumo, `mudancas`, **snapshot do registro antes** (resultado de `ver()` naquele momento) |
| `continuar()`, ramo "sim" | `correcao_aprovada` | ref, quem, quando |
| `continuar()`, ramo "não" / ajuste | `correcao_rejeitada` / `correcao_ajustada` | ref, texto do dono |
| `_aplicar_tip()` / `_aplicar_aposta()` | `correcao_aplicada` | id, **antes** (cópia profunda do registro antes de mudar), **depois**, `reconferir`, resultado novo |
| `anotar_para_claude()` | `padrao_reportado` | texto, chave relacionada |
| `segunda_leitura._marcar/_trocar` | `divergencia` / `troca_2a` | chave, regras, claude, **campos estruturados antes** (hoje só texto) |
| `reconferir_ao_vivo` (status mudou) | `liquidacao_corrigida` | chave, status e placar antes e depois |
| `privado.py:411` (g/r/d) | `resultado_manual` | chave, status antes e depois |

**Formato sugerido:** append-only `JSONL` em diretório próprio, uma linha por evento:

```
{"v":1,"evento":"correcao_aplicada","quando":"…","onde":"tip","id":"Tipster A:123","antes":{…},"depois":{…},"origem":"corretor","ref":"906469"}
```

É gravado pelo processo dono (sem concorrência) e lido pelo Memory. Custo mínimo, e não muda nenhuma decisão do corretor.

---

## 14. Exportar só o necessário

**Incluir:**
- Tip:
  - chave, tipster, msg_id, recebida;
  - mercado: tipo, esporte, times, time, periodo, quarto, set, lado, linha, handicap, jogador, stat, pernas;
  - odd, unidades, casa, alternativas, status, placar, fonte, liquidada_em, vinculo.ids;
  - marcas da seção 4;
  - `texto` (≤ 600).
- Track: id, tip, tip_origem, origem, criada, jogo, mercado, aposta, casa, odd, valor, unidade, status, `leitura` (sem `texto` longo), `mao`, `excluida`.
- `divergencias.json`, `cupula_mercados_novos.json` e a saída da regressão.

**Pseudonimizar:**
- `usuario` (id Telegram) → `U<n>` estável (hash com sal guardado fora do export);
- em `privado`, nada de ids de chat.

**Excluir sempre:**
- `.env`, sessões Telethon (`*.session`), tokens;
- do Track: `usuarios` (nomes, preferências, logins), `sessoes`, `rascunhos`;
- `cupula_estado.json`;
- conversas do corretor com blocos `thinking`/`signature`;
- prints (imagens) e chaves de API;
- links com `shareCode`/`cupom` (podem identificar contas): mascarar.

**Formato:** JSONL por coleção + manifesto (contagens, sha256, data do snapshot, versão do contrato).

---

## 15. Esquema proposto para a base independente (Memory + Learning)

SQLite próprio (ex.: `/var/lib/cupula-ai/memory.db`), **escrito só pela Cúpula AI**.

```sql
-- Fontes de dados importadas (cada snapshot / arquivo / documento)
CREATE TABLE fonte (
  id INTEGER PRIMARY KEY,
  tipo TEXT NOT NULL CHECK (tipo IN ('snapshot_tips','snapshot_track','divergencias','mercados_novos','regressao',
                                     'log','backup','memoria_doc','evento_corretor','git')),
  origem TEXT NOT NULL,            -- caminho/nome
  sha256 TEXT NOT NULL,
  capturado_em TEXT NOT NULL,      -- ISO UTC
  UNIQUE (tipo, sha256)
);

-- Um erro (ou suspeita) em UM registro
CREATE TABLE incidente (
  id TEXT PRIMARY KEY,             -- sha1(dominio|chave[|campo])
  dominio TEXT NOT NULL CHECK (dominio IN ('leitura_tip','liquidacao_tip','leitura_print','mercado_desconhecido','infra')),
  chave_tip TEXT, aposta_id TEXT,
  tipster TEXT, casa_norm TEXT, esporte TEXT, tipo_mercado TEXT,
  classificacao TEXT NOT NULL CHECK (classificacao IN ('confirmado_humano','confirmado_automatico','suspeito',
                                                        'inconclusivo','nao_erro')),
  impacto TEXT CHECK (impacto IN ('resultado_mudou','so_leitura','desconhecido')),
  primeiro_visto TEXT NOT NULL, ultimo_visto TEXT NOT NULL,
  padrao_id TEXT REFERENCES padrao(id),
  texto_hash TEXT,                 -- liga cópias da mesma mensagem
  notas TEXT
);

-- Cada prova que sustenta (ou contradiz) um incidente
CREATE TABLE evidencia (
  id INTEGER PRIMARY KEY,
  incidente_id TEXT NOT NULL REFERENCES incidente(id),
  fonte_id INTEGER NOT NULL REFERENCES fonte(id),
  tipo TEXT NOT NULL,              -- 'divergencia','trocada_2a','corrigida_a_mao','odd_corrigida_de','log_corrigida',
                                   -- 'correcao_corretor','track_leitura_vs_atual','mercado_novo','regressao_diff','manual'
  campo TEXT,                      -- campo afetado, quando conhecido
  antes_json TEXT,                 -- NULL = indisponível (nunca inventar)
  depois_json TEXT,
  antes_disponivel INTEGER NOT NULL CHECK (antes_disponivel IN (0,1)),
  quando TEXT,                     -- quando o fato ocorreu (se conhecido)
  trecho TEXT                      -- citação curta (≤ 300 caracteres) do texto/log
);

-- Assinatura que agrupa incidentes
CREATE TABLE padrao (
  id TEXT PRIMARY KEY,             -- sha1(assinatura)
  assinatura TEXT NOT NULL UNIQUE, -- ex.: 'trunfopt|total→jogador|P mais N'
  descricao TEXT,
  dominio TEXT NOT NULL,
  estado TEXT NOT NULL CHECK (estado IN ('aberto','em_correcao','resolvido','ignorado')) DEFAULT 'aberto',
  ocorrencias INTEGER NOT NULL DEFAULT 0,
  impacto_u REAL,                  -- soma de |pl_u| de incidentes com resultado alterado (quando conhecido)
  resolvido_em TEXT, resolvido_por_commit TEXT
);

-- Correção aplicada (por humano, corretor, script ou deploy)
CREATE TABLE correcao (
  id INTEGER PRIMARY KEY,
  incidente_id TEXT REFERENCES incidente(id),
  padrao_id TEXT REFERENCES padrao(id),
  origem TEXT NOT NULL CHECK (origem IN ('corretor','botao_privado','script_claude_code','deploy_codigo','segunda_leitura',
                                         'reconferencia','desconhecida')),
  ref TEXT,                        -- ref do privado / hash de commit / conversa
  aplicada_em TEXT,
  antes_json TEXT, depois_json TEXT, antes_disponivel INTEGER NOT NULL,
  revisao TEXT CHECK (revisao IN ('nenhuma','humana','reviewer_ia')) DEFAULT 'nenhuma'
);

-- Caso de regressão gerado (Learning)
CREATE TABLE caso_teste (
  id TEXT PRIMARY KEY,             -- sha1(entrada)
  padrao_id TEXT REFERENCES padrao(id),
  incidente_id TEXT REFERENCES incidente(id),
  chave_tip TEXT,
  entrada_texto TEXT NOT NULL,     -- texto/legenda (anonimizado)
  entrada_ocr TEXT,                -- OCR (anonimizado)
  esperado_json TEXT,              -- campos esperados (subset), NULL se ainda não confirmado
  esperado_status TEXT NOT NULL CHECK (esperado_status IN ('confirmado','proposto','desconhecido')),
  campos_verificados TEXT NOT NULL,-- JSON list: ex. ["tipo","jogador","stat","linha","lado"]
  criado_em TEXT NOT NULL,
  ultimo_resultado TEXT CHECK (ultimo_resultado IN ('passa','falha','erro', NULL))
);

CREATE INDEX ix_inc_padrao ON incidente(padrao_id);
CREATE INDEX ix_ev_inc ON evidencia(incidente_id);
CREATE INDEX ix_inc_tip ON incidente(chave_tip);
```

**Regras do esquema:**
- `antes_json IS NULL` ⇔ `antes_disponivel = 0`.
- `caso_teste.esperado_status = 'confirmado'` **só** quando há evidência `confirmado_humano` com os campos de `campos_verificados`.
- `trocada_2a` sozinha gera `esperado_status = 'proposto'`.
- O formato do caso é **compatível** com a regressão atual: `entender(entrada_texto, entrada_ocr)` + comparação **só** dos `campos_verificados`. É o "oráculo" que a regressão de hoje não tem.

---

## 16. Fixtures sintéticas (`docs/cupula_ai_fixtures/`)

| Arquivo | Conteúdo |
|---|---|
| `divergencias.json` | 5 registros (2 trocadas, 3 só divergentes), com os mesmos campos e formatos reais |
| `cupula_mercados_novos.json` | 4 registros (1 resolvido com `como`) |
| `tips.json` | Estrutura `{"topico":…, "tips":{…}}` com 14 tips cobrindo todas as marcas da seção 4 (incluindo `#1`, `#M`, `manual` por web, `corrigida_a_mao` booleano e texto, `odd_corrigida_de`, `trocada_2a`, `divergente`, `reconferida`, `nao_encontrada`, `descartada`) |
| `track.json` | `{"usuarios":{}, "apostas":{…}, "espera":{}, "seq":N}` com 10 apostas: print com leitura ≠ atual, cópia (`tip_origem`), outra casa (`outras`), `mao` de status/valor, `excluida` |
| `privado.json` | `{"msgs":{…}}` com pendente, nao_entendi (ignorada e não), correcao proposta, aplicada e só pergunta |
| `regressao_antes.json`, `regressao_depois.json` | Saídas no formato do `regressao.py`, com 1 mudança e 1 ERRO |
| `log_trechos.txt` | Linhas reais de formato (sintéticas): `CORRIGIDA`, `TROCADA`, `DIVERGENTE`, registro de tip |
| `memoria_exemplo.md` | Documento de memória no formato real (frontmatter + corpo) |
| `gerar_sqlite.py` | Gera `cupula_tips.db` e `cupula_track.db` com o **esquema exato** do `banco.py` (linhas/meta/controle, WAL) a partir dos JSON acima |
| `esperado_classificacao.json` | Classificação esperada (seção 9) para cada registro das fixtures: serve de teste para o primeiro módulo |

Todos os nomes de tipster, usuário e ids são fictícios. Times e jogadores são públicos e foram usados só para manter o realismo dos textos.

---

## 17. Resumo para quem vai implementar

1. **Ler** só de snapshots (JSON exportado ou backup do SQLite com `mode=ro`). Nunca importar `banco.py`, `resultados.py` ou `track.py` em produção para observar.
2. **Classificar** com a tabela da seção 9. `mao` e `manual` sozinhos **não** são erro.
3. **Antes/depois:** usar só as fontes da seção 5. Na falta, `NULL` + `antes_disponivel=0`.
4. **Agrupar** por assinatura (seção 11) e gerar casos de teste com `campos_verificados` e `esperado_status` (seção 15).
5. A integração com o corretor (seção 13) é **futura** e só emite eventos: não muda a decisão nem a aplicação.
