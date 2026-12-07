import 'dart:math' as math;

import 'package:flutter/material.dart';

import 'ai_pet_sprites.dart';
import 'ai_pet_status.dart';

class AiPetCharacter extends StatefulWidget {
  final AiPetStatus status;
  final double size;
  final bool reducedMotion;
  final bool mini;

  const AiPetCharacter({
    super.key,
    required this.status,
    required this.size,
    this.reducedMotion = false,
    this.mini = false,
  });

  @override
  State<AiPetCharacter> createState() => _AiPetCharacterState();
}

class _AiPetCharacterState extends State<AiPetCharacter>
    with TickerProviderStateMixin {
  static const _crossfade = Duration(milliseconds: 240);

  late final AnimationController _hold;
  late final AnimationController _loop;
  late final AnimationController _fade;
  int _index = 0;
  String _shown = AiPetSprites.wave;
  String _incoming = AiPetSprites.wave;

  List<AiPetClip> get _clips => AiPetSprites.clipsFor(widget.status);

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
    if (nextAsset == _shown) {
      _armHold();
      return;
    }
    setState(() => _incoming = nextAsset);
    _fade.forward(from: 0).whenComplete(_finishFade);
  }

  @override
  void didUpdateWidget(covariant AiPetCharacter oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.status != widget.status) {
      _index = 0;
      _incoming = AiPetSprites.stillFor(widget.status);
      if (_incoming != _shown) {
        _fade.forward(from: 0).whenComplete(_finishFade);
      } else if (_shouldAnimate) {
        _armHold();
      }
    }
    if (_shouldAnimate) {
      if (!_loop.isAnimating) _loop.repeat();
      if (!_hold.isAnimating && !_fade.isAnimating) _armHold();
    } else {
      _hold.stop();
      _loop.stop();
      _index = 0;
      _shown = AiPetSprites.stillFor(widget.status);
      _incoming = _shown;
    }
  }

  @override
  void dispose() {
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
      filterQuality: FilterQuality.medium,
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

  Widget _withMotion(Widget child, double t) {
    final motion = _shouldAnimate ? _clip.motion : AiPetMotion.still;
    switch (motion) {
      case AiPetMotion.breathe:
        final s = 1.0 + 0.016 * math.sin(t * math.pi * 2);
        return Transform.scale(
          scale: s,
          alignment: Alignment.bottomCenter,
          child: child,
        );
      case AiPetMotion.bob:
        return Transform.translate(
          offset: Offset(0, -3.6 * math.sin(t * math.pi * 2)),
          child: child,
        );
      case AiPetMotion.nod:
        final y = -2.4 * math.pow(math.sin(t * math.pi * 2), 2).toDouble();
        return Transform.translate(offset: Offset(0, y), child: child);
      case AiPetMotion.bounce:
        final s = 1.0 + 0.055 * math.sin(_hold.value * math.pi);
        return Transform.scale(
          scale: s,
          alignment: Alignment.bottomCenter,
          child: child,
        );
      case AiPetMotion.shake:
        return Transform.rotate(
          angle: 0.035 * math.sin(t * math.pi * 8),
          alignment: Alignment.bottomCenter,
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
                if (fade > 0) Opacity(opacity: fade, child: _frame(_incoming)),
              ],
            ),
          ),
          _loop.value,
        );
      },
    );
  }
}
