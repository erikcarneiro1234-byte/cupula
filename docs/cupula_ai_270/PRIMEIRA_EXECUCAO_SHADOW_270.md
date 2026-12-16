# Cúpula AI 2.7.0: instalação e 1ª execução do Shadow Mode

**Data:** 15/12/2026, 12:35 (BRT).

**Autoria:** feita pelo desenvolvedor (Claude); não é auditoria independente.

**Escopo deste relatório:** só números agregados. Não há textos, nomes, IDs nem valores em reais.

## Resultado

**A instalação e a 1ª execução deram certo.** A execução terminou em 11,3 s, com `Result=success`. A operação original não foi afetada, e o **timer não foi instalado**.

## 1. Instalação

| Item | Estado |
|---|---|
| Pacote | `CUPULA_270_ADAPTADOR_rc1a.zip` (SHA-256 `6ffe2a5f…b3b2f4`), extraído em `/opt/cupula-ai` (root:root, 755/644); os 124 hashes do manifesto conferem |
| Usuário | `cupula-ai` (UID/GID 987), shell `nologin`, só no próprio grupo |
| Pasta de dados | `/var/lib/cupula-ai` (700 cupula-ai) |
| Serviço | `/etc/systemd/system/cupula-ai-shadow.service` (644 root). `systemd-analyze verify` OK; nota de exposição **0,6 SAFE** |
| Timer | **Não instalado.** `is-enabled=static`, nenhum timer `cupula-ai` |
| Detalhes | Criei `/etc/sysusers.d`, que não existia no Ubuntu do servidor. `/opt/cupula-ai` já existia vazia: tinha sido criada pelo systemd como ponto de montagem no teste da validação anterior e escapou da limpeza daquela vez. Foi reaproveitada |

## 2. Restrições efetivas (conferidas no systemd e por teste)

- **Usuário e privilégios:** roda como `cupula-ai`, com `NoNewPrivileges` e sem capacidades.
- **Rede:** `PrivateNetwork=yes` e `IPAddressDeny=0.0.0.0/0 ::/0`.
- **Disco:** `ProtectSystem=strict` e `ProtectHome=yes`. A escrita é permitida só em `/var/lib/cupula-ai`.
- **Arquivos escondidos:** `InaccessiblePaths=/opt/cupula /etc/caddy …`. O serviço enxerga só os 5 JSON, em `/cupula-src`, somente leitura.
- **Recursos:** CPU limitada a 25% (`250ms/s`), memória máxima de 1 GB.
- **Mesmo fora do sandbox**, o usuário `cupula-ai` **não consegue** ler o `.env` nem a sessão do Telegram, nem gravar em `/opt/cupula`.

## 3. Registros processados

| Fonte | Lidos | Rejeitados |
|---|---|---|
| Tips | 11.937 | 0 |
| Track (apostas) | 10.544 (10.300 entram no total; o restante foi filtrado pelo núcleo, por exemplo apostas excluídas) | 0 |
| Divergências | 146 | 0 (todas "não suportadas", ver 5) |
| Mercados novos | 137 (15 resolvidos) | — (só contagem) |
| Privado | 3.720 | — (só contagem) |

Esportes, juntando tips e track:

| Esporte | Registros |
|---|---|
| Futebol | 9.315 |
| Basquete | 9.631 |
| Hóquei | 1.153 |
| Futebol americano | 1.016 |
| Vôlei | 338 |
| Tênis | 256 |
| Handebol | 161 |
| MMA | 159 |
| eSports | 128 |
| Sem esporte | 238 |
| Outros | 68 |
| Demais | 18 |

## 4. Resultados analíticos (agregados)

| Domínio | Liquidadas | ROI | Observação |
|---|---|---|---|
| Tips | 10.245 | **+6,24%** | Lucro de +1.087,8 u sobre 17.429 u apostadas; maior queda de 86,5 u |
| Track | 9.558 | **+9,08%** | Valores em reais ficam só no relatório local |

Nenhuma aposta liquidada estava sem data de liquidação.

Marcas de correção encontradas:

| Marca | Quantidade |
|---|---|
| Reconferida | 2.316 |
| Corrigida à mão | 188 |
| Registrada à mão | 36 |
| Odd corrigida | 21 |
| Linha corrigida | 1 |
| Fonte corrigida | 1 |

## 5. Memória persistente e padrões

- **Banco `profile.db`:** 146 incidentes, cada um com 1 evidência, 1 identidade, 1 origem, 1 histórico e 1 fonte.
- Nenhum padrão, nenhuma correção, nenhum caso de teste.
- **Erros confirmados:** 0, porque o Shadow só observa e não corrige.
- **Achado:** as 146 divergências reais caíram como "não suportadas" e formaram um único padrão vazio ("sem valores").
  - O leitor de descrições da Cúpula AI só entende frases exatas como "Total Over 9.5".
  - As divergências reais da Cúpula vêm em outro formato.
  - **Consequência:** nesta versão, a parte de "aprender com as divergências" **ainda não aprende nada** com os dados reais.
  - Não é risco de segurança, mas é a principal melhoria necessária antes de o Shadow dar valor.

## 6. Recursos e saúde dos serviços originais

| Serviço | Antes | Depois | Reinícios | PID |
|---|---|---|---|---|
| cupula | ativo, 3.936 MB | ativo, 3.949 MB (oscilação normal) | 0 | mesmo |
| cupula-track | ativo, 1.509 MB | ativo, 1.509 MB | 0 | mesmo |
| cupula-oddscup | ativo, 575 MB | ativo, 576 MB | 0 | mesmo |
| caddy | ativo, 11 MB | ativo, 11 MB | 0 | mesmo |

- **Shadow:** 11,3 s no total, 2,8 s de CPU.
- **Carga do servidor:** 1,18 → 1,60 durante a execução. O servidor tem 24 GB, com 17 GB livres.
- **Logs dos serviços originais:** 0 erros depois da execução.

## 7. Nenhum dado bruto armazenado ou transmitido

| Verificação | Resultado |
|---|---|
| Arquivos gerados | Só `identity.key`, `profile.db` (308 KB), `profile-report.json` (1 KB) e `shadow-report.json` (1,2 KB), todos 0600 |
| Busca de **39.753 trechos reais** nas saídas (textos de tips, tipsters, descrições, OCR, usuários e chaves) | **0 encontrados** (busca automática; nada foi exibido) |
| Arquivos do usuário `cupula-ai` fora de `/var/lib/cupula-ai` | 0 |
| Arquivos alterados em `/opt/cupula` | 0 |
| Rede | Sem interface de rede (`PrivateNetwork`) e bloqueio de IP total; contador de tráfego sem dados |
| Ações automáticas | `automatic_actions=false` |

## 8. Limpeza e estado final

- O pacote temporário em `/tmp/s/cupula-ai-inst-*` foi removido.
- O serviço está **inativo**, rodando só quando chamado à mão.
- Não houve apostas, correções nem uso de APIs pagas.

## 9. Próximos passos sugeridos

1. Ensinar o leitor de divergências da Cúpula AI o formato real, com dados sintéticos no mesmo formato, para a memória passar a aprender (ver 5).
2. Resolver o teto de 20 mil registros: tips estão em 11.937, com previsão de passar em 1 a 2 meses.
3. Depois disso, verificação independente e só então decidir sobre o timer (a cada 30 min).
