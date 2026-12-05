import 'package:hesabix_ui/theme/glass.dart';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:go_router/go_router.dart';
import '../../core/api_client.dart';
import '../../utils/snackbar_helper.dart';
import '../../widgets/business_subpage_back_leading.dart';
import '../../utils/error_extractor.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';


/// صفحه مدیریت قالب‌های نوتیفیکیشن کسب‌وکار
class NotificationTemplatesPage extends StatefulWidget {
  final int businessId;

  const NotificationTemplatesPage({
    super.key,
    required this.businessId,
  });

  @override
  State<NotificationTemplatesPage> createState() => _NotificationTemplatesPageState();
}

class _NotificationTemplatesPageState extends State<NotificationTemplatesPage> {
  final _apiClient = ApiClient();
  
  bool _isLoading = true;
  List<Map<String, dynamic>> _templates = [];
  String? _errorMessage;
  
  // فیلترها
  String? _selectedChannel;
  String? _selectedStatus;
  int _currentPage = 0;
  int _totalItems = 0;
  static const int _itemsPerPage = 20;

  @override
  void initState() {
    super.initState();
    _loadTemplates();
  }

  Future<void> _loadTemplates() async {
    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });

    try {
      final query = <String, dynamic>{
        'offset': _currentPage * _itemsPerPage,
        'limit': _itemsPerPage,
      };
      if (_selectedChannel != null) query['channel'] = _selectedChannel;
      if (_selectedStatus != null) query['status'] = _selectedStatus;

      final response = await _apiClient.get<Map<String, dynamic>>(
        '/api/v1/business-notifications/businesses/${widget.businessId}/templates',
        query: query,
      );
      
      final data = response.data?['data'] as Map<String, dynamic>?;
      final items = data?['items'] as List? ?? [];
      final total = data?['total'] as int? ?? 0;
      
      setState(() {
        _templates = items.map((e) => e as Map<String, dynamic>).toList();
        _totalItems = total;
        _isLoading = false;
      });
    } catch (e) {
      setState(() {
        _errorMessage =
            appL10n().ntfTplErrorLoadingTemplatesP0('${ErrorExtractor.forContext(e, context)}');
        _isLoading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colorScheme = theme.colorScheme;

    return Scaffold(
      appBar: AppBar(
        title: Text(appL10n().settingsNotificationTemplates),
        leading: businessSubpageBackLeading(context, widget.businessId),
        actions: [
          // فیلتر کانال
          PopupMenuButton<String>(
            icon: const Icon(Icons.filter_list),
            tooltip: appL10n().ntfTplChannelFilter,
            onSelected: (value) {
              setState(() {
                _selectedChannel = value == 'all' ? null : value;
                _currentPage = 0; // بازگشت به صفحه اول
              });
              _loadTemplates();
            },
            itemBuilder: (context) => [
              PopupMenuItem(value: 'all', child: Text(appL10n().ntfTplAllChannels)),
              const PopupMenuDivider(),
              PopupMenuItem(value: 'sms', child: Text(appL10n().ntfTplSms)),
              PopupMenuItem(value: 'email', child: Text(appL10n().ntfLeftEmail)),
            ],
          ),
          // فیلتر وضعیت
          PopupMenuButton<String>(
            icon: const Icon(Icons.tune),
            tooltip: appL10n().workflowConfigFieldStatusFilter,
            onSelected: (value) {
              setState(() {
                _selectedStatus = value == 'all' ? null : value;
                _currentPage = 0; // بازگشت به صفحه اول
              });
              _loadTemplates();
            },
            itemBuilder: (context) => [
              PopupMenuItem(value: 'all', child: Text(appL10n().allStatuses)),
              const PopupMenuDivider(),
              PopupMenuItem(value: 'draft', child: Text(appL10n().ntfTplDraft)),
              PopupMenuItem(value: 'pending_approval', child: Text(appL10n().ntfTplPendingApproval)),
              PopupMenuItem(value: 'approved', child: Text(appL10n().verifyPgVerified)),
              PopupMenuItem(value: 'rejected', child: Text(appL10n().ntfTplRejected)),
            ],
          ),
          // راهنما
          IconButton(
            icon: const Icon(Icons.help_outline),
            tooltip: appL10n().taxSettingsTabGuide,
            onPressed: () => _showHelp(),
          ),
        ],
      ),
      body: _buildBody(theme, colorScheme),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => _createTemplate(),
        icon: const Icon(Icons.add),
        label: Text(appL10n().oaNewTemplate),
      ),
    );
  }

  Widget _buildBody(ThemeData theme, ColorScheme colorScheme) {
    if (_isLoading) {
      return const Center(child: CircularProgressIndicator());
    }

    if (_errorMessage != null) {
      return Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(Icons.error_outline, size: 64, color: colorScheme.error),
            const SizedBox(height: 16),
            Text(_errorMessage!, textAlign: TextAlign.center),
            const SizedBox(height: 16),
            ElevatedButton.icon(
              onPressed: _loadTemplates,
              icon: const Icon(Icons.refresh),
              label: Text(appL10n().loanFacilityRetry),
            ),
          ],
        ),
      );
    }

    if (_templates.isEmpty) {
      return Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(Icons.notifications_off, size: 80, color: colorScheme.primary.withOpacity(0.3)),
            const SizedBox(height: 16),
            Text(appL10n().ntfTplNoTemplatesYet, style: theme.textTheme.titleLarge),
            const SizedBox(height: 8),
            Text(
              appL10n().ntfTplCreateNotificationTemplatesToSendSms,
              style: theme.textTheme.bodyMedium,
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 24),
            ElevatedButton.icon(
              onPressed: _createTemplate,
              icon: const Icon(Icons.add),
              label: Text(appL10n().ntfTplCreateFirstTemplate),
            ),
          ],
        ),
      );
    }

    return RefreshIndicator(
      onRefresh: _loadTemplates,
      child: Column(
        children: [
          Expanded(
            child: ListView.builder(
              padding: const EdgeInsets.all(16),
              itemCount: _templates.length,
              itemBuilder: (context, index) {
                return _buildTemplateCard(_templates[index], theme, colorScheme);
              },
            ),
          ),
          // Pagination
          if (_totalItems > _itemsPerPage)
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: colorScheme.surface,
                border: Border(top: BorderSide(color: colorScheme.outline.withOpacity(0.2))),
              ),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  IconButton(
                    icon: const Icon(Icons.chevron_right),
                    onPressed: _currentPage > 0
                        ? () {
                            setState(() => _currentPage--);
                            _loadTemplates();
                          }
                        : null,
                    tooltip: appL10n().previousPage,
                  ),
                  Text(
                    appL10n().aAdminOperationsPagesP0OfP1('${_currentPage + 1}', '${(_totalItems / _itemsPerPage).ceil()}'),
                    style: theme.textTheme.bodyMedium,
                  ),
                  IconButton(
                    icon: const Icon(Icons.chevron_left),
                    onPressed: (_currentPage + 1) * _itemsPerPage < _totalItems
                        ? () {
                            setState(() => _currentPage++);
                            _loadTemplates();
                          }
                        : null,
                    tooltip: appL10n().nextPage,
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildTemplateCard(Map<String, dynamic> template, ThemeData theme, ColorScheme colorScheme) {
    final name = template['name'] as String? ?? '';
    final channel = template['channel'] as String? ?? '';
    final status = template['status'] as String? ?? '';
    final approvalStatus = template['approval_status'] as String? ?? '';
    final isActive = template['is_active'] as bool? ?? false;
    final eventType = template['event_type'] as String? ?? '';

    final channelIcon = channel == 'sms' ? Icons.sms : Icons.email;
    final statusColor = _getStatusColor(status, isActive);
    final statusLabel = _getStatusLabel(status, approvalStatus);

    final isDraftOrRejected = status == 'draft' || status == 'rejected';

    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: InkWell(
        onTap: () => _viewTemplate(template),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Icon(channelIcon, color: colorScheme.primary),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Text(
                      name,
                      style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold),
                    ),
                  ),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                    decoration: BoxDecoration(
                      color: statusColor.withOpacity(0.1),
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: statusColor),
                    ),
                    child: Text(
                      statusLabel,
                      style: TextStyle(color: statusColor, fontSize: 12, fontWeight: FontWeight.bold),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Row(
                children: [
                  Icon(Icons.event, size: 16, color: Colors.grey[600]),
                  const SizedBox(width: 4),
                  Expanded(
                    child: Text(
                      appL10n().ntfLeftEventP0('${eventType}'),
                      style: theme.textTheme.bodyMedium?.copyWith(color: Colors.grey[600]),
                    ),
                  ),
                ],
              ),
              if (template['description'] != null) ...[
                const SizedBox(height: 4),
                Text(
                  template['description'] as String,
                  style: theme.textTheme.bodySmall?.copyWith(color: Colors.grey[600]),
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                ),
              ],
              const SizedBox(height: 8),
              // اطلاعات اضافی
              Wrap(
                spacing: 8,
                runSpacing: 4,
                children: [
                  if (template['daily_limit'] != null)
                    Chip(
                      label: Text(appL10n().ntfTplDailyLimitP0('${template['daily_limit']}')),
                      materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
                      visualDensity: VisualDensity.compact,
                      labelStyle: theme.textTheme.bodySmall,
                    ),
                  if (template['is_automated'] == true)
                    Chip(
                      label: Text(appL10n().bizInfoAutomatic),
                      materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
                      visualDensity: VisualDensity.compact,
                      labelStyle: theme.textTheme.bodySmall,
                      avatar: const Icon(Icons.autorenew, size: 16),
                    ),
                  if (template['ai_confidence_score'] != null)
                    Chip(
                      label: Text('AI: ${(template['ai_confidence_score'] as num).toStringAsFixed(0)}%'),
                      materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
                      visualDensity: VisualDensity.compact,
                      labelStyle: theme.textTheme.bodySmall,
                      avatar: const Icon(Icons.smart_toy, size: 16),
                    ),
                ],
              ),
              const SizedBox(height: 4),
              // تاریخ
              if (template['created_at'] != null)
                Text(
                  appL10n().priceListCreatedP0('${_formatDate(template['created_at']?.toString())}'),
                  style: theme.textTheme.bodySmall?.copyWith(color: Colors.grey[500], fontSize: 11),
                ),
              // دکمه‌های اقدام برای پیش‌نویس و رد شده: ارسال برای تایید + ویرایش
              if (isDraftOrRejected) ...[
                const SizedBox(height: 12),
                const Divider(height: 1),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: () => _viewTemplate(template),
                        icon: const Icon(Icons.info_outline, size: 18),
                        label: Text(appL10n().crmNoteTabDetails),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: FilledButton.icon(
                        onPressed: () => _submitForApproval(template['id'] as int),
                        icon: const Icon(Icons.send, size: 18),
                        label: Text(appL10n().ntfTplSubmitForApproval),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: () => _openEditPage(template['id'] as int),
                        icon: const Icon(Icons.edit, size: 18),
                        label: Text(appL10n().reportTemplateEdit),
                      ),
                    ),
                  ],
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _openEditPage(int templateId) async {
    final result = await context.push<bool>(
      '/business/${widget.businessId}/notification-templates/$templateId/edit',
    );
    if (result == true && mounted) _loadTemplates();
  }

  Color _getStatusColor(String status, bool isActive) {
    if (!isActive) return Colors.grey;
    switch (status) {
      case 'approved': return SemanticColorResolver.positive(context);
      case 'pending_approval': return SemanticColorResolver.warning(context);
      case 'rejected': return SemanticColorResolver.negative(context);
      default: return Colors.grey;
    }
  }

  String _getStatusLabel(String status, String approvalStatus) {
    if (status == 'approved') {
      if (approvalStatus == 'ai_approved') return appL10n().ntfTplApprovedAi;
      if (approvalStatus == 'admin_approved') return appL10n().verifyPgVerified;
      return appL10n().ntfTplActive;
    }
    if (status == 'pending_approval') return appL10n().ntfTplUnderReview;
    if (status == 'rejected') return appL10n().ntfTplRejected;
    if (status == 'draft') return appL10n().ntfTplDraft;
    return status;
  }

  void _viewTemplate(Map<String, dynamic> template) async {
    // پیش‌نویس و رد شده: نمایش جزئیات (دلیل رد، محتوا) با دکمه‌های ارسال برای تایید و ویرایش
    // تایید شده / در انتظار تایید: فقط نمایش جزئیات
    _showTemplateDetails(template);
  }

  void _createTemplate() async {
    final result = await context.push(
      '/business/${widget.businessId}/notification-templates/new',
    );
    
    if (result == true) {
      _loadTemplates();
    }
  }
  
  void _showTemplateDetails(Map<String, dynamic> template) {
    final name = template['name'] as String? ?? '';
    final code = template['code'] as String? ?? '-';
    final eventType = template['event_type'] as String? ?? '-';
    final channel = template['channel'] as String? ?? '-';
    final status = template['status'] as String? ?? '-';
    final body = template['body'] as String? ?? '';
    final rejectionReason = template['rejection_reason'] as String?;
    final adminNotes = template['admin_review_notes'] as String?;
    final rawId = template['id'];
    final templateId = rawId is int ? rawId : int.tryParse(rawId?.toString() ?? '');

    showGlassDialog(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(name.isEmpty ? appL10n().workflowTemplateDefault : name),
        content: SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(appL10n().rpCodeP0('${code}')),
              Text(appL10n().ntfLeftEventP0('${eventType}')),
              Text(appL10n().ntfTplChannelP0('${channel}')),
              Text(appL10n().personDlgStatusP0('${status}')),
              // نمایش توضیحات/یادداشت برای مالک (دلیل تایید یا رد + نظر AI)
              if ((rejectionReason?.trim().isNotEmpty == true) ||
                  (adminNotes?.trim().isNotEmpty == true)) ...[
                SizedBox(height: 12),
                const Divider(),
                Text(appL10n().ntfTplReviewNotesForTheBusinessOwner, style: TextStyle(fontWeight: FontWeight.bold)),
                const SizedBox(height: 6),
                if (rejectionReason != null && rejectionReason.trim().isNotEmpty) ...[
                  SelectableText(
                    rejectionReason,
                    style: Theme.of(context).textTheme.bodyMedium?.copyWith(color: SemanticColorResolver.negative(context)),
                  ),
                  if (adminNotes != null && adminNotes.trim().isNotEmpty) const SizedBox(height: 8),
                ],
                if (adminNotes != null && adminNotes.trim().isNotEmpty)
                  SelectableText(
                    adminNotes,
                    style: Theme.of(context).textTheme.bodyMedium,
                  ),
              ],
              const Divider(),
              Text(appL10n().aNotificationModerationQueuePageContent, style: TextStyle(fontWeight: FontWeight.bold)),
              const SizedBox(height: 8),
              Text(body),
              if ((status == 'draft' || status == 'rejected') && templateId != null && templateId > 0) ...[
                const SizedBox(height: 16),
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: () {
                          Navigator.pop(context);
                          _openEditPage(templateId);
                        },
                        icon: const Icon(Icons.edit, size: 18),
                        label: Text(appL10n().reportTemplateEdit),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: FilledButton.icon(
                        onPressed: () {
                          Navigator.pop(context);
                          _submitForApproval(templateId);
                        },
                        icon: const Icon(Icons.send, size: 18),
                        label: Text(appL10n().ntfTplSubmitForApproval),
                      ),
                    ),
                  ],
                ),
              ],
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: Text(appL10n().close),
          ),
        ],
      ),
    );
  }
  
  Future<void> _submitForApproval(int templateId) async {
    try {
      await _apiClient.post(
        '/api/v1/business-notifications/businesses/${widget.businessId}/templates/$templateId/submit-for-approval',
      );
      
      if (mounted) {
        SnackBarHelper.showSuccess(context, message: appL10n().ntfTplTheTemplateWasSubmittedForApproval);
        _loadTemplates();
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(context, message: appL10n().docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
      }
    }
  }

  void _showHelp() {
    showGlassDialog(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(appL10n().ntfTplNotificationTemplatesGuide),
        content: SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(appL10n().ntfTplNotificationTemplatesLetYouSendCustomers),
              SizedBox(height: 16),
              Text(appL10n().ntfTplFeatures, style: TextStyle(fontWeight: FontWeight.bold)),
              SizedBox(height: 8),
              Text(appL10n().ntfTplUseVariablesSuchAsCustomerName),
              Text(appL10n().ntfTplAutomaticAiApproval),
              Text(appL10n().ntfTplSpamPrevention),
              Text(appL10n().ntfTplDailySendLimit),
              SizedBox(height: 16),
              Text(appL10n().ntfTplNote, style: TextStyle(fontWeight: FontWeight.bold)),
              SizedBox(height: 8),
              Text(appL10n().ntfTplTemplatesAreReviewedBeforeActivationTo),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: Text(appL10n().gotIt),
          ),
        ],
      ),
    );
  }

  String _formatDate(String? isoDate) {
    if (isoDate == null || isoDate.isEmpty) return '-';
    try {
      final date = DateTime.parse(isoDate);
      final persianDate = '${date.year}/${date.month.toString().padLeft(2, '0')}/${date.day.toString().padLeft(2, '0')}';
      return persianDate;
    } catch (e) {
      return isoDate.length >= 10 ? isoDate.substring(0, 10) : isoDate;
    }
  }
}

