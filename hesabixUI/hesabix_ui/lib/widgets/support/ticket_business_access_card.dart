import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/models/support_models.dart';
import 'package:hesabix_ui/services/support_service.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';

class TicketBusinessAccessCard extends StatefulWidget {
  final SupportTicket ticket;
  final bool isOperator;
  final VoidCallback? onChanged;

  const TicketBusinessAccessCard({
    super.key,
    required this.ticket,
    required this.isOperator,
    this.onChanged,
  });

  @override
  State<TicketBusinessAccessCard> createState() => _TicketBusinessAccessCardState();
}

class _TicketBusinessAccessCardState extends State<TicketBusinessAccessCard> {
  late SupportTicketBusinessAccess? _access;
  bool _busy = false;
  int? _requestBusinessId;

  @override
  void initState() {
    super.initState();
    _access = widget.ticket.businessAccess;
    _syncRequestDefault();
  }

  @override
  void didUpdateWidget(covariant TicketBusinessAccessCard oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.ticket.businessAccess != widget.ticket.businessAccess) {
      _access = widget.ticket.businessAccess;
      _syncRequestDefault();
    }
  }

  void _syncRequestDefault() {
    final candidates = _access?.candidates ?? const <SupportTicketBusinessCandidate>[];
    if (candidates.length == 1) {
      _requestBusinessId = candidates.first.id;
    } else if (_requestBusinessId != null &&
        candidates.every((item) => item.id != _requestBusinessId)) {
      _requestBusinessId = null;
    }
  }

  Future<void> _run(Future<SupportTicketBusinessAccess> Function() action) async {
    setState(() => _busy = true);
    try {
      final access = await action();
      if (!mounted) return;
      setState(() {
        _access = access;
        _busy = false;
      });
      widget.onChanged?.call();
    } catch (e) {
      if (!mounted) return;
      setState(() => _busy = false);
      SnackBarHelper.show(
        context,
        message: ErrorExtractor.forContext(e, context),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = appL10n();
    final theme = Theme.of(context);
    final access = _access;
    final businessLabel = (access?.businessName ?? '').trim().isEmpty
        ? l10n.supportBusinessAccessSelect
        : access!.businessName!;

    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(12, 10, 12, 12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              l10n.supportBusinessAccessTitle,
              style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 4),
            Text(
              access == null || access.status == null
                  ? (widget.isOperator
                      ? l10n.supportBusinessAccessRequestHint
                      : l10n.supportBusinessAccessNone)
                  : access.isPending
                      ? l10n.supportBusinessAccessPending(businessLabel)
                      : access.isActive
                          ? l10n.supportBusinessAccessActive(businessLabel)
                          : l10n.supportBusinessAccessNone,
              style: theme.textTheme.bodySmall,
            ),
            if (_busy)
              const Padding(
                padding: EdgeInsets.only(top: 8),
                child: LinearProgressIndicator(minHeight: 2),
              ),
            const SizedBox(height: 8),
            if (!widget.isOperator && access?.isPending == true)
              Wrap(
                spacing: 8,
                children: [
                  FilledButton(
                    onPressed: _busy
                        ? null
                        : () => _run(
                              () => SupportService(ApiClient()).approveTicketBusinessAccess(
                                widget.ticket.id,
                                grantId: access?.grantId,
                              ),
                            ),
                    child: Text(l10n.supportBusinessAccessApprove),
                  ),
                  TextButton(
                    onPressed: _busy
                        ? null
                        : () => _run(
                              () => SupportService(ApiClient()).denyTicketBusinessAccess(
                                widget.ticket.id,
                                grantId: access?.grantId,
                              ),
                            ),
                    child: Text(l10n.supportBusinessAccessDeny),
                  ),
                ],
              )
            else if (!widget.isOperator && access?.isActive == true)
              TextButton(
                onPressed: _busy
                    ? null
                    : () => _run(
                          () => SupportService(ApiClient()).revokeTicketBusinessAccess(
                            widget.ticket.id,
                          ),
                        ),
                child: Text(l10n.supportBusinessAccessRevoke),
              )
            else if (widget.isOperator && access?.isActive != true && access?.isPending != true)
              _buildOperatorRequest(l10n)
            else if (widget.isOperator && access?.isPending == true)
              Text(
                l10n.supportBusinessAccessRequested,
                style: theme.textTheme.labelMedium,
              ),
          ],
        ),
      ),
    );
  }

  Widget _buildOperatorRequest(AppLocalizations l10n) {
    final candidates = _access?.candidates ?? const <SupportTicketBusinessCandidate>[];
    if (candidates.isEmpty) {
      return Text(l10n.supportBusinessAccessNoBusiness);
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (candidates.length > 1)
          DropdownButtonFormField<int>(
            initialValue: _requestBusinessId,
            decoration: InputDecoration(labelText: l10n.supportBusinessAccessSelect),
            items: [
              for (final item in candidates)
                DropdownMenuItem(value: item.id, child: Text(item.name)),
            ],
            onChanged: _busy
                ? null
                : (value) => setState(() => _requestBusinessId = value),
          ),
        const SizedBox(height: 8),
        FilledButton(
          onPressed: _busy || (candidates.length > 1 && _requestBusinessId == null)
              ? null
              : () => _run(
                    () => SupportService(ApiClient()).requestTicketBusinessAccess(
                      widget.ticket.id,
                      businessId: candidates.length == 1
                          ? candidates.first.id
                          : _requestBusinessId,
                    ),
                  ),
          child: Text(l10n.supportBusinessAccessRequest),
        ),
      ],
    );
  }
}
