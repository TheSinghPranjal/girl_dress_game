// Saves every code-painted layer as a PNG, for thumbnails and character previews.
//
// Run from the repository root: flutter test tool/painted_art/render_painted_test.dart
import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter_test/flutter_test.dart';
import 'package:girl_dress_game/services/dressing/painted/painted_art.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('render painted layers', () async {
    final out = Directory('tool/art_pipeline/.cache/painted')..createSync(recursive: true);
    for (final id in PaintedArt.ids) {
      final image = PaintedArt.render('${PaintedArt.scheme}$id')!;
      final bytes = await image.toByteData(format: ui.ImageByteFormat.png);
      File('${out.path}/${id.replaceAll('/', '_')}.png')
          .writeAsBytesSync(bytes!.buffer.asUint8List());
      image.dispose();
    }
  });
}
