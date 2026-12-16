"""Testes isolados do quadro, sem iniciar agentes."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import sqlite3
import unittest
from unittest.mock import patch
import ponte

from painel import main


class Painel(unittest.TestCase):
    def setUp(self):
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.db = Path(pasta.name) / "teste.db"

    def executar(self, *args):
        main(args, self.db)

    def valor(self, sql):
        db = sqlite3.connect(self.db)
        try:
            return db.execute(sql).fetchone()[0]
        finally:
            db.close()

    def test_simultaneo(self):
        barreira = Barrier(2)

        def tentar(agente):
            barreira.wait()
            try:
                self.executar(agente, "iniciar", agente, "docs/a.md", agente)
                return True
            except ValueError as erro:
                self.assertIn("Conflito", str(erro))
                return False

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(tentar, ["claude", "codex"])), 1)
        self.assertEqual(self.valor("SELECT count(*) FROM eventos"), 1)

    def test_fluxo(self):
        self.executar("codex", "iniciar", "a", "docs", "Teste")
        consulta = "SELECT chave FROM tarefas WHERE id='a'"
        antiga = self.valor(consulta)
        for caminho, titulo in [("DOCS/a", "Outra"), ("b", "teste"), (".env", "Outra")]:
            with self.assertRaises(ValueError):
                self.executar("claude", "iniciar", "b", caminho, titulo)
        self.executar("codex", "retomar", "a", "sessao-encerrada teste")
        with self.assertRaises(ValueError):
            self.executar("codex", "fim", "a", antiga, "erro")
        self.executar("codex", "passar", "a", self.valor(consulta), "rever")
        self.executar("claude", "assumir", "a")
        self.executar("claude", "auditoria", "a", "validado")
        self.executar("claude", "fim", "a", self.valor(consulta), "feito")
        self.executar("codex", "li", "5", "6")
        self.assertEqual(self.valor("SELECT sum(lido) FROM eventos"), 2)
        self.executar("codex", "pedir", "b", "docs", "Outra")
        self.executar("claude", "assumir", "b")
        self.assertEqual(self.valor("SELECT count(*) FROM eventos"), 8)

    @patch("ponte.consultar", return_value=("ok", 100))
    def test_limites(self, modelo):
        def enviar(i, modo="delegar"):
            ponte.despachar("claude", modo, str(i), "Exemplo", self.db)
        enviar("a", "dupla")
        self.assertEqual([x.args[0] for x in modelo.call_args_list], ["codex", "claude"])
        with self.assertRaisesRegex(ValueError, "já enviado"):
            enviar("a")
        with patch.dict("os.environ", EQUIPE_FILHO="1"):
            with self.assertRaisesRegex(ValueError, "recursivo"):
                enviar("filho")
        for i in range(6):
            enviar(i)
        with self.assertRaisesRegex(ValueError, "Limite"):
            enviar(9)
        self.assertEqual(modelo.call_count, 8)

    @patch("ponte.consultar", return_value=("ok", 80000))
    def test_consumo(self, modelo):
        ponte.chamar("codex", "revisar", "x", "Teste", self.db)
        with self.assertRaisesRegex(ValueError, "Limite"):
            ponte.chamar("codex", "revisar", "y", "Teste", self.db)
        modelo.assert_called_once()

    @patch("ponte.consultar", side_effect=TimeoutError)
    def test_interrupcao(self, modelo):
        with self.assertRaises(TimeoutError):
            ponte.despachar("codex", "dupla", "x", "Teste", self.db)
        modelo.assert_called_once()
        self.assertEqual(self.valor("SELECT estado FROM chamadas"), "erro")


if __name__ == "__main__":
    unittest.main()
