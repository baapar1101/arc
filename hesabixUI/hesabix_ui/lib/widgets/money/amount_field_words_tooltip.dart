import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/utils/amount_to_words.dart';

/// در دسکتاپ با hover و در موبایل با long-press، معادل نوشتاری مبلغ را نشان می‌دهد.
///
/// متن tooltip از طریق [OverlayEntry] به‌روز می‌شود تا [child] (معمولاً TextField)
/// با تغییر مقدار دوباره ساخته نشود و فوکوس از دست نرود.
///
/// مهم: این ویجت را داخل [Tooltip] متریال قرار ندهید؛ هر دو روی hover فعال می‌شوند
/// و روی هم می‌افتند. راهنمای فیلد را روی آیکون/Semantics یا hint فیلد بگذارید.
class AmountFieldWordsTooltip extends StatefulWidget {
  final Widget child;
  final TextEditingController controller;
  final String? currencyUnit;

  AmountFieldWordsTooltip({
    super.key,
    required this.child,
    required this.controller,
    this.currencyUnit,
  });

  @override
  State<AmountFieldWordsTooltip> createState() => _AmountFieldWordsTooltipState();
}

class _AmountFieldWordsTooltipState extends State<AmountFieldWordsTooltip> {
  final LayerLink _layerLink = LayerLink();
  final GlobalKey _targetKey = GlobalKey();
  OverlayEntry? _overlayEntry;
  bool _hovering = false;
  bool _longPressVisible = false;
  bool _wordsVisible = false;

  @override
  void initState() {
    super.initState();
    widget.controller.addListener(_onControllerChanged);
  }

  @override
  void didUpdateWidget(covariant AmountFieldWordsTooltip oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.controller != widget.controller) {
      oldWidget.controller.removeListener(_onControllerChanged);
      widget.controller.addListener(_onControllerChanged);
    }
    if (_overlayEntry != null) {
      _overlayEntry!.markNeedsBuild();
    }
  }

  @override
  void dispose() {
    widget.controller.removeListener(_onControllerChanged);
    _removeOverlay(updateState: false);
    super.dispose();
  }

  void _onControllerChanged() {
    _overlayEntry?.markNeedsBuild();
  }

  String? _currentMessage() {
    if (!mounted) return null;
    return amountFormattedInputToWords(
      widget.controller.text,
      l10n: appL10n(),
      locale: Localizations.localeOf(context),
      currencyUnit: (widget.currencyUnit ?? appL10n().taxCurrencyRial),
    );
  }

  void _removeOverlay({bool updateState = true}) {
    if (_overlayEntry == null && !_wordsVisible) return;
    _overlayEntry?.remove();
    _overlayEntry = null;
    if (_wordsVisible) {
      _wordsVisible = false;
      if (updateState && mounted) {
        setState(() {});
      }
    }
  }

  Widget _buildOverlay(BuildContext overlayContext) {
    final text = _currentMessage();
    if (text == null || text.isEmpty) {
      return const SizedBox.shrink();
    }

    final theme = Theme.of(overlayContext);
    final box = _targetKey.currentContext?.findRenderObject() as RenderBox?;
    final fieldWidth = (box != null && box.hasSize) ? box.size.width : 200.0;
    final screenHeight = MediaQuery.sizeOf(overlayContext).height;
    final maxWidth = fieldWidth.clamp(120.0, 260.0);
    final maxHeight = (screenHeight * 0.22).clamp(72.0, 140.0);

    // IgnorePointer: موس روی باکس حروف، hover فیلدهای مجاور را خراب نکند
    // و با Tooltip متریال روی هم نیفتد.
    return IgnorePointer(
      child: Stack(
        clipBehavior: Clip.none,
        children: [
          CompositedTransformFollower(
            link: _layerLink,
            showWhenUnlinked: false,
            targetAnchor: Alignment.bottomCenter,
            followerAnchor: Alignment.topCenter,
            offset: const Offset(0, 6),
            child: Material(
              color: Colors.transparent,
              child: ConstrainedBox(
                constraints: BoxConstraints(maxWidth: maxWidth, maxHeight: maxHeight),
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    color: theme.colorScheme.inverseSurface,
                    borderRadius: BorderRadius.circular(8),
                    boxShadow: [
                      BoxShadow(
                        color: theme.colorScheme.shadow.withValues(alpha: 0.18),
                        blurRadius: 8,
                        offset: const Offset(0, 2),
                      ),
                    ],
                  ),
                  child: SingleChildScrollView(
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                    child: Text(
                      text,
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: theme.colorScheme.onInverseSurface,
                        height: 1.35,
                      ),
                    ),
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  void _showOverlay() {
    final msg = _currentMessage();
    if (msg == null || msg.isEmpty) {
      _removeOverlay();
      return;
    }

    if (_overlayEntry != null) {
      _overlayEntry!.markNeedsBuild();
      return;
    }

    final overlay = Overlay.of(context, rootOverlay: true);

    _overlayEntry = OverlayEntry(
      builder: _buildOverlay,
    );
    overlay.insert(_overlayEntry!);
    if (!_wordsVisible) {
      _wordsVisible = true;
      if (mounted) setState(() {});
    }
  }

  void _handleHoverEnter(_) {
    _hovering = true;
    Future<void>.delayed(const Duration(milliseconds: 380), () {
      if (!mounted || !_hovering) return;
      _showOverlay();
    });
  }

  void _handleHoverExit(_) {
    _hovering = false;
    if (!_longPressVisible) {
      _removeOverlay();
    }
  }

  void _handleLongPressStart(LongPressStartDetails _) {
    _longPressVisible = true;
    _showOverlay();
  }

  void _handleLongPressEnd(LongPressEndDetails _) {
    _longPressVisible = false;
    if (!_hovering) {
      _removeOverlay();
    }
  }

  @override
  Widget build(BuildContext context) {
    return CompositedTransformTarget(
      link: _layerLink,
      child: KeyedSubtree(
        key: _targetKey,
        // هنگام نمایش معادل حروف، Tooltipهای متریالِ فرزند (مثل suffix IconButton)
        // را مخفی می‌کند تا دو حباب روی هم نیفتند.
        child: TooltipVisibility(
          visible: !_wordsVisible,
          child: MouseRegion(
            onEnter: _handleHoverEnter,
            onExit: _handleHoverExit,
            child: GestureDetector(
              behavior: HitTestBehavior.deferToChild,
              onLongPressStart: _handleLongPressStart,
              onLongPressEnd: _handleLongPressEnd,
              child: widget.child,
            ),
          ),
        ),
      ),
    );
  }
}
