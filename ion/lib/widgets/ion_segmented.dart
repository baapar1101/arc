import 'package:ion/theme/ion_theme.dart';
import 'package:material_ui/material_ui.dart';

class IonSegment {
  const IonSegment({
    required this.label,
    required this.selected,
    required this.onPressed,
  });

  final String label;
  final bool selected;
  final VoidCallback onPressed;
}

/// تب گرد با حاشیهٔ داخلی، تا متن یکان از لبه بیرون نزند.
class IonSegmented extends StatelessWidget {
  const IonSegmented({required this.segments, super.key});

  final List<IonSegment> segments;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return DecoratedBox(
      decoration: BoxDecoration(
        color: scheme.surfaceContainerHighest,
        borderRadius: BorderRadius.circular(18),
      ),
      child: Padding(
        padding: const EdgeInsets.all(4),
        child: Row(
          children: [
            for (final segment in segments)
              Expanded(child: _SegmentButton(segment: segment)),
          ],
        ),
      ),
    );
  }
}

class _SegmentButton extends StatelessWidget {
  const _SegmentButton({required this.segment});

  final IonSegment segment;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Material(
      color: segment.selected ? ionRaised(scheme) : const Color(0x00000000),
      borderRadius: BorderRadius.circular(14),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: segment.onPressed,
        borderRadius: BorderRadius.circular(14),
        child: Padding(
          padding: EdgeInsets.symmetric(
            horizontal: MediaQuery.sizeOf(context).width < 400 ? 8 : 12,
            vertical: 12,
          ),
          child: Text(
            segment.label,
            textAlign: TextAlign.center,
            maxLines: 2,
            style: ionText(
              size: 15,
              weight: segment.selected ? FontWeight.w700 : FontWeight.w500,
              color: segment.selected
                  ? scheme.onSurface
                  : scheme.onSurfaceVariant,
              height: 1.8,
            ),
          ),
        ),
      ),
    );
  }
}
