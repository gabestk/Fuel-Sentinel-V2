// Ordem de leitura dos PIDs na coleta.
//
// Duas ideias para ler mais rápido:
//  * juntar PIDs num mesmo pedido (até 6 em CAN, ver tamanhosModo01): uma ida
//    e volta ao adaptador traz vários valores
//  * prioridade: com a telemetria ligada, os PIDs dela (velocidade, rotação,
//    borboleta, carga, temperatura e pedal) são lidos várias vezes por volta,
//    intercalados com os outros, em vez de uma vez só por volta
//
// Lógica pura, sem Bluetooth, para ser testada.

import 'obd_pids.dart';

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
