import 'package:material_ui/material_ui.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/core/hesabix_back.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/services/ai_service.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

class AISubscriptionPaymentResultPage extends StatefulWidget {
  const AISubscriptionPaymentResultPage({super.key, required this.authStore});

  final AuthStore authStore;

  @override
  State<AISubscriptionPaymentResultPage> createState() =>
      _AISubscriptionPaymentResultPageState();
}

class _AISubscriptionPaymentResultPageState
    extends State<AISubscriptionPaymentResultPage> {
  bool _loading = true;
  bool _paidPlanActive = false;

  @override
  void initState() {
    super.initState();
    _loadSubscription();
  }

  Future<void> _loadSubscription() async {
    final apiKey = widget.authStore.apiKey;
    if (apiKey == null || apiKey.isEmpty) {
      if (mounted) setState(() => _loading = false);
      return;
    }
    try {
      final current = await AIService(ApiClient()).getCurrentSubscription();
      final source = (current?.source ?? '').trim();
      final paid = current != null &&
          current.isActive &&
          source != 'free' &&
          source != 'byok' &&
          !(current.plan?.isSystemFree ?? false);
      if (!mounted) return;
      setState(() {
        _paidPlanActive = paid;
        _loading = false;
      });
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _goHome() {
    context.go('/user/profile/dashboard');
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final qp = GoRouterState.of(context).uri.queryParameters;
    final status = (qp['status'] ?? '').toLowerCase();
    final sessionId = qp['session_id'];
    final ref = qp['ref'];
    final isSuccess = _paidPlanActive || status == 'success';
    final icon = isSuccess ? Icons.check_circle : Icons.error_outline;
    final color = isSuccess
        ? SemanticColorResolver.positive(context)
        : SemanticColorResolver.negative(context);

    return Scaffold(
      appBar: AppBar(
        title: Text(t.aiPaymentResultTitle),
        leading: HesabixBackButton(onPressed: _goHome),
      ),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (_loading) const LinearProgressIndicator(),
            Row(
              children: [
                Icon(icon, color: color, size: 32),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    isSuccess ? t.walletPaymentSuccess : t.walletPaymentFailed,
                    style: Theme.of(context)
                        .textTheme
                        .titleLarge
                        ?.copyWith(color: color),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Text(t.aiPaymentReturnToIon),
            const SizedBox(height: 12),
            if (sessionId != null && sessionId.isNotEmpty)
              Text('${t.transactionId}: $sessionId'),
            if (ref != null && ref.isNotEmpty)
              Text('${t.paymentReference}: $ref'),
            const Spacer(),
            FilledButton(
              onPressed: _goHome,
              child: Text(t.aiPaymentBackToDashboard),
            ),
          ],
        ),
      ),
    );
  }
}
