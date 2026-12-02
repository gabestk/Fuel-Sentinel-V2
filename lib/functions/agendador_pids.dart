// Ordem de leitura dos PIDs na coleta.
//
// Duas ideias para ler mais rápido:
//  * juntar PIDs num mesmo pedido (até 6 em CAN, ver tamanhosModo01): uma ida
//    e volta ao adaptador traz vários valores
//  * prioridade: os PIDs da eficiência energética ([pidsPrioritarios]) são
//    lidos várias vezes por volta, intercalados com os outros, em vez de uma
//    vez só por volta
//
// Lógica pura, sem Bluetooth, para ser testada.

import 'obd_calculados.dart';
import 'obd_pids.dart';

/// PIDs lidos com prioridade em toda coleta: os que entram no cálculo do
/// combustível e do consumo (vazão de combustível, consumo instantâneo e médio,
/// MAF calculado, potência), mais os da dinâmica do veículo.
///  * velocidade (0D) e rotação (0C)
///  * MAF (10), ou, sem ele, MAP (0B) e temperatura do ar admitido (0F), de onde
///    o app calcula o MAF
///  * borboleta (11), carga (04) e pedal (49): o que o motorista pede
///  * consumo de combustível do motor (5E), nos veículos que informam
/// Só entram os que o veículo suporta e que estão sendo lidos.
const pidsPrioritarios = <int>{
  pidVel, pidRpm, pidMaf, pidMap, pidIat, //
  0x11, 0x04, 0x49, 0x5E,
};

/// Agrupa os PIDs em pedidos. Os que estão em [tamanhosModo01] vão juntos, até
/// [maxPidsPorPedido] por pedido. Os outros vão um por pedido. Com [juntar]
/// desligado, todos vão um por pedido.
List<List<PidDef>> agruparPedidos(List<PidDef> defs, {bool juntar = true}) {
  final pedidos = <List<PidDef>>[];
  final grupo = <PidDef>[];
  for (final d in defs) {
    if (juntar && podeJuntar(d.pid)) {
      grupo.add(d);
      if (grupo.length == maxPidsPorPedido) {
        pedidos.add(List.of(grupo));
        grupo.clear();
      }
    } else {
      pedidos.add([d]);
    }
  }
  if (grupo.isNotEmpty) pedidos.add(List.of(grupo));
  return pedidos;
}

/// Uma volta de leitura: os pedidos de [outros], com os de [prioritarios]
/// repetidos antes de cada bloco de [intervalo] pedidos. Sem prioritários,
/// devolve só [outros]. Sem outros, devolve só os prioritários.
List<List<PidDef>> montarVolta(
  List<List<PidDef>> prioritarios,
  List<List<PidDef>> outros, {
  int intervalo = 2,
}) {
  if (prioritarios.isEmpty) return List.of(outros);
  if (outros.isEmpty) return List.of(prioritarios);
  final volta = <List<PidDef>>[];
  for (var i = 0; i < outros.length; i++) {
    if (i % intervalo == 0) volta.addAll(prioritarios);
    volta.add(outros[i]);
  }
  return volta;
}
