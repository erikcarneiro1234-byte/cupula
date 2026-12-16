# Cúpula AI 2.8: Learning Real (cópia de desenvolvimento)

- **Data:** 15/12/2026.
- **Autoria:** desenvolvedor (Claude). Não é auditoria independente.
- **Estado:** desenvolvida e validada com dados **sintéticos**. **Não está instalada.** A 2.7 continua no ar, sem mudança, e o timer segue desligado.
- **Observação:** o pedido chegou cortado no item "4. Validação · Preserve…". Segui o que dava para inferir:
  - preservar todos os testes, a memória da 2.7 e o isolamento;
  - validar na VPS com os limites atuais.

## 1. Formato real das divergências (investigação do código original)

Investiguei o código de `segunda_leitura.py` e `resultados.py` (código, não dados).

**Como uma divergência nasce:**
- **`_marcar`:** grava em `divergencias.json` a entrada `{regras, claude, quando, texto, ocr}` e marca a tip com `divergente`.
- **`_trocar`:** quando o Haiku e o Sonnet leram a mesma coisa, troca o mercado da tip. Grava `{…, trocada: true}` e marca a tip com `trocada_2a`.

**Formato dos campos:**
- `regras` e `claude` são **textos gerados por `resultados.descricao()`**. São mais de 40 mercados, por exemplo:
  - "Total de gols Over 2.25 (asiática) (1º tempo)";
  - "Jogador – Pontos + Rebotes Over 25.5";
  - "Combo: A + B".
- `regras` pode vir como "?".
- `claude` pode juntar várias leituras separadas por " | ".

**Marcas nas tips:**

| Marca | De onde vem | O que significa |
|---|---|---|
| `odd_corrigida_de` / `linha_corrigida_de` | `leitor2.py` | O 2º leitor corrigiu o valor; os dois leitores e o OCR viram o mesmo número |
| `reconferida` | `resultados.reconferir_ao_vivo` | Checagem depois do jogo; não registra se o resultado mudou |
| `corrigida_a_mao` / `registrada_a_mao` | Scripts manuais | Correção manual ou registro manual |
| `fonte_corrigida` | — | Semântica não documentada no código |

**Mercados novos:** chave = nome do mercado normalizado, com os campos `vezes`, `resolvido` e `exemplos`.

## 2. O que a 2.8 faz (arquivo novo `learning28.py`, mais ajustes pequenos)

**Interpretador:**
- Cobre todos os mercados de `descricao()`, incluindo períodos, linha asiática, combos (o "+" dentro de "Pontos + Rebotes" não quebra a perna) e várias leituras.
- **Validação:** 315 descrições geradas pela **própria função original**, extraída do código sem rodar a Cúpula. O teste lê cada descrição de volta e compara com a tip que a gerou: **315/315 iguais**.

**Comparação:**
- Compara campo a campo: mercado, lado, linha (com direção e diferença), handicap, período, estatística, time/jogador e número de seleções.
- Campo ausente fica "ausente"; **nunca é inventado**.

**Classificação (com motivo e confiança):**

| Categoria | Quando | Exemplos |
|---|---|---|
| **comprovada** | Só com marca explícita | `corrigida_a_mao` com a tip passando para a leitura do Claude; `odd_corrigida_de`/`linha_corrigida_de` |
| **suspeita** | Indício sem prova | Troca automática (dois modelos concordaram); divergência pendente; tip alterada sem marca |
| **legítima** | Não é erro | Revisão manual que manteve as regras; `reconferida`; `registrada_a_mao` |
| **inconclusiva** | Falta base para decidir | Tip ausente; formato não reconhecido; `fonte_corrigida` |

**Padrões e recomendações:**
- **Padrões recorrentes:** mercado + campo + direção, com pelo menos 3 casos (ou 2 com algum comprovado), número de tipsters distintos, exemplos (sem nomes) e causa provável marcada como hipótese.
- **Mercados problemáticos:** taxa de divergência pelo menos 2 vezes a média.
- **Mercados novos:** agrupados por família (sem o texto).
- **Recomendações:** cada uma traz a ação, as evidências (casos, comprovadas, suspeitas, tipsters) e a confiança (alta/média/baixa).

**Memória:**
- Usa os **mesmos IDs da 2.7**.
- A evidência antiga é preservada e a nova é somada.
- O histórico guarda cada mudança de classificação.
- Rodar de novo não duplica nada.
- `confirmed_errors` conta só os confirmados por humano.

**Privacidade:**
- Nomes de time/jogador viram pseudônimo com chave.
- Textos livres, OCR e exemplos são descartados **durante a leitura do JSON**.

## 3. Escalabilidade

**Mudanças:**
- **Teto de registros:** 20 mil → **250 mil por domínio**, sem janela de dias, então o histórico financeiro fica completo.
- **Avisos antecipados:**
  - uso do teto (50%, 75% e 90%);
  - **meses até o teto**, pelo ritmo dos últimos 30 dias;
  - tamanho dos arquivos em relação ao limite de 256 MB;
  - memória usada.

**Teste na VPS:**
- Mesmo isolamento do serviço: sem rede, `/opt/cupula` escondido, CPU limitada a 25%, memória máxima de 1 GB.
- Dados sintéticos **mais pesados que os reais**: cerca de 1,9 KB por tip, contra 1,2 KB nos reais.
- Cada tamanho rodou duas vezes.

| Registros (tips + apostas) | Tempo | Memória máx. | Memória criada (incidentes = evidências = histórico) | 2ª execução | Vazamento de texto | Avisos |
|---|---|---|---|---|---|---|
| 12 mil + 12 mil | 9,0 s | 82 MB | 385 | nada duplicou | não | — |
| 25 mil + 25 mil | 18,9 s | 149 MB | 761 | nada duplicou | não | — |
| 50 mil + 50 mil | 38,2 s | 276 MB | 1.465 | nada duplicou | não | — |
| 100 mil + 100 mil | 77,1 s | 532 MB | 2.918 | nada duplicou | não | memória (atenção), crescimento (alto), arquivo de tips 75% de 256 MB (alto) |

- **Otimização:** a primeira versão usava 700 MB em 100 mil. Ler um arquivo por vez e descartar o texto já na leitura baixou para 532 MB.
- **Limite real a observar:** o limite de 256 MB por arquivo. Com o tamanho real das tips, ele chega por volta de 200 mil tips; o aviso dispara antes.

## 4. Validação

- **Testes:** **163 OK** (os 151 da 2.7 mais 12 novos).
  - No Windows: 2 pulados (symlink).
  - Na VPS (ARM64/Python 3.12, pasta do código somente leitura): **OK**, sem `.pyc`, 60 MB, 8 s.
- **O que os testes novos cobrem:**
  - ida e volta das 315 descrições;
  - lixo, "?", NaN e números enormes;
  - várias leituras;
  - "não inventa";
  - nome nunca sai;
  - "comprovada só com marca";
  - padrões e recomendações;
  - capacidade;
  - preservação de uma memória no formato da 2.7 (evidência antiga mantida, histórico somado, sem duplicar);
  - aceita mais de 20 mil registros.
- **Isolamento:** o unit systemd não mudou (nota 0,6 SAFE). Os testes de escala rodaram no mesmo sandbox: sem rede, só os 5 JSON visíveis, código somente leitura.

## 5. Limpeza

- **Na VPS:**
  - a pasta temporária foi apagada;
  - 4 pastas vazias de uma tentativa de teste foram removidas.
- **Confirmações:**
  - nada sobrou em `/var/lib/private`;
  - a 2.7 instalada não mudou (mesmos arquivos e mesma memória de 12:35);
  - o serviço está inativo e sem timer;
  - `cupula`, `cupula-track`, `cupula-oddscup` e `caddy` estão ativos, com 0 reinícios.

## 6. Limites honestos

- **Sem dados reais:** nada desta versão rodou com dados reais. Quantas das 146 divergências reais serão interpretadas só aparece numa execução manual depois de instalar.
- **Leitura do Claude difícil de casar:** a leitura do Claude pode ter mercado sem suporte ou nome escrito de outro jeito. Nesses casos fica "inconclusiva" ou o time aparece como "trocado", com confiança baixa.
- **`reconferida`:** não diz se o resultado mudou. Por isso conta como legítima, não como correção.
- **Casas e tipsters:** não são nomeados nas saídas; só aparecem como contagem e concentração.

## 7. Próximo passo (precisa de autorização)

1. Instalar a 2.8 no lugar da 2.7: trocar os arquivos em `/opt/cupula-ai`, sem mexer no unit, no usuário ou na Cúpula.
2. Fazer **uma execução manual** com os dados reais.
3. Conferir quantas divergências reais foram interpretadas e quais recomendações saíram.

O timer continua desligado.

## Arquivos

- `docs/cupula_ai_280/CUPULA_280_LEARNING_REAL.zip`
  - 132 arquivos;
  - SHA-256 `09a1d2a14652a9df43c7225734f45592ef3368faa32763be341da14408d3a430`;
  - manifesto `HASHES_2.8.0.txt`;
  - notas `RELEASE_2.8.0.md`.
