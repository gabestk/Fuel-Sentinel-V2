"""Teste do endpoint de ponta a ponta com o TestClient do FastAPI."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import criar_app  # noqa: E402
from tests.test_ingestao_monitor import PACOTE  # noqa: E402


def test_ack_perdas_e_arquivos(tmp_path, capsys):
    app = criar_app(pasta_dados=tmp_path, imprimir_cada=1, resumo_s=3600)
    cliente = TestClient(app)
    sid = PACOTE["session_id"]
    with cliente.websocket_connect(f"/ws/vehicle/{sid}") as ws:
        for seq in (1, 2, 5):  # 3 e 4 se perdem
            ws.send_text(json.dumps({**PACOTE, "sequence": seq}))
            assert json.loads(ws.receive_text()) == {"type": "ack", "sequence": seq}
        ws.send_text("isto não é json")

    saida = capsys.readouterr().out
    assert "conectou" in saida
    assert "PERDA: faltaram 2" in saida
    assert "não é JSON" in saida
    assert "54.0 km/h" in saida  # obd.speed 15 m/s

    brutos = (tmp_path / "brutos" / f"{sid}.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(brutos) == 4 and brutos[-1] == "isto não é json"  # original, sem alteração
    resumo = json.loads((tmp_path / "processados" / f"{sid}_resumo.json").read_text(encoding="utf-8"))
    assert resumo["perdidos"] == 2 and resumo["invalidos"] == 1 and resumo["ultimo_sequence"] == 5

    st = cliente.get("/").json()
    assert st["sessoes"][0]["session_id"] == sid
