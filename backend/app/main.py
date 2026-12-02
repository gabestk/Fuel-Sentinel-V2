"""Servidor FastAPI que recebe a telemetria do Fuel Sentinel (seção 4 da
especificação do projeto AIDA) e mostra no terminal o que está chegando.

Endpoint do app:  ws://<ip do PC>:8000/ws/vehicle/{session_id}
  * cada pacote recebe a resposta {"type": "ack", "sequence": n}, que o app usa
    para medir a latência de ida e volta
  * os pacotes são validados (ingestao.py), monitorados (monitor.py) e gravados
    sem alteração em dados/brutos/ (armazenamento.py)

Status em JSON:   http://<ip do PC>:8000/          (sessões e contadores)

O que aparece no terminal:
  * uma linha completa a cada N pacotes (padrão 25, meio segundo a 50 Hz)
  * uma linha sempre que um valor do OBD muda (ex.: ao mexer no emulador)
  * erros de formato sempre, e cada tipo de aviso no máximo uma vez por resumo
  * um resumo a cada X segundos (padrão 5) e outro quando o app desconecta
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from . import formatar
from .armazenamento import Armazenamento
from .ingestao import validar
from .monitor import MonitorSessao


def agora_ms() -> int:
    return time.time_ns() // 1_000_000


def _p(texto: str) -> None:
    print(texto, flush=True)


def criar_app(
    pasta_dados: Path | None = None,
    imprimir_cada: int | None = None,
    resumo_s: float | None = None,
) -> FastAPI:
    pasta = pasta_dados or Path(os.environ.get("FS_DADOS", Path(__file__).resolve().parent.parent / "dados"))
    cada = max(1, imprimir_cada or int(os.environ.get("FS_IMPRIMIR_CADA", "25")))
    intervalo_ms = int(1000 * (resumo_s or float(os.environ.get("FS_RESUMO_S", "5"))))

    app = FastAPI(title="Fuel Sentinel - backend de teste")
    app.state.armazenamento = Armazenamento(Path(pasta))
    app.state.sessoes: dict[str, MonitorSessao] = {}

    @app.get("/")
    def status() -> dict:
        t = agora_ms()
        return {
            "servidor": "Fuel Sentinel - backend de teste",
            "endpoint_app": "/ws/vehicle/{session_id}",
            "sessoes": [m.resumo_total(t) for m in app.state.sessoes.values()],
        }

    @app.websocket("/ws/vehicle/{session_id}")
    async def veiculo(ws: WebSocket, session_id: str) -> None:
        await ws.accept()
        arm: Armazenamento = app.state.armazenamento
        mon = app.state.sessoes.get(session_id)
        if mon is None:
            mon = MonitorSessao(session_id, agora_ms())
            app.state.sessoes[session_id] = mon
        mon.conexoes += 1
        cliente = f"{ws.client.host}:{ws.client.port}" if ws.client else "?"
        _p(f"\n>>> [{formatar.hora(agora_ms())}] conectou: {session_id} de {cliente} (conexão {mon.conexoes})")
        avisos_ja_mostrados: set[str] = set()

        try:
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    break
                texto = msg.get("text")
                if texto is None:
                    texto = (msg.get("bytes") or b"").decode("utf-8", errors="replace")
                t = agora_ms()
                arm.gravar_bruto(session_id, texto)

                try:
                    p = json.loads(texto)
                except json.JSONDecodeError as e:
                    mon.registrar(None, valido=False, agora_ms=t)
                    _p(f"[{formatar.hora(t)}] ERRO: mensagem não é JSON ({e.msg}): {texto[:120]!r}")
                    continue

                r = validar(p, session_id_url=session_id, agora_ms=t)
                reg = mon.registrar(p, valido=r.valido, agora_ms=t)
                if reg.sequence is not None:
                    await ws.send_text(json.dumps({"type": "ack", "sequence": reg.sequence}))

                for e in r.erros:
                    _p(f"[{formatar.hora(t)}] ERRO seq {reg.sequence}: {e}")
                for a in r.avisos:
                    chave = a.split(" ")[0]
                    if chave not in avisos_ja_mostrados:
                        avisos_ja_mostrados.add(chave)
                        _p(f"[{formatar.hora(t)}] aviso seq {reg.sequence}: {a}")
                if reg.perdidos_antes:
                    _p(f"[{formatar.hora(t)}] PERDA: faltaram {reg.perdidos_antes} pacote(s) antes do seq {reg.sequence}")
                if reg.fora_de_ordem:
                    _p(f"[{formatar.hora(t)}] fora de ordem: seq {reg.sequence} depois do {mon.ultimo_seq}")
                if reg.obd_mudou and isinstance(p, dict):
                    _p(formatar.linha_mudanca(reg.sequence, reg.obd_mudou, t))
                if isinstance(p, dict) and (mon.total == 1 or mon.total % cada == 0):
                    _p(formatar.linha_pacote(p, t))

                if t - mon.janela.inicio_ms >= intervalo_ms:
                    _p(formatar.linha_resumo(mon.fechar_janela(t)))
                    avisos_ja_mostrados.clear()
        except WebSocketDisconnect:
            pass
        finally:
            t = agora_ms()
            total = mon.resumo_total(t)
            arm.fechar(session_id)
            caminho = arm.gravar_resumo(session_id, total)
            _p(formatar.linha_total(total))
            _p(f"    dados brutos em {arm.brutos} | resumo em {caminho}\n")

    return app


app = criar_app()
