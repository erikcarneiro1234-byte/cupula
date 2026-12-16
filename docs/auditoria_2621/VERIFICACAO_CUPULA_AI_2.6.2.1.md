# Verificação direcionada: Cúpula AI 2.6.2.1 (Foundation Patch)

**Data:** 15/12/2026.

**Pacote:** `CUPULA_2621_COMPLETO.zip`

| Item | Valor |
|---|---|
| Arquivos | 53 |
| Tamanho | 92.291 bytes |
| SHA-256 | `ea50d339…57a6` |

**Ambiente:** Windows 11, Python 3.13.15. A execução rodou numa cópia isolada, com a **home fictícia** (USERPROFILE/HOME apontando para a pasta de rascunho), para não criar nada na home real.

**Originais:** 53/53 hashes iguais antes e depois.

**Diferenças em relação à 2.6.2:**
- código alterado: `foundation`, `data262`, `core`, `exporter`, `guardian`, `hardening`, `main` e `reviewer`;
- testes: todos ajustados, mais o novo `tests/test_patch2621.py`;
- `analytics.py` **idêntico** byte a byte.

---

## 1. Escritas inspecionadas antes da execução

**Destino de toda escrita:** a pasta fixa `Path.home()/.cupula-ai-offline-2621`, criada por `foundation.workspace()`.
- `temporary_directory()` cria subpastas ali.
- `safe_output` exige que o caminho esteja dentro dessa pasta. Ela recusa:
  - links simbólicos e junctions (atributo de reparse) no caminho e nas pastas acima;
  - hard links na pasta de saída;
  - `/opt/cupula`;
  - o próprio pacote.
- `core.persist` também passa pela guarda.

**Na execução:**
- a pasta foi criada **somente** na home fictícia e ficou vazia ao final;
- `C:\Users\PC\.cupula-ai-offline-2621` não existe;
- `C:\opt` não foi tocado;
- a cópia do pacote não ganhou arquivos.

## 2. Testes

| Execução | Resultado |
|---|---|
| `python -B -m unittest discover -s tests -v` (Windows) | **90 testes OK, 2 pulados** (`test_link` e `test_symlink`, porque criar symlink no Windows exige privilégio). Tempo: 4,2 s |
| Testes próprios (`verif2621.py` / `verif2621.json`) | 36 verificações, todas com o comportamento esperado, exceto as ressalvas abaixo |

Os 2 testes pulados foram cobertos por fora usando **junction**, que não exige privilégio: a saída via junction, uma pasta de saída contendo junction e uma pasta com hard link foram **recusadas**.

---

## 3. Itens verificados

| # | Item | Resultado |
|---|---|---|
| 1 | Raiz independente de TEMP/TMP/TMPDIR | **OK.** Com TEMP, TMP e TMPDIR apontando para uma pasta externa fictícia, a saída externa foi recusada e a saída dentro da raiz foi aceita; `temporary_directory()` ignorou TEMP. **Ressalva:** a raiz agora depende de **HOME/USERPROFILE**. Com USERPROFILE apontando para uma pasta fictícia "de projeto", a raiz foi criada dentro dela e a escrita foi aceita. É bem mais difícil de acontecer por acidente, e `/opt/cupula` continua bloqueado |
| 2 | Caminhos externos, links e pastas não autorizadas | **OK.** Recusados: caminho externo, `..` para fora da raiz, `/opt/cupula`, o pacote, a própria raiz, `root` explícito fora da raiz, junction, junction dentro da pasta e hard link |
| 3 | Contrato: cashout, exclusão ISO, USD numérico, esports, handball, datas sem fuso | **Aceitos.** Valores inválidos (exclusão "ontem", status "void") continuam recusados |
| 4 | Sem invenção de lucro, câmbio ou cronologia | **OK.** Cashout é excluído das métricas. USD faz a aposta sair como `moeda_conversao_nao_validada`. A exclusão ISO conta como exclusão lógica. A data sem fuso é preservada como veio, entra no lucro, mas o **drawdown fica indisponível** e a curva fica vazia. **Ressalva menor:** `usd: 0` (zero) não é tratado como USD e a aposta entra como R$ |
| 5 | NaN e ±Infinity em memória no Guardian e no Reviewer | **OK.** As duas funções recusam com `ValueError('invalid in-memory JSON')` antes de emitir qualquer parecer, inclusive com o valor aninhado em pernas ou na regressão. A mensagem de erro não expõe o dado bruto, e uma entrada válida continua funcionando |
| 6 | Linha de comando (CLI) dos exportadores legados | **Desativada.** `python exporter.py` / `hardening.py` e também `-m exporter` / `-m hardening` saem com código 1 e a mensagem "CLI disabled". As funções internas continuam disponíveis para os testes |
| 7 | Expectativa da tip B:36395 | **Removida.** O teste `test_json` agora só verifica invariantes. O novo `test_evidence_not_oracle` confirma que uma proposta **não aplicada** não gera classificação nem caso "confirmado". **Ressalva:** não há teste para a proposta **aplicada**; ela continua virando `confirmado_humano` (AUD-011, pendente). A fixture `esperado_classificacao.json` continua com o rótulo contestado |
| 8 | Analytics preservado | **OK.** Arquivo idêntico ao da 2.6.2; as fórmulas são as mesmas da 2.6.1 |
| 9 | Escritas inspecionadas antes | Feito (seção 1) |

---

## 4. Situação dos seis achados prioritários

| Achado | Na 2.6.2 | Na 2.6.2.1 |
|---|---|---|
| **AUD-001** Guardas de produção | Parcial | **RESOLVIDO (escopo offline).** A raiz fixa não depende de TEMP, e links, junctions e hard links são recusados. Resíduo baixo: depende de HOME/USERPROFILE; não é sandbox de sistema operacional nem protege contra corrida |
| **AUD-002** Validação tautológica | Parcial | **PARCIALMENTE RESOLVIDO.** O perfil financeiro agora é compatível com o contrato. Faltam as outras coleções (divergências, mercados, privado, log), a integração com o Core, e o transporte legado continua restrito às fixtures |
| **AUD-013** NaN e chaves duplicadas | Parcial | **RESOLVIDO.** Há parser estrito em todas as entradas JSON e validação em memória no Guardian e no Reviewer |
| **AUD-017** Privacidade em texto livre | Parcial | **PARCIALMENTE RESOLVIDO.** O perfil novo é fechado e a CLI legada foi desativada. Mas as APIs legadas ainda carregam texto livre, e valor, odd e data exatos permitem reidentificação |
| **AUD-022** Suíte não portátil | Resolvido (Windows) | **RESOLVIDO.** 90 OK e 2 pulados no Windows; links cobertos por junction. ARM64 e Python 3.12 não testados |
| **AUD-023** Testes consagram a implementação | Parcial | **PARCIALMENTE RESOLVIDO.** A expectativa de B:36395 saiu e há um teste independente. Continuam as contagens fixas (24, 9, 9 alertas, 515, etc.) e não há teste para proposta aplicada (AUD-011) |

## 5. Bloqueadores restantes

São bloqueadores para dados reais, não para seguir offline:
1. A memória continua temporária no Core (AUD-006); o Learning continua sem oráculo (AUD-004/005); não há equivalência por entidade (AUD-003).
2. Proposta aplicada ainda vira confirmação humana (AUD-011).
3. O transporte de divergências, mercados, privado e log não existe no perfil novo; o legado carrega texto livre (AUD-002/017).
4. A reidentificação por valor, odd e data exatos não foi tratada (AUD-018).
5. ARM64 e Python 3.12 não foram testados.

## 6. Parecer final

| Autorização | Parecer |
|---|---|
| Continuidade offline | **APROVADO** |
| Homologação com fixtures sintéticas | **APROVADO COM RESSALVAS** (contagens fixas antigas) |
| Exportação ou uso de dados reais, modo observação e produção | **REPROVADO** |

**Avançar para a 2.6.3 (Memory Rebuild): RECOMENDADO.** A fundação (raiz de trabalho, guardas, parser, portabilidade e CLI legada desligada) está adequada para isso.

Sugestões para a 2.6.3:
- incluir os testes X01–X05 da auditoria (A→B→A, múltiplos incidentes, reclassificação, colisão e promoção de casos);
- corrigir junto a AUD-011, com um teste de proposta aplicada;
- manter o `data262` longe de dados reais até o perfil cobrir as demais coleções.

## 7. Preservação

| Item | Situação |
|---|---|
| Originais | Intactos |
| VPS, GitHub, dados reais, rede, deploy, instalações | Nenhum |
| Escritas | Somente na pasta de rascunho isolada, incluindo a home fictícia. Nada na home real, em `C:\opt` ou no projeto |
