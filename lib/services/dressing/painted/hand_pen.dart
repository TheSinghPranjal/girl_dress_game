import 'dart:math' as math;
import 'dart:ui';

/// Hand-drawn drawing helpers: wobbly doubled pencil lines and soft hatching.
///
/// The wobble is seeded, so a shape always keeps the same imperfections.
class HandPen {
  HandPen(this.canvas);

  final Canvas canvas;

  Path wobbly(Path source, {double amplitude = .5, int seed = 0}) {
    if (amplitude <= 0) return source;
    final out = Path();
    final random = math.Random(seed);
    for (final metric in source.computeMetrics()) {
      final length = metric.length;
      if (length <= 0) continue;
      final phaseA = random.nextDouble() * math.pi * 2;
      final phaseB = random.nextDouble() * math.pi * 2;
      final steps = math.max(2, (length / 4).ceil());
      for (var i = 0; i <= steps; i++) {
        final distance = length * i / steps;
        final tangent = metric.getTangentForOffset(distance);
        if (tangent == null) continue;
        final normal = Offset(-tangent.vector.dy, tangent.vector.dx);
        final push = amplitude *
            (.7 * math.sin(distance * .05 + phaseA) +
                .3 * math.sin(distance * .14 + phaseB));
        final point = tangent.position + normal * push;
        if (i == 0) {
          out.moveTo(point.dx, point.dy);
        } else {
          out.lineTo(point.dx, point.dy);
        }
      }
      if (metric.isClosed) out.close();
    }
    return out;
  }

  Paint _line(Color color, double width) => Paint()
    ..style = PaintingStyle.stroke
    ..strokeCap = StrokeCap.round
    ..strokeJoin = StrokeJoin.round
    ..color = color
    ..strokeWidth = width;

  /// A confident pencil line plus a fainter second pass.
  void stroke(
    Path path,
    Color color, {
    double width = 1,
    double wobble = .4,
    int seed = 0,
  }) {
    final paint = _line(color, width);
    canvas.drawPath(wobbly(path, amplitude: wobble, seed: seed), paint);
    paint
      ..color = color.withValues(alpha: color.a * .35)
      ..strokeWidth = width * .55;
    canvas.drawPath(
      wobbly(path, amplitude: wobble * 1.4 + .15, seed: seed + 97),
      paint,
    );
  }

  void fill(Path path, Color color) {
    canvas.drawPath(path, Paint()..color = color);
  }

  /// Coloured-pencil shading: parallel strokes clipped to [area].
  void hatch(
    Path area,
    Color color, {
    double spacing = 3,
    double angle = -.9,
    double width = .7,
    int seed = 0,
  }) {
    final bounds = area.getBounds();
    if (bounds.isEmpty) return;
    canvas
      ..save()
      ..clipPath(area);
    final random = math.Random(seed);
    final paint = _line(color, width)..strokeCap = StrokeCap.butt;
    final direction = Offset(math.cos(angle), math.sin(angle));
    final normal = Offset(-direction.dy, direction.dx);
    final reach = bounds.size.longestSide * .75 + spacing;
    for (var k = -reach; k <= reach; k += spacing) {
      final base = bounds.center + normal * k;
      paint.color =
          color.withValues(alpha: color.a * (.55 + .45 * random.nextDouble()));
      canvas.drawLine(base - direction * reach, base + direction * reach, paint);
    }
    canvas.restore();
  }
}

/// Smooth line through [points] (Catmull-Rom), sampled [count] times.
List<Offset> smoothLine(List<Offset> points, int count) {
  final out = <Offset>[];
  final last = points.length - 1;
  for (var i = 0; i < count; i++) {
    final position = i / (count - 1) * last;
    final index = math.min(position.floor(), last - 1);
    final t = position - index;
    final p0 = points[math.max(index - 1, 0)];
    final p1 = points[index];
    final p2 = points[index + 1];
    final p3 = points[math.min(index + 2, last)];
    double blend(double a, double b, double c, double d) =>
        .5 *
        (2 * b +
            (c - a) * t +
            (2 * a - 5 * b + 4 * c - d) * t * t +
            (3 * b - a - 3 * c + d) * t * t * t);
    out.add(Offset(blend(p0.dx, p1.dx, p2.dx, p3.dx),
        blend(p0.dy, p1.dy, p2.dy, p3.dy)));
  }
  return out;
}

Path pathOf(List<Offset> points, {bool close = false}) {
  final path = Path()..moveTo(points.first.dx, points.first.dy);
  for (final point in points.skip(1)) {
    path.lineTo(point.dx, point.dy);
  }
  if (close) path.close();
  return path;
}
