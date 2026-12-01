import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import '../../core/api_client.dart';
import '../../services/business_api_service.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

class DeleteBusinessPage extends StatefulWidget {
  final int businessId;
  
  const DeleteBusinessPage({
    super.key,
    required this.businessId,
  });

  @override
  State<DeleteBusinessPage> createState() => _DeleteBusinessPageState();
}

class _DeleteBusinessPageState extends State<DeleteBusinessPage> {
  Map<String, dynamic>? _deleteInfo;
  bool _loading = true;
  bool _confirming = false;
  bool _skipRestorePeriod = false;
  final TextEditingController _deleteConfirmController = TextEditingController();

  /// Accepts English `delete` (case-insensitive) or Persian `حذف`.
  bool _isDeleteConfirmationPhrase(String raw) {
    final s = raw.trim();
    if (s.isEmpty) return false;
    if (s.toLowerCase() == 'delete') return true;
    return s == AppLocalizations.of(context).reportTemplateDelete;
  }
  
  @override
  void initState() {
    super.initState();
    _loadDeleteInfo();
  }
  
  @override
  void dispose() {
    _deleteConfirmController.dispose();
    super.dispose();
  }
  
  Future<void> _loadDeleteInfo() async {
    try {
      final info = await BusinessApiService.getBusinessDeleteInfo(widget.businessId);
      if (mounted) {
        setState(() {
          _deleteInfo = info;
          _loading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() => _loading = false);
        SnackBarHelper.showError(
        context,
        message:
            AppLocalizations.of(context).yeCloseErrorLoadingDataP0('${ErrorExtractor.forContext(e, context)}'),
      );
      }
    }
  }
  
  Future<void> _deleteBusiness() async {
    if (_deleteInfo == null) return;
    
    final restrictions = _deleteInfo!['restrictions'] as Map<String, dynamic>;
    if (restrictions['can_delete'] != true) {
      _showRestrictionError(restrictions);
      return;
    }
    
    final businessName = _deleteInfo!['business']['name'] as String;
    final t = AppLocalizations.of(context);
    _deleteConfirmController.clear();

    // تایید اول: نمایش دیالوگ هشدار
    final confirm1 = await showDialog<bool>(
      context: context,
      builder: (ctx) => Dialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
        child: StatefulBuilder(
          builder: (dialogContext, setDialogState) {
            return Container(
              padding: const EdgeInsets.all(24),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  // هدر هشدار
                  Container(
                    padding: const EdgeInsets.all(16),
                    decoration: BoxDecoration(
                      color: SemanticColorResolver.negative(context).withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Row(
                      children: [
                        Icon(Icons.warning_amber_rounded, color: SemanticColorResolver.negative(context), size: 32),
                        SizedBox(width: 12),
                        Expanded(
                          child: Text(
                            AppLocalizations.of(context).delBizDeleteBusinessWarning,
                            style: TextStyle(
                              fontSize: 18,
                              fontWeight: FontWeight.bold,
                              color: SemanticColorResolver.negative(context),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                  SizedBox(height: 24),
                  // متن هشدار
                  Text(
                    AppLocalizations.of(context).delBizAreYouSureYouWantTo('${businessName}'),
                    style: TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                  const SizedBox(height: 16),
                  Container(
                    padding: const EdgeInsets.all(16),
                    decoration: BoxDecoration(
                      color: SemanticColorResolver.warning(context).withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(color: SemanticColorResolver.warning(context).withValues(alpha: 0.35)),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Icon(Icons.info_outline, color: SemanticColorResolver.warning(context), size: 20),
                            SizedBox(width: 8),
                            Text(
                              AppLocalizations.of(context).delBizThisAction,
                              style: TextStyle(fontWeight: FontWeight.w600),
                            ),
                          ],
                        ),
                        const SizedBox(height: 12),
                        _buildWarningItem(Icons.backup, AppLocalizations.of(context).delBizAnAutomaticBackupIsCreatedBefore),
                        if (_skipRestorePeriod) ...[
                          const SizedBox(height: 8),
                          _buildWarningItem(
                            Icons.timer_off,
                            AppLocalizations.of(context).delBizNoRecoveryWindowItCannotBe,
                          ),
                        ] else ...[
                          const SizedBox(height: 8),
                          _buildWarningItem(Icons.delete_forever, AppLocalizations.of(context).delBizItCannotBeUndoneAfter30),
                          const SizedBox(height: 8),
                          _buildWarningItem(Icons.restore, AppLocalizations.of(context).delBizYouHave30DaysToRestore),
                        ],
                      ],
                    ),
                  ),
                  const SizedBox(height: 24),
                  Text(
                    t.deleteBusinessConfirmTypeInstruction,
                    style: const TextStyle(fontWeight: FontWeight.w500),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: _deleteConfirmController,
                    decoration: InputDecoration(
                      hintText: t.deleteBusinessConfirmTypeHint,
                      prefixIcon: const Icon(Icons.keyboard),
                      border: OutlineInputBorder(
                        borderRadius: BorderRadius.circular(12),
                      ),
                      focusedBorder: OutlineInputBorder(
                        borderRadius: BorderRadius.circular(12),
                        borderSide: BorderSide(color: SemanticColorResolver.negative(context).withValues(alpha: 0.5), width: 2),
                      ),
                    ),
                    onChanged: (_) => setDialogState(() {}),
                  ),
                  const SizedBox(height: 24),
                  // دکمه‌ها
                  Row(
                    mainAxisAlignment: MainAxisAlignment.end,
                    children: [
                      TextButton(
                        onPressed: () => Navigator.of(ctx).pop(false),
                        child: Text(AppLocalizations.of(context).cancel),
                      ),
                      const SizedBox(width: 8),
                      Builder(
                        builder: (btnContext) {
                          final isMatch = _isDeleteConfirmationPhrase(
                            _deleteConfirmController.text,
                          );

                          return FilledButton.icon(
                            onPressed: isMatch
                                ? () => Navigator.of(ctx).pop(true)
                                : null,
                            icon: Icon(Icons.delete_forever),
                            label: Text(AppLocalizations.of(context).authContinue),
                            style: FilledButton.styleFrom(
                              backgroundColor: SemanticColorResolver.negative(context),
                              foregroundColor: Colors.white,
                              padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
                            ),
                          );
                        },
                      ),
                    ],
                  ),
                ],
              ),
            );
          },
        ),
      ),
    );
    
    if (confirm1 != true) return;
    
    // تایید دوم: نمایش دیالوگ نهایی
    final confirm2 = await showDialog<bool>(
      context: context,
      builder: (ctx) => Dialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
        child: Container(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  color: SemanticColorResolver.negative(context).withValues(alpha: 0.18),
                  shape: BoxShape.circle,
                ),
                child: Icon(
                  Icons.warning_amber_rounded,
                  color: SemanticColorResolver.negative(context),
                  size: 48,
                ),
              ),
              SizedBox(height: 24),
              Text(
                AppLocalizations.of(context).delBizFinalConfirmation,
                style: TextStyle(
                  fontSize: 20,
                  fontWeight: FontWeight.bold,
                ),
              ),
              const SizedBox(height: 16),
              Text(
                AppLocalizations.of(context).delBizDoYouReallyWantToDelete,
                textAlign: TextAlign.center,
                style: TextStyle(fontSize: 16),
              ),
              const SizedBox(height: 8),
              Text(
                AppLocalizations.of(context).delBizThisIsYourLastChance,
                textAlign: TextAlign.center,
                style: TextStyle(
                  fontSize: 14,
                  color: SemanticColorResolver.negative(context),
                  fontWeight: FontWeight.w600,
                ),
              ),
              SizedBox(height: 24),
              Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  TextButton(
                    onPressed: () => Navigator.of(ctx).pop(false),
                    child: Text(AppLocalizations.of(context).cancel),
                  ),
                  const SizedBox(width: 8),
                  FilledButton.icon(
                    onPressed: () => Navigator.of(ctx).pop(true),
                    icon: const Icon(Icons.delete_forever),
                    label: Text(AppLocalizations.of(context).chkRecYesDelete),
                    style: FilledButton.styleFrom(
                      backgroundColor: SemanticColorResolver.negative(context),
                      foregroundColor: Colors.white,
                      padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
    
    if (confirm2 != true) return;
    
    // انجام حذف
    setState(() => _confirming = true);
    try {
      await BusinessApiService.deleteBusiness(
        businessId: widget.businessId,
        skipRestorePeriod: _skipRestorePeriod,
      );
      final authStore = ApiClient.getAuthStore();
      if (authStore?.currentBusiness?.id == widget.businessId) {
        await authStore!.clearCurrentBusiness();
      }
      if (mounted) {
        SnackBarHelper.show(
          context,
          message: _skipRestorePeriod
              ? AppLocalizations.of(context).delBizTheBusinessWasDeletedThereIs
              : AppLocalizations.of(context).delBizTheBusinessWasDeletedYouHave,
        );
        // هدایت به صفحه لیست کسب و کارها
        context.go('/user/profile/businesses');
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
        context,
        message:
            AppLocalizations.of(context).delBizErrorDeletingTheBusinessP0('${ErrorExtractor.forContext(e, context)}'),
      );
      }
    } finally {
      if (mounted) {
        setState(() => _confirming = false);
      }
    }
  }
  
  Widget _buildWarningItem(IconData icon, String text) {
    return Row(
      children: [
        Icon(icon, size: 18, color: SemanticColorResolver.warning(context)),
        const SizedBox(width: 8),
        Expanded(
          child: Text(
            text,
            style: const TextStyle(fontSize: 14),
          ),
        ),
      ],
    );
  }
  
  void _showRestrictionError(Map<String, dynamic> restrictions) {
    final errors = <Widget>[];
    if (restrictions['has_finalized_invoices'] == true) {
      errors.add(_buildErrorItem(
        Icons.receipt_long,
        AppLocalizations.of(context).delBizThereAreP0PostedInvoices('${restrictions['finalized_invoices_count']}'),
      ));
    }
    if (restrictions['has_tax_workspace_invoices'] == true) {
      errors.add(_buildErrorItem(
        Icons.workspace_premium,
        AppLocalizations.of(context).delBizThereAreP0InvoicesInThe('${restrictions['tax_workspace_invoices_count']}'),
      ));
    }
    if (restrictions['has_locked_documents'] == true) {
      errors.add(_buildErrorItem(
        Icons.lock,
        AppLocalizations.of(context).delBizThereAreP0LockedDocuments('${restrictions['locked_documents_count']}'),
      ));
    }
    
    showDialog(
      context: context,
      builder: (ctx) => Dialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
        child: Container(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: SemanticColorResolver.negative(context).withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Row(
                  children: [
                    Icon(Icons.error_outline, color: SemanticColorResolver.negative(context), size: 32),
                    SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        AppLocalizations.of(context).delBizCannotDelete,
                        style: TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.bold,
                          color: SemanticColorResolver.negative(context),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 24),
              Text(
                AppLocalizations.of(context).delBizTheBusinessCannotBeDeletedBecause,
                style: TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w600,
                ),
              ),
              const SizedBox(height: 16),
              ...errors,
              const SizedBox(height: 24),
              SizedBox(
                width: double.infinity,
                child: FilledButton(
                  onPressed: () => Navigator.of(ctx).pop(),
                  child: Text(AppLocalizations.of(context).gotIt),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
  
  Widget _buildErrorItem(IconData icon, String text) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Row(
        children: [
          Icon(icon, color: SemanticColorResolver.negative(context), size: 20),
          const SizedBox(width: 12),
          Expanded(
            child: Text(
              text,
              style: const TextStyle(fontSize: 14),
            ),
          ),
        ],
      ),
    );
  }
  
  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final cs = Theme.of(context).colorScheme;
    
    if (_loading) {
      return Scaffold(
        appBar: AppBar(
          title: Text(t.deleteBusiness),
          leading: IconButton(
            icon: const Icon(Icons.arrow_back),
            onPressed: () => Navigator.of(context).pop(),
          ),
        ),
        body: const Center(child: CircularProgressIndicator()),
      );
    }
    
    if (_deleteInfo == null) {
      return Scaffold(
        appBar: AppBar(
          title: Text(t.deleteBusiness),
          leading: IconButton(
            icon: const Icon(Icons.arrow_back),
            onPressed: () => Navigator.of(context).pop(),
          ),
        ),
        body: Center(
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(Icons.error_outline, size: 64, color: cs.error),
              const SizedBox(height: 16),
              Text(
                AppLocalizations.of(context).delBizErrorLoadingInformation,
                style: TextStyle(color: cs.error, fontSize: 16),
              ),
            ],
          ),
        ),
      );
    }
    
    final restrictions = _deleteInfo!['restrictions'] as Map<String, dynamic>;
    final stats = _deleteInfo!['statistics'] as Map<String, dynamic>;
    final business = _deleteInfo!['business'] as Map<String, dynamic>;
    final canDelete = restrictions['can_delete'] == true;
    
    return Scaffold(
      appBar: AppBar(
        title: Text(t.deleteBusiness),
        leading: IconButton(
          icon: Icon(Icons.arrow_back),
          onPressed: () => Navigator.of(context).pop(),
        ),
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // هدر هشدار
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  colors: [SemanticColorResolver.negative(context).withValues(alpha: 0.12), SemanticColorResolver.warning(context).withValues(alpha: 0.12)],
                  begin: Alignment.topRight,
                  end: Alignment.bottomLeft,
                ),
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: SemanticColorResolver.negative(context).withValues(alpha: 0.35), width: 2),
              ),
              child: Column(
                children: [
                  Icon(
                    Icons.warning_amber_rounded,
                    size: 56,
                    color: SemanticColorResolver.negative(context),
                  ),
                  SizedBox(height: 16),
                  Text(
                    AppLocalizations.of(context).delBizPermanentlyDeleteBusiness,
                    style: TextStyle(
                      fontSize: 22,
                      fontWeight: FontWeight.bold,
                      color: SemanticColorResolver.negative(context),
                    ),
                  ),
                  SizedBox(height: 8),
                  Text(
                    AppLocalizations.of(context).delBizThisActionCannotBeUndone,
                    style: TextStyle(
                      fontSize: 14,
                      color: SemanticColorResolver.negative(context),
                    ),
                  ),
                ],
              ),
            ),
            SizedBox(height: 24),
            
            // اطلاعات کسب و کار
            Card(
              elevation: 2,
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Container(
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            color: cs.primaryContainer,
                            borderRadius: BorderRadius.circular(12),
                          ),
                          child: Icon(Icons.business, color: cs.primary, size: 28),
                        ),
                        const SizedBox(width: 16),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                AppLocalizations.of(context).business,
                                style: TextStyle(
                                  fontSize: 12,
                                  color: cs.onSurfaceVariant,
                                ),
                              ),
                              const SizedBox(height: 4),
                              Text(
                                business['name'] as String,
                                style: TextStyle(
                                  fontSize: 18,
                                  fontWeight: FontWeight.bold,
                                  color: cs.onSurface,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 20),
            
            // آمار کسب و کار
            Text(
              AppLocalizations.of(context).businessStatistics,
              style: TextStyle(
                fontSize: 16,
                fontWeight: FontWeight.w600,
                color: cs.onSurface,
              ),
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: _buildStatCard(
                    icon: Icons.description,
                    label: AppLocalizations.of(context).documents,
                    value: '${stats['total_documents']}',
                    color: SemanticColorResolver.info(context),
                  ),
                ),
                SizedBox(width: 12),
                Expanded(
                  child: _buildStatCard(
                    icon: Icons.person,
                    label: AppLocalizations.of(context).people,
                    value: '${stats['total_persons']}',
                    color: SemanticColorResolver.positive(context),
                  ),
                ),
                SizedBox(width: 12),
                Expanded(
                  child: _buildStatCard(
                    icon: Icons.inventory_2,
                    label: AppLocalizations.of(context).pluginMarketplaceCategoryProductManagement,
                    value: '${stats['total_products']}',
                    color: Colors.purple,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 24),
            
            // نمایش محدودیت‌ها
            if (!canDelete) ...[
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  color: SemanticColorResolver.negative(context).withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(color: SemanticColorResolver.negative(context).withValues(alpha: 0.35)),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Icon(Icons.block, color: SemanticColorResolver.negative(context), size: 28),
                        SizedBox(width: 12),
                        Text(
                          AppLocalizations.of(context).delBizCannotDelete,
                          style: TextStyle(
                            fontSize: 18,
                            fontWeight: FontWeight.bold,
                            color: SemanticColorResolver.negative(context),
                          ),
                        ),
                      ],
                    ),
                    SizedBox(height: 16),
                    if (restrictions['has_finalized_invoices'] == true)
                      _buildRestrictionItem(
                        Icons.receipt_long,
                        AppLocalizations.of(context).delBizP0PostedInvoices('${restrictions['finalized_invoices_count']}'),
                      ),
                    if (restrictions['has_tax_workspace_invoices'] == true)
                      _buildRestrictionItem(
                        Icons.workspace_premium,
                        AppLocalizations.of(context).delBizP0InvoicesInTheTaxWorkbox('${restrictions['tax_workspace_invoices_count']}'),
                      ),
                    if (restrictions['has_locked_documents'] == true)
                      _buildRestrictionItem(
                        Icons.lock,
                        AppLocalizations.of(context).delBizP0LockedDocuments('${restrictions['locked_documents_count']}'),
                      ),
                  ],
                ),
              ),
              const SizedBox(height: 24),
            ],
            
            // اطلاعات مهم
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: cs.surfaceContainerHighest,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Icon(Icons.info_outline, color: cs.primary, size: 20),
                      const SizedBox(width: 8),
                      Text(
                        AppLocalizations.of(context).delBizImportantInformation,
                        style: TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w600,
                          color: cs.onSurface,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  _buildInfoItem(Icons.backup, AppLocalizations.of(context).delBizAnAutomaticBackupIsCreatedBefore2),
                  const SizedBox(height: 8),
                  if (_skipRestorePeriod)
                    _buildInfoItem(
                      Icons.timer_off,
                      AppLocalizations.of(context).delBizQuickDeleteNo30DayRecovery,
                    )
                  else ...[
                    _buildInfoItem(Icons.restore, AppLocalizations.of(context).delBizYouHave30DaysToRestore2),
                    const SizedBox(height: 8),
                    _buildInfoItem(Icons.delete_forever, AppLocalizations.of(context).delBizAfter30DaysItIsPermanently),
                  ],
                ],
              ),
            ),
            const SizedBox(height: 16),
            Card(
              elevation: 0,
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(12),
                side: BorderSide(color: cs.outlineVariant),
              ),
              child: CheckboxListTile(
                value: _skipRestorePeriod,
                onChanged: canDelete && !_confirming
                    ? (value) => setState(() => _skipRestorePeriod = value ?? false)
                    : null,
                controlAffinity: ListTileControlAffinity.leading,
                title: Text(
                  AppLocalizations.of(context).delBizQuickDeleteNoRecoveryWindow,
                  style: TextStyle(fontWeight: FontWeight.w600),
                ),
                subtitle: Text(
                  AppLocalizations.of(context).delBizTheBusinessIsDeletedImmediatelyAnd,
                  style: TextStyle(fontSize: 13),
                ),
                secondary: Icon(Icons.flash_on, color: _skipRestorePeriod ? SemanticColorResolver.warning(context) : cs.onSurfaceVariant),
              ),
            ),
            SizedBox(height: 24),
            
            // دکمه حذف
            SizedBox(
              width: double.infinity,
              height: 56,
              child: FilledButton.icon(
                onPressed: canDelete && !_confirming ? _deleteBusiness : null,
                icon: _confirming
                    ? const SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(
                          strokeWidth: 2,
                          valueColor: AlwaysStoppedAnimation<Color>(Colors.white),
                        ),
                      )
                    : Icon(Icons.delete_forever),
                label: Text(
                  _confirming ? AppLocalizations.of(context).delBizDeleting : t.deleteBusiness,
                  style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                ),
                style: FilledButton.styleFrom(
                  backgroundColor: SemanticColorResolver.negative(context),
                  foregroundColor: Colors.white,
                  disabledBackgroundColor: Colors.grey.shade300,
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(12),
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
  
  Widget _buildStatCard({
    required IconData icon,
    required String label,
    required String value,
    required Color color,
  }) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: color.withOpacity(0.1),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: color.withOpacity(0.3)),
      ),
      child: Column(
        children: [
          Icon(icon, color: color, size: 32),
          const SizedBox(height: 8),
          Text(
            value,
            style: TextStyle(
              fontSize: 20,
              fontWeight: FontWeight.bold,
              color: color,
            ),
          ),
          const SizedBox(height: 4),
          Text(
            label,
            style: TextStyle(
              fontSize: 12,
              color: color.withOpacity(0.8),
            ),
          ),
        ],
      ),
    );
  }
  
  Widget _buildRestrictionItem(IconData icon, String text) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Row(
        children: [
          Icon(icon, color: SemanticColorResolver.negative(context), size: 20),
          SizedBox(width: 12),
          Expanded(
            child: Text(
              text,
              style: TextStyle(
                fontSize: 14,
                color: SemanticColorResolver.negative(context),
              ),
            ),
          ),
        ],
      ),
    );
  }
  
  Widget _buildInfoItem(IconData icon, String text) {
    final cs = Theme.of(context).colorScheme;
    return Row(
      children: [
        Icon(icon, size: 16, color: cs.onSurfaceVariant),
        const SizedBox(width: 8),
        Expanded(
          child: Text(
            text,
            style: TextStyle(
              fontSize: 13,
              color: cs.onSurfaceVariant,
            ),
          ),
        ),
      ],
    );
  }
}

