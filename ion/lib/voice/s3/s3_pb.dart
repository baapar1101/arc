import 'dart:convert';
import 'dart:typed_data';

/// Minimal protobuf wire-format writer/reader for speech.s3 messages.
class S3Pb {
  static Uint8List varint(int v) {
    var x = v;
    final out = BytesBuilder(copy: false);
    while (true) {
      if (x & ~0x7F == 0) {
        out.addByte(x);
        return out.takeBytes();
      }
      out.addByte((x & 0x7F) | 0x80);
      x >>= 7;
    }
  }

  static Uint8List tag(int field, int wireType) =>
      varint((field << 3) | wireType);

  static Uint8List intField(int field, int v) =>
      concat(tag(field, 0), varint(v));

  static Uint8List boolField(int field, bool v) => intField(field, v ? 1 : 0);

  static Uint8List bytesField(int field, List<int> b) =>
      concat(concat(tag(field, 2), varint(b.length)), b);

  static Uint8List str(int field, String s) =>
      bytesField(field, utf8.encode(s));

  static Uint8List msg(int field, List<int> b) => bytesField(field, b);

  static Uint8List f32(int field, double v) {
    final data = ByteData(4)..setFloat32(0, v, Endian.little);
    return concat(tag(field, 5), data.buffer.asUint8List());
  }

  static Uint8List concat(List<int> a, List<int> b) {
    final out = Uint8List(a.length + b.length);
    out.setAll(0, a);
    out.setAll(a.length, b);
    return out;
  }

  static Uint8List join(Iterable<List<int>> parts) {
    final builder = BytesBuilder(copy: false);
    for (final part in parts) {
      builder.add(part);
    }
    return builder.takeBytes();
  }

  static List<S3Field>? decode(List<int> buf) {
    final out = <S3Field>[];
    var i = 0;
    try {
      while (i < buf.length) {
        final kr = readVarint(buf, i);
        if (kr == null) return null;
        final key = kr.$1;
        i = kr.$2;
        final num = key >> 3;
        final wt = key & 7;
        if (num == 0) return null;
        switch (wt) {
          case 0:
            final r = readVarint(buf, i);
            if (r == null) return null;
            i = r.$2;
            out.add(S3Field(num, wt, r.$1));
          case 1:
            if (i + 8 > buf.length) return null;
            out.add(S3Field(num, wt, buf.sublist(i, i + 8)));
            i += 8;
          case 2:
            final l = readVarint(buf, i);
            if (l == null) return null;
            i = l.$2;
            final len = l.$1;
            if (len < 0 || i + len > buf.length) return null;
            out.add(S3Field(num, wt, buf.sublist(i, i + len)));
            i += len;
          case 5:
            if (i + 4 > buf.length) return null;
            out.add(S3Field(num, wt, buf.sublist(i, i + 4)));
            i += 4;
          default:
            return null;
        }
      }
    } catch (_) {
      return null;
    }
    return i == buf.length ? out : null;
  }

  static List<Uint8List> fields(List<int> buf, int field) {
    final decoded = decode(buf);
    if (decoded == null) return const [];
    return [
      for (final f in decoded)
        if (f.num == field && f.wt == 2) Uint8List.fromList(f.value as List<int>),
    ];
  }

  static Uint8List? first(List<int> buf, int field) {
    final all = fields(buf, field);
    return all.isEmpty ? null : all.first;
  }

  static int? firstVarint(List<int> buf, int field) {
    final decoded = decode(buf);
    if (decoded == null) return null;
    for (final f in decoded) {
      if (f.num == field && f.wt == 0) return f.value as int;
    }
    return null;
  }

  static (int, int)? readVarint(List<int> buf, int start) {
    var v = 0;
    var shift = 0;
    var i = start;
    while (true) {
      if (i >= buf.length || shift > 63) return null;
      final b = buf[i] & 0xFF;
      i++;
      v |= (b & 0x7F) << shift;
      if (b & 0x80 == 0) return (v, i);
      shift += 7;
    }
  }
}

class S3Field {
  const S3Field(this.num, this.wt, this.value);
  final int num;
  final int wt;
  final Object value;
}
