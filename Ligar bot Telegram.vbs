' Liga o bot do Telegram sem abrir janela (prints da Bookmaker, saldos, painel ao vivo).
' Abre o vigia, que mantem o bot rodando e o religa sozinho se ele cair.
' Caminhos fixos: esta copia tambem fica na pasta Inicializar do Windows.
Set shell = CreateObject("WScript.Shell")
pasta = "C:\Users\PC\OneDrive\Documentos\Bot Nomade"
shell.CurrentDirectory = pasta
WScript.Sleep 30000 ' espera o Windows/OneDrive/internet subirem depois de ligar o PC
shell.Run """C:\Users\PC\AppData\Local\Programs\Python\Python313\pythonw.exe"" """ & pasta & "\vigia_bot.py""", 0, False
