# Cúpula AI 2.6.6 (Auditoria 02 + correções)

**Escopo:** protótipo offline, somente com dados sintéticos.

**Base:** 2.6.5 (`CUPULA_265_COMPLETO.zip`, SHA-256 `7396ca35…163f0a`), com os 73 hashes conferidos e uma cópia preservada.

**Autoria:** esta auditoria e as correções foram feitas pelo próprio desenvolvedor (Claude). **Não é auditoria independente.** O Qwen/Ollama não foi usado, porque não havia benefício concreto.

## Problemas reproduzidos na 2.6.5

Todos foram confirmados antes da correção (`repro.py`).

| ID | Problema | Reprodução na 2.6.5 | Correção na 2.6.6 |
|---|---|---|---|
| B1 | Episódios diferentes no mesmo campo colapsam em 1 incidente (V3/AUD-007) | Odd 2,5→2,0 e depois 2,0→1,7 deram 1 incidente. Status green→red e depois red→void também deram 1 | `memory263.episode_incident_id`. O 1º episódio mantém o ID legado, e um `antes` diferente gera um ID de episódio. Vale para `odd_corrigida_de`, `status_antes` e `log_corrigida`. Agora saem 2 incidentes nos dois casos |
| B2 | `learning264.declare` com caso inexistente levanta `KeyError` cru | `KeyError: 'nao-existe'` | `ValueError('unknown synthetic case')` |
| B3 | `verify_case` aceita linha negativa em mercado de total e não limita a faixa numérica | `{'tipo':'total','linha':-7.5}` foi aceito | Recusa linha < 0 em total, time_total, escanteios e cartões, e recusa \|valor\| > 1e5 em linha, handicap e odd. Handicap negativo continua válido |

## O que foi revisado sem encontrar defeito novo

- **Persistência e migração v1→v2:** um banco real da 2.6.3 (8 incidentes, 27 linhas e 9 evidências canônicas) migrou e foi reimportado na 2.6.6 sem criar incidentes novos: 8→8, `unique_evidence = 9`. A compatibilidade dos IDs legados está preservada.
- **Learning 2.6.5:** histórico A→B→A, separação entre evidência observada e de revisão, assinaturas por campo e direção, e adaptador apenas simulado. Os testes da 2.6.5 continuam passando.
- **Regressões:** todos os 118 testes da 2.6.5 passam sem alteração.
  - A única mudança na suíte foi a versão esperada (2.6.5 → 2.6.6) em `test_exporter`.
  - O teste X01 (A→B→A dentro do mesmo episódio) continua passando.
- **Analytics:** idêntico byte a byte, e o teste fixa o hash.

## Testes

`python -B -m unittest discover -s tests -v` no Windows 11, com Python 3.13.15 e home fictícia: **123 testes, OK, 2 pulados** (symlink).

Os 5 testes novos estão em `tests/test_audit266.py`:
- episódios de odd;
- A→B→A dentro do mesmo episódio;
- episódios de status;
- caso inexistente;
- semântica da confirmação.

## Limitações e pendências

- **Retorno a um episódio anterior** (antes 2,5 → 2,0 → 2,5) reutiliza o incidente do 1º episódio. Se o estado é idêntico, nenhuma transição nova é registrada; a recorrência não é contada.
- **O episódio é definido só pelo `antes`.** Leituras (`divergente`, `trocada_2a`, `corrigida_a_mao`) não têm `antes` comparável e continuam com um incidente por campo.
- **Bancos já migrados:** os episódios antigos fundidos antes da 2.6.6 não são separados retroativamente; o histórico deles continua preservado.
- **Pendências herdadas da 2.6.5:**
  - leitor real não integrado;
  - autenticação do autor do rótulo;
  - HOME define a raiz de trabalho;
  - APIs legadas com texto livre;
  - ARM64 e Python 3.12 sem teste;
  - não há atomicidade entre `memory.db` e `core.db`;
  - os módulos não foram movidos fisicamente para os blocos.
- Antes de qualquer uso, é preciso verificação independente. Dados reais continuam proibidos.
