import base64, hashlib, json, sys, winreg
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization as s
from abas import BASE, LOCAL, DOMINIOS

LOCAL.mkdir(exist_ok=True)
origens = {}
for papel in ["Erik","Destino"]:
    pasta = LOCAL/papel
    pasta.mkdir(exist_ok=True)
    arq = pasta/"manifest.json"
    if arq.exists():
        chave = base64.b64decode(json.loads(arq.read_text())["key"])
    else:
        chave = rsa.generate_private_key(public_exponent=65537,key_size=2048).public_key().public_bytes(
            s.Encoding.DER,s.PublicFormat.SubjectPublicKeyInfo)
    ident = "".join(chr(97+int(c,16)) for c in hashlib.sha256(chave).hexdigest()[:32])
    origens["chrome-extension://"+ident+"/"] = papel
    arq.write_text(json.dumps(dict(manifest_version=3,name="Abas Cúpula - "+papel,version="1.1.2",
        content_scripts=[dict(matches=["https://"+p+d+"/*" for d in DOMINIOS if DOMINIOS[d]=="99play"
                                      for p in ("","www.")],js=["destaque.js"])],
        key=base64.b64encode(chave).decode(),background={"service_worker":"worker.js"},
        permissions=["nativeMessaging","alarms","scripting"],action={"default_title":"Abas Cúpula"},
        host_permissions=["https://"+p+d+"/*" for d in DOMINIOS for p in ("","www.")]),indent=2))
    (pasta/"worker.js").write_bytes((BASE/"worker.js").read_bytes())
    (pasta/"destaque.js").write_bytes((BASE/"destaque.js").read_bytes())
(LOCAL/"origens.json").write_text(json.dumps(origens))
cmd = LOCAL/"host.cmd"
cmd.write_text('@echo off\n"'+sys.executable+'" -B -u "'+str(BASE/'abas.py')+'" "%~1"\n',encoding="ascii")
nome = "br.local.cupula.abas"
manifesto = LOCAL/"host.json"
manifesto.write_text(json.dumps(dict(name=nome,description="Abas locais",path=str(cmd),
                                     type="stdio",allowed_origins=list(origens))))
for app in (r"Google\Chrome",r"Microsoft\Edge"):
    sub = "Software\\"+app+"\\NativeMessagingHosts\\"+nome
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,sub) as k:
        winreg.SetValueEx(k,"",0,winreg.REG_SZ,str(manifesto))
        assert winreg.QueryValue(k,None)==str(manifesto)
print("Host local registrado em Chrome e Edge.")
