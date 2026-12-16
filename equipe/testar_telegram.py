import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from telegram_pc import privado, responder
import telegram_pc as tg


class Telegram(unittest.TestCase):
    @patch("telegram_pc.requests.Session")
    def test_reentrada(self, session):
        with tempfile.TemporaryDirectory() as tmp:
            def mensagem(uid, texto):
                return {"from": {"id": uid, "is_bot": False}, "chat": {"type": "private", "id": uid},
                        "date": int(tg.time.time()), "text": texto}
            post = session.return_value.post
            post.return_value.json.side_effect = [
                {"result": {"username": tg.BOT}}, {"result": {"url": ""}},
                {"result": [{"update_id": i, "message": m} for i, m in enumerate(
                    [mensagem(8, "/status"), mensagem(7, "/status"), mensagem(7, "/sair")])]},
                {"result": True}]
            with patch.object(tg, "carregar", return_value=("teste", 7, Path(tmp))):
                tg.main(True)
            self.assertEqual(post.call_count, 4)
            self.assertEqual(post.call_args.kwargs["json"]["chat_id"], 7)

    def test_privado(self):
        m = {"from": {"id": 7, "is_bot": False}, "chat": {"type": "private", "id": 7}}
        self.assertTrue(privado(m))
        self.assertFalse(privado(dict(m, forward_origin={})))
        self.assertFalse(privado(dict(m, chat={"id": 7, "type": "group"})))
        self.assertFalse(privado(dict(m, chat={"id": 8, "type": "private"})))

    def test_anexo(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            m = {"message_id": 34, "caption": "/guardar", "document": {"file_id": "a",
                 "file_name": "../fora.exe", "file_size": 3, "mime_type": "text/plain"}}
            responder(m, pasta, lambda _: b"abc")
            self.assertEqual((pasta / "34.txt").read_bytes(), b"abc")
            m["document"]["file_size"] = 6000000
            self.assertIn("permitido", responder(m, pasta, None))

    @patch("telegram_pc.subprocess.run")
    def test_ponte(self, run):
        run.return_value.returncode = 0
        run.return_value.stdout = b"ok"
        for cmd, autor in [("/claude", "codex"), ("/codex", "claude"), ("/revisar", "claude")]:
            m = {"message_id": 1, "text": cmd + " teste"}
            self.assertEqual(responder(m, Path("teste"), None), "ok")
            self.assertEqual(run.call_args.args[0][-4], autor)


if __name__ == "__main__":
    unittest.main()
