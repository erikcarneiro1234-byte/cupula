"""Testes rápidos do protótipo do Despachante Multi-Conta."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import despachante as D


def main():
    # 1. Normalização equivalente: '10+' == 'mais 9,5' e ordem de times
    k1 = D.chave_selecao("Denver Nuggets x LA Lakers", "Jokic 10+ Rebotes")
    k2 = D.chave_selecao("LA Lakers vs Denver Nuggets", "Nikola Jokic mais 9,5 Rebotes")
    assert k1 == k2, f"Chaves deveriam bater: {k1} != {k2}"

    # 2. Aliases de casas
    assert D.casa_padrao("BR365") == "Br365"
    assert D.casa_padrao("Trunfo") == "Trunfobet"
    assert D.casa_padrao("trunfopt") == "Trunfobet"
    assert D.casa_padrao("velbet") == "Velvetspin"

    # 3. Fluxo multi-conta + bloqueio de duplicata
    contas = [
        {"id": "andre", "nome": "Andre", "perfil": "Chrome · Andre", "casas": {"Br365": 50.0, "Trunfobet": 50.0}},
        {"id": "felipe", "nome": "Felipe", "perfil": "Chrome · Felipe", "casas": {"Br365": 50.0, "Trunfobet": 50.0}},
        {"id": "main", "nome": "Main", "perfil": "Chrome · Main", "casas": {"Br365": 50.0, "Trunfobet": 50.0}},
    ]
    e = D.DespachanteEstado(contas)
    a1 = e.criar_alerta({
        "jogo": "Denver Nuggets x LA Lakers",
        "mercado": "Jokic 10+ Rebotes",
        "odd": 1.50,
        "casas": ["BR365", "Trunfo"],
    })
    e.atualizar_item(a1["id"], "main", "Br365", "apostada")
    a2 = e.criar_alerta({
        "jogo": "Denver Nuggets x LA Lakers",
        "mercado": "Nikola Jokic mais 9,5 Rebotes",
        "odd": 1.50,
        "casas": ["BR365", "Trunfo"],
    })
    e.acao_lote(a2["id"], "confirmar")
    a2_final = next(x for x in e.snapshot()["alertas"] if x["id"] == a2["id"])
    assert "R$ 250,00 em 5 apostas" in a2_final["card"]["texto"], a2_final["card"]["texto"]
    assert "Main (Br365): já tinha apostado" in a2_final["card"]["texto"] or "Main (BR365): já tinha apostado" in a2_final["card"]["texto"]
    print("OK: normalização, aliases, deduplicação e card R$ 250,00 em 5 apostas!")
    print("\n--- Exemplo de card gerado ---")
    print(a2_final["card"]["texto"])


if __name__ == "__main__":
    main()
