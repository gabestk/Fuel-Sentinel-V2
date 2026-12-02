"""Testes da lógica pura: validação, monitor e textos (não precisam do FastAPI)."""

import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import formatar  # noqa: E402
from app.armazenamento import nome_seguro  # noqa: E402
from app.ingestao import validar  # noqa: E402
from app.monitor import MonitorSessao  # noqa: E402

AGORA = 1_794_950_000_500

# Exemplo da seção "Telemetria do gêmeo digital" do README do app.
PACOTE = {
    "session_id": "session_20261119_113700",
    "vehicle_id": "9BHBG51CAJP000000",
    "sequence": 1250,
    "gps": {"timestamp": 1794950000125, "latitude": -22.58912, "longitude": -43.28431,
            "altitude": 24.0, "speed": 15.2, "heading": 120.5,
            "horizontal_accuracy": 3.0, "speed_accuracy": 0.5},
    "imu": {"timestamp": 1794950000120,
            "accelerometer": {"x": 0.45, "y": 1.20, "z": 9.81},
            "gyroscope": {"x": 0.01, "y": 0.02, "z": 0.18}},
    "obd": {"timestamp": 1794950000115, "speed": 15.0, "rpm": 3200, "throttle_position": 35,
            "engine_load": 22.4, "coolant_temperature": 88, "accelerator_pedal_position": 24.3},
}


def p(**mudancas):
    d = copy.deepcopy(PACOTE)
    d.update(mudancas)
    return d


# ---------------------------------------------------------------- validação
def test_pacote_do_readme_e_valido_sem_avisos():
    r = validar(PACOTE, session_id_url="session_20261119_113700", agora_ms=AGORA)
    assert r.erros == [] and r.avisos == []


def test_blocos_null_sao_aceitos():
    r = validar(p(gps=None, imu=None, obd=None), agora_ms=AGORA)
    assert r.valido and r.avisos == []


def test_bloco_ausente_e_erro():
    d = p()
    del d["gps"]
    assert any("gps" in e for e in validar(d, agora_ms=AGORA).erros)


def test_sequence_invalido():
    for ruim in (0, -1, "1", 1.5, True, None):
        assert not validar(p(sequence=ruim), agora_ms=AGORA).valido


def test_tipo_errado_no_obd_e_erro():
    d = p()
    d["obd"]["rpm"] = "3200"
    assert any("obd.rpm" in e for e in validar(d, agora_ms=AGORA).erros)


def test_valor_fora_da_faixa_e_aviso():
    d = p()
    d["obd"]["speed"] = 80.0  # 288 km/h: acima do máximo do PID 0D (255 km/h)
    d["obd"]["throttle_position"] = 120
    r = validar(d, agora_ms=AGORA)
    assert r.valido
    assert any("obd.speed" in a for a in r.avisos)
    assert any("obd.throttle_position" in a for a in r.avisos)


def test_timestamp_estranho_e_aviso():
    d = p()
    d["gps"]["timestamp"] = 12345  # relógio errado ou segundos em vez de ms
    r = validar(d, agora_ms=AGORA)
    assert r.valido and any("gps.timestamp" in a for a in r.avisos)


def test_session_id_diferente_da_url_e_aviso():
    r = validar(PACOTE, session_id_url="outra", agora_ms=AGORA)
    assert any("session_id" in a for a in r.avisos)


def test_campo_obd_desconhecido_e_aviso():
    d = p()
    d["obd"]["maf"] = 3.2
    assert any("obd.maf" in a for a in validar(d, agora_ms=AGORA).avisos)


def test_nao_objeto():
    assert not validar([1, 2], agora_ms=AGORA).valido


# ---------------------------------------------------------------- monitor
def test_detecta_perdas_e_fora_de_ordem():
    m = MonitorSessao("s", AGORA)
    assert m.registrar(p(sequence=1), True, AGORA).perdidos_antes == 0
    assert m.registrar(p(sequence=2), True, AGORA).perdidos_antes == 0
    r = m.registrar(p(sequence=6), True, AGORA)
    assert r.perdidos_antes == 3 and m.perdidos == 3
    assert m.registrar(p(sequence=4), True, AGORA).fora_de_ordem
    assert m.fora_de_ordem == 1 and m.ultimo_seq == 6
    assert m.resumo_total(AGORA)["lacunas_recentes"] == [(3, 5)]


def test_primeiro_pacote_nao_conta_perda():
    m = MonitorSessao("s", AGORA)
    assert m.registrar(p(sequence=500), True, AGORA).perdidos_antes == 0  # reconexão no meio


def test_obd_mudou_e_leitura_nova():
    m = MonitorSessao("s", AGORA)
    m.registrar(p(sequence=1), True, AGORA)
    d = p(sequence=2)  # mesmo OBD (mesmo timestamp): nada novo
    r = m.registrar(d, True, AGORA)
    assert not r.obd_novo and r.obd_mudou == {}
    d = p(sequence=3)
    d["obd"]["timestamp"] += 200
    d["obd"]["rpm"] = 2500
    r = m.registrar(d, True, AGORA)
    assert r.obd_novo and r.obd_mudou == {"rpm": (3200, 2500)}


def test_resumo_da_janela():
    m = MonitorSessao("s", AGORA)
    for i in range(1, 51):
        d = p(sequence=i, gps=None if i % 2 else PACOTE["gps"])
        m.registrar(d, True, AGORA + i * 20)
    r = m.fechar_janela(AGORA + 1000)
    assert r["pacotes"] == 50 and abs(r["taxa_hz"] - 50) < 1e-9
    assert r["disponibilidade_pct"]["gps"] == 50 and r["disponibilidade_pct"]["obd"] == 100
    assert r["idade_mediana_ms"]["obd"] is not None
    assert m.janela.pacotes == 0  # começou outra janela


def test_invalido_conta():
    m = MonitorSessao("s", AGORA)
    m.registrar(None, False, AGORA)
    assert m.invalidos == 1 and m.total == 1


# ---------------------------------------------------------------- textos
def test_velocidade_aparece_em_kmh_e_ms():
    assert formatar.valor_obd("speed", 15.0) == "54.0 km/h (15.00 m/s)"


def test_linha_do_pacote_e_resumos_nao_quebram():
    t = AGORA
    assert "seq 1250" in formatar.linha_pacote(PACOTE, t)
    assert "OBD null" in formatar.linha_pacote(p(obd=None, gps=None, imu=None), t)
    m = MonitorSessao("s", t)
    m.registrar(PACOTE, True, t)
    assert "Hz" in formatar.linha_resumo(m.fechar_janela(t + 1000))
    assert "nenhuma" in formatar.linha_total(m.resumo_total(t + 1000))


def test_nome_seguro():
    assert nome_seguro("../../etc/passwd") == ".._.._etc_passwd"
    assert "/" not in nome_seguro("a/b\\c")
