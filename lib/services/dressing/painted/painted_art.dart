import 'dart:ui' as ui;

import 'eva_art.dart';

/// Character layers drawn by code instead of loaded from a file.
///
/// Such a layer's asset path starts with [scheme], for example
/// `painted://eva_waves/front`, and always covers the whole canvas.
abstract final class PaintedArt {
  static const scheme = 'painted://';
  static const canvasWidth = 1024;
  static const canvasHeight = 2048;

  static const _painters = <String, void Function(ui.Canvas)>{
    'eva_waves/back': EvaArt.paintBackHair,
    'eva_waves/front': EvaArt.paintFrontHair,
    'headband_lilac': EvaArt.paintHeadband,
    'earrings_heart': EvaArt.paintEarrings,
  };

  static Iterable<String> get ids => _painters.keys;

  static bool handles(String path) => path.startsWith(scheme);

  /// Draws the layer once, as a full-canvas image. Null for an unknown id.
  static ui.Image? render(String path) {
    final painter = _painters[path.substring(scheme.length)];
    if (painter == null) return null;
    final recorder = ui.PictureRecorder();
    painter(ui.Canvas(recorder));
    final picture = recorder.endRecording();
    final image = picture.toImageSync(canvasWidth, canvasHeight);
    picture.dispose();
    return image;
  }
}
