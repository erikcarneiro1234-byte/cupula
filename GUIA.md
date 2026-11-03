# Guia do Bot Peixe Nômade → Polymarket

Faça um passo por vez. Se algo der errado, copie **a mensagem de erro** (nunca as chaves) e me mande.

## Arquivos da pasta

| Arquivo | Para que serve |
|---|---|
| `bot.py` | O bot em si |
| `.env.example` | Modelo da configuração. Vira o `.env` |
| `descobrir_grupo.py` | Faz o login no Telegram e mostra o número do canal |
| `testar_polymarket.py` | Confere a chave da Polymarket (não aposta) |
| `Ligar bot.bat` | Liga o bot com dois cliques |
| `requirements.txt` | Lista das bibliotecas que o bot usa |

O bot cria sozinho: `sessao_peixe.session` (seu login do Telegram: **secreto**),
`device_id.txt`, `tips_processadas.json` e `bot.log`.

---

## Passo 1: Instalar o Python
1. Abra https://www.python.org/downloads/ e clique no botão amarelo **Download Python 3.x**.
2. Abra o arquivo baixado. **Marque a caixinha "Add python.exe to PATH"** lá embaixo.
3. Clique em **Install Now** e depois em **Close**.

## Passo 2: Abrir o terminal na pasta do bot
1. Abra a pasta do bot no Explorador de Arquivos.
2. Clique na barra de endereço lá em cima, apague o que tiver, digite `cmd` e aperte **Enter**.
3. Vai abrir uma janela preta já dentro da pasta.

## Passo 3: Instalar as bibliotecas
Na janela preta, digite e aperte Enter:
```
py -m pip install -r requirements.txt
```
Espere terminar (pode aparecer muito texto, é normal).

## Passo 4: Pegar o api_id e o api_hash do Telegram
1. Entre em https://my.telegram.org e faça login com o seu número (o código chega no Telegram).
2. Clique em **API development tools**.
3. Preencha *App title* (ex.: `meubot`) e *Short name* (ex.: `meubot123`), plataforma **Desktop**, e clique em **Create application**.
4. Deixe essa página aberta: você vai usar o **App api_id** e o **App api_hash**.

## Passo 5: Criar o arquivo .env
1. Na pasta, clique com o botão direito em `.env.example` → **Abrir com** → **Bloco de Notas**.
2. Preencha `TG_API_ID=` e `TG_API_HASH=` (cole logo depois do `=`, sem espaço).
3. Em `VALOR_UNIDADE_USD=`, coloque quanto vale 1 unidade, em dólares.
4. Menu **Arquivo → Salvar como…**. Em *Tipo*, escolha **Todos os arquivos (\*.\*)**, e em *Nome* digite `.env`. Salve.

> Se o Windows esconder extensões, confira se o nome ficou `.env` mesmo (e não `.env.txt`).

## Passo 6: Login no Telegram e número do canal
Na janela preta:
```
py descobrir_grupo.py
```
- Ele pede seu telefone com DDI (ex.: `+5511999999999`), depois o código que chega no Telegram (e a senha de 2 etapas, se você usar).
  Você digita isso **só nessa janela**, nunca no chat.
- No fim aparece uma lista `número | nome`. Copie o número do **Peixe Nômade** (com o `-` na frente) para `GRUPO_ID=` no `.env` e salve.

## Passo 7: Conferir os campos que a mini app manda
No `.env`, preencha `TG_VERSION`, `TG_PLATFORM`, `DEVICE_ORIGEM` e `PERF` com os valores que você viu no DevTools.
Esses **não** são secretos. **Não** copie o `initData` nem o `deviceId` de lá.
Se os **nomes** dos campos no DevTools forem diferentes de `initData`, `deviceId`, `deviceOrigem`, `tgVersion`,
`tgPlatform` e `perf`, me avise que eu ajusto o `bot.py` (função `buscar_tip_no_site`).

## Passo 8: Testar com uma tip que já saiu
```
py bot.py --tip t2374
```
(Troque `t2374` pelo código de uma tip recente: é o que vem depois de `startapp=` no link do botão.)
Abra suas **Mensagens salvas** no Telegram: vai aparecer "🧪 MODO TESTE… eu apostaria" ou "⏭️ PULEI" com o motivo.
Esse comando é **sempre** em modo teste.

## Passo 9: Ligar o bot de verdade (ainda em modo teste)
Dê dois cliques em **`Ligar bot.bat`**. Deixe a janela aberta: fechar a janela desliga o bot.
A cada tip nova chega um resumo nas Mensagens salvas. Compare com a tip e veja se o mercado e o lado estão certos.

### Atalho na Área de Trabalho
Clique com o botão direito em `Ligar bot.bat` → **Mostrar mais opções** → **Enviar para** → **Área de trabalho (criar atalho)**.

---

## Passo 10 (só depois de várias tips certas): apostas reais

### 10.1 Exportar a chave da conta Magic (e-mail)
1. Entre em polymarket.com logado.
2. Clique na sua foto → **Settings** (Configurações) → procure **Export Private Key**.
   (Se não achar, o endereço do Magic para a Polymarket é https://reveal.magic.link/polymarket.)
3. Confirme pelo e-mail. Copie a chave (começa com `0x`) e cole **direto no `.env`**, em `POLY_PRIVATE_KEY=`.
   **Não** cole em nenhum outro lugar: com essa chave dá para mexer no seu dinheiro.

### 10.2 Endereço da carteira (funder)
1. Na Polymarket, clique na foto → **Profile** (ou **Deposit**). Copie o endereço `0x…` da sua carteira Polymarket.
2. Cole em `POLY_FUNDER=` no `.env`. Deixe `POLY_SIGNATURE_TYPE=1` (é o tipo das contas por e-mail/Magic).

### 10.3 Testar sem apostar
```
py testar_polymarket.py
```
Se aparecer o seu saldo certinho, está tudo configurado.

### 10.4 Ligar as apostas
No `.env`, troque `MODO_TESTE=true` por `MODO_TESTE=false`, salve, feche a janela do bot e ligue de novo.
A primeira mensagem nas Mensagens salvas vai dizer "💸 MODO REAL".
Comece com `VALOR_UNIDADE_USD` e `STAKE_MAXIMA_USD` baixos.

---

## Como o bot decide

- **Casa**: se não for Polymarket, ignora.
- **Resultado final** ("Andorra - Resultado final") → "Will Andorra win…?" → **Yes**. "Empate" → mercado de empate → **Yes**.
- **Handicap** ("Peru +1.5") → lado **Peru** do mercado "Spread: Mexico (-1.5)".
  "Mexico -1.5" → lado Mexico de "Spread: Mexico (-1.5)".
  **-0.5** = vitória (Yes). **+0.5** = "No" na vitória do adversário.
  Linhas .0 / .25 / .75 → pula e avisa.
- **Gols** ("Over 2.5") → "Mexico vs. Peru: O/U 2.5" → Over/Under. **Ambas marcam** → "Both Teams to Score" → Yes/No.
- Escanteios, cartões, 1º tempo, dupla chance e empate anula: pula e avisa.
- **Odd**: preço máximo = 1 ÷ odd da tip (ou da odd justa, se `LIMITE_ODD=justa`).
  O bot soma no livro de ofertas tudo que está à venda até esse preço e compra até a stake
  (`unidades × VALOR_UNIDADE_USD`, no máximo `STAKE_MAXIMA_USD`).
- Nenhuma tip é processada duas vezes (fica anotada em `tips_processadas.json`).

## Cuidados
- Nunca mande para ninguém: `.env`, `sessao_peixe.session`, `device_id.txt`.
- O bot conta como **mais um aparelho** na sua assinatura (sempre o mesmo, graças ao `device_id.txt`).
- A tip é "pessoal e intransferível": o bot é só para você. Não repasse as tips.
- Confira se usar a Polymarket e automatizar apostas é permitido no seu país e nos termos da Polymarket.
