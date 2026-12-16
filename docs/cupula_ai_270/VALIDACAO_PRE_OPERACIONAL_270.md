# Validação pré-operacional: Cúpula AI 2.7.0 (Shadow candidato)

**Data:** 15/12/2026.

**Autoria:** feita pelo mesmo desenvolvedor (Claude). **Não é auditoria independente.**

**Veredito: AINDA NÃO está pronta para iniciar o Shadow Mode.** O código passa em ARM64/Python 3.12 e a configuração de isolamento está pronta. Falta, porém, o **adaptador dos espelhos reais** (B1), e há um **arquivo secreto legível por qualquer usuário** (B2), que precisa ser resolvido antes de criar o usuário dedicado.

---

## 1. Integridade do pacote

| Item | Resultado |
|---|---|
| `CUPULA_270_SHADOW_CANDIDATO.zip` | 176.549 bytes, SHA-256 `602dd58abf65632a85009c895fd9ff703e585ab5a45fa0263cf963336c62f65c` |
| Conteúdo | 115 entradas; CRC ok (`testzip`); sem caminhos absolutos, `..` ou links |
| Manifesto de hashes da 2.7.0 | **Não existe** (só `HASHES_2.6.6.txt`, antigo). Gerei `HASHES_2.7.0-rc3a.txt` para a cópia corrigida |
| Varredura do código | Sem `socket`, `urllib`, `http`, `requests` ou Telegram. As referências a `/opt/cupula` são só guardas que **recusam** esse caminho. Toda escrita passa pela raiz de trabalho (`safe_output`/`temporary_directory`) |
| Windows (Python 3.13) | 150 testes OK, 2 pulados (symlink) |

## 2. Testes na VPS (ARM64 + Python 3.12)

**Como foi feito:**
- Transferi **só o zip sintético** para `/tmp/s/cupula-ai-270-pFmf` (permissão 700), conferindo o hash no destino.
- Usei uma home fictícia dentro da pasta temporária e nenhum dado real.
- Limites aplicados: `systemd-run --user --scope -p MemoryMax=1G -p CPUQuota=50%`, `nice 19`, `ionice -c3` e `timeout 900`.

| Execução | Resultado |
|---|---|
| Pacote original | **150/150 OK, 0 pulados**: em Linux, os testes de symlink rodam. 6,9 s, pico de 59 MB de RAM e 47% de CPU |
| Problema encontrado | Dois testes (`test_analytics`, `test_release`) rodam `gerar_sqlite.py` **sem `-B`**: gravaram `__pycache__/foundation.cpython-312.pyc` **dentro da pasta do código** |
| Cópia corrigida com a **pasta do código somente leitura** (`chmod -R a-w`, simulando `/opt/cupula-ai`) | 1ª tentativa: 16 erros `PermissionError`. Os testes copiam as fixtures com `shutil.copytree`, que **preserva o modo somente leitura**, e depois tentam reescrevê-las. 2ª tentativa, depois da correção: **150/150 OK**, 7,2 s, 59 MB, sem `.pyc` e sem arquivo novo na pasta do código |

**Correções feitas na cópia local** (`CUPULA_270_SHADOW_CANDIDATO_rc3a.zip`):
1. `tests/test_analytics.py` e `tests/test_release.py`: `-B` nas chamadas de subprocesso.
2. `tests/test_audit266.py`, `test_memory263.py`, `test_patch2621.py` e `test_release.py`: `copytree(..., copy_function=shutil.copyfile)`.
3. Nada no código de produção da Cúpula AI mudou. Os ajustes são só nos testes, mais a pasta `deploy/` nova (seção 4).

**Limpeza:**
- `/tmp/s/cupula-ai-270-pFmf` foi removida e confirmada.
- Nenhuma raiz `~/.cupula-ai-offline-2621` criada na home real.
- O scope do systemd é transitório e encerrado.
- Nenhum serviço foi reiniciado e nenhuma permissão foi alterada.

## 3. Permissões dos arquivos secretos (só metadados; conteúdo não lido)

| Arquivo | Modo | Avaliação |
|---|---|---|
| `/opt/cupula/.env` | 600 ubuntu | ok |
| `/opt/cupula/autotracker_token.txt` | 600 ubuntu | ok |
| `/opt/cupula/track_token.txt` | 600 ubuntu:root | ok |
| **`/opt/cupula/sessao_cupula.session`** e `-journal` | **644** | **CRÍTICO.** É a sessão do Telegram, que dá acesso à conta, e **qualquer usuário local consegue ler**. Um usuário `cupula-ai` conseguiria ler |
| `/opt/cupula/autotracker_token.html` (root) e `site/track/autotracker-token.html` | 644 | Verificar (o nome sugere token; não li). O de `site/` é servido pelo Caddy de propósito? |
| `/opt/cupula/backups/*.zip` (42) | 644, pasta 755 | Dados reais completos, legíveis por qualquer usuário |
| `/opt/cupula/versoes/` (21) | 755 | Sem `.env`, sessão ou token até 3 níveis |
| `/home/ubuntu` | 750 | ok: protege `.claude/.credentials.json` (600), `poe_token.sh` (775) e `cupula-dev/` |

Não alterei nenhuma permissão, conforme a instrução.

## 4. Configuração definitiva de isolamento (preparada, NÃO instalada)

Fica em `deploy/`, dentro do zip rc3a.

| Arquivo | O que faz |
|---|---|
| `cupula-ai.sysusers.conf` | Usuário de sistema `cupula-ai`, com `nologin` e fora do grupo `ubuntu` |
| `cupula-ai.tmpfiles.conf` | `/var/lib/cupula-ai` (0700) e `snap/`, com limpeza após 3 dias |
| `cupula-ai-shadow.service` | Ver abaixo |
| `cupula-ai-shadow.timer` | A cada 30 min |
| `snapshot_copia.py` | Copia os 5 JSON numa única leitura cada; JSON estrito; recusa links; limite de 256 MB; manifesto com sha256; troca atômica; apaga o parcial se falhar. Testado com arquivos sintéticos: sucesso, e recusa de chave duplicada sem deixar sobra |
| `shadow_run.py` | **Placeholder** do adaptador (B1). Só confirma o snapshot e encerra |

Detalhes do `cupula-ai-shadow.service` (oneshot):
- **Allowlist de leitura:**
  - `TemporaryFileSystem=/cupula-src:ro`, mais `BindReadOnlyPaths` **só** para `cupula_tips.json`, `cupula_track.json`, `divergencias.json`, `cupula_mercados_novos.json` e `cupula_privado.json`;
  - `/opt/cupula` **não** é montado inteiro;
  - `InaccessiblePaths` como defesa extra para `.env`, a sessão, os tokens, `site`, `backups`, `versoes` e `/home`.
- **Sem rede:** `PrivateNetwork`, `IPAddressDeny=any` e `RestrictAddressFamilies=AF_UNIX`.
- **Sem privilégios:** `NoNewPrivileges`, `CapabilityBoundingSet=` vazio, `SystemCallFilter=@system-service` e todas as proteções de kernel. Também `ProtectSystem=strict`, `ProtectHome` e `PrivateTmp`.
- **Escrita:** só em `/var/lib/cupula-ai`, com `HOME=/var/lib/cupula-ai`. A raiz de trabalho fica em `/var/lib/cupula-ai/.cupula-ai-offline-2621`.
- **Recursos:** `Nice=19`, `IOSchedulingClass=idle`, `CPUQuota=25%`, `MemoryMax=1G` e `TasksMax=16`.
- **Observação:** os espelhos são trocados por `os.replace`. Como o serviço é oneshot, o bind pega o arquivo atual a cada execução, sem ver arquivos antigos.

## 5. Bloqueadores antes do Shadow Mode

| # | Bloqueador | O que fazer | Quem |
|---|---|---|---|
| **B1** | **Não existe adaptador dos espelhos reais.** O próprio release diz "no production adapter", e o `engine` recusa ler `/opt/cupula` por desenho | Escrever o adaptador `snapshot → formato do engine` (incluindo esportes em português, `boxing`/"outros" e divergências em texto) e testá-lo com fixtures que **imitam o perfil estrutural** do diagnóstico, sem dados reais. Depois, trocar o `shadow_run.py` | Desenvolvimento offline |
| **B2** | `sessao_cupula.session` (e o `-journal`) com 644 | `chmod 600` nos dois **antes** de criar qualquer usuário novo. Não muda nada para os serviços, que rodam como `ubuntu`. Mesmo com o allowlist do systemd, o arquivo continua exposto a qualquer outro usuário ou processo local | Dono (alteração de permissão; não feita aqui) |
| B3 | `autotracker_token.html` com 644 (root e `site/`) | O dono confirmar se é público de propósito | Dono |
| B4 | Backups 644 com dados reais | Opcional: 640/600. O Shadow já os bloqueia por `InaccessiblePaths` | Dono |
| B5 | Instalar usuário, unit e timer | `systemd-sysusers`, `systemd-tmpfiles --create`, copiar para `/opt/cupula-ai` (root, 644/755), `systemd-analyze verify`, primeira execução manual | Dono / próxima etapa autorizada |
| B6 | Pendências herdadas | A raiz depende de HOME (resolvido no unit); APIs legadas com texto livre (o relatório do Shadow precisa ficar local e sem `texto`/`ocr`); não há verificação independente da 2.7.0 | — |

## 6. Ordem sugerida

1. Corrigir B2 (o dono, um `chmod`) e responder B3.
2. Construir e testar o adaptador (B1) offline.
3. Fazer a verificação independente da 2.7.0 com o adaptador.
4. Com autorização: instalar o usuário e o unit (B5), rodar `systemd-analyze security cupula-ai-shadow` (meta < 2,0) e fazer a primeira execução manual, medindo o impacto no `cupula.service`.
5. Shadow por 7 dias, com relatório local.

## Arquivos

Em `docs/cupula_ai_270/`:
- este relatório;
- `CUPULA_270_SHADOW_CANDIDATO_rc3a.zip` (122 arquivos, SHA-256 `8dd695e88dee7e692799f5350e2948e176848a76b2f8b8b7a9d01a0d59f4b75a`);
- `TESTES_ARM64_PY312_original.txt` e `TESTES_ARM64_PY312_corrigido_codigo_ro.txt`.

O pacote original em Downloads ficou intacto (hash `602dd58a…`).
