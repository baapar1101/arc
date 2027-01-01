import 'dart:async';
import 'dart:math' as math;
import 'dart:ui' show lerpDouble;

import 'package:material_ui/material_ui.dart';

import 'ai_pet_sprites.dart';
import 'ai_pet_status.dart';

class AiPetCharacter extends StatefulWidget {
  final AiPetStatus status;
  final double size;
  final bool reducedMotion;
  final bool mini;
  final bool allowSleep;

  const AiPetCharacter({
    super.key,
    required this.status,
    required this.size,
    this.reducedMotion = false,
    this.mini = false,
    this.allowSleep = true,
  });

  @override
  State<AiPetCharacter> createState() => _AiPetCharacterState();
}

class _AiPetCharacterState extends State<AiPetCharacter>
    with TickerProviderStateMixin {
  static const _crossfade = Duration(milliseconds: 180);

  late final AnimationController _hold;
  late final AnimationController _loop;
  late final AnimationController _fade;
  int _index = 0;
  int _fadeGen = 0;
  bool _sleepy = false;
  Timer? _sleepTimer;
  String _shown = AiPetSprites.wave;
  String _incoming = AiPetSprites.wave;

  List<AiPetClip> get _clips =>
      AiPetSprites.clipsFor(widget.status, sleepy: _sleepy);

  AiPetClip get _clip => _clips[_index % _clips.length];

  bool get _shouldAnimate => !widget.reducedMotion && !widget.mini;

  @override
  void initState() {
    super.initState();
    _shown = AiPetSprites.stillFor(widget.status);
    _incoming = _shown;
    _hold = AnimationController(vsync: this);
    _loop = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 2200),
    );
    _fade = AnimationController(vsync: this, duration: _crossfade);
    _hold.addStatusListener(_onHoldDone);
    if (_shouldAnimate) {
      _armHold();
      _loop.repeat();
    }
    _armSleepTimer();
  }

  void _armSleepTimer() {
    _sleepTimer?.cancel();
    final canSleep = widget.allowSleep &&
        widget.status == AiPetStatus.idle &&
        _shouldAnimate;
    if (!canSleep) {
      if (_sleepy) {
        _sleepy = false;
        _index = 0;
      }
      return;
    }
    _sleepTimer = Timer(AiPetSprites.idleSleepAfter, () {
      if (!mounted || widget.status != AiPetStatus.idle || !widget.allowSleep) {
        return;
      }
      setState(() {
        _sleepy = true;
        _index = 0;
      });
      _crossfadeTo(AiPetSprites.stillFor(widget.status, sleepy: true));
    });
  }

  void _armHold() {
    _hold
      ..duration = _clip.hold
      ..forward(from: 0);
  }

  void _finishFade() {
    if (!mounted) return;
    setState(() => _shown = _incoming);
    _fade.value = 0;
    if (_shouldAnimate) _armHold();
  }

  void _crossfadeTo(String asset) {
    if (asset == _shown) {
      if (_shouldAnimate) _armHold();
      return;
    }
    final gen = ++_fadeGen;
    setState(() => _incoming = asset);
    _fade.forward(from: 0).whenComplete(() {
      if (!mounted || gen != _fadeGen) return;
      _finishFade();
    });
  }

  void _onHoldDone(AnimationStatus status) {
    if (status != AnimationStatus.completed || !mounted || !_shouldAnimate) {
      return;
    }
    if (_fade.isAnimating) return;
    if (_clips.length < 2) {
      _armHold();
      return;
    }
    final next = (_index + 1) % _clips.length;
    final nextAsset = _clips[next].asset;
    _index = next;
    _crossfadeTo(nextAsset);
  }

  @override
  void didUpdateWidget(covariant AiPetCharacter oldWidget) {
    super.didUpdateWidget(oldWidget);
    final statusChanged = oldWidget.status != widget.status;
    final sleepChanged = oldWidget.allowSleep != widget.allowSleep;
    if (statusChanged) {
      _sleepy = false;
      _index = 0;
      _crossfadeTo(AiPetSprites.stillFor(widget.status));
    }
    if (statusChanged || sleepChanged) {
      _armSleepTimer();
    }
    if (_shouldAnimate) {
      if (!_loop.isAnimating) _loop.repeat();
      if (!_hold.isAnimating && !_fade.isAnimating) _armHold();
    } else {
      _hold.stop();
      _loop.stop();
      _sleepTimer?.cancel();
      _index = 0;
      _sleepy = false;
      _shown = AiPetSprites.stillFor(widget.status);
      _incoming = _shown;
    }
  }

  @override
  void dispose() {
    _sleepTimer?.cancel();
    _fadeGen++;
    _hold.dispose();
    _loop.dispose();
    _fade.dispose();
    super.dispose();
  }

  Widget _frame(String asset) {
    return Image.asset(
      asset,
      width: widget.size,
      height: widget.size,
      fit: BoxFit.contain,
      filterQuality: FilterQuality.none,
      isAntiAlias: false,
      gaplessPlayback: true,
      errorBuilder: (context, error, stack) {
        return Icon(
          Icons.pets_rounded,
          size: widget.size * 0.72,
          color: Theme.of(context).colorScheme.primary,
        );
      },
    );
  }

  double _px(double value) => value.roundToDouble();

  Widget _withMotion(Widget child, double t) {
    final motion = _shouldAnimate ? _clip.motion : AiPetMotion.still;
    switch (motion) {
      case AiPetMotion.breathe:
        return Transform.translate(
          offset: Offset(0, _px(math.sin(t * math.pi * 2))),
          child: child,
        );
      case AiPetMotion.bob:
        return Transform.translate(
          offset: Offset(0, _px(-2 * math.sin(t * math.pi * 2))),
          child: child,
        );
      case AiPetMotion.nod:
        final y = -2.0 * math.pow(math.sin(t * math.pi * 2), 2).toDouble();
        return Transform.translate(offset: Offset(0, _px(y)), child: child);
      case AiPetMotion.bounce:
        final y = -2.0 * math.sin(_hold.value * math.pi);
        return Transform.translate(offset: Offset(0, _px(y)), child: child);
      case AiPetMotion.shake:
        return Transform.translate(
          offset: Offset(_px(2 * math.sin(t * math.pi * 8)), 0),
          child: child,
        );
      case AiPetMotion.still:
        return child;
    }
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: Listenable.merge([_loop, _hold, _fade]),
      builder: (context, _) {
        final fade = Curves.easeInOut.transform(_fade.value);
        return _withMotion(
          SizedBox(
            width: widget.size,
            height: widget.size,
            child: Stack(
              alignment: Alignment.center,
              children: [
                Opacity(opacity: 1.0 - fade, child: _frame(_shown)),
                if (fade > 0)
                  Opacity(
                    opacity: lerpDouble(0, 1, fade) ?? fade,
                    child: _frame(_incoming),
                  ),
              ],
            ),
          ),
          _loop.value,
        );
      },
    );
  }
}
