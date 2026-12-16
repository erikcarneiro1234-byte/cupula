# Validação final da Cúpula AI 2.7.0 com adaptador

**Data:** 15/12/2026.

**Autoria:** feita pelo mesmo desenvolvedor (Claude). **Não é auditoria independente.**

## Veredito: **APROVADO** para instalar o Shadow Mode, com o timer desligado e as condições da seção 8

Tudo o que podia ser testado sem dados reais passou:
- a suíte de testes no servidor (ARM64, Python 3.12), com a pasta do código somente leitura;
- a leitura dos 5 JSON;
- a deduplicação;
- a privacidade das saídas;
- o isolamento efetivo (credenciais, rede e escrita);
- o consumo de recursos.

Corrigi 3 defeitos, um deles de segurança, no pacote final `CUPULA_270_ADAPTADOR_rc1a.zip`.

---

## 1. Pacote recebido

| Item | Resultado |
|---|---|
| `CUPULA_270_ADAPTADOR.zip` | 194.653 bytes, SHA-256 `62bae5279f0a46f11aad62bb07ddb3f37658cdefbd3c702354a76872e69e53c4`. Ficou intacto em Downloads |
| Estrutura | 126 entradas; CRC ok; sem caminhos absolutos, `..` ou links |
| `HASHES_ADAPTADOR.txt` | Todos os hashes conferem |
| Diferenças em relação ao rc3a | Novo `deploy/shadow_run.py` (o adaptador); `profile_memory.py` (serialização de Decimal); novo `tests/test_real_adapter.py`; documentos |

## 2. Auditoria do adaptador e correções

O adaptador:
- abre os 5 arquivos de `/cupula-src` com `O_NOFOLLOW`, limite de 256 MB e JSON estrito;
- valida linha por linha, descartando e contando as inválidas;
- passa os dados ao núcleo (`profile_memory.run`), que pseudonimiza com uma chave local de 32 bytes, criada com 0600 e `O_EXCL`;
- grava só agregados;
- não guarda cópia dos dados brutos;
- em caso de falha, encerra sem mostrar detalhes.

| # | Defeito encontrado | Correção |
|---|---|---|
| D1 (segurança) | O serviço ainda rodava o `snapshot_copia.py`, que **copiava os 5 JSON brutos** (textos de tips, privado, OCR) para o disco da Cúpula AI. Isso contradiz o desenho do adaptador, que diz "no raw snapshots persisted" | Tirei o `ExecStartPre`. A leitura agora é direta do bind somente leitura, e a pasta `snap/` saiu do tmpfiles |
| D2 (segurança) | O isolamento listava os segredos um por um. Ficavam visíveis os bancos `.db`, o `/etc/caddy/Caddyfile` (com o cookie da `/minha-banca`) e qualquer arquivo novo. O próprio `ADAPTADOR.md` pede uma allowlist efetiva | Agora uso `InaccessiblePaths=/opt/cupula /etc/caddy -/root -/var/lib/caddy -/var/backups -/var/log`. A Cúpula original fica **inteira** invisível, e só os 5 binds em `/cupula-src` ficam acessíveis |
| D3 (portabilidade) | `os.O_NOFOLLOW` não existe no Windows, então o teste do adaptador quebrava fora do Linux | Uso `getattr(os,'O_NOFOLLOW',0)` mais uma recusa explícita de link. No Linux, o comportamento é o mesmo |
| — | Testei subir o limite de 20 mil linhas, mas o núcleo (`data262.project`) também recusa acima de 20 mil | Mantive 20.000, agora como constante `MAX_ROWS`. Testado: acima do limite, o adaptador recusa sem deixar nenhum arquivo |

`profile_memory.py` (a correção do Decimal) foi revisado e está correto.

## 3. Suíte completa: ARM64 / Python 3.12.3 (VPS)

| Execução | Resultado |
|---|---|
| Pacote corrigido, pasta do código `chmod -R a-w`, `MemoryMax=1G`, `CPUQuota=50%`, `nice 19`, `ionice idle` | **151/151 OK** (150 antigos mais o do adaptador). 6,8 s, 59 MB de RAM, nenhum `__pycache__` |
| Repetição após o ajuste final de `MAX_ROWS` | **151/151 OK**, sem `.pyc` |
| Windows (cópia local) | OK (2 testes pulados: symlink) |

## 4. Leitura dos 5 JSON (dados sintéticos em escala real)

**Dados de teste:** gerei JSON sintéticos com a mesma estrutura e volume dos reais:
- 12.000 tips;
- 10.600 apostas, com esportes em português (Vários, Boxe, Luta, Padel, Cassino), `valor` inteiro e `excluida`;
- 145 divergências (metade em texto livre);
- 135 mercados;
- 3.719 mensagens do privado.

Todos os campos de texto têm um "canário" (uma marca para detectar vazamento).

| Verificação | Resultado |
|---|---|
| Leitura dos 5 arquivos | ok: tips 12.000 · track 10.600 · divergências 145 · mercados 135 · privado 3.719 |
| Linhas rejeitadas | 0 (dados válidos). O teste do pacote confirma que linha inválida é descartada e contada |
| Esportes em português ou desconhecidos | Aceitos e mapeados para "outros", sem rejeitar |
| Divergências em texto livre | Viram "não interpretável", sem quebrar a execução |
| Ações automáticas | `automatic_actions=false` |

## 5. Persistência, deduplicação e privacidade

| Verificação | Resultado |
|---|---|
| 2 execuções seguidas com os mesmos dados | Relatório idêntico. Banco com **145** registros em cada tabela (incidente, evidência, identidade, origem, histórico, fonte): **nada duplicou** |
| Arquivos gerados | Só `identity.key`, `profile.db`, `profile-report.json` e `shadow-report.json`, **todos 0600** |
| Canário de texto (tips, apostas, OCR, privado) | **Não aparece** em nenhum arquivo de saída |
| Nomes de tipster e IDs de mensagem | **Não aparecem** (estão pseudonimizados) |
| Cópia bruta dos JSON | Nenhuma (depois da correção D1) |

## 6. Isolamento efetivo (sandbox systemd real na VPS)

**Como testei:**
- Rodei um serviço transitório com `DynamicUser` (usuário descartável) e as **mesmas proteções do unit final**.
- Os binds apontavam para os JSON sintéticos.
- Uma sonda tentou cada acesso (só abrir e fechar, sem ler conteúdo).

| Tentativa dentro do sandbox | Resultado |
|---|---|
| Ler `.env`, `sessao_cupula.session`, `autotracker_chave.txt` | **Bloqueado** |
| Ler `cupula_tips.db` e `cupula_tips.json` direto em `/opt/cupula`, e `backups` | **Bloqueado** |
| Listar `/opt/cupula` | **Bloqueado** |
| Ler `/etc/caddy/Caddyfile` | **Bloqueado** |
| Ler `/home/ubuntu/.claude/.credentials.json` | **Bloqueado** |
| Escrever em `/opt/cupula`, na pasta do código, em `/cupula-src` e em `/tmp/s` | **Bloqueado** |
| Conectar a 1.1.1.1:443, ao Track local (127.0.0.1:8377) e ao DNS do Telegram; criar socket IPv6 | **Bloqueado** |
| Ler `/cupula-src/*.json` | Permitido (só isso) |
| Escrever no HOME do serviço | Permitido (só isso) |

**Teste com as fontes reais montadas:**
- Montei os 5 arquivos reais de `/opt/cupula` com `/opt/cupula` escondido.
- Os 5 abrem pelo `/cupula-src` (só abri e fechei, sem ler conteúdo).
- `.env` e `/opt/cupula/cupula_tips.json` continuaram bloqueados.
- Isso confirma que o bind acontece antes do bloqueio.

**Nota de segurança do unit:** `systemd-analyze security` deu **0,6 SAFE**.

## 7. Recursos

| Cenário | Tempo | RAM máx. | CPU |
|---|---|---|---|
| Escala real (12k tips, 10,6k apostas), `CPUQuota=25%` | 8,2 s | 84 MB | limitado a 25% |
| Escala 5× (60k, 50k) | Recusado de propósito (acima de 20 mil), sem deixar arquivos | 234 MB até recusar | — |
| Suíte de testes | 7 s | 59 MB | — |

O servidor tem 1 GB de limite por serviço, e a execução a cada 30 min pesa pouco. `cupula`, `cupula-track`, `cupula-oddscup` e `caddy` ficaram ativos o tempo todo, **0 reinícios**.

## 8. Condições para a instalação

1. **Limite de 20 mil:** hoje há **11.935 tips e 10.544 apostas** (só contei as chaves).
   - No ritmo atual, as tips passam de 20 mil em cerca de 1 a 2 meses.
   - Aí o Shadow **para com segurança** (recusa sem gravar nada) e não quebra a Cúpula.
   - Antes disso, o núcleo precisa de uma janela (por exemplo, só os últimos 90 dias) ou de um teto maior com teste.
2. **Primeira execução só manual** (`systemctl start cupula-ai-shadow.service`), conferindo o relatório. O **timer continua desligado** até você aprovar.
3. **Dados reais nunca foram processados nesta validação.** A taxa real de linhas rejeitadas só aparece na 1ª execução manual. É observação, sem nenhuma ação automática.
4. **Sem garantia de consistência entre os 5 arquivos** (eles mudam em momentos diferentes). Aceitável para observação.
5. **Pendência registrada:** o cookie da `/minha-banca` está escrito no Caddyfile. O Shadow já não enxerga esse arquivo.
6. **Ainda não houve verificação independente da 2.7.0.**

## 9. Limpeza

- `/tmp/s/cupula-ai-val-5qvn` foi removida (`sudo rm`, por causa dos arquivos criados pelo DynamicUser) e confirmada.
- Os scopes e o serviço transitório foram coletados (`--collect`).
- Não sobrou usuário `cupula-ai`, unit em `/etc/systemd/system` nem `~/.cupula-ai-offline-2621`.
- A Cúpula original não foi alterada e nenhum serviço foi reiniciado.

## 10. Instalação (quando você autorizar)

Os comandos abaixo pressupõem o zip `CUPULA_270_ADAPTADOR_rc1a.zip` extraído em `/opt/cupula-ai`, com dono root, arquivos 644 e pastas 755. A etapa de enviar e extrair o pacote ainda não está nesta lista.

```
sudo cp deploy/cupula-ai.sysusers.conf /etc/sysusers.d/cupula-ai.conf && sudo systemd-sysusers
sudo cp deploy/cupula-ai.tmpfiles.conf /etc/tmpfiles.d/cupula-ai.conf && sudo systemd-tmpfiles --create /etc/tmpfiles.d/cupula-ai.conf
sudo cp deploy/cupula-ai-shadow.service deploy/cupula-ai-shadow.timer /etc/systemd/system/ && sudo systemctl daemon-reload
sudo systemd-analyze verify /etc/systemd/system/cupula-ai-shadow.service
sudo systemctl start cupula-ai-shadow.service   # 1ª execução manual; NÃO habilitar o timer ainda
```

## Arquivos (em `docs/cupula_ai_270/`)

- este relatório;
- `CUPULA_270_ADAPTADOR_rc1a.zip`: 125 arquivos, SHA-256 `6ffe2a5f0549ab9417259cfb4c69c86d5fcda67360c838b185795b5134b3b2f4`, com o manifesto `HASHES_ADAPTADOR_rc1a.txt`.
  - Mudaram `deploy/shadow_run.py`, `deploy/cupula-ai-shadow.service` e `deploy/cupula-ai.tmpfiles.conf`.
  - O manifesto antigo `HASHES_ADAPTADOR.txt` saiu.
