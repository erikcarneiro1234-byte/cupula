import json
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ponte


def saida(codigo=0, **dados):
    return subprocess.CompletedProcess([], codigo, json.dumps(dados).encode(), b"")


class TestarPonte(unittest.TestCase):
    def test_integra(self):
        texto, uso = ponte.ler_claude(saida(result="[INICIO] Olá! [FIM]", usage={}, stop_reason="end_turn"))
        self.assertEqual(ponte.validar(texto), "Olá!")

    def test_cortes(self):
        for texto in ("fim [FIM]", "[INICIO] inicio", "[INICIO][FIM]",
                      "[INICIO]" + "a" * 1401 + "[FIM]", "[INICIO]x[FIM][INICIO]y[FIM]"):
            with self.subTest(texto=texto[:12]), self.assertRaises(ponte.Falha):
                ponte.validar(texto)

    def test_limite(self):
        with self.assertRaisesRegex(ponte.Falha, "max_tokens"):
            ponte.ler_claude(saida(stop_reason="max_tokens", result="[INICIO] x [FIM]", usage={}))

    def test_erro_cli(self):
        with self.assertRaisesRegex(ponte.Falha, "error_max_turns"):
            ponte.ler_claude(saida(1, subtype="error_max_turns"))

    def test_json(self):
        p = subprocess.CompletedProcess([], 1, b"", b"rate limit DADO_PRIVADO")
        with self.assertRaisesRegex(ponte.Falha, "limite de uso") as erro:
            ponte.ler_claude(p)
        self.assertNotIn("DADO_PRIVADO", str(erro.exception))

    def test_registro(self):
        with tempfile.TemporaryDirectory() as pasta:
            db = Path(pasta) / "teste.sqlite"
            with patch("ponte.consultar", side_effect=ponte.Falha("motivo=max_tokens")) as consulta:
                with self.assertRaises(ponte.Falha):
                    ponte.chamar("codex", "revisar", "teste", "Sintetico", db)
                consulta.assert_called_once()
            con = sqlite3.connect(db)
            try:
                self.assertIn("max_tokens", con.execute("SELECT texto FROM eventos WHERE tipo='decisao'").fetchone()[0])
            finally:
                con.close()

    def test_dupla_sem_corte(self):
        with patch("ponte.chamar", return_value="x" * 671) as chamada:
            with self.assertRaisesRegex(ValueError, "integral"):
                ponte.despachar("codex", "dupla", "teste", "Sintetico")
            chamada.assert_called_once()


if __name__ == "__main__":
    unittest.main()
