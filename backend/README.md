# Backend de teste do Fuel Sentinel

Servidor em Python + [FastAPI](https://fastapi.tiangolo.com/) que recebe a telemetria do app por
WebSocket (seção 4 da especificação do projeto AIDA), responde o `ack` de cada pacote e mostra no
terminal tudo o que está chegando. Serve para conferir o app com o carro ou com o emulador
Freematics na bancada, antes do backend do gêmeo digital.

## O que ele faz

- **Recebe** os pacotes em `ws://<ip do PC>:8000/ws/vehicle/{session_id}` e responde
  `{"type": "ack", "sequence": n}`, que o app usa para mostrar a latência
- **Valida** cada pacote (`app/ingestao.py`):
  - **erro**: falta um campo ou o tipo está errado (ex.: `rpm` como texto)
  - **aviso**: o valor está fora da faixa que o PID consegue representar (SAE J1979, modo 01),
    ou o timestamp está estranho (relógio do celular errado)
- **Monitora** a sessão (`app/monitor.py`): pacotes perdidos pela sequência, fora de ordem, taxa
  em Hz, com que frequência o OBD traz leitura nova, quanto tempo cada fonte fica disponível e a
  idade de cada leitura
- **Grava** cada mensagem exatamente como chegou em `dados/brutos/<session_id>.jsonl` e, ao
  desconectar, o resumo em `dados/processados/<session_id>_resumo.json`

A idade de uma leitura é o horário em que o pacote chegou ao PC menos o timestamp que o celular
gravou. Como os relógios dos dois não são o mesmo, ela inclui essa diferença: serve para comparar
as fontes e ver se o atraso cresce, não como valor absoluto. Para o atraso real, use a latência
que o app mostra (ida e volta, medida pelo `ack`).

## Instalar (uma vez)

Precisa do Python 3.10 ou mais novo. No PowerShell, dentro da pasta `backend`:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Rodar

```powershell
.venv\Scripts\activate
python rodar.py
```

Ele mostra o endereço para colocar no app, por exemplo `ws://192.168.0.15:8000`.

| Opção | O que faz |
|---|---|
| `--cada 1` | imprime a linha completa de todos os pacotes (padrão: a cada 25, meio segundo a 50 Hz) |
| `--resumo 2` | resumo a cada 2 s (padrão: 5 s) |
| `--porta 8001` | outra porta |

Na primeira vez o Windows pergunta se libera o Python no firewall: marque **redes privadas**. O
celular e o PC precisam estar na mesma rede Wi-Fi (rede de visitante costuma isolar os aparelhos).

## Testar com o emulador Freematics

1. Ligue o emulador no PC pelo USB, abra a interface dele e ligue o adaptador ELM327 na porta
   OBD-II do emulador.
2. Rode `python rodar.py` e anote o endereço.
3. No app, pareie com o ELM327, ligue a telemetria no Scanner, ative *Enviar telemetria por
   WebSocket*, coloque o endereço em *Servidor* e comece a coleta.
4. Mexa na velocidade, rotação, borboleta, carga ou temperatura no emulador e veja a linha
   `OBD mudou` aparecer no terminal com o valor novo.

### O que aparece no terminal

```
>>> [09:30:01.120] conectou: session_20261202_093000 de 192.168.0.23:51522 (conexão 1)
[09:30:01.140] seq 1 | OBD vel 60.0 km/h (16.67 m/s), rot 2400 rpm, borb 35.0 %, carga 22.4 %, temp 88 °C, pedal 24.3 % | GPS -22.58912, -43.28431 ±3.0 m, 0.10 m/s | IMU |a| 9.81 m/s², |ω| 0.012 rad/s
[09:30:03.402] seq 114 OBD mudou: vel 60.0 km/h (16.67 m/s) → 80.0 km/h (22.22 m/s); rot 2400 rpm → 3100 rpm
=== session_20261202_093000 | 5.0 s | 250 pacotes (50.0 Hz) | perdidos 0 | fora de ordem 0 | inválidos 0
    disponível: GPS 100%  IMU 100%  OBD 100% | OBD atualiza a 4.6 Hz | idade mediana: OBD 180 ms, GPS 950 ms, IMU 15 ms (inclui a diferença de relógio celular x PC)
```

(Os números acima são só para mostrar o formato.)

O que conferir:

- **km/h igual ao do emulador**: o app manda m/s e o servidor converte de volta (× 3,6). Valor
  diferente indica erro na conversão ou no PID.
- **taxa perto da escolhida no app** (10, 25, 50 ou 100 Hz) e **perdidos = 0** com o Wi-Fi bom
- **OBD atualiza a X Hz**: quantas leituras novas do OBD chegam por segundo. Depende de quantos
  PIDs o app lê em sequência e da *Leitura rápida*. Os pacotes saem a 50 Hz, mas o bloco `obd`
  repete a última leitura até chegar outra
- **disponível**: GPS abaixo de 100% em ambiente fechado é normal (bloco `null` sem sinal)
- **ERRO** ou **aviso** no terminal: indica o campo e o problema

Para ver tudo o que chegou, abra `http://<ip do PC>:8000/` no navegador (status das sessões) ou o
`.jsonl` em `dados/brutos/`.

## Testar sem celular

Com o servidor rodando, em outro terminal:

```powershell
python cliente_simulado.py                # 50 Hz por 10 s
python cliente_simulado.py --perder 100   # pula o seq 100, o servidor deve acusar a perda
```

Os valores do cliente simulado são inventados, só para exercitar o servidor.

## Testes

```powershell
python -m pytest -v
```

O CI do repositório (`.github/workflows/testes.yml`, job `backend`) roda os mesmos testes a cada push.

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `app/main.py` | servidor FastAPI e o endpoint `/ws/vehicle/{session_id}` |
| `app/ingestao.py` | validação dos pacotes |
| `app/monitor.py` | sequência, perdas, taxa, disponibilidade e idade das leituras |
| `app/armazenamento.py` | dados brutos e resumos em `dados/` |
| `app/formatar.py` | as linhas impressas no terminal |
| `rodar.py` | inicia o servidor e mostra o endereço para o app |
| `cliente_simulado.py` | imita o app, para testar sem celular |
| `tests/` | testes com pytest |

Ainda não existe o endpoint do simulador (`/ws/simulator/{session_id}`) nem o processamento da
seção 5 (mudança de referencial, sincronização e fusão).
