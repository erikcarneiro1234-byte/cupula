# Diagnóstico de integração: Cúpula AI × infraestrutura real

**Data:** 15/12/2026. Coleta às 12:00 (−03).

**Base avaliada:** Cúpula AI 2.6.6 (`CUPULA_266_COMPLETO.zip`). Este diagnóstico prepara a 2.7.0.

**Acesso:** SSH somente leitura, como `ubuntu`, em 163.176.75.30.

## Como foi coletado

O que foi feito:
- Os comandos só leram: `uname`, `systemctl show`/`list-units`, `stat`, `ps`, `free`, `df` e `systemd-analyze security`.
- Também rodei scripts Python enviados por stdin (`python3 -B -I -`), com `nice 19`. Eles carregaram os JSON **em memória** e imprimiram **apenas** nomes de campos, tipos, percentuais de presença, contagens e formatos de data mascarados (dígitos trocados por `9`).
- Os bancos SQLite foram abertos com `mode=ro&immutable=1`: só o cabeçalho e o esquema, sem lock e sem `-shm`.

O que não foi feito:
- nenhuma instalação, escrita ou reinício;
- nenhuma cópia de dados, de `.env` ou de credenciais;
- nenhum valor de tip, aposta, texto ou OCR saiu do servidor.

Este diagnóstico foi feito pelo mesmo desenvolvedor da Cúpula AI (Claude), **não é auditoria independente**.

---

## 1. Plataforma

| Item | Servidor | Cúpula AI 2.6.6 | Situação |
|---|---|---|---|
| Arquitetura | **aarch64** (Oracle A1, 4 vCPU) | Testada só em x86-64 (Windows) | ⚠️ Não testada em ARM64. Código 100% stdlib, sem binários |
| Sistema | Ubuntu 24.04.5, kernel 7.0.0-1013-oracle | — | ok |
| Python | **3.12.3**, o do sistema e o do venv da Cúpula | Testada em 3.13.15 | ⚠️ Faltam testes em 3.12. A busca estática não achou APIs exclusivas do 3.13 (`from_uri`, `full_match`, `copy.replace`, `batched`, `autocommit=` etc.) |
| SQLite | **3.45.1**, com `deserialize` disponível | Exige `deserialize` (3.11+) | ok |
| systemd / cgroup | systemd 255, **cgroup v2** | — | ok para sandbox (`ProtectSystem`, `MemoryMax`, `CPUQuota`, `IOSchedulingClass`) |

## 2. Serviços, recursos e permissões

| Item | Situação |
|---|---|
| Serviços ativos | `cupula` (`cupula_servidor.py`), `cupula-track` (`track_servidor.py`), `cupula-oddscup`, `caddy` e o timer `cupula-vigia` (a cada 2 min). Todos rodam como **`ubuntu`**, com `ProtectSystem=no` e sem `ReadWritePaths` |
| Exposição do `cupula.service` | `systemd-analyze security` deu **9,2 UNSAFE**. Não é escopo da Cúpula AI, fica registrado |
| Memória | 23 GiB no total, ~16 GiB disponíveis. `cupula` ocupa ~4,0 GB de RSS, `cupula-track` ~1,5 GB, `oddscup` ~0,6 GB |
| CPU | Carga de 1,3 a 1,5 em 4 vCPU. **`cupula` ocupa ~92% de 1 núcleo** de forma contínua |
| Disco | 96 GB, dos quais 7,6 GB em uso (89 GB livres) |
| Usuários | `ubuntu` (que tem sudo) e `opc`. **Não existe** usuário `cupula-ai`, e `/var/lib/cupula-ai` não existe |
| Permissões | `/opt/cupula` com 755 e os JSON/DB com 644, todos de `ubuntu:ubuntu`. Um usuário dedicado **consegue ler os espelhos JSON sem mudar permissões**. Exceção: `copawin_liberados.json` é de `root:root` (644 também) |

## 3. Snapshots JSON (estrutura e atualização)

| Arquivo | Tamanho | Idade na coleta | Estrutura |
|---|---|---|---|
| `cupula_tips.json` | 14,6 MB (carrega em 0,24 s) | 11 s | `topico`, `curtos`, `relatorio_dia`, `descartadas`, **`tips` (11.924)** |
| `cupula_track.json` | 8,7 MB (0,16 s) | 5 s | `usuarios`, `espera`, `seq`, `sessoes`, `rascunhos`, `resumo_enviado`, **`apostas` (10.530)** |
| `divergencias.json` | 98 KB | 48 min | 145 registros com `regras`, `claude`, `ocr`, `texto`, `quando` e `trocada` |
| `cupula_mercados_novos.json` | 147 KB | 2 min | 135 registros com `exemplos`, `vezes`, `primeira`, `ultima`, `resolvido` e `como` |
| `cupula_privado.json` | 1,5 MB | 12 s | `msgs` (3.719) |
| `cupula_tips.db` / `cupula_track.db` | 18,5 / 10,5 MB, com WAL de 4 MB cada | — | `linhas(chave TEXT, dados TEXT)`, `meta` e `controle`, com `user_version=0` |
| `backups/` | 42 arquivos | — | Zips diários desde 16/11, mais cópias pontuais |

**Atualização:**
- Os espelhos de tips, track e privado são regravados a cada ≤1 min, por troca atômica (como no contrato).
- Ler o JSON é consistente e não toca no banco.
- **Recomendação:** o Shadow Mode deve ler os JSON e **não** abrir os `.db`.

## 4. Compatibilidade com o contrato e com a Cúpula AI 2.6.6

O que bate com o contrato:
- o esquema `linhas/meta/controle` dos bancos;
- os campos principais de tips e de apostas;
- `liquidada_em` das tips: **100% com fuso** (10.299 de 10.299);
- `liquidada` e `excluida` do Track: ISO com fuso;
- `usd` como float (5%);
- os status do Track, incluindo `cashout` (4) e `pendente`;
- os status das tips (`aberta`, `nao_encontrada`, `descartada` etc.).

**Incompatibilidades encontradas:**

| # | Gravidade | Problema | Evidência (só contagens) |
|---|---|---|---|
| I1 | **BLOQUEADOR** | O vocabulário de esporte do `data262` recusaria a exportação inteira (falha fechada) | Tips: `boxing` (2) e `None` (189). Track: `Vários` (66), `Boxe` (4), `Luta` (2), `Padel` (2), `Cassino`, `Outros`, `Críquete` e `Tênis de Mesa` (1 cada), e `None` (49). Testei localmente: `data262.project` com `esporte: 'boxing'` dá **"invalid schema value"** |
| I2 | **BLOQUEADOR (valor)** | Em `divergencias.json`, **`regras` e `claude` são texto**, não dicionários | 145/145 como `str`. O `learning265.changes()` só compara dicionários, então as divergências reais gerariam apenas `sem_valores`. As assinaturas por campo e direção não funcionariam sem um parser desses textos |
| I3 | ALTO (privacidade) | Há texto livre e OCR em fontes que a Cúpula AI importaria | `divergencias` (`ocr`, `texto`, `regras`, `claude`), `privado` (`texto`, `ocr` em 38%), tips (`texto` em 99%), track (`descricao`, `aposta`, `obs`). As APIs legadas ainda carregam texto livre. Shadow Mode **só local**, sem exportar relatório com texto |
| I4 | MÉDIO | Marcas de correção que o `engine` não trata | `linha_corrigida_de` (1), `fonte_corrigida` (1), `registrada_a_mao` (36) e `reconferida` (2.316). Também há `corrigida_a_mao` como bool e como str, `trocada_2a` (101), `divergente` (28), `odd_corrigida_de` (21) e `status_antes` (1) |
| I5 | BAIXO | Tipos variados que o código precisa aceitar | `msg_id` int (91%) e str (8%); `odd`/`valor`/`linha` int ou float; `unidade` null (25%); `casa` null (1%). O `data262` aceita `None` nos campos testados |
| I6 | INFO | Volume real ~1.000× maior que as fixtures | 11,9 mil tips e 10,5 mil apostas, contra 16/10 nas fixtures. Desempenho e memória da Cúpula AI não medidos nessa escala |

## 5. Isolamento: usuário dedicado + systemd

**É viável e recomendado.** Nada disso foi criado: precisa de `sudo` e de aprovação.

- **Usuário:** `cupula-ai`, de sistema, sem shell, sem sudo e fora do grupo `ubuntu`. Lê `/opt/cupula/*.json` por permissão 644. **Antes de criar, auditar o que mais é legível por outros**: `.env`, sessões do Telegram e tokens precisam ficar **inacessíveis**. Se estiverem com 644, o `.env` precisa ir para 600 (mudança na Cúpula que precisa de aprovação à parte).
- **Código:** `/opt/cupula-ai` (de `root`, somente leitura).
- **Dados:** `/var/lib/cupula-ai` (0700, de `cupula-ai`).
- **Unit** `cupula-ai-shadow.service` (oneshot) + timer a cada 15–30 min:

```
User=cupula-ai
Nice=19
IOSchedulingClass=idle
CPUQuota=25%
MemoryMax=1G
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateNetwork=yes
NoNewPrivileges=yes
ReadOnlyPaths=/opt/cupula
ReadWritePaths=/var/lib/cupula-ai
InaccessiblePaths=/opt/cupula/.env <sessões/tokens>
RestrictAddressFamilies=AF_UNIX
CapabilityBoundingSet=
```

- **Raiz de trabalho:** a `foundation.WORKSPACE` usa `Path.home()`. Para o serviço, `HOME=/var/lib/cupula-ai` faz a raiz cair em `/var/lib/cupula-ai/.cupula-ai-offline-2621`. Melhor ainda: uma raiz fixa configurada no unit (pendência herdada).

## 6. Shadow Mode sem interferência na produção

**Viável, sob condições:**
- Ler só os espelhos JSON, que já são atômicos e consistentes. Nunca abrir os `.db`/WAL de produção, nem em modo somente leitura (o `-shm` exige escrita).
- Fazer **snapshot por cópia em memória** a cada execução e gravar só em `/var/lib/cupula-ai`.
- Não postar no Telegram, não usar rede (`PrivateNetwork`) e não chamar API paga.
- `CPUQuota` e `Nice` baixos: o `cupula` já usa ~1 núcleo, e o Shadow não pode disputar com ele.
- Saída: relatório local; revisão pelo dono antes de qualquer ação.

## 7. Bloqueadores (antes de ligar o Shadow Mode)

1. **I1 – vocabulário de esportes:** aceitar `boxing` e mapear os rótulos do Track (`Vários`, `Boxe`, `Luta` etc.) para um balde `outros`, com contagem e sem falhar o lote inteiro.
2. **I2 – divergências em texto:** um parser offline de `regras`/`claude` para campos (tipo, linha, lado, odd), ou aceitar que as divergências entrem como `sem_valores` (com menos valor).
3. **Testes em ARM64 + Python 3.12.3:** a suíte nunca rodou nessa combinação. Precisa de autorização para copiar **só o pacote sintético** para uma área isolada do servidor (ou para outro ambiente ARM64).
4. **Usuário dedicado e auditoria de permissões** dos arquivos secretos (`.env`, sessões), com `sudo` e aprovação.
5. **I3 – privacidade:** garantir que nenhum relatório do Shadow contenha `texto`/`ocr`/`descricao`, e que nada saia do servidor.

## 8. Plano de integração (proposto, nada executado)

| Fase | O que | Onde | Requer aprovação |
|---|---|---|---|
| 0 | Cúpula AI 2.6.7 offline: corrigir I1/I2/I4, com fixtures sintéticas que **imitam o perfil estrutural** deste diagnóstico (campos, tipos e proporções, sem valores reais). Rodar a suíte e um teste de escala (~12 mil tips sintéticas) | PC | Não (já autorizado offline) |
| 1 | Rodar a suíte da 2.6.7 em ARM64/Python 3.12.3. Copiar só o zip sintético para uma área temporária, rodar e apagar | Servidor | **Sim** (escrita em `/tmp/s`) |
| 2 | Auditar as permissões dos secretos; criar o usuário `cupula-ai` e `/var/lib/cupula-ai`; instalar o código em `/opt/cupula-ai` | Servidor | **Sim** (sudo) |
| 3 | Unit e timer do Shadow com o sandbox da seção 5. Primeira execução manual, medindo CPU, RAM e tempo | Servidor | **Sim** |
| 4 | Shadow por 7 dias: Memory + Learning sobre os espelhos reais, relatório só local. Critérios: zero escrita fora de `/var/lib/cupula-ai`, <25% de CPU, <1 GB de RAM, nenhum impacto nos serviços (latência dos posts, CPU do `cupula`) | Servidor | **Sim** |
| 5 | Revisão dos resultados pelo dono e decisão sobre o próximo passo. Sem automação de ações | — | **Sim** |

## 9. Preservação

| Item | Situação |
|---|---|
| Arquivos no servidor | Nenhum criado ou alterado. Os scripts rodaram por stdin com `python3 -B -I`, sem `.pyc` |
| Serviços | Nenhum reiniciado |
| Dados reais e credenciais | Nenhum transferido. Só metadados estruturais e contagens neste relatório |
| GitHub, deploy, instalação | Nenhum |
