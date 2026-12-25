import 'dart:math' as math;
import 'dart:ui';

import 'hand_pen.dart';

/// Eva's headband and earrings, painted entirely in code.
///
/// Points are in the space of her reference drawing (900 x 1620), which
/// [_toCanvas] places on the shared character canvas.
abstract final class EvaArt {
  static void _toCanvas(Canvas canvas) {
    canvas
      ..translate(_originX, _originY)
      ..scale(_scale);
  }

  static const _originX = 176.0;
  static const _originY = -32.0;
  static const _scale = .7467;

  // ---- Headband and earrings ------------------------------------------------

  static const _lilac = Color(0xFFCDB6F0);
  static const _lilacDeep = Color(0xFFA48AD8);
  static const _lilacLine = Color(0xFF5A4A82);

  static void paintHeadband(Canvas canvas) {
    canvas.save();
    _toCanvas(canvas);
    final pen = HandPen(canvas);
    final middle = smoothLine(const [
      Offset(304, 246),
      Offset(318, 182),
      Offset(368, 132),
      Offset(452, 112),
      Offset(532, 136),
      Offset(572, 186),
      Offset(582, 240),
    ], 80);
    final top = <Offset>[];
    final bottom = <Offset>[];
    for (var i = 0; i < middle.length; i++) {
      final t = i / (middle.length - 1);
      final before = middle[math.max(i - 1, 0)];
      final after = middle[math.min(i + 1, middle.length - 1)];
      final tangent = after - before;
      final normal = Offset(-tangent.dy, tangent.dx) / tangent.distance;
      final width = 4 + 7.5 * math.sin(t * math.pi);
      top.add(middle[i] + normal * width);
      bottom.add(middle[i] - normal * width);
    }
    final band = pathOf([...top, ...bottom.reversed], close: true);
    pen
      ..fill(band, _lilac)
      ..hatch(band, _lilacDeep.withValues(alpha: .55), spacing: 4, width: 1, seed: 81)
      ..stroke(band, _lilacLine, width: 1.6, wobble: .3, seed: 82);
    _bowLoop(pen, const [
      Offset(442, 112),
      Offset(404, 86),
      Offset(362, 50),
      Offset(366, 82),
      Offset(388, 112),
      Offset(440, 122),
    ], 83);
    _bowLoop(pen, const [
      Offset(470, 112),
      Offset(516, 80),
      Offset(566, 74),
      Offset(548, 116),
      Offset(516, 130),
      Offset(470, 124),
    ], 84);
    final knot = pathOf(smoothLine(const [
      Offset(442, 104),
      Offset(470, 102),
      Offset(476, 124),
      Offset(444, 128),
    ], 24), close: true);
    pen
      ..fill(knot, _lilacDeep)
      ..stroke(knot, _lilacLine, width: 1.5, wobble: .2, seed: 85);
    canvas.restore();
  }

  static void _bowLoop(HandPen pen, List<Offset> points, int seed) {
    final loop = pathOf(smoothLine(points, 50), close: true);
    pen
      ..fill(loop, _lilac)
      ..hatch(loop, _lilacDeep.withValues(alpha: .6), spacing: 4, angle: .7, width: 1, seed: seed)
      ..stroke(loop, _lilacLine, width: 1.6, wobble: .35, seed: seed + 1);
    final fold = pathOf(smoothLine([points[0], points[1], points[2]], 16));
    pen.stroke(fold, _lilacLine.withValues(alpha: .5), width: 1, wobble: .3, seed: seed + 2);
  }

  static const _heart = Color(0xFFF4A9BC);
  static const _heartDeep = Color(0xFFE27E98);
  static const _heartLine = Color(0xFF8C4557);
  static const _gold = Color(0xFFC89A4E);

  static void paintEarrings(Canvas canvas) {
    canvas.save();
    _toCanvas(canvas);
    final pen = HandPen(canvas);
    _earring(pen, const Offset(339, 438), 21);
    _earring(pen, const Offset(557, 425), 22);
    canvas.restore();
  }

  static void _earring(HandPen pen, Offset centre, int seed) {
    final hook = Path()
      ..moveTo(centre.dx, centre.dy - 40)
      ..quadraticBezierTo(centre.dx - 7, centre.dy - 30, centre.dx, centre.dy - 21);
    pen.stroke(hook, _gold, width: 2.2, wobble: 0, seed: seed);
    final x = centre.dx;
    final y = centre.dy;
    final heart = Path()
      ..moveTo(x, y + 24)
      ..cubicTo(x - 30, y + 2, x - 24, y - 24, x - 8, y - 22)
      ..cubicTo(x - 3, y - 22, x, y - 16, x, y - 12)
      ..cubicTo(x, y - 16, x + 3, y - 22, x + 8, y - 22)
      ..cubicTo(x + 24, y - 24, x + 30, y + 2, x, y + 24)
      ..close();
    pen
      ..fill(heart, _heart)
      ..hatch(heart, _heartDeep.withValues(alpha: .7), spacing: 3.4, width: .9, seed: seed + 1)
      ..stroke(heart, _heartLine, width: 1.6, wobble: .2, seed: seed + 2);
  }
}
