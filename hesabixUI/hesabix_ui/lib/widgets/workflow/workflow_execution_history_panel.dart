import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:flutter/services.dart' show Clipboard, ClipboardData;
import 'package:intl/intl.dart';
import '../../l10n/app_localizations.dart';
import '../../models/workflow_editor_models.dart';
import '../../services/workflow_service.dart';
import 'workflow_analytics_dialog.dart';
import 'workflow_timeline_dialog.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import '../../utils/workflow_log_clipboard.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';


/// Panel برای نمایش تاریخچه اجرای workflow
class WorkflowExecutionHistoryPanel extends StatefulWidget {
  final int businessId;
  final int workflowId;
  final List<WorkflowNodeModel>? nodes;
  /// ترتیب `executed_nodes` از بک‌اند؛ هایلیت یکجای نودها و یال‌های مسیر
  final void Function(List<String> executedNodeIds)? onExecutedNodesHighlight;
  /// پاک کردن هایلیت نود/یال روی بوم بدون بستن کشو
  final VoidCallback? onClearCanvasHighlight;

  const WorkflowExecutionHistoryPanel({
    super.key,
    required this.businessId,
    required this.workflowId,
    this.nodes,
    this.onExecutedNodesHighlight,
    this.onClearCanvasHighlight,
  });

  @override
  State<WorkflowExecutionHistoryPanel> createState() => _WorkflowExecutionHistoryPanelState();
}

class _WorkflowExecutionHistoryPanelState extends State<WorkflowExecutionHistoryPanel> {
  final WorkflowService _workflowService = WorkflowService();
  bool _loading = false;
  List<Map<String, dynamic>> _executions = [];
  Map<String, dynamic>? _selectedExecution;
  List<Map<String, dynamic>> _logs = [];
  int _page = 1;
  final int _pageSize = 20;

  @override
  void initState() {
    super.initState();
    _loadExecutions();
  }

  Future<void> _loadExecutions() async {
    setState(() => _loading = true);
    try {
      final result = await _workflowService.listExecutions(
        businessId: widget.businessId,
        workflowId: widget.workflowId,
        page: _page,
        pageSize: _pageSize,
      );
      setState(() {
        _executions = (result['items'] as List?)?.cast<Map<String, dynamic>>() ?? [];
        _loading = false;
      });
    } catch (e) {
      setState(() => _loading = false);
      if (mounted) {
        SnackBarHelper.show(
          context,
          message:
              '${AppLocalizations.of(context).workflowErrorLoadHistory}: ${ErrorExtractor.forContext(e, context)}',
        );
      }
    }
  }

  Future<void> _copyAllLogsToClipboard() async {
    if (_logs.isEmpty) return;
    final text = formatWorkflowExecutionLogsForClipboard(_logs);
    await Clipboard.setData(ClipboardData(text: text));
    if (!mounted) return;
    SnackBarHelper.show(
      context,
      message: AppLocalizations.of(context).reportTemplateCopied,
    );
  }

  Future<void> _copyOneLogToClipboard(Map<String, dynamic> log) async {
    final text = formatWorkflowExecutionLogForClipboard(log);
    await Clipboard.setData(ClipboardData(text: text));
    if (!mounted) return;
    SnackBarHelper.show(
      context,
      message: AppLocalizations.of(context).reportTemplateCopied,
    );
  }

  Future<void> _loadLogs(int executionId) async {
    try {
      final logs = await _workflowService.getExecutionLogs(
        businessId: widget.businessId,
        workflowId: widget.workflowId,
        executionId: executionId,
      );
      setState(() {
        _logs = logs;
      });
    } catch (e) {
      if (mounted) {
        SnackBarHelper.show(
          context,
          message:
              '${AppLocalizations.of(context).workflowErrorLoadLogs}: ${ErrorExtractor.forContext(e, context)}',
        );
      }
    }
  }

  void _selectExecution(Map<String, dynamic> execution) {
    setState(() {
      _selectedExecution = execution;
    });
    final executionId = execution['id'] as int?;
    if (executionId != null) {
      _loadLogs(executionId);

      final executionData = execution['execution_data'] as Map<String, dynamic>?;
      final executedNodes = executionData?['executed_nodes'] as List<dynamic>?;
      widget.onExecutedNodesHighlight?.call(
        executedNodes?.map((e) => e.toString()).toList() ?? const [],
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    
    return Container(
      width: 400,
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        border: Border(
          left: BorderSide(color: theme.dividerColor),
        ),
      ),
      child: Column(
        children: [
          // Header
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: theme.colorScheme.surfaceVariant,
              border: Border(
                bottom: BorderSide(color: theme.dividerColor),
              ),
            ),
            child: Row(
              children: [
                Icon(Icons.history, color: theme.colorScheme.primary),
                const SizedBox(width: 8),
                Text(
                  AppLocalizations.of(context).workflowExecutionHistory,
                  style: theme.textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const Spacer(),
                if (widget.onClearCanvasHighlight != null)
                  IconButton(
                    icon: const Icon(Icons.layers_clear_outlined),
                    onPressed: widget.onClearCanvasHighlight,
                    tooltip: AppLocalizations.of(context).workflowHistoryClearCanvasHighlight,
                  ),
                IconButton(
                  icon: const Icon(Icons.analytics_outlined),
                  onPressed: () {
                    showDialog(
                      context: context,
                      builder: (context) => WorkflowAnalyticsDialog(
                        businessId: widget.businessId,
                        workflowId: widget.workflowId,
                      ),
                    );
                  },
                  tooltip: AppLocalizations.of(context).workflowAnalyticsTitle,
                ),
                IconButton(
                  icon: const Icon(Icons.refresh),
                  onPressed: _loadExecutions,
                  tooltip: AppLocalizations.of(context).refresh,
                ),
              ],
            ),
          ),
          // Content
          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : _executions.isEmpty
                    ? Center(
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Icon(
                              Icons.history,
                              size: 48,
                              color: theme.colorScheme.onSurfaceVariant,
                            ),
                            const SizedBox(height: 16),
                            Text(
                              AppLocalizations.of(context).wfHistNoRunsFound,
                              style: theme.textTheme.bodyMedium?.copyWith(
                                color: theme.colorScheme.onSurfaceVariant,
                              ),
                            ),
                          ],
                        ),
                      )
                    : Row(
                        children: [
                          // لیست اجراها
                          Expanded(
                            flex: 1,
                            child: ListView.builder(
                              itemCount: _executions.length,
                              itemBuilder: (context, index) {
                                final execution = _executions[index];
                                final isSelected = _selectedExecution?['id'] == execution['id'];
                                return _buildExecutionItem(execution, isSelected);
                              },
                            ),
                          ),
                          // جزئیات و لاگ‌ها
                          if (_selectedExecution != null)
                            Container(
                              width: 1,
                              color: theme.dividerColor,
                            ),
                          if (_selectedExecution != null)
                            Expanded(
                              flex: 1,
                              child: _buildExecutionDetails(),
                            ),
                        ],
                      ),
          ),
        ],
      ),
    );
  }

  Widget _buildExecutionItem(Map<String, dynamic> execution, bool isSelected) {
    final theme = Theme.of(context);
    final status = execution['status']?.toString() ?? '';
    final startedAt = execution['started_at']?.toString();
    final completedAt = execution['completed_at']?.toString();
    
    Color statusColor;
    IconData statusIcon;
    switch (status) {
      case AppLocalizations.of(context).woocommerceOrderStatusCompleted:
      case 'completed':
        statusColor = SemanticColorResolver.positive(context);
        statusIcon = Icons.check_circle;
        break;
      case AppLocalizations.of(context).statusFailed:
      case 'failed':
        statusColor = SemanticColorResolver.negative(context);
        statusIcon = Icons.error;
        break;
      case AppLocalizations.of(context).aiSubagentStatusRunning:
      case 'running':
        statusColor = SemanticColorResolver.info(context);
        statusIcon = Icons.sync;
        break;
      default:
        statusColor = Colors.grey;
        statusIcon = Icons.pending;
    }

    DateTime? startDate;
    if (startedAt != null) {
      try {
        startDate = DateTime.parse(startedAt);
      } catch (e) {
        // ignore
      }
    }

    return InkWell(
      onTap: () => _selectExecution(execution),
      child: Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: isSelected 
              ? theme.colorScheme.primaryContainer.withOpacity(0.3)
              : null,
          border: Border(
            left: BorderSide(
              color: isSelected ? theme.colorScheme.primary : Colors.transparent,
              width: 3,
            ),
          ),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(statusIcon, size: 16, color: statusColor),
                SizedBox(width: 8),
                Expanded(
                  child: Text(
                    status,
                    style: theme.textTheme.bodyMedium?.copyWith(
                      fontWeight: FontWeight.bold,
                      color: statusColor,
                    ),
                  ),
                ),
              ],
            ),
            if (startDate != null) ...[
              const SizedBox(height: 4),
              Text(
                DateFormat('yyyy/MM/dd HH:mm').format(startDate),
                style: theme.textTheme.bodySmall?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
            ],
            if (execution['error_message'] != null) ...[
              const SizedBox(height: 4),
              Text(
                execution['error_message'].toString(),
                style: theme.textTheme.bodySmall?.copyWith(
                  color: SemanticColorResolver.negative(context),
                ),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildExecutionDetails() {
    final theme = Theme.of(context);
    if (_selectedExecution == null) return const SizedBox();

    return Column(
      children: [
        // Header جزئیات
        Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: theme.colorScheme.surfaceVariant,
            border: Border(
              bottom: BorderSide(color: theme.dividerColor),
            ),
          ),
          child: Row(
            children: [
              Text(
                AppLocalizations.of(context).aSystemScriptsPageRun,
                style: theme.textTheme.titleSmall?.copyWith(
                  fontWeight: FontWeight.bold,
                ),
              ),
              const Spacer(),
              IconButton(
                icon: const Icon(Icons.timeline, size: 18),
                onPressed: () {
                  final executionId = _selectedExecution!['id'] as int?;
                  if (executionId != null) {
                    showDialog(
                      context: context,
                      builder: (context) => WorkflowTimelineDialog(
                        businessId: widget.businessId,
                        workflowId: widget.workflowId,
                        executionId: executionId,
                      ),
                    );
                  }
                },
                tooltip: AppLocalizations.of(context).wfHistViewTimeline,
              ),
              IconButton(
                icon: const Icon(Icons.close, size: 18),
                onPressed: () {
                  setState(() {
                    _selectedExecution = null;
                    _logs = [];
                  });
                },
                tooltip: AppLocalizations.of(context).close,
              ),
            ],
          ),
        ),
        // محتوای جزئیات
        Expanded(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _buildDetailRow(AppLocalizations.of(context).loanFacilitySummaryStatus, _selectedExecution!['status']?.toString() ?? ''),
                SizedBox(height: 8),
                if (_selectedExecution!['started_at'] != null)
                  _buildDetailRow(
                    AppLocalizations.of(context).workflowConfigFieldStart,
                    _formatDate(_selectedExecution!['started_at']?.toString()),
                  ),
                if (_selectedExecution!['completed_at'] != null) ...[
                  const SizedBox(height: 8),
                  _buildDetailRow(
                    AppLocalizations.of(context).workflowConfigFieldEnd,
                    _formatDate(_selectedExecution!['completed_at']?.toString()),
                  ),
                ],
                if (_selectedExecution!['error_message'] != null) ...[
                  const SizedBox(height: 8),
                  Container(
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(
                      color: SemanticColorResolver.negative(context).withValues(alpha: 0.1),
                      borderRadius: BorderRadius.circular(4),
                    ),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Icon(Icons.error, size: 16, color: SemanticColorResolver.negative(context)),
                        SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            _selectedExecution!['error_message'].toString(),
                            style: theme.textTheme.bodySmall?.copyWith(
                              color: SemanticColorResolver.negative(context),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
                const Divider(),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Text(
                      AppLocalizations.of(context).wfHistRunLogs,
                      style: theme.textTheme.titleSmall?.copyWith(
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    const Spacer(),
                    IconButton(
                      icon: const Icon(Icons.copy_all_outlined, size: 20),
                      visualDensity: VisualDensity.compact,
                      padding: EdgeInsets.zero,
                      constraints: const BoxConstraints(
                        minWidth: 32,
                        minHeight: 32,
                      ),
                      tooltip: AppLocalizations.of(context).workflowExecutionLogsCopyAll,
                      onPressed: _logs.isEmpty ? null : _copyAllLogsToClipboard,
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                if (_logs.isEmpty)
                  Padding(
                    padding: const EdgeInsets.all(16),
                    child: Text(
                      AppLocalizations.of(context).workflowNoLogs,
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: theme.colorScheme.onSurfaceVariant,
                      ),
                    ),
                  )
                else
                  ..._logs.map((log) => _buildLogItem(log)),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildDetailRow(String label, String value) {
    final theme = Theme.of(context);
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(
          width: 80,
          child: Text(
            '$label:',
            style: theme.textTheme.bodySmall?.copyWith(
              fontWeight: FontWeight.bold,
              color: theme.colorScheme.onSurfaceVariant,
            ),
          ),
        ),
        Expanded(
          child: Text(
            value,
            style: theme.textTheme.bodySmall,
          ),
        ),
      ],
    );
  }

  Widget _buildLogItem(Map<String, dynamic> log) {
    final theme = Theme.of(context);
    final level = log['level']?.toString() ?? 'info';
    final message = log['message']?.toString() ?? '';
    final createdAt = log['created_at']?.toString();

    Color levelColor;
    IconData levelIcon;
    switch (level.toLowerCase()) {
      case 'error':
        levelColor = SemanticColorResolver.negative(context);
        levelIcon = Icons.error;
        break;
      case 'warning':
        levelColor = SemanticColorResolver.warning(context);
        levelIcon = Icons.warning;
        break;
      case 'info':
        levelColor = SemanticColorResolver.info(context);
        levelIcon = Icons.info;
        break;
      default:
        levelColor = Colors.grey;
        levelIcon = Icons.circle;
    }

    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(8),
      decoration: BoxDecoration(
        color: levelColor.withOpacity(0.1),
        borderRadius: BorderRadius.circular(4),
        border: Border.all(color: levelColor.withOpacity(0.3)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(levelIcon, size: 14, color: levelColor),
              const SizedBox(width: 4),
              Text(
                level.toUpperCase(),
                style: theme.textTheme.bodySmall?.copyWith(
                  color: levelColor,
                  fontWeight: FontWeight.bold,
                ),
              ),
              const Spacer(),
              IconButton(
                icon: const Icon(Icons.copy_outlined, size: 18),
                visualDensity: VisualDensity.compact,
                padding: EdgeInsets.zero,
                constraints: const BoxConstraints(
                  minWidth: 32,
                  minHeight: 32,
                ),
                tooltip: AppLocalizations.of(context).workflowExecutionLogCopyOne,
                onPressed: () => _copyOneLogToClipboard(log),
              ),
              if (createdAt != null)
                Text(
                  _formatDate(createdAt),
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: theme.colorScheme.onSurfaceVariant,
                    fontSize: 10,
                  ),
                ),
            ],
          ),
          const SizedBox(height: 4),
          Text(
            message,
            style: theme.textTheme.bodySmall,
          ),
        ],
      ),
    );
  }

  String _formatDate(String? dateStr) {
    if (dateStr == null) return '';
    try {
      final date = DateTime.parse(dateStr);
      return DateFormat('yyyy/MM/dd HH:mm:ss').format(date);
    } catch (e) {
      return dateStr;
    }
  }
}

