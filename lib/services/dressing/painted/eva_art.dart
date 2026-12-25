import 'dart:math' as math;
import 'dart:ui';

import 'hand_pen.dart';

/// Eva's hair, headband and earrings, painted entirely in code.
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
  static const _sheetSteps = 46;
  static const _capSteps = 110;

  static const _line = Color(0xFF341B0C);
  static const _deep = Color(0xFF45240F);
  static const _mid = Color(0xFF7C4822);
  static const _warm = Color(0xFFA9692F);
  static const _light = Color(0xFFD09A5E);
  static const _blond = Color(0xFFEFD6B4);

  static void paintBackHair(Canvas canvas) {
    canvas.save();
    _toCanvas(canvas);
    final pen = HandPen(canvas);
    final mass = pathOf(
      smoothLine(_backMass, 260),
      close: true,
    );
    pen.fill(mass, _deep);
    for (final (i, lock) in _backLocks.indexed) {
      _flow(pen, lock, 400 + i * 10);
    }
    _flyaways(pen);
    canvas.restore();
  }

  static void paintFrontHair(Canvas canvas) {
    canvas.save();
    _toCanvas(canvas);
    final pen = HandPen(canvas);
    for (final (i, lock) in _shoulderLocks.indexed) {
      _flow(pen, lock, 500 + i * 10, children: 2);
    }
    _sheet(pen, smoothLine(_leftOuter, _capSteps), smoothLine(_leftInner, _capSteps), 601,
        waves: 1.15, bands: 22, strands: 18, drift: 0);
    _sheet(pen, smoothLine(_rightOuter, _capSteps), smoothLine(_rightInner, _capSteps), 602,
        waves: 1.15, bands: 22, strands: 18, drift: 0);
    for (final (i, lock) in _curtainEnds.indexed) {
      _flow(pen, lock, 650 + i * 10, children: 2);
    }
    for (final (i, streak) in _streaks.indexed) {
      _lock(pen, streak, 700 + i, lift: .62, outlined: false);
    }
    canvas.restore();
  }

  // ---- Hair primitives ------------------------------------------------------

  /// A guide line grown into several thin waving locks that curl at the tip.
  static void _flow(HandPen pen, _Lock guide, int seed, {int children = 3}) {
    final random = math.Random(seed);
    final centre = smoothLine(guide.points, _sheetSteps);
    final outward = guide.points.last.dx < 450 ? -1.0 : 1.0;
    final order = [for (var c = 0; c < children; c++) c]..shuffle(random);
    for (final c in order) {
      final side = children == 1 ? 0.0 : (c / (children - 1) - .5) * guide.width * .72;
      final amplitude = 8 + random.nextDouble() * 12;
      final cycles = guide.waves + random.nextDouble() * .9;
      final phase = random.nextDouble() * math.pi * 2;
      final reach = .92 + random.nextDouble() * .08;
      final curl = 28 + random.nextDouble() * 40;
      final line = <Offset>[];
      for (var i = 0; i < centre.length; i++) {
        final t = i / (centre.length - 1) * reach;
        final index = (t * (centre.length - 1)).floor();
        final before = centre[math.max(index - 1, 0)];
        final after = centre[math.min(index + 1, centre.length - 1)];
        final tangent = after - before;
        final normal = Offset(-tangent.dy, tangent.dx) / tangent.distance;
        final wave = amplitude * math.pow(t, .75) * math.sin(math.pi * 2 * cycles * t + phase);
        final tip = math.max(0, (t - .8) / .2);
        line.add(centre[index] +
            normal * (side + wave) +
            Offset(outward * curl * tip * tip, -curl * .45 * tip * tip * tip));
      }
      _lock(
        pen,
        _Lock(guide.width * .68, line, waves: guide.waves),
        seed + c + 1,
        presampled: true,
        lift: (random.nextDouble() - .5) * .16,
      );
    }
  }

  /// One lock around a centre line.
  static void _lock(HandPen pen, _Lock lock, int seed, {bool presampled = false, double lift = 0, bool outlined = true}) {
    final centre = presampled ? lock.points : smoothLine(lock.points, _sheetSteps);
    final left = <Offset>[];
    final right = <Offset>[];
    for (var i = 0; i < centre.length; i++) {
      final t = i / (centre.length - 1);
      final before = centre[math.max(i - 1, 0)];
      final after = centre[math.min(i + 1, centre.length - 1)];
      final tangent = after - before;
      final size = tangent.distance == 0 ? 1.0 : tangent.distance;
      final normal = Offset(-tangent.dy / size, tangent.dx / size);
      final width = lock.width *
          math.pow(math.sin(math.pi * math.min(t * 3 + .18, 1) / 2), .7) *
          (1 - math.pow(t, 3) * .95);
      left.add(centre[i] + normal * width / 2);
      right.add(centre[i] - normal * width / 2);
    }
    _sheet(pen, left, right, seed,
        waves: lock.waves, lift: lift, strands: 5, bands: 7, outlined: outlined);
  }

  /// Fine loose hairs around the outline.
  static void _flyaways(HandPen pen) {
    for (final (i, points) in _loose.indexed) {
      pen.stroke(pathOf(smoothLine(points, 28)), _deep.withValues(alpha: .75),
          width: 1.1, wobble: .4, seed: 800 + i);
    }
  }

  /// A sheet of hair between two edges: banded colour, strands and an outline.
  static void _sheet(HandPen pen, List<Offset> a, List<Offset> b, int seed,
      {double waves = 3, double lift = 0, int strands = 11, int bands = 12, bool outlined = true, double drift = 1.4}) {
    final random = math.Random(seed);
    final outline = pathOf([...a, ...b.reversed], close: true);
    pen.fill(outline, _mid);
    final bandTone = [for (var i = 0; i < bands; i++) random.nextDouble()];
    final phase = random.nextDouble() * math.pi * 2;
    Offset at(int i, double f) => a[i] + (b[i] - a[i]) * f;
    for (var band = 0; band < bands; band++) {
      final f0 = band / bands;
      final f1 = (band + 1) / bands;
      for (var i = 0; i < a.length - 1; i++) {
        final t = i / (a.length - 1);
        // Light catches the crest of each wave, and shadow sits in the troughs.
        final crest = math.sin(t * math.pi * 2 * waves + phase + f0 * drift);
        final edge = (f0 + f1 - 1).abs();
        final tone = .42 +
            lift +
            .34 * crest +
            (bandTone[band] - .5) * (drift == 0 ? .1 : .16) -
            edge * .42 -
            (1 - t / .14).clamp(0.0, 1.0) * .14;
        final segment = Path()
          ..moveTo(at(i, f0).dx, at(i, f0).dy)
          ..lineTo(at(i + 1, f0).dx, at(i + 1, f0).dy)
          ..lineTo(at(i + 1, f1).dx, at(i + 1, f1).dy)
          ..lineTo(at(i, f1).dx, at(i, f1).dy)
          ..close();
        pen.canvas.drawPath(
          segment,
          Paint()
            ..color = _tone(tone)
            ..style = PaintingStyle.fill,
        );
      }
    }
    // Fine pencil strands following the flow.
    for (var s = 0; s < strands; s++) {
      final f = (s + .5 + (random.nextDouble() - .5) * .6) / strands;
      final start = (random.nextDouble() * 6).floor();
      final end = a.length - (random.nextDouble() * 8).floor();
      final strand = [for (var i = start; i < end; i++) at(i, f)];
      final dark = s.isEven;
      pen.stroke(
        pathOf(strand),
        (dark ? _line : _light).withValues(alpha: dark ? .55 : .5),
        width: dark ? 1.1 : .9,
        wobble: .5,
        seed: seed + s,
      );
    }
    if (!outlined) return;
    pen
      ..stroke(pathOf(a), _line, width: 1.3, wobble: .35, seed: seed + 40)
      ..stroke(pathOf(b), _line, width: 1.3, wobble: .35, seed: seed + 41);
  }

  static Color _tone(double value) {
    final v = value.clamp(0.0, 1.25);
    if (v > 1) return Color.lerp(_light, _blond, (v - 1) / .25)!;
    if (v < .4) return Color.lerp(_deep, _mid, v / .4)!;
    if (v < .75) return Color.lerp(_mid, _warm, (v - .4) / .35)!;
    return Color.lerp(_warm, _light, (v - .75) / .25)!;
  }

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

  // ---- Shapes traced from the reference --------------------------------------

  static const _backMass = <Offset>[
    Offset(455, 104), Offset(380, 116), Offset(330, 155), Offset(296, 210),
    Offset(276, 268), Offset(250, 320), Offset(232, 380), Offset(212, 450),
    Offset(205, 540), Offset(195, 640), Offset(205, 740), Offset(235, 840),
    Offset(285, 935), Offset(450, 890), Offset(610, 935), Offset(660, 850),
    Offset(690, 750), Offset(695, 640), Offset(690, 540), Offset(672, 440),
    Offset(650, 360), Offset(628, 285), Offset(600, 225), Offset(575, 165),
    Offset(530, 122), Offset(455, 104),
  ];

  static const _backLocks = <_Lock>[
    _Lock(60, [Offset(325, 235), Offset(262, 335), Offset(192, 440), Offset(178, 522), Offset(122, 640), Offset(140, 702), Offset(106, 788)]),
    _Lock(66, [Offset(325, 270), Offset(250, 400), Offset(216, 500), Offset(156, 592), Offset(142, 682), Offset(168, 762), Offset(136, 830)]),
    _Lock(66, [Offset(330, 300), Offset(275, 420), Offset(246, 520), Offset(192, 622), Offset(182, 722), Offset(208, 802), Offset(186, 892)]),
    _Lock(60, [Offset(340, 340), Offset(300, 450), Offset(280, 540), Offset(242, 642), Offset(242, 742), Offset(264, 832), Offset(248, 918)]),
    _Lock(52, [Offset(345, 380), Offset(320, 470), Offset(302, 580), Offset(286, 692), Offset(302, 792), Offset(290, 882), Offset(306, 968)]),
    _Lock(60, [Offset(588, 232), Offset(660, 342), Offset(692, 470), Offset(732, 545), Offset(774, 642), Offset(752, 720), Offset(796, 782)]),
    _Lock(66, [Offset(585, 270), Offset(650, 400), Offset(690, 510), Offset(712, 600), Offset(748, 688), Offset(722, 772), Offset(770, 836)]),
    _Lock(66, [Offset(580, 300), Offset(636, 430), Offset(660, 530), Offset(676, 628), Offset(704, 720), Offset(684, 806), Offset(722, 902)]),
    _Lock(60, [Offset(572, 340), Offset(610, 450), Offset(628, 548), Offset(640, 650), Offset(660, 748), Offset(640, 838), Offset(664, 925)]),
    _Lock(52, [Offset(566, 380), Offset(590, 472), Offset(600, 584), Offset(612, 694), Offset(602, 796), Offset(620, 884), Offset(604, 966)]),
  ];

  /// Locks that fall forward over the shoulders.
  static const _shoulderLocks = <_Lock>[
    _Lock(44, [Offset(340, 395), Offset(296, 470), Offset(260, 556), Offset(292, 640), Offset(340, 722), Offset(300, 806), Offset(322, 880)], waves: 2.6),
    _Lock(30, [Offset(590, 410), Offset(632, 500), Offset(650, 590), Offset(618, 668)], waves: 2),
  ];

  /// Waves that carry the front sections on past the cheeks.
  static const _curtainEnds = <_Lock>[
    _Lock(58, [Offset(286, 395), Offset(226, 462), Offset(190, 540), Offset(150, 620)], waves: 2),
    _Lock(46, [Offset(316, 410), Offset(268, 482), Offset(236, 560), Offset(214, 640)], waves: 2),
    _Lock(58, [Offset(630, 395), Offset(684, 462), Offset(716, 540), Offset(748, 620)], waves: 2),
    _Lock(46, [Offset(600, 410), Offset(644, 482), Offset(672, 560), Offset(690, 640)], waves: 2),
  ];

  /// Lighter streaks, where the sun catches her hair.
  static const _streaks = <_Lock>[
    _Lock(46, [Offset(606, 368), Offset(640, 420), Offset(626, 470), Offset(604, 500)], waves: .9),
    _Lock(40, [Offset(190, 612), Offset(164, 668), Offset(190, 716), Offset(176, 760)], waves: .9),
  ];

  static const _loose = <List<Offset>>[
    [Offset(290, 300), Offset(246, 332), Offset(222, 392), Offset(190, 412)],
    [Offset(210, 470), Offset(160, 500), Offset(134, 560), Offset(150, 590)],
    [Offset(140, 640), Offset(96, 690), Offset(104, 742), Offset(86, 772)],
    [Offset(160, 780), Offset(122, 826), Offset(138, 870), Offset(120, 880)],
    [Offset(620, 280), Offset(668, 330), Offset(700, 400), Offset(726, 420)],
    [Offset(700, 500), Offset(750, 540), Offset(776, 600), Offset(758, 626)],
    [Offset(770, 660), Offset(806, 712), Offset(798, 768), Offset(816, 796)],
    [Offset(740, 790), Offset(780, 830), Offset(764, 876), Offset(786, 892)],
  ];

  static const _leftOuter = <Offset>[
    Offset(455, 103), Offset(380, 112), Offset(318, 160), Offset(282, 230),
    Offset(262, 310), Offset(228, 378), Offset(192, 442), Offset(176, 522),
  ];
  static const _leftInner = <Offset>[
    Offset(452, 198), Offset(412, 222), Offset(384, 256), Offset(350, 318),
    Offset(330, 392), Offset(270, 442), Offset(216, 492), Offset(176, 522),
  ];
  static const _rightOuter = <Offset>[
    Offset(455, 103), Offset(530, 112), Offset(582, 160), Offset(612, 226),
    Offset(652, 310), Offset(684, 382), Offset(704, 446), Offset(722, 522),
  ];
  static const _rightInner = <Offset>[
    Offset(452, 198), Offset(492, 222), Offset(520, 256), Offset(554, 318),
    Offset(578, 392), Offset(612, 442), Offset(644, 502), Offset(722, 522),
  ];
}

class _Lock {
  const _Lock(this.width, this.points, {this.waves = 3});

  final double width;
  final List<Offset> points;
  final double waves;
}
