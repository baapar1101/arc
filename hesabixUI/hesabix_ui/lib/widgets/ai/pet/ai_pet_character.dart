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
    with SingleTickerProviderStateMixin {
  late final AnimationController _frames;
  int _index = 0;

  List<String> get _assets => AiPetSprites.framesFor(widget.status);

  bool get _shouldAnimate =>
      !widget.reducedMotion && !widget.mini && _assets.length > 1;

  @override
  void initState() {
    super.initState();
    _frames = AnimationController(
      vsync: this,
      duration: AiPetSprites.frameDuration(widget.status),
    )
      ..addStatusListener(_onStatus)
      ..addListener(_onTick);
    if (_shouldAnimate) {
      _frames.forward();
    }
  }

  void _onTick() {
    if (mounted &&
        (widget.status == AiPetStatus.running ||
            widget.status == AiPetStatus.teaser)) {
      setState(() {});
    }
  }

  void _onStatus(AnimationStatus status) {
    if (status != AnimationStatus.completed || !mounted || !_shouldAnimate) {
      return;
    }
    setState(() => _index = (_index + 1) % _assets.length);
    _frames
      ..duration = AiPetSprites.frameDuration(widget.status)
      ..forward(from: 0);
  }

  @override
  void didUpdateWidget(covariant AiPetCharacter oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.status != widget.status) {
      _index = 0;
      _frames.duration = AiPetSprites.frameDuration(widget.status);
    }
    if (_shouldAnimate && !_frames.isAnimating) {
      _frames.forward(from: 0);
    } else if (!_shouldAnimate) {
      _frames.stop();
      _index = 0;
    }
  }

  @override
  void dispose() {
    _frames.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final asset = widget.mini || widget.reducedMotion
        ? AiPetSprites.stillFor(widget.status)
        : _assets[_index % _assets.length];
    final bounce = !widget.reducedMotion &&
            (widget.status == AiPetStatus.running ||
                widget.status == AiPetStatus.teaser)
        ? 1.0 + (widget.status == AiPetStatus.teaser ? 0.045 : 0.03) * _frames.value
        : 1.0;
    return Transform.scale(
      scale: bounce,
      child: Image.asset(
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
      ),
    );
  }
}
