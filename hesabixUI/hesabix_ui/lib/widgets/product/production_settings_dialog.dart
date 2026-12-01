import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import '../../services/production_settings_service.dart';
import '../../utils/error_extractor.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

class ProductionSettingsDialog extends StatefulWidget {
  final int businessId;
  const ProductionSettingsDialog({super.key, required this.businessId});

  @override
  State<ProductionSettingsDialog> createState() => _ProductionSettingsDialogState();
}

class _ProductionSettingsDialogState extends State<ProductionSettingsDialog> {
  final _service = ProductionSettingsService();
  final _formKey = GlobalKey<FormState>();
  final _invCtrl = TextEditingController();
  final _wipCtrl = TextEditingController();
  final _overheadCtrl = TextEditingController();
  bool _loading = true;
  bool _saving = false;
  String? _errorMessage;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final (inv, wip, overhead) = await _service.getDefaultAccounts(widget.businessId);
    if (!mounted) return;
    setState(() {
      _invCtrl.text = inv ?? '10102';
      _wipCtrl.text = wip ?? '10106';
      _overheadCtrl.text = overhead ?? '70408';
      _loading = false;
    });
  }

  @override
  void dispose() {
    _invCtrl.dispose();
    _wipCtrl.dispose();
    _overheadCtrl.dispose();
    super.dispose();
  }

  Future<void> _handleSave() async {
    if (!_formKey.currentState!.validate()) return;

    setState(() {
      _saving = true;
      _errorMessage = null;
    });

    try {
      await _service.saveDefaultAccounts(
        businessId: widget.businessId,
        inventoryCode: _invCtrl.text.trim(),
        wipCode: _wipCtrl.text.trim(),
        overheadCode: _overheadCtrl.text.trim(),
      );
      if (!mounted) return;
      Navigator.pop(context, true);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _saving = false;
        _errorMessage =
            AppLocalizations.of(context).warSetErrorSavingSettingsP0('${ErrorExtractor.forContext(e, context)}');
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Dialog(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 500),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(AppLocalizations.of(context).prodSetProductionAccountSettings, style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: 12),
              if (_loading) const Center(child: CircularProgressIndicator()) else ...[
                Form(
                  key: _formKey,
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      TextFormField(
                        controller: _invCtrl,
                        enabled: !_saving,
                        decoration: InputDecoration(
                          border: OutlineInputBorder(),
                          labelText: AppLocalizations.of(context).prodSetInventoryAccountCodeMaterialConsumption,
                          helperText: AppLocalizations.of(context).prodSetAccountCodeForRawMaterialConsumption,
                        ),
                        validator: (value) {
                          if (value == null || value.trim().isEmpty) {
                            return AppLocalizations.of(context).prodSetPleaseEnterTheAccountCode;
                          }
                          if (value.trim().length < 3) {
                            return AppLocalizations.of(context).prodSetAccountCodeMustBeAtLeast;
                          }
                          return null;
                        },
                      ),
                      const SizedBox(height: 10),
                      TextFormField(
                        controller: _wipCtrl,
                        enabled: !_saving,
                        decoration: InputDecoration(
                          border: OutlineInputBorder(),
                          labelText: AppLocalizations.of(context).prodSetWipFinishedGoodsAccountCode,
                          helperText: AppLocalizations.of(context).prodSetAccountCodeForWorkInProgress,
                        ),
                        validator: (value) {
                          if (value == null || value.trim().isEmpty) {
                            return AppLocalizations.of(context).prodSetPleaseEnterTheAccountCode;
                          }
                          if (value.trim().length < 3) {
                            return AppLocalizations.of(context).prodSetAccountCodeMustBeAtLeast;
                          }
                          return null;
                        },
                      ),
                      const SizedBox(height: 10),
                      TextFormField(
                        controller: _overheadCtrl,
                        enabled: !_saving,
                        decoration: InputDecoration(
                          border: OutlineInputBorder(),
                          labelText: AppLocalizations.of(context).prodSetProductionOperationsOverheadAccountCode,
                          helperText: AppLocalizations.of(context).prodSetToRecordProductionOperationsCostDebit,
                        ),
                        validator: (value) {
                          if (value == null || value.trim().isEmpty) {
                            return AppLocalizations.of(context).prodSetPleaseEnterTheAccountCode;
                          }
                          if (value.trim().length < 3) {
                            return AppLocalizations.of(context).prodSetAccountCodeMustBeAtLeast;
                          }
                          return null;
                        },
                      ),
                      if (_errorMessage != null) ...[
                        SizedBox(height: 12),
                        Container(
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            color: SemanticColorResolver.negative(context).withValues(alpha: 0.12),
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(color: SemanticColorResolver.negative(context).withValues(alpha: 0.5)),
                          ),
                          child: Row(
                            children: [
                              Icon(Icons.error_outline, color: SemanticColorResolver.negative(context)),
                              SizedBox(width: 8),
                              Expanded(
                                child: Text(
                                  _errorMessage!,
                                  style: TextStyle(color: SemanticColorResolver.negative(context)),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                Row(
                  mainAxisAlignment: MainAxisAlignment.end,
                  children: [
                    TextButton(
                      onPressed: _saving ? null : () => Navigator.pop(context, false),
                      child: Text(AppLocalizations.of(context).cancel),
                    ),
                    const SizedBox(width: 8),
                    FilledButton(
                      onPressed: _saving ? null : _handleSave,
                      child: _saving
                          ? const SizedBox(
                              width: 16,
                              height: 16,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : Text(AppLocalizations.of(context).save),
                    ),
                  ],
                )
              ],
            ],
          ),
        ),
      ),
    );
  }
}


