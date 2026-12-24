import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

import '../core/api_client.dart';
import '../services/unverified_contact_reminder.dart';

/// نوار یادآوری تأیید ایمیل/موبایل در حساب کاربری و پنل کسب‌وکار.
class UnverifiedContactReminderBanner extends StatefulWidget {
  const UnverifiedContactReminderBanner({super.key});

  @override
  State<UnverifiedContactReminderBanner> createState() =>
      _UnverifiedContactReminderBannerState();
}

class _UnverifiedContactReminderBannerState
    extends State<UnverifiedContactReminderBanner> with WidgetsBindingObserver {
  UnverifiedContactReminder _reminder = const UnverifiedContactReminder();
  bool _loaded = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    UnverifiedContactReminder.revision.addListener(_onReminderChanged);
    unawaited(_refresh());
  }

  @override
  void dispose() {
    UnverifiedContactReminder.revision.removeListener(_onReminderChanged);
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  void _onReminderChanged() {
    unawaited(_refresh());
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      unawaited(_refresh(forceRefresh: true));
    }
    super.didChangeAppLifecycleState(state);
  }

  Future<void> _refresh({bool forceRefresh = false}) async {
    try {
      final next = await UnverifiedContactReminder.fetch(
        ApiClient(),
        forceRefresh: forceRefresh,
      );
      if (!mounted) return;
      setState(() {
        _reminder = next;
        _loaded = true;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() => _loaded = true);
    }
  }

  bool _isVerificationRoute() {
    try {
      return GoRouterState.of(context).uri.path.startsWith('/user/profile/verification');
    } catch (_) {
      return false;
    }
  }

  void _openVerification() {
    context.go('/user/profile/verification');
  }

  @override
  Widget build(BuildContext context) {
    if (!_loaded || !_reminder.shouldShow || _isVerificationRoute()) {
      return const SizedBox.shrink();
    }

    final t = appL10n();
    final warning = SemanticColorResolver.warning(context);
    final theme = Theme.of(context);

    return Material(
      color: warning.withValues(alpha: 0.14),
      child: InkWell(
        onTap: _openVerification,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          child: Row(
            children: [
              Icon(Icons.verified_user_outlined, color: warning, size: 18),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  _reminder.messageFor(t),
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: warning,
                    fontWeight: FontWeight.w600,
                    height: 1.25,
                  ),
                ),
              ),
              const SizedBox(width: 6),
              Icon(
                Directionality.of(context) == TextDirection.rtl
                    ? Icons.chevron_left
                    : Icons.chevron_right,
                size: 18,
                color: warning,
              ),
            ],
          ),
        ),
      ),
    );
  }
}
