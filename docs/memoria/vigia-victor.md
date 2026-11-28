---
name: vigia-victor
description: Vigia de escalação NBA + Polymarket para o Victor (privado do @CupulaTips_Bot), vigia_poly.py
metadata:
  type: project
---

Desde 20/11/2026: o Victor (membro que tem um sistema sem API que apita props de valor na Polymarket) recebe no
privado do @CupulaTips_Bot avisos de jogador da NBA que joga hoje: FORA/dúvida/liberado (canais @NBAInjuries e
@nba_injurynews lidos a cada ~1 min + lista de lesões da ESPN a cada 1 min) e titulares confirmados; quando alguém fica
FORA, lista os props de pontos dos companheiros na Polymarket com a odd do livro (CLOB, ignora ordens < US$0,02).
Ele manda print/texto do alerta e o bot responde status + odd de agora. Ligação: "/start <código>" (vigia_victor.json).

**Why:** Polymarket não devolve aposta se o jogador não entra; odds caem rápido após notícia.
**How to apply:** o bot só avisa, nunca aposta. Fontes abertas chegam 1-5 min depois do X/Twitter. Ver [[resultados-cupula]].

Prints do Victor: uma aposta por linha ("Nome · Mais de X / Pontos Prop / Polymarket"); jogadores dos prints ficam "observados" (vigia_victor.json) e as notícias deles vêm marcadas 👀 com a odd de agora. Todo aviso diz a fonte (Telegram @canal / site da ESPN). X/Twitter (@UnderdogNBA) não dá para ler sem a API paga do X (não contornar).

21/11: o usuário recebe CÓPIA de tudo que vai ao Victor (mesmo bot, chat dele). Ofertas da Cloudbet no privado do usuário DESLIGADAS (cupula.OFERTAS_NO_PRIVADO=False; o "📈 Odd maior" no grupo continua). Leitor dos canais entende "Fulano (lesão) - AVAILABLE/OUT" e "#Time starters (Friday): A · B" e lê mensagens editadas.
21/11: @CupulaTips_Bot no privado do usuário = SÓ avisos do Victor (sem ofertas, sem "📝 Conferir tip" de reserva, sem "🗒️ Tips sem resultado"). Pendências seguem pelo AUTOMAÇÃO.
21/11: avisos SÓ dos jogadores dos prints do Victor (observados): nada do resto do canal; titulares só "Fulano TITULAR" se observado; citação só a linha dele.
