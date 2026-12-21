import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/shell/mode_picker.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:ion/widgets/ion_segmented.dart';
import 'package:ion/workspace/workspace_api.dart';
import 'package:ion/workspace/workspace_controller.dart';
import 'package:material_ui/material_ui.dart';

Future<void> openPackageOffer(
  BuildContext context,
  WorkspaceController workspace,
) {
  return Navigator.of(context).push(
    MaterialPageRoute<void>(
      builder: (context) => Scaffold(
        appBar: AppBar(
          title: Text(AppLocalizations.of(context).packageTitle),
        ),
        body: SafeArea(child: PackageOffer(workspace: workspace)),
      ),
    ),
  );
}

class PackageOffer extends StatefulWidget {
  const PackageOffer({required this.workspace, super.key});

  final WorkspaceController workspace;

  @override
  State<PackageOffer> createState() => _PackageOfferState();
}

class _PackageOfferState extends State<PackageOffer> {
  int? _planId;
  int? _gatewayId;
  bool _yearly = false;

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: widget.workspace,
      builder: (context, _) => _buildOffer(context),
    );
  }

  Widget _buildOffer(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final workspace = widget.workspace;
    final scheme = Theme.of(context).colorScheme;
    final plans = workspace.plans;
    final selected = _selected(plans);
    final yearlyAvailable = plans.any((plan) => plan.yearlyPrice > 0);
    final gateways = workspace.gateways;
    final gatewayId = _gatewayId ?? (gateways.isEmpty ? null : gateways.first.id);
    final errorText = _offerError(l10n, workspace);

    return LayoutBuilder(
      builder: (context, constraints) {
        return SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(20, 28, 20, 28),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 560),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Align(
                    alignment: AlignmentDirectional.centerStart,
                    child: ChatContextBar(workspace: workspace),
                  ),
                  const SizedBox(height: 20),
                  Text(
                    l10n.packageTitle,
                    textAlign: TextAlign.center,
                    style: ionText(size: 26, weight: FontWeight.w600, height: 1.45),
                  ),
                  const SizedBox(height: 12),
                  Text(
                    l10n.packageBody,
                    textAlign: TextAlign.center,
                    style: ionText(size: 15, height: 1.7, color: scheme.onSurfaceVariant),
                  ),
                  const SizedBox(height: 22),
                  if (yearlyAvailable) ...[
                    const SizedBox(height: 16),
                    IonSegmented(
                      segments: [
                        IonSegment(
                          label: l10n.packageMonthly,
                          selected: !_yearly,
                          onPressed: () => setState(() => _yearly = false),
                        ),
                        IonSegment(
                          label: l10n.packageYearly,
                          selected: _yearly,
                          onPressed: () => setState(() => _yearly = true),
                        ),
                      ],
                    ),
                  ],
                  const SizedBox(height: 16),
                  if (plans.isEmpty)
                    Text(
                      l10n.packageEmpty,
                      textAlign: TextAlign.center,
                      style: ionText(size: 14, color: scheme.onSurfaceVariant),
                    )
                  else
                    for (final plan in plans)
                      _PlanCard(
                        plan: plan,
                        yearly: _yearly && yearlyAvailable,
                        selected: selected?.id == plan.id,
                        l10n: l10n,
                        onTap: () => setState(() => _planId = plan.id),
                      ),
                  if (gateways.length > 1) ...[
                    const SizedBox(height: 8),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        for (final gateway in gateways)
                          ChoiceChip(
                            label: Text(gateway.name),
                            selected: gatewayId == gateway.id,
                            onSelected: (_) => setState(() => _gatewayId = gateway.id),
                          ),
                      ],
                    ),
                  ],
                  if (errorText != null) ...[
                    const SizedBox(height: 12),
                    Text(
                      errorText,
                      textAlign: TextAlign.center,
                      style: ionText(size: 13, height: 1.6, color: scheme.error),
                    ),
                  ],
                  if (workspace.paymentUrl.isNotEmpty) ...[
                    const SizedBox(height: 16),
                    Text(
                      l10n.packagePaymentPending,
                      textAlign: TextAlign.center,
                      style: ionText(size: 14, height: 1.7),
                    ),
                    const SizedBox(height: 12),
                    FilledButton(
                      key: const Key('package-open-payment'),
                      onPressed: workspace.purchasing ? null : workspace.openPayment,
                      child: Text(l10n.packageOpenPayment),
                    ),
                    const SizedBox(height: 8),
                    OutlinedButton(
                      key: const Key('package-paid'),
                      onPressed: workspace.purchasing
                          ? null
                          : () async {
                              await workspace.confirmPayment();
                              if (context.mounted &&
                                  (workspace.packageSource == 'paid' ||
                                      workspace.packageSource == 'byok')) {
                                Navigator.of(context).maybePop();
                              }
                            },
                      child: _buyLabel(
                        workspace.purchasing ? l10n.packageBuying : l10n.packagePaid,
                        workspace.purchasing,
                      ),
                    ),
                  ] else ...[
                    const SizedBox(height: 8),
                    if (gateways.isEmpty && _needsGateway(selected, yearlyAvailable))
                      Padding(
                        padding: const EdgeInsets.only(bottom: 12),
                        child: Text(
                          l10n.packageNoGateway,
                          textAlign: TextAlign.center,
                          style: ionText(size: 13, color: scheme.error),
                        ),
                      ),
                    FilledButton(
                      key: const Key('package-buy'),
                      onPressed: workspace.purchasing || selected == null
                          ? null
                          : () => workspace.purchase(
                                planId: selected.id,
                                period: _yearly && yearlyAvailable ? 'yearly' : 'monthly',
                                gatewayId: gatewayId,
                              ),
                      child: _buyLabel(
                        workspace.purchasing ? l10n.packageBuying : l10n.packageBuy,
                        workspace.purchasing,
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ),
        );
      },
    );
  }

  IonPlan? _selected(List<IonPlan> plans) {
    if (plans.isEmpty) return null;
    for (final plan in plans) {
      if (plan.id == _planId) return plan;
    }
    return plans.first;
  }

  bool _needsGateway(IonPlan? plan, bool yearlyAvailable) {
    if (plan == null) return false;
    final price = _yearly && yearlyAvailable ? plan.yearlyPrice : plan.monthlyPrice;
    return price > 0;
  }
}

Widget _buyLabel(String label, bool purchasing) {
  if (!purchasing) return Text(label);
  return Row(
    mainAxisAlignment: MainAxisAlignment.center,
    mainAxisSize: MainAxisSize.min,
    children: [
      const SizedBox(
        width: 16,
        height: 16,
        child: CircularProgressIndicator(strokeWidth: 2),
      ),
      const SizedBox(width: 8),
      Text(label),
    ],
  );
}

String? _offerError(AppLocalizations l10n, WorkspaceController workspace) {
  final code = workspace.errorCode;
  if (code == null || code.isEmpty) return null;
  if (code == 'NETWORK') return l10n.errorNetwork;
  if (code == 'PAYMENT_PENDING') return l10n.packagePaymentNotConfirmed;
  final message = workspace.errorMessage?.trim() ?? '';
  if (message.isNotEmpty && message != code) return message;
  return l10n.errorGeneric;
}

class _PlanCard extends StatelessWidget {
  const _PlanCard({
    required this.plan,
    required this.yearly,
    required this.selected,
    required this.l10n,
    required this.onTap,
  });

  final IonPlan plan;
  final bool yearly;
  final bool selected;
  final AppLocalizations l10n;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final price = yearly ? plan.yearlyPrice : plan.monthlyPrice;
    final label = price <= 0
        ? l10n.packageFree
        : '${_money(_tomanFromRial(price))} ${l10n.packageToman} ${yearly ? l10n.packagePerYear : l10n.packagePerMonth}';
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Material(
        color: selected ? scheme.primaryContainer : scheme.surface,
        borderRadius: BorderRadius.circular(16),
        child: InkWell(
          key: Key('plan-${plan.id}'),
          borderRadius: BorderRadius.circular(16),
          onTap: onTap,
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(16),
              border: Border.all(
                color: selected ? scheme.primary : scheme.outlineVariant,
              ),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(plan.name, style: ionText(size: 16, weight: FontWeight.w600)),
                    ),
                    Text(label, style: ionText(size: 13, color: scheme.onSurfaceVariant)),
                  ],
                ),
                if (plan.description.isNotEmpty) ...[
                  const SizedBox(height: 6),
                  Text(
                    plan.description,
                    style: ionText(size: 13, height: 1.6, color: scheme.onSurfaceVariant),
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

double _tomanFromRial(double rial) => rial / 10;

String _money(double value) {
  final rounded = value.round().abs().toString();
  final buffer = StringBuffer();
  for (var index = 0; index < rounded.length; index++) {
    if (index > 0 && (rounded.length - index) % 3 == 0) buffer.write(',');
    buffer.write(rounded[index]);
  }
  return value < 0 ? '-$buffer' : buffer.toString();
}
