import 'package:ion/l10n/generated/app_localizations.dart';
import 'package:ion/shell/business_picker.dart';
import 'package:ion/theme/ion_theme.dart';
import 'package:ion/widgets/ion_segmented.dart';
import 'package:ion/workspace/workspace_api.dart';
import 'package:ion/workspace/workspace_controller.dart';
import 'package:material_ui/material_ui.dart';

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
    final l10n = AppLocalizations.of(context);
    final workspace = widget.workspace;
    final scheme = Theme.of(context).colorScheme;
    final plans = workspace.plans;
    final selected = _selected(plans);
    final yearlyAvailable = plans.any((plan) => plan.yearlyPrice > 0);
    final gateways = workspace.gateways;
    final gatewayId = _gatewayId ?? (gateways.isEmpty ? null : gateways.first.id);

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
                    child: BusinessPicker(workspace: workspace),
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
                  _Balance(workspace: workspace, l10n: l10n),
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
                        currency: workspace.walletCurrency,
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
                      onPressed: workspace.purchasing || selected == null
                          ? null
                          : () => workspace.purchase(
                                planId: selected.id,
                                period: _yearly && yearlyAvailable ? 'yearly' : 'monthly',
                                gatewayId: gatewayId,
                              ),
                      child: Text(workspace.purchasing ? l10n.packageBuying : l10n.packagePaid),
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
                      child: Text(workspace.purchasing ? l10n.packageBuying : l10n.packageBuy),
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
    return price > widget.workspace.walletBalance;
  }
}

class _Balance extends StatelessWidget {
  const _Balance({required this.workspace, required this.l10n});

  final WorkspaceController workspace;
  final AppLocalizations l10n;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final amount = _money(workspace.walletBalance);
    final currency = workspace.walletCurrency;
    return DecoratedBox(
      decoration: BoxDecoration(
        color: scheme.surfaceContainerHighest,
        borderRadius: BorderRadius.circular(16),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
        child: Row(
          children: [
            Expanded(child: Text(l10n.packageWallet, style: ionText(size: 14))),
            Text(
              currency.isEmpty ? amount : '$amount $currency',
              style: ionText(size: 15, weight: FontWeight.w600),
            ),
          ],
        ),
      ),
    );
  }
}

class _PlanCard extends StatelessWidget {
  const _PlanCard({
    required this.plan,
    required this.yearly,
    required this.currency,
    required this.selected,
    required this.l10n,
    required this.onTap,
  });

  final IonPlan plan;
  final bool yearly;
  final String currency;
  final bool selected;
  final AppLocalizations l10n;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final price = yearly ? plan.yearlyPrice : plan.monthlyPrice;
    final label = price <= 0
        ? l10n.packageFree
        : '${_money(price)}${currency.isEmpty ? '' : ' $currency'} ${yearly ? l10n.packagePerYear : l10n.packagePerMonth}';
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

String _money(double value) {
  final rounded = value.round().abs().toString();
  final buffer = StringBuffer();
  for (var index = 0; index < rounded.length; index++) {
    if (index > 0 && (rounded.length - index) % 3 == 0) buffer.write(',');
    buffer.write(rounded[index]);
  }
  return value < 0 ? '-$buffer' : buffer.toString();
}
