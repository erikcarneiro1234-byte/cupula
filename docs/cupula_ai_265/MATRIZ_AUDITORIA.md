# Matriz de achados — 2.6.5 (atualizada pelo desenvolvedor; não é auditoria independente)

| ID | Gravidade | Achado | Situação |
|---|---|---|---|
| AUD-001 | ALTO | Guardas de produção dependentes de string/plataforma; testes chamam run() com /opt/cupula | Resolvido no escopo offline pela auditoria 2.6.2.1; HOME e corrida pendentes. |
| AUD-002 | ALTO | Exporter/Hardening só aceitam as fixtures empacotadas: validação de snapshot é tautológica | Parcial: cashout, exclusão ISO, USD numérico, esports/handball e datas sem fuso aceitos; demais coleções e Core pendentes. |
| AUD-003 | ALTO | Equivalência declarada esconde rebaixamento de classificação (Tipster E:28000) | Pendente — não tratado nesta etapa |
| AUD-004 | ALTO | Learning: 6 -> 3 casos; os 3 restantes ficam inúteis e o único confirmado é rebaixado | Parcial (2.6.5): registro separado de rótulos declarados, Runner com histórico por execução; casos ainda dependem de rótulo manual sintético. |
| AUD-005 | ALTO | Learning não aprende: padrão fixo e "esperado" tirado do estado atual | Parcial (2.6.5): padrões por campo e direção a partir das evidências observadas e das falhas do Runner; recomendações específicas e rastreáveis. Leitor real não integrado (adaptador só simulado). |
| AUD-006 | ALTO | Core descarta a memória histórica a cada execução | Implementado: Core conserva memory/memory.db; X13 reinício testado. Snapshots distintos testados em main, não no Core; transações entre bancos separadas. |
| AUD-007 | MÉDIO | Uma tip = uma classificação: incidentes distintos colapsam | Parcial: leitura, odd e liquidação independentes (X02); episódios repetidos e campos adicionais ainda não identificados automaticamente. |
| AUD-008 | MÉDIO | Reclassificação cria incidente novo e deixa o antigo com classificação obsoleta | Parcial: identidade domínio/chave/campo, X03; ausência de evidência e conflitos históricos ainda não reconciliados. |
| AUD-009 | MÉDIO | Histórico A -> B -> A perdido | Implementado na Memory (2.6.3) e no Runner (2.6.5: histórico de execuções preserva passed→failed→passed). |
| AUD-010 | MÉDIO | caso_teste: INSERT OR IGNORE impede promoção e colide por texto | Parcial: colisão resolvida; confirmação só por rótulo declarado em registro separado (2.6.4/2.6.5); autenticação pendente. |
| AUD-011 | MÉDIO | "Aplicada" e "status_antes" tratados como erro confirmado por humano | Parcial: proposta aplicada, status_antes e corrigida_a_mao não confirmam erro; revisão explícita ainda depende de atestação externa; confirmado_automatico significa mudança observada. |
| AUD-012 | MÉDIO | Leitura do log frágil e inviável em escala | Pendente — não tratado nesta etapa |
| AUD-013 | MÉDIO | Valores não finitos derrubam Guardian e Reviewer; snapshot aceita chave duplicada/NaN | Resolvido no escopo auditado 2.6.2.1; outras APIs não homologadas. |
| AUD-014 | MÉDIO | Guardian: cobertura de mercados baixa (falsos negativos) | Pendente — não tratado nesta etapa |
| AUD-015 | MÉDIO | Guardian: regex em texto livre gera gravidade alta (falsos positivos) | Pendente — não tratado nesta etapa |
| AUD-016 | MÉDIO | Sanitização acoplada às regras atuais do Guardian | Pendente — não tratado nesta etapa |
| AUD-017 | ALTO | Privacidade: campos de texto livre passam sem sanitização | Parcial: CLI legado desativado; APIs de fixtures fixas preservadas; reidentificação financeira permanece. |
| AUD-018 | MÉDIO | Pseudonimização, não anonimização; risco de reidentificação | Pendente — não tratado nesta etapa |
| AUD-019 | MÉDIO | Lock cooperativo sem recuperação | Pendente — não tratado nesta etapa |
| AUD-020 | MÉDIO | Sentinel: falha persistente é mascarada pelo baseline | Pendente — não tratado nesta etapa |
| AUD-021 | MÉDIO | Sentinel analisa uma série que a Cúpula original não produz | Pendente — não tratado nesta etapa |
| AUD-022 | MÉDIO | Suíte não reproduzida: não portátil e com conexões SQLite abertas | 2.6.2.1 Windows 88 + 2 skips; 2.6.3 Linux 99; Windows/ARM pendentes. |
| AUD-023 | MÉDIO | Testes consagram a implementação | Parcial: novos testes independentes X01–X05, contagens Core substituídas; outras expectativas antigas permanecem. |
| AUD-024 | MÉDIO | Limites incompatíveis com o crescimento real | Pendente — não tratado nesta etapa |
| AUD-025 | BAIXO | Esquema sem versão/migração; campos de correção nunca preenchidos | Parcial: PRAGMA user_version=1; bancos antigos/desconhecidos recusados, migração não implementada. |
| AUD-026 | BAIXO | Reviewer: falsos positivos de campo e visão só no nível da proposta | Pendente — não tratado nesta etapa |
| AUD-027 | BAIXO | Gravidade do Core = máximo entre módulos; entidade agrega leitura e liquidação | Pendente — não tratado nesta etapa |
| AUD-028 | BAIXO | Detalhes menores de robustez de arquivos | Pendente — não tratado nesta etapa |
| AUD-029 | BAIXO | Versão mínima de Python inconsistente na documentação | Parcial: documentação nova exige Python 3.12 recomendado; compatibilidade Windows/ARM não testada. |
| AUD-030 | INFORMATIVO | Colisão de token entre int e str | Parcial: novo token distingue tipos; legado preservado. |
| AUD-031 | INFORMATIVO | Analytics conferido manualmente: sem defeito encontrado | Preservado: fórmulas intactas; teste de equivalência financeira sintética. |
| AUD-032 | INFORMATIVO | Independência limitada: contrato e fixtures foram escritos pelo mesmo assistente que audita | Pendente — não tratado nesta etapa |

## Adendo Memory Patch
V1/AUD-010: índice canônico e vínculo de fontes; duplicatas históricas preservadas na migração. V2/AUD-010: validação parcial de campos e evidência sintética vinculada; sem autenticação. V3/AUD-007: identidade explícita já suportada, importador não infere episódios. V4/AUD-008: estado observado/não observado separado. V5/AUD-025: esquema v2 e migração v1 sintética. V6: omissão da lista de evidências no estado histórico novo. Demais achados mantidos.

## Adendo 2.6.4
AUD-004/005/010: parcial, registro separado e runner simulado para total; não recupera entradas perdidas nem valida leitor real. AUD-025/V7: checagem antes da migração e antes do commit, teste de FK inválida. AUD-022: Linux 108 testes; Windows da 2.6.3.1 102 aprovados e 2 skips; nova versão não homologada. AUD-023: quatro novos testes. Demais 32 linhas mantidas.

V1 resolvido no cenário auditado; V2 parcial (registro separado, sem autenticação); V3/V4 parciais, inalterados; V5 resolvido no cenário auditado; V6 resolvido para novas transições; V7 corrigido no cenário sintético de FK inválida.

## Notas 2.6.5
- Sentinel (séries) arquivado no Core: sem fonte confiável de métricas. `sentinel.parse_logs` mantido (Hardening).
- Arquitetura consolidada em fachadas: `data_engine.py`, `memory_learning.py`, `quality_engine.py`, `analytics.py` (byte a byte idêntico).
- Verificação externa pendente: esta matriz foi atualizada pelo próprio desenvolvedor (Claude) e não substitui auditoria independente.
