---
name: login-automatico-clientes
description: Cúpula Auto — robô entra sozinho na casa com o login que o cliente salvou (clientes/login_casa.py); casas com e sem captcha
metadata:
  type: project
---
31/12/2026 (Victor: "se o cara salvar e-mail e senha, o próprio bot faz login?"; escolheu "Fazer, começando por uma casa").
- Opcional, conta por conta, botão "🔐 Deixar o robô entrar sozinho" no cartão. `LIBERADO` em login_casa.py: só Betou e só o cliente 5 (Bika) no teste (o Victor preferiu que ele testasse).
- Guardado cifrado (tabela `logins`; chave em /opt/clientes/.chave_logins, 0600, fora do banco e NUNCA no git/backup junto do banco). Nunca vai para log/painel/Telegram.
- Uma tentativa: não entrou -> `parado` até salvar de novo. Captcha/código: para e avisa, NUNCA tentar passar. Caiu em < 10 min: para.
- Conta fora na hora da tip (sempre antes do clique de apostar) -> entra e refaz o bilhete uma vez (`apostador._com_login`).
- Telas de login vistas em 31/12 (sem entrar): sem captcha à vista = Velvet, Betou, Bota Ficha, Bullsw, Ivibet, LuckVolt. Com captcha/Cloudflare = BR365, Betaro,
  99play, Betako, Thunderpick, 1win, Jogou, CocoBet, MyStake. Não vistas: Trunfobet, CopaWin.
- Ao liberar para os clientes: pôr a casa em LIBERADO/HOSTS/URL, conferir o form dela e trocar o "nunca a senha" da página de venda (venda_corpo.html + web/assinar.html).
- Betou (código da página lido em 31/12): a sessão fica em cookies com validade em bettou.com; a entrada pode pedir código de 6 números e a casa
  guarda uma marca do aparelho no perfil (localStorage). Desconectar apaga o perfil -> pode pedir o código de novo.
- Teste: testes/clientes_login.py (Betou de mentira).
- 01/01 (Bika, Betou 12:43 "a página da casa deu erro", parou na 1ª): falha ANTES do Enter (página não abriu) não gasta mais o login: 3 idas na hora (5 e 15 s) e, no login recém-salvo, 6 voltas de 5 em 5 min, calado até o fim; na conta que caiu, a próxima tip/conferência tenta de novo. Depois do Enter continua uma vez só. O registro diz o passo e o código net::ERR_ (nunca o texto do erro).
- 01/01 causa achada (3 de 3 em navegador vazio): betou.fun pula sozinho para bettou.com ~5 s depois de abrir e a leitura do saldo morre ("Execution context was destroyed"). Login e superodd da Betou abrem direto em bettou.com/sports; no login, leitura interrompida por recarga é refeita (_calma, só leitura) e, se a recarga apagar os campos, não dá Enter.
