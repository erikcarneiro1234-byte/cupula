"""Assistente local de ativação. Só abre as configurações por solicitação."""
import os
import subprocess
import sys
import tkinter as tk
from tkinter import ttk, messagebox
from abas import LOCAL, SESSAO, BASE

app = tk.Tk()
app.title("Abas da Cúpula • Ativação")
app.resizable(False,False)
painel=ttk.Frame(app,padding=22)
painel.pack()
processo = None

def login():
    global processo
    if processo is None or processo.poll() is not None:
        processo=subprocess.Popen([str(BASE_PY),"-B",str(BASE/"abas.py"),"--login"],
                                  creationflags=subprocess.CREATE_NEW_CONSOLE)
        checar()

def checar():
    if SESSAO.exists():
        aviso.configure(text="Telegram vinculado. Agora ative as extensões.",foreground="green")
    elif processo and processo.poll() is None:
        aviso.configure(text="Conclua o login na janela preta. Digite os dados apenas lá.")
        app.after(1000,checar)
    elif processo:
        aviso.configure(text="Login não concluído. Tente novamente.",foreground="red")

def abrir(perfil, papel):
    edge=perfil=="Edge"
    programa=r"Microsoft\Edge\Application\msedge.exe" if edge else r"Google\Chrome\Application\chrome.exe"
    from pathlib import Path
    caminhos=[Path(os.environ[x])/programa for x in ("ProgramFiles","ProgramFiles(x86)","LOCALAPPDATA")]
    exe=next((p for p in caminhos if p.is_file()),None)
    if not exe:
        messagebox.showerror("Navegador","Navegador não localizado.")
        return
    app.clipboard_clear()
    app.clipboard_append(str(LOCAL/papel))
    app.update()
    args=[] if edge else ["--profile-directory="+perfil]
    subprocess.Popen([str(exe),*args,"edge://extensions/" if edge else "chrome://extensions/"])
    rodape.configure(text="Pasta copiada para este perfil: "+str(LOCAL/papel))

BASE_PY=__import__('pathlib').Path(sys.executable).with_name('python.exe')
ttk.Label(painel,text="1. Vincule sua conta do Telegram",font=("Segoe UI",13,"bold")).pack(anchor="w")
ttk.Button(painel,text="Entrar no Telegram",command=login).pack(anchor="w",pady=6)
aviso=ttk.Label(painel,text="Este login é separado do bot privado. Não envie códigos pelo chat.")
aviso.pack(anchor="w")
ttk.Separator(painel).pack(fill="x",pady=14)
ttk.Label(painel,text="2. Ative uma vez em cada perfil",font=("Segoe UI",13,"bold")).pack(anchor="w")
ttk.Label(painel,text="Clique em um perfil abaixo. A pasta certa será copiada.\nConfira o perfil aberto. Em Extensões, ative o Modo do desenvolvedor.\nClique em Carregar sem compactação. Na caixa da pasta, cole com Ctrl+V\ne confirme. Volte aqui e repita nos demais perfis. No Edge, confira se é Rafael.").pack(anchor="w",pady=9)
for label,perfil,papel in [("Erik • origem","Default","Erik"),("Bianca","Profile 3","Destino"),
                           ("Nexell","Profile 1","Destino"),("Pedro","Profile 5","Destino"),("Edge • Rafael","Edge","Destino")]:
    ttk.Button(painel,text=label,command=lambda p=perfil,r=papel: abrir(p,r)).pack(fill="x",pady=3)
rodape=ttk.Label(painel,text="Deixe uma janela normal aberta em cada perfil para receber abas.")
rodape.pack(anchor="w",pady=8)
checar()
app.mainloop()
