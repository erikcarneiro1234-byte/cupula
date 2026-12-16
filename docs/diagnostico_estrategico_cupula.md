# Diagnóstico estratégico do ecossistema Cúpula

**Data:** 15/12/2026.
**Método:** investigação só de leitura, com três fontes:
- o código do repositório (cerca de 32 mil linhas de Python);
- os dados do servidor (tips, Track, OddsCup, arquivos de estado);
- os logs dos últimos 5 dias e o histórico do git.

Nada foi instalado, alterado, commitado ou reiniciado. Credenciais, IPs e IDs de usuário foram omitidos de propósito.

> Complementa `docs/ecossistema_cupula.md` (descrição funcional). Aqui o foco é **evidência e oportunidade**.

---

## 0. Números do ecossistema real (fotografia de 15/12/2026)

| Item | Valor |
|---|---|
| Tips registradas (desde 29/10) | **11.828** (16,7 mil leituras na regressão, contando pernas e prints) |
| Status das tips | 5.048 red · 4.583 green · 1.085 não encontrada · 478 abertas · 293 devolvidas · 282 descartadas · 59 meio green/red |
| Tips nos últimos 7 dias | 3.775 (≈540/dia) |
| Tipo de tip | jogador 5.777 (49%) · vencedor 1.283 · handicap 1.108 · combo 1.071 · total 1.002 · cartões 487 · … |
| Tipsters ativos | 13 tópicos. Maiores: Chimpa Chasing 2.842, Oca 1.656, Lucxs 1.626, Lemos 1.473, Envios 1.419 |
| Casas nas tips | Cloudbet 2.755, Bet25 1.660, Stake 1.612, 99play 1.325, CopaWin 657, 1win 554, Kalshi 345… |
| Fonte de liquidação | 365scores 3.821 · ESPN 3.326 · 365+Flashscore 1.363 · Flashscore 118 · web (Claude) 99 · NHL 57 · manual ~100 |
| Intervenção humana registrada nas tips | 165 `manual` · 188 `corrigida_a_mao` · 2.179 `reconferida` · 89 `trocada_2a` · 28 `divergente` |
| Track (Cúpula Track) | **10.430 apostas** de 5 usuários. Status: 5.341 red, 4.432 green, 402 pendentes |
| Apostas do Track ligadas a uma tip | 1.912 (18%). O resto vem de print, SharkTrack ou manual |
| Apostas com campo editado à mão (`mao`) | 3.522 (34%) |
| OddsCup | 1.779 linhas EV no ar, cada uma com 27 campos (ev, justa, sharps, confiança, suspeito, clv…) |
| Golazo EV | 16.229 avisos históricos guardados com justa e CLV |
| Deploys em dezembro | **259 commits em 14 dias** (pico de 41/dia). Arquivos mais mexidos: resultados.py 67, autotracker.py 45, track.py 26 |
| Liquidação (7 dias) | mediana de **2,0 h** após o início do jogo; p90 de **24,8 h** |
| Tips abertas há mais de 12 h depois do jogo | 61 (vencedor 22, handicap 18, jogador 11) |
| Não encontradas (7 dias) | 362: hóquei 175 (props antigas, decisão do dono de não liquidar), futebol 51, basquete 42, sem esporte 33, NFL 26, MMA 16 |

---

## 1. Funcionalidades existentes e responsabilidades

| Componente | Arquivo(s) | Responsabilidade |
|---|---|---|
| Leitor de tips (tempo real) | `cupula.py` (2,2 mil linhas) | Telethon com a conta do dono: recebe mensagens dos tópicos, filtra tip × conversa, baixa prints, enfileira, varredura de 15 min, reações (👾, espelho de 👍) |
| Entendimento e liquidação | `resultados.py` (**9,4 mil linhas**) | Centenas de regras por casa e mercado, vínculo com o jogo (365scores/Flashscore/ESPN/NHL), liquidação ao vivo e final, repetidas, painel ao vivo |
| 2ª leitura por IA | `segunda_leitura.py`, `leitor_visao.py` | Haiku e depois Sonnet releem a tip às cegas. Divergência bloqueia avisos; consenso pode **trocar** a leitura |
| Tips "auto" (mercado novo) | `autolidas.py` | Aprende mercados que o leitor não conhece (`cupula_mercados_novos.json`, 131 padrões) |
| Corretor por frase | `corretor.py` | Claude Opus com ferramentas (buscar/ver/simular/propor/perguntar/responder/anotar) no privado AUTOMAÇÃO |
| Privado AUTOMAÇÃO | `privado.py` | Não lidas, pendências, botões g/r/d, backup diário |
| Raio-x diário | `raiox.py` | Uma mensagem às 9h com pontos de atenção |
| Alarme de erro repetido | `alarme.py` | O mesmo erro 5× em 10 min vira aviso (1/h). Ignora erros de site de fora |
| Vigia externo | `vigia_externo.py` | Batimento (600 s) e frescor do OddsCup (300 s) |
| Avisos de casa melhor | `ivibet.py`, `ivibet_peixe.py`, `cloudbet.py`, `cartao.py` | Ivibet/Cloudbet/outras pagam igual ou mais. Vigia de odd a cada 5 min; cópias no grupo de avisos |
| Cúpula Track | `track.py`, `track_web.py`, `track_print.py`, `track_servidor.py` | Apostas por 👍/print/manual, contas por casa, liquidação, painel com login, SharkTrack |
| Superodds | `autotracker.py` (1,9 mil linhas) | AutoTracker (terceiro) + Altenar (Br365/Velvet/Betou/Betaro) + CopaWin/Ivibet. Justa Pinnacle, post no Envios, planilha |
| OddsCup | `oddscup.py`, `oddscup_servico.py` | Painel EV+ multicasa: justa Pinnacle + votação de sharps, filtros, ¼ Kelly |
| Scanner Golazo | `golazo_ev.py` | EV ≥ 2,5% contra a Pinnacle, CLV no fechamento (avisos privados desligados) |
| Método HT / Win To Nil | `winnil.py`, `jogos_dia.py`, `ht_relatorio.py` | Planilha diária, justa 25 min antes, relatório e vigia de gol |
| Lesões / titulares | `lesoes.py`, `vigia_poly.py` | NBA injury report, quintetos e Polymarket (privado do Victor) |
| Canais Peixe/Caçador | `aguas.py`, `aguas_like.py` | 👍 do dono vira aposta no Track |
| Painel público | `painel_cupula.py` | Site a cada 60 s: resultados por tipster, ao vivo por partida |
| Infra / deploy | `atualizar_servidor.sh`, `atualizar.sh`, `testes/regressao.py` | Deploy com regressão de 16,7 mil leituras, rollback automático, versões |
| Persistência | JSON atômico + SQLite (`banco.py`) | `cupula_tips.db` (18 MB), `cupula_track.db` (10 MB), WAL |

---

## 2. O corretor integrado ao Claude: como funciona de fato

**Fluxo** (`corretor.py`):
1. Uma mensagem solta no AUTOMAÇÃO (texto, print ou encaminhada; mensagens que chegam em até 6 s são juntadas) chama `pedido()`.
2. Claude Opus 5.5 (`MODELO = "claude-opus-5-5"`, `max_tokens=12000`) recebe um prompt de sistema com o formato das tips e 7 ferramentas:
   - `buscar(palavras, tipster, dias, status, tipo, onde, usuario)`: procura tips e apostas;
   - `ver(onde, id)`: mostra o registro inteiro;
   - `simular(onde, id, mudar, remover)`: aplica numa **cópia** e refaz a conferência;
   - `anotar_para_claude(texto)`: grava em `cupula_pedidos_claude.jsonl` o que precisa de código;
   - `propor`, `perguntar`, `responder`: são finais.
3. A proposta chega como "✏️ Correção · ref #…". "sim" ou o botão ✅ chamam `aplicar()`, que muda os campos, reconfere e edita ou apaga a mensagem de resultado.
4. A conversa fica guardada 3 dias em `corretor_conversas/` (hoje são 3 arquivos).

**Capacidades:** entende português informal, prints e encaminhadas; corrige tip e aposta; simula antes; pergunta na dúvida.

**Limitações** (com evidência):
- **Não há revisão independente.** O mesmo modelo propõe e simula. O único "revisor" é o dono dizendo "sim" no celular (seção 12).
- **Não há memória entre correções.** As conversas são apagadas em 3 dias. O arquivo `cupula_pedidos_claude.jsonl` estava **ausente** no levantamento: ou foi esvaziado, ou nunca recebeu nada, e não há como distinguir.
- **Não corrige código.** Só anota. O conserto depende do Claude Code no PC, chamado pelo dono no chat.
- **Atua em um registro por vez.** Não percebe que o mesmo erro atingiu outras tips: não há correção em lote.
- **Sem histórico das correções aplicadas.** Só restam marcas nos registros (`manual`, `corrigida_a_mao`, `fonte="correção"`). Não existe um log estruturado de antes → depois, de quem pediu e do porquê.

---

## 3. O raio-x: capacidades e limitações

**O que olha** (`raiox.py`, uma vez por dia às 9h):
- não lidas nas últimas 24 h;
- tips sem resultado 12 h depois do jogo;
- apostas do Track pendentes depois do jogo;
- estado dos 4 serviços systemd;
- fontes com muitos erros no log (regex por fonte: Pinnacle, ESPN, Flashscore, 365, Telegram, Claude);
- token do AutoTracker;
- divergências da conferência dupla;
- disco abaixo de 5 GB.

**O que não olha** (sinais que ficam só nos dados):
- **Qualidade da leitura:** taxa de não lidas por tipster ou casa, nem a tendência dia a dia.
- **Liquidações erradas:** green/red que o dono corrigiu depois.
- **Atrasos:** tempo entre a tip e o registro, e entre o fim do jogo e o resultado (mediana 2 h, p90 24,8 h, sem alerta).
- **Concorrência:** superodd que um concorrente postou antes.
- **Avisos que a vigia não conseguiu editar:** erro `MessageNotModified` (34 em 5 dias).
- **Sujeira acumulada:** 54 arquivos `.tmp` órfãos (136 MB) e nomes de casa duplicados (`br365`/`BR365`, `Velvetspin`/`Velvet Spin`).
- **Resultado financeiro:** ROI por tipster, casa e mercado; drawdown.

**Formato:** é um retrato do dia. Não compara com ontem e não aprende o que é normal.

---

## 4. Dados disponíveis por componente

**Tips** (`cupula_tips.db`): até 80 campos por tip. Entre eles:
- `tipster`, `casa`, `odd`, `unidades`, `alternativas` (casas e odds alternativas);
- `tipo`, `stat`, `linha`, `lado`, `periodo`, `quarto`, `set`;
- `jogo_inicio`, `vinculo` (ids do 365 e do Flashscore);
- `recebida`, `liquidada_em`, `conferida_em`;
- `placar`, `pl_u`, `fonte`;
- `repetida_de`, `trocada_2a`, `divergente`, `manual`, `corrigida_a_mao`, `odd_corrigida_de`;
- `lesao_avisada`, `superodd`, `copias`, `texto` original.

**Track** (`cupula_track.db`), 10,4 mil apostas de 5 usuários:
- `casa`, `odd`, `valor`, `contas`, `status`, `tip` (ligação), `origem`, `criada`, `liquidada`, `print`, `leitura` do print;
- `mao` (campos editados à mão), `obs`, `shark`, `usd`/`cotacao`, `ivibet_aviso`, `outras`;
- mais as chaves `usuarios`, `espera`, `rascunhos` e `sessoes`.

**OddsCup** (`oddscup_dados.json`), 1.779 linhas com:
- `ev`, `odd`, `justa`, `kelly`, `stake_u`;
- `sharps`, `n_sharps`, `n_bons`, `tem_pinnacle`;
- `tendencia`, `confianca`, `suspeito`, `confiavel`, `motivos`;
- `desde`, `visto`, `clv`.

**Golazo EV** (`golazo_ev.json`): 16.229 avisos, cada um com a justa no momento e a de fechamento (CLV).

**Superodds** (`autotracker_99play.json`): `vistas` (98) e `recusadas` (68, com motivo: EV, odd, já começou).

**Outros dados guardados:**
- `ivibet_avisadas.json` (288): odd da Ivibet × odd da tip ao longo do tempo;
- `cartoes.json` (569);
- `divergencias.json` (133, sendo 92 trocadas): regras × Claude × texto × OCR;
- `cupula_mercados_novos.json` (131 padrões);
- 17.345 prints guardados.

**Logs:** um único `cupula_servidor.log` de 42 MB, sem rotação aparente.

---

## 5. Análises estatísticas já realizadas

- **Painel público:** resultado, lucro em u e ROI por tipster, com histórico.
- **Painel do Track:** lucro e ROI do usuário, saldo e resultado do mês por casa, gráfico dia a dia.
- **Justa e EV:**
  - devig power da Pinnacle (superodds, OddsCup, Golazo);
  - progressão de linha;
  - Poisson para faixa de gols.
- **Consenso de sharps no OddsCup** ("N de M justas", suspeita quando divergem).
- **Kelly:** calculadora do Lucxs nas tips e ¼ Kelly no OddsCup.
- **CLV:** **só** no Golazo EV e nos campos do OddsCup e do AutoTracker. **Tips e apostas do Track não têm CLV.**
- **Método HT:** relatório por horário.

Não existe:
- ROI por **mercado/tipo**, **faixa de odd**, **esporte** ou **casa** cruzado com tipster;
- intervalo de confiança ou significância (diferenciar sorte de habilidade);
- comparação entre o resultado do tipster e o do dono seguindo esse tipster (perda por odd caída, por não pegar, por stake diferente).

---

## 6. Informações disponíveis mas não aproveitadas

| Dado | Onde está | Não usado para |
|---|---|---|
| Odd da tip × odd que o dono realmente pegou | tip `odd` + Track `odd` (1.912 ligadas) | Medir **slippage** por tipster/casa: quanto se perde por chegar tarde |
| Hora da tip × hora da aposta no Track | `recebida` × `criada` | Tempo de reação do dono e a relação com o slippage |
| `alternativas` (casas e odds alternativas) | 11.359 tips | "Melhor casa disponível" histórica: quanto se ganharia apostando sempre na melhor |
| Justa da Pinnacle no momento da tip | o OddsCup tem a Pinnacle ao vivo, mas não guarda na tip | **CLV/EV das tips de cada tipster** (o melhor indicador de habilidade de longo prazo) |
| `golazo_ev.json` com CLV de 16 mil avisos | arquivo | Nenhum relatório: o CLV é gravado, mas ninguém lê |
| `divergencias.json` (regras × Claude) | 133 casos | Gerar automaticamente regras novas do leitor ou casos de teste de regressão |
| `recusadas` do AutoTracker | 68 | Mostrar superodds de EV negativo que concorrentes postam (alerta "não pegue") |
| `mao` no Track (34% das apostas) | Track | Descobrir **quais campos o leitor de print erra mais** (casa? odd? valor?) e priorizar consertos |
| `repetida_de` | 11.345 | Medir concordância entre tipsters ("2+ tipsters na mesma aposta") e o ROI disso |
| `lesao_avisada` | 100 | Medir se a tip perdeu valor depois de uma lesão |
| Os 17 mil prints | disco | Base de teste para o leitor e para o OCR |

---

## 7. Problemas silenciosos que os alertas atuais não pegam

| Problema | Evidência | Por que é silencioso |
|---|---|---|
| **Tip lida errado que liquida "certo" para a leitura errada** | 14/12: Tari Eason "mais 2.5" (roubos) virou total do jogo e deu green no 3x2. Utah Mammoth 2º período lido como jogo inteiro | Não gera erro: só o dono percebe olhando |
| **Casa principal errada** | 14/12: FroggyBet lida como 99play (nome ausente do dicionário); clones com odd inteira ignorados | Sem alerta de "casa não reconhecida no texto" quando há várias |
| **Tips perdidas em reinício** | 259 deploys em 14 dias; tips que chegam durante o restart só voltam pela varredura de 15 min | O alarme não mede o atraso tip → registro |
| **Superodd do concorrente chegou antes** | Towns Br365: Peixe 16h10, nós 16h11 | Ninguém compara |
| **Alertas abafados pelo filtro** | O alarme ignora 403/429/Timeout. A ESPN falhou 27.680 vezes e o bo3.gg 23.454 vezes em 5 dias | Uma fonte morta por dias pode nunca alarmar (o raio-x só cita "muitos erros") |
| **FloodWait do Telegram nas reações** | 1.337 em 5 dias | 👾/👍 atrasados sem aviso |
| **Edição de aviso falhando** | `MessageNotModified` 34, `TimeoutError` 4 | O aviso de "odd caiu" pode não ter sido aplicado |
| **Arquivos órfãos** | 54 `.tmp` (136 MB) de gravações interrompidas | Indício de gravações que morreram no meio |
| **Nomes de casa duplicados** | `br365` 103 + `BR365` 89; `Velvetspin` 115 + `Velvet Spin` 89 | Divide estatísticas por casa sem ninguém notar |
| **Log sem rotação** | 42 MB num arquivo só | Cresce até virar problema |
| **Token do AutoTracker vence a cada 24 h** | `docs/memoria/autotracker.md` | Superodds da 99play param até o dono renovar à mão |

---

## 8. Tarefas que ainda exigem Erik ou Victor

1. **Apontar leitura errada.** É a principal fonte de correções: 165 manuais, 188 corrigidas à mão e dezenas de mensagens "pq não leu?" e "puxou o mercado errado" só em 14/12.
2. **Renovar o token do AutoTracker** a cada 24 h, por um caminho complicado (DevTools → copiar cURL → scp).
3. **Responder pendências e "conferir"** no AUTOMAÇÃO (tips sem fonte, jogos não achados).
4. **Escolher casa e valor no Track** quando o padrão está errado; 34% das apostas têm campo editado à mão.
5. **Mandar prints** das apostas feitas em casas sem integração.
6. **Pedir ao Claude Code no PC** cada conserto de código. Não há fila automática: o dono manda um print no chat.
7. **Decidir políticas.** Exemplos: Velvet só na página de Super Odds?; liquidar props antigas?; aposta automática (fica desligada).
8. **Atualizar saldos** de casas manuais (Bookmaker, 4casters, banca).

---

## 9. Problemas técnicos recorrentes

| Tema | Evidência |
|---|---|
| Leitor de regras frágil a layouts novos | resultados.py teve 67 commits em dezembro. Cada casa nova (ChuteDaSorte, LuckVolt, Trunfopt) e cada quebra de OCR ("2º \| período") exige regra nova |
| Bloqueios de fontes | ESPN 403/JSON vazio (27,7 mil), bo3.gg 403 (23,5 mil), Pinnacle 503 em manutenção (~400) |
| Rate limit do Telegram | FloodWait nas reações (1,3 mil) |
| Concorrência entre processos | Perda do arquivo de tips em 03/11; regras de "parar serviço antes de gravar"; `.tmp` órfãos |
| Reinícios frequentes | 259 deploys em 14 dias; cada um derruba a leitura por ~1 min |
| Casas e nomes | Aliases espalhados em vários dicionários (`CASAS` em resultados.py, `APELIDOS_CASA` em track.py, `NOME_CASA`) que divergem |
| Períodos e frações de jogo | 1º tempo do basquete, período do hóquei e quarto: tratados caso a caso, um por bug reportado |

---

## 10. Oportunidades de otimização (técnicas, sem IA)

- **Dicionário único de casas** (nome canônico + aliases + domínios), usado por todos os módulos.
- **Rotação de log** (logrotate) e limpeza de `.tmp` órfãos.
- **Deploy sem perder leitura:** ao ligar, ler o "atrasado" dos últimos minutos na hora, em vez de esperar a varredura de 15 min. Também dá para agrupar deploys.
- **Alarme por fonte:** separar "erro de site de fora, normal" de "fonte morta há mais de X horas".
- **Regressão também por resultado**, não só por leitura: reliquidar uma amostra de tips já fechadas e comparar.

---

## 11. Memória persistente de incidentes, correções e decisões

- **Existe, mas é para humanos e para o Claude Code**, não para o sistema:
  - `docs/memoria/*.md` (22 arquivos, cerca de 137 KB): regras do dono, incidentes, decisões;
  - comentários datados no código ("14/12 (dono: …)"), que são de fato o maior registro de decisões.
- **Não existe uma base estruturada consultável** de incidentes (data, sintoma, causa, correção, tips afetadas) nem de correções do corretor.
- O corretor e a 2ª leitura **não consultam** essa memória: cada correção começa do zero.
- `divergencias.json` e `cupula_mercados_novos.json` são memórias parciais e úteis, mas isoladas.

---

## 12. Revisão independente das alterações do corretor

**Não existe.**
- O mesmo Claude propõe e simula.
- A única barreira é o "sim" do dono no celular, sem diff detalhado de campos e sem lista do que mais muda (outras tips do mesmo padrão, apostas do Track ligadas, mensagens que serão editadas).
- O código que o Claude Code sobe é protegido pela **regressão de leitura** (16,7 mil tips) e pelo rollback automático. Isso é uma revisão independente para o código, mas não cobre resultados nem dados.

---

## 13. Funcionalidades realmente novas para uma camada de IA

Seguem as oportunidades, cada uma com problema atual, evidência, funcionalidade proposta, benefício, dados, complexidade, riscos, prioridade e se já existe algo parecido.

### O1. Auditor de leituras (detector de leitura suspeita antes do erro aparecer)

**Problema atual:** leituras erradas só são descobertas pelo dono (Eason, Mammoth, FroggyBet, Danny Wolf, Moreira…).

**Evidência:**
- 188 `corrigida_a_mao` e 165 `manual`;
- 67 commits em resultados.py em dezembro;
- 92 trocas da 2ª leitura.

**Funcionalidade proposta:** a cada tip registrada, um auditor (regras + IA) procura incoerências entre o texto e a leitura. Exemplos:
- nome de pessoa no texto e tipo ≠ jogador;
- "período" ou "quarto" no texto sem `quarto` na leitura;
- casa citada como "Entrada … na X" ≠ casa lida;
- odd do texto ≠ odd lida;
- linha incompatível com o mercado (total 2,5 no basquete);
- linha de "clones" não capturada.

Suspeita → a tip **não liquida** até a 2ª leitura confirmar, e o caso vai para um lote de "ensinar o leitor".

**Benefício:** pega erros silenciosos antes do green ou red errado; menos "pq não leu?".

**Dados necessários:** texto, OCR, leitura atual, `divergencias.json` e histórico de correções.

**Complexidade:** média. Regras de coerência são baratas; IA só nos suspeitos.

**Riscos:** falso positivo segurando liquidação. Mitigar com tempo limite.

**Prioridade:** **altíssima**.

**Já existe algo parecido?** Em parte: a 2ª leitura compara campos, mas não checa coerência semântica nem segura a liquidação.

### O2. CLV e EV das tips por tipster (inteligência de valor real)

**Problema atual:** o ROI de 30 dias tem muita sorte. Chimpa Chasing +295u em 4.426u apostadas; Lucxs −9u em 1.641u. Não se sabe quem tem **valor de verdade**.

**Evidência:**
- as tips não guardam a justa da Pinnacle;
- o CLV só existe no Golazo e no OddsCup (seção 5).

**Funcionalidade proposta:**
- no registro de cada tip, gravar a justa da Pinnacle (o OddsCup já a tem em memória);
- perto do início do jogo, gravar a justa de fechamento;
- painel e relatório semanal com CLV médio, EV na entrada, ROI esperado × real e significância, por tipster, mercado, casa e faixa de odd.

**Benefício:** decidir **quem seguir, em quais mercados e com qual stake**, com base em valor e não em sorte. Também mostra quais tipsters "vendem" linha já morta.

**Dados necessários:** tips + Pinnacle (já integrada) + horário de início.

**Complexidade:** média. A Pinnacle só cobre parte dos mercados; props precisam de outra referência.

**Riscos:**
- custo de chamadas à Pinnacle;
- cobertura incompleta, que tem de ficar explícita no relatório.

**Prioridade:** **alta**.

**Já existe algo parecido?** Só no Golazo, onde é gravado e não usado.

### O3. Slippage e tempo de reação do dono

**Problema atual:** o dono não sabe quanto perde por pegar depois, em outra casa ou com odd menor.

**Evidência:**
- 1.912 apostas do Track ligadas a tips, com `odd` da tip × `odd` pega e `recebida` × `criada`;
- 👎 = "odd caiu".

**Funcionalidade proposta:** relatório de slippage por tipster e casa, em u perdidas. Mostra também quanto o "melhor preço disponível" (`alternativas` e avisos Ivibet/Cloudbet) teria rendido, e em que horário e grupo ele é mais lento.

**Benefício:** recurso direto: priorizar grupos e casas onde a velocidade paga.

**Dados necessários:** Track + tips + alternativas + avisos.

**Complexidade:** baixa a média. É estatística; a IA só redige.

**Riscos:** baixo.

**Prioridade:** **alta**.

**Já existe algo parecido?** Não.

### O4. Memória de incidentes e correções, com revisão independente do corretor

**Problema atual:**
- o corretor começa do zero a cada caso;
- não há log estruturado de correções;
- não há revisor independente.

**Evidência:** seções 2, 11 e 12. As conversas são apagadas em 3 dias; o arquivo de pedidos estava ausente.

**Funcionalidade proposta:**
- (a) registro permanente de cada correção: antes → depois, motivo, padrão, quem pediu, tips e apostas afetadas;
- (b) o corretor consulta esse registro ("já corrigimos isso 3 vezes: é o leitor da LuckVolt");
- (c) um **revisor** (outro modelo ou outro prompt) confere cada proposta antes do "sim": campos coerentes, resultado simulado plausível, impacto em outras tips e no Track;
- (d) **correção em lote:** "aplicar o mesmo conserto às outras 12 tips com o mesmo padrão?".

**Benefício:**
- menos correção repetida;
- menos erro aplicado com um "sim" apressado;
- o Claude Code recebe uma fila priorizada de consertos de código.

**Dados necessários:** histórico do corretor, `divergencias`, `mao` do Track, comentários datados.

**Complexidade:** média.

**Riscos:** custo de IA (dois modelos por correção). Mitigar usando o revisor só quando há mudança de resultado.

**Prioridade:** **alta**.

**Já existe algo parecido?** O corretor, sem memória e sem revisor.

### O5. Fila automática "ensinar o leitor", com casos de teste

**Problema atual:** cada leitura errada vira uma conversa do dono com o Claude Code.

**Evidência:**
- 259 deploys em 14 dias;
- 131 padrões em mercados novos;
- 133 divergências;
- 34% de campos `mao` no Track.

**Funcionalidade proposta:**
- agrupar automaticamente os erros de leitura (divergências, correções, não lidas, `mao`) por padrão;
- gerar um **caso de teste** com o texto/OCR e a leitura esperada;
- montar uma fila priorizada pelo volume e impacto em u. O Claude Code trabalha a fila em lote e a regressão ganha esses casos.

**Benefício:** menos deploys, menos reinícios e menos tips perdidas; o leitor melhora sozinho no ritmo da fila.

**Dados necessários:** os já citados.

**Complexidade:** média.

**Riscos:** baixo. Não muda nada em produção sem o fluxo de deploy atual.

**Prioridade:** **alta**.

**Já existe algo parecido?** `testes/nao_lidas.py` e `autolidas.py` (parcial).

### O6. Detector de anomalias operacionais (raio-x com memória)

**Problema atual:** o raio-x é uma foto do dia. Fonte morta, FloodWait e atrasos passam despercebidos (seção 7).

**Funcionalidade proposta:** séries diárias por métrica, com alerta quando a métrica sai do normal dela:
- tips por tópico;
- taxa de não lidas e de não encontradas por fonte;
- tempo tip → registro e jogo → resultado;
- FloodWait;
- edições falhas;
- `.tmp` órfãos;
- superodds postadas × concorrentes;
- frescor de cada fonte.

Por exemplo: "Lemos postou 0 tips hoje, média 50", "ESPN morta há 6 h", "liquidação p90 subiu para 30 h".

**Benefício:** acha o problema antes do dono.

**Dados necessários:** logs, tips, Track, estado dos serviços.

**Complexidade:** baixa a média. A estatística é simples; a IA só resume.

**Riscos:** ruído. Calibrar.

**Prioridade:** média-alta.

**Já existe algo parecido?** raio-x + alarme (sem séries nem comparação).

### O7. Painel de concordância entre tipsters ("consenso")

**Problema atual:** `repetida_de` (11.345 registros) só gera o aviso "🔁 Aposta repetida".

**Funcionalidade proposta:** ROI e CLV de apostas com 2 ou mais tipsters concordando contra 1 só, e alerta em tempo real "3 tipsters na mesma linha".

**Benefício:** sinal de convicção.

**Dados necessários:** tips.

**Complexidade:** baixa.

**Riscos:** amostra pequena.

**Prioridade:** média.

**Já existe algo parecido?** Só o aviso de repetida.

### O8. Superodds: vigilância de concorrentes e alerta de "não pegue"

**Problema atual:**
- concorrentes postam antes;
- superodds de EV negativo são recusadas (68), mas o dono não fica sabendo se um grupo as postou.

**Funcionalidade proposta:**
- comparar com o horário dos posts dos canais que o dono já lê (Peixe etc.);
- medir o "tempo até postar" por casa;
- marcar no próprio canal concorrente quando a superodd é EV negativo pela Pinnacle.

**Benefício:** velocidade e proteção.

**Dados necessários:** canais já lidos + `recusadas`.

**Complexidade:** média.

**Riscos:** baixo.

**Prioridade:** média.

**Já existe algo parecido?** Não.

### O9. Gestão de banca e risco por casa (Kelly com limites reais)

**Problema atual:** a stake vem da tip ou do padrão de contas. Não há visão de exposição aberta por jogo, casa e dia, nem de drawdown.

**Funcionalidade proposta:** exposição em tempo real, Kelly fracionado ajustado pelo CLV histórico do tipster (O2) e alerta de concentração ("R$ 1.200 abertos no mesmo jogo").

**Benefício:** controle de risco.

**Dados necessários:** Track, banca, CLV.

**Complexidade:** média.

**Riscos:** pode ser lido como conselho de aposta; tem de ficar como informação.

**Prioridade:** média.

**Já existe algo parecido?** Banca e contas por casa (básico).

### O10. Higiene de dados automática

**Problema atual:** nomes duplicados de casa, `.tmp` órfãos, log sem rotação e aliases divergentes.

**Funcionalidade proposta:** checagem semanal com proposta de normalização, aplicada pelo fluxo de deploy.

**Benefício:** estatísticas corretas.

**Complexidade:** baixa.

**Riscos:** baixo.

**Prioridade:** média. É barato.

**Já existe algo parecido?** Não.

---

## 14. Integrações que reutilizam o que já existe

| Recurso existente | Reutilizar para |
|---|---|
| `corretor.py`: ferramentas buscar/ver/simular | Base do revisor (O4) e do auditor (O1): as ferramentas já existem |
| `segunda_leitura.py` + `divergencias.json` | Entrada do auditor e da fila de ensino (O1, O5) |
| `testes/regressao.py` | Receber os casos gerados (O5) e a regressão de resultados |
| OddsCup / `_idx_pinnacle` | Justa na entrada e no fechamento das tips (O2) |
| `golazo_ev.py` (CLV já implementado) | Molde do cálculo de CLV (O2) |
| `raiox.py` + `alarme.py` | Canal e formato dos alertas de anomalia (O6) |
| Privado AUTOMAÇÃO (botões, ref #) | Interface única para tudo: relatórios, revisões, filas |
| Painel do Track (`track_web.py`) | Novas abas: CLV/slippage/exposição (O2, O3, O9) |
| `banco.py` (SQLite) | Tabelas novas: `incidentes`, `correcoes`, `metricas_diarias`, `clv` |

---

## 15. Ampliar o AUTOMAÇÃO ou manter a Cúpula AI independente?

**Recomendação: ampliar o ecossistema existente (AUTOMAÇÃO + painel do Track), como módulos novos, sem aplicação paralela.**

Motivos:
- Tudo de valor acima depende de **ler** tips, Track, OddsCup e logs. A Cúpula AI RC2 foi feita justamente para **não** enxergar `/opt/cupula`, o que a impede de fazer qualquer item.
- O corretor já tem a interface (Telegram com botões), as ferramentas e o modelo. Duplicar isso cria dois lugares para o dono conversar.
- O painel do Track já tem login e é onde o dono olha números.
- **Isolamento ainda é útil em um ponto:** módulos analíticos (O2, O3, O6, O7) podem rodar como **serviço separado, só de leitura**, que lê **cópias** (snapshot) do SQLite e escreve só nas próprias tabelas e relatórios. Esse é o melhor aproveitamento da ideia de isolamento da RC2. Ações com efeito (corrigir tip, editar mensagem) continuam passando pelo corretor e pelo "sim" do dono.

Arquitetura sugerida:
- **`cupula-analise`** (serviço novo, leitura de snapshot): métricas diárias, CLV, slippage, consenso, anomalias. Escreve em `analise.db` e manda relatórios pelo AUTOMAÇÃO.
- **Corretor 2.0** (dentro do `cupula`): memória de correções + revisor + correção em lote.
- **Auditor de leitura** (dentro do `cupula`, no registro da tip): regras de coerência, IA só nos suspeitos, com poder de "segurar liquidação".
- **Fila de ensino** (arquivo + página no painel): o Claude Code consome em lote.

---

## 16. Ranking: impacto real × esforço

| # | Oportunidade | Impacto | Esforço | Já existe parecido |
|---|---|---|---|---|
| O1 | Auditor de leituras | **Muito alto** (evita green/red errado) | Médio | 2ª leitura (parcial) |
| O3 | Slippage e reação | Alto (dinheiro direto) | **Baixo** | Não |
| O2 | CLV/EV das tips por tipster | **Muito alto** (decisão de quem seguir) | Médio | Só Golazo |
| O5 | Fila "ensinar o leitor" + casos de teste | Alto (menos deploys e erros) | Médio | Parcial |
| O4 | Memória + revisor do corretor + lote | Alto | Médio | Corretor sem memória |
| O6 | Anomalias operacionais | Médio-alto | Baixo-médio | raio-x/alarme |
| O10 | Higiene de dados | Médio | **Baixo** | Não |
| O7 | Consenso entre tipsters | Médio | Baixo | Aviso de repetida |
| O8 | Vigilância de superodds de concorrentes | Médio | Médio | Não |
| O9 | Banca e exposição | Médio | Médio | Básico |

**Quick wins (alto impacto, baixo esforço):** O3, O10, O6.
**Estratégicos (impacto muito alto, esforço médio):** O1, O2.

---

## 17. As cinco funcionalidades de maior valor que ainda não existem

1. **Auditor de leituras com trava de liquidação (O1).** Ataca a dor nº 1 do dono, "leu errado e liquidou", antes que o erro chegue ao grupo e à planilha.
2. **CLV/EV de cada tip e ranking de valor por tipster e mercado (O2).** Transforma 11,8 mil tips em decisão: quem seguir, onde e com quanto. Hoje o ROI de 30 dias mistura sorte e habilidade.
3. **Relatório de slippage e tempo de reação (O3).** Mede em reais o que se perde por pegar tarde ou na casa pior, com dados que já existem (Track ligado às tips).
4. **Corretor com memória, revisor independente e correção em lote (O4).** Cada correção passa a ensinar o sistema e a ser revisada antes do "sim".
5. **Fila automática de ensino do leitor com casos de teste (O5).** Converte divergências, correções e edições do Track em uma fila priorizada e em testes de regressão, reduzindo os 259 deploys de dezembro e os reinícios que fazem perder tips.

**Princípios** (das regras do dono, que valem para tudo acima):
- aposta sempre manual;
- não contornar proteção de sites;
- não publicar resultado incerto;
- nada de mensagens extras no grupo;
- não pedir correção manual ao dono quando o sistema pode resolver;
- ações com efeito só com confirmação.
