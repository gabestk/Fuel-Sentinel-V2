// Testes da leitura de vários PIDs num pedido e da ordem de leitura.
// Rodar com:  flutter test test/agendador_pids_test.dart

import 'package:flutter_test/flutter_test.dart';
import 'package:obdapp/functions/agendador_pids.dart';
import 'package:obdapp/functions/obd_calculados.dart';
import 'package:obdapp/functions/obd_pids.dart';

void main() {
  group('Resposta a vários PIDs', () {
    test('uma linha, sem espaços (ATS0)', () {
      // 0C = 1AF8 (1726 rpm), 0D = 32 (50 km/h), 11 = 40
      final r = respostasVarios('410C1AF80D321140\r\r>', [0x0C, 0x0D, 0x11]);
      expect(r, {
        0x0C: [0x1A, 0xF8],
        0x0D: [0x32],
        0x11: [0x40],
      });
    });

    test('com espaços', () {
      final r = respostasVarios('41 0D 32 0C 1A F8\r', [0x0D, 0x0C]);
      expect(r[0x0D], [0x32]);
      expect(r[0x0C], [0x1A, 0xF8]);
    });

    test('vários quadros (mais de 7 bytes), com o enchimento no fim', () {
      const bruta = '00F\r'
          '0:410C1AF80D32\r'
          '1:11400433057B49\r'
          '2:3D000000000000\r\r>';
      final r = respostasVarios(bruta, [0x0C, 0x0D, 0x11, 0x04, 0x05, 0x49]);
      expect(r, {
        0x0C: [0x1A, 0xF8],
        0x0D: [0x32],
        0x11: [0x40],
        0x04: [0x33],
        0x05: [0x7B],
        0x49: [0x3D],
      });
    });

    test('usa só a mensagem da primeira ECU', () {
      const bruta = '00B\r0:410C1AF80D32\r1:11400000000000\r'
          '009\r0:410C00000D00\r1:00000000000000\r';
      final r = respostasVarios(bruta, [0x0C, 0x0D, 0x11]);
      expect(r[0x0D], [0x32]);
      expect(r[0x11], [0x40]);
    });

    test('ECU que só respondeu parte dos PIDs', () {
      final r = respostasVarios('410C1AF8\r', [0x0C, 0x0D]);
      expect(r.keys, [0x0C]);
    });

    test('sem dados ou resposta estranha devolve vazio', () {
      expect(respostasVarios('NO DATA\r', [0x0C, 0x0D]), isEmpty);
      expect(respostasVarios('?\r', [0x0C, 0x0D]), isEmpty);
      expect(respostasVarios('7F0112\r', [0x0C, 0x0D]), isEmpty);
    });

    test('interpreta com as mesmas fórmulas da leitura de um PID', () {
      final r = respostasVarios('410C1AF80D32\r', [0x0C, 0x0D]);
      final rpm = interpretarBytes(r[0x0C]!, definicaoDoPid(0x0C));
      final vel = interpretarBytes(r[0x0D]!, definicaoDoPid(0x0D));
      expect(rpm.valor, interpretar('410C1AF8', definicaoDoPid(0x0C)).valor);
      expect(vel.valor, interpretar('410D32', definicaoDoPid(0x0D)).valor);
    });

    test('comando do pedido', () {
      expect(comandoVarios([0x0C, 0x0D, 0x11]), '010C0D11');
    });
  });

  group('Ordem de leitura', () {
    List<int> pids(List<PidDef> l) => l.map((d) => d.pid).toList();
    final defs = [0x04, 0x05, 0x0C, 0x0D, 0x11, 0x49, 0x10, 0x0F, 0x01, 0x03]
        .map(definicaoDoPid)
        .toList();

    test('junta até 6 PIDs de tamanho conhecido e deixa os outros sozinhos', () {
      expect(agruparPedidos(defs).map(pids).toList(), [
        [0x04, 0x05, 0x0C, 0x0D, 0x11, 0x49],
        [0x01],
        [0x03],
        [0x10, 0x0F],
      ]);
    });

    test('sem juntar, um PID por pedido', () {
      final g = agruparPedidos(defs, juntar: false);
      expect(g.length, defs.length);
      expect(g.every((p) => p.length == 1), isTrue);
    });

    test('prioritários antes de cada bloco de 2 pedidos', () {
      final p = [
        [definicaoDoPid(0x0D)]
      ];
      final o = [0x01, 0x03, 0x06, 0x07, 0x08].map((x) => [definicaoDoPid(x)]).toList();
      final v = montarVolta(p, o).map((x) => x.first.pid).toList();
      expect(v, [0x0D, 0x01, 0x03, 0x0D, 0x06, 0x07, 0x0D, 0x08]);
    });

    test('prioridade cobre os PIDs do cálculo de combustível e consumo', () {
      const ids = {'inst_fe', 'total_fe', 'fuel_rate', 'trip_fuel', 'trip_fe', 'maf_calc', 'power'};
      final todos = List.generate(0x60, (i) => i + 1);
      for (final c in tabelaCalculados.where((c) => ids.contains(c.id))) {
        for (final alt in c.requer) {
          expect(pidsPrioritarios.containsAll(alt), isTrue, reason: '${c.id} precisa de $alt');
        }
        expect(c.pidsNecessarios(todos), isNotNull);
      }
      // todos podem ir juntos num pedido
      expect(pidsPrioritarios.every(podeJuntar), isTrue);
    });

    test('sem prioritários ou sem outros', () {
      final o = [
        [definicaoDoPid(0x01)]
      ];
      expect(montarVolta([], o).length, 1);
      expect(montarVolta(o, []).length, 1);
    });
  });
}
