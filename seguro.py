"""Gravação segura de arquivos: escreve numa cópia temporária e só depois troca pelo arquivo de verdade.
Se o PC desligar no meio, fica o arquivo antigo inteiro (antes podia sobrar um arquivo só com zeros)."""
import json
import os
import threading
from pathlib import Path


def gravar_json(caminho, dados, **opcoes):
    caminho = Path(caminho)
    # temporário único por processo/thread: com o mesmo nome, dois processos gravando juntos trocavam um arquivo ainda
    # sendo escrito pelo outro (03/11 19:09: cupula_tips.json ficou pela metade e depois com 8 tips de ~1050)
    tmp = caminho.with_name(f"{caminho.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(dados, **opcoes))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, caminho)


def salvar_planilha(wb, caminho):
    """Mesmo cuidado para a planilha. Com ela aberta no Excel, continua dando PermissionError (quem chama trata)."""
    caminho = Path(caminho)
    tmp = caminho.with_name("~salvando " + caminho.name)
    wb.save(tmp)
    try:
        os.replace(tmp, caminho)
    except PermissionError:
        tmp.unlink(missing_ok=True)
        raise
