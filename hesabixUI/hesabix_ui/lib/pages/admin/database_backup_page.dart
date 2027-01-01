import 'dart:async';

import 'package:hesabix_ui/core/file_pick.dart';
import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/services/admin_system_settings_service.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'admin_compact_scaffold.dart';
import 'package:hesabix_ui/theme/tokens/extensions.dart';
import 'package:hesabix_ui/services/bytes_export/bytes_export_service.dart';

class DatabaseBackupPage extends StatefulWidget {
  const DatabaseBackupPage({super.key});

  @override
  State<DatabaseBackupPage> createState() => _DatabaseBackupPageState();
}

class _DatabaseBackupPageState extends State<DatabaseBackupPage> {
  final _service = AdminSystemSettingsService(ApiClient());
  final _restoreConfirmationController = TextEditingController();
  final _retentionController = TextEditingController(text: '7');

  bool _isLoading = false;
  String? _loadingAction;
  bool _loadingPage = true;
  List<Map<String, dynamic>> _storageConfigs = [];
  List<Map<String, dynamic>> _history = [];
  Map<String, dynamic> _schedule = {};
  String _destinationId = '';
  String _scheduleDestinationId = '';
  bool _scheduleEnabled = false;
  String _frequency = 'daily';
  int _hour = 3;
  int _weekday = 4;

  String? _backupJobId;
  Map<String, dynamic>? _backupJobStatus;
  Timer? _backupJobTimer;

  List<int>? _restoreFileBytes;
  String? _restoreFilename;
  String? _restorePhraseError;
  String? _restoreJobId;
  Map<String, dynamic>? _restoreJobStatus;
  Timer? _restoreJobTimer;

  @override
  void initState() {
    super.initState();
    _reload();
  }

  @override
  void dispose() {
    _restoreConfirmationController.dispose();
    _retentionController.dispose();
    _backupJobTimer?.cancel();
    _restoreJobTimer?.cancel();
    super.dispose();
  }

  Future<void> _reload() async {
    setState(() => _loadingPage = true);
    try {
      final api = ApiClient();
      final response = await api.get('/api/v1/admin/files/storage-configs/');
      final configs = <Map<String, dynamic>>[];
      if (response.data != null &&
          response.data['success'] == true &&
          response.data['data'] != null) {
        for (final item in (response.data['data']['configs'] as List<dynamic>)) {
          final config = Map<String, dynamic>.from(item as Map);
          final type = (config['storage_type'] as String?)?.toLowerCase() ?? '';
          if (config['is_active'] == true && (type == 'ftp' || type == 's3')) {
            configs.add(config);
          }
        }
      }
      final history = await _service.listDatabaseBackups();
      final schedule = await _service.getDatabaseBackupSchedule();
      if (!mounted) return;
      setState(() {
        _storageConfigs = configs;
        _history = history;
        _applySchedule(schedule);
      });
      _resumeRunningBackup();
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: ErrorExtractor.extractErrorMessage(e, appL10n()),
        );
      }
    } finally {
      if (mounted) setState(() => _loadingPage = false);
    }
  }

  void _applySchedule(Map<String, dynamic> schedule) {
    _schedule = schedule;
    _scheduleEnabled = schedule['enabled'] == true;
    _frequency = schedule['frequency'] == 'weekly' ? 'weekly' : 'daily';
    _hour = (schedule['hour'] as num?)?.toInt() ?? 3;
    _weekday = (schedule['weekday'] as num?)?.toInt() ?? 4;
    _retentionController.text = '${(schedule['retention_count'] as num?)?.toInt() ?? 7}';
    _scheduleDestinationId = (schedule['storage_config_id'] as String?) ?? '';
  }

  void _resumeRunningBackup() {
    Map<String, dynamic>? running;
    for (final item in _history) {
      final status = item['status'] as String?;
      if (status == 'queued' || status == 'running') {
        running = item;
        break;
      }
    }
    final jobId = running?['job_id'] as String?;
    if (jobId == null || jobId.isEmpty || _backupJobId == jobId) return;
    setState(() {
      _backupJobId = jobId;
      _backupJobStatus = {'state': running?['status'], 'message': appL10n().aDatabaseBackupPageRunning};
    });
    _backupJobTimer?.cancel();
    _backupJobTimer = Timer.periodic(const Duration(seconds: 2), (_) => _pollBackupJob());
    _pollBackupJob();
  }

  String _destinationLabel(Map<String, dynamic> config) {
    final name = config['name'] as String? ?? '';
    final type = (config['storage_type'] as String? ?? '').toUpperCase();
    return '$name · $type';
  }

  String _weekdayLabel(int weekday) {
    final t = appL10n();
    switch (weekday) {
      case 0:
        return t.calWeekdayMonday;
      case 1:
        return t.calWeekdayTuesday;
      case 2:
        return t.calWeekdayWednesday;
      case 3:
        return t.calWeekdayThursday;
      case 4:
        return t.calWeekdayFriday;
      case 5:
        return t.calWeekdaySaturday;
      default:
        return t.calWeekdaySunday;
    }
  }

  String _statusLabel(String? status) {
    final t = appL10n();
    switch (status) {
      case 'succeeded':
        return t.aDatabaseBackupPageSucceeded;
      case 'failed':
        return t.aDatabaseBackupPageFailed;
      case 'running':
        return t.aDatabaseBackupPageRunning;
      default:
        return t.aDatabaseBackupPageQueued;
    }
  }

  String _formatSize(num? bytes) {
    if (bytes == null) return '—';
    if (bytes < 1024) return '$bytes B';
    if (bytes < 1024 * 1024) return '${(bytes / 1024).toStringAsFixed(1)} KB';
    if (bytes < 1024 * 1024 * 1024) return '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB';
    return '${(bytes / (1024 * 1024 * 1024)).toStringAsFixed(2)} GB';
  }

  Future<void> _startBackup() async {
    setState(() {
      _isLoading = true;
      _loadingAction = 'backup';
    });
    try {
      final result = await _service.startDatabaseBackup(
        storageConfigId: _destinationId.isEmpty ? null : _destinationId,
      );
      final jobId = result['job_id'] as String?;
      if (!mounted) return;
      setState(() {
        _backupJobId = jobId;
        _backupJobStatus = {'state': 'queued', 'message': appL10n().aDatabaseBackupPageQueued};
      });
      _backupJobTimer?.cancel();
      if (jobId != null) {
        _backupJobTimer = Timer.periodic(const Duration(seconds: 2), (_) => _pollBackupJob());
        _pollBackupJob();
      }
      SnackBarHelper.showSuccess(context, message: appL10n().aDatabaseBackupPageStarted);
      await _refreshHistory();
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: ErrorExtractor.extractErrorMessage(e, appL10n()),
        );
      }
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
          _loadingAction = null;
        });
      }
    }
  }

  void _pollBackupJob() {
    final jobId = _backupJobId;
    if (jobId == null) return;
    _service.getJobStatus(jobId).then((status) async {
      if (!mounted) return;
      setState(() => _backupJobStatus = status);
      var state = status['state'] as String?;
      if (state != 'succeeded' && state != 'failed') {
        await _refreshHistory();
        if (!mounted) return;
        Map<String, dynamic>? current;
        for (final item in _history) {
          if (item['job_id'] == jobId) {
            current = item;
            break;
          }
        }
        final rowStatus = current?['status'] as String?;
        if (rowStatus == 'succeeded' || rowStatus == 'failed') {
          state = rowStatus;
          if (rowStatus == 'failed') {
            status = {
              ...status,
              'state': 'failed',
              'error': current?['error_message'] ?? status['error'],
            };
            setState(() => _backupJobStatus = status);
          }
        }
      }
      if (state == 'succeeded' || state == 'failed') {
        _backupJobTimer?.cancel();
        _backupJobTimer = null;
        await _refreshHistory();
        if (!mounted) return;
        if (state == 'succeeded') {
          SnackBarHelper.showSuccess(context, message: appL10n().aDatabaseBackupPageSucceeded);
        } else {
          final errVal = status['error'];
          final err = errVal is Map
              ? (errVal['message'] as String?) ?? errVal.toString()
              : (errVal as String?) ?? appL10n().aDatabaseBackupPageFailed;
          SnackBarHelper.showError(context, message: err);
        }
      }
    }).catchError((_) {
      if (mounted) _backupJobTimer?.cancel();
    });
  }

  Future<void> _refreshHistory() async {
    final history = await _service.listDatabaseBackups();
    final schedule = await _service.getDatabaseBackupSchedule();
    if (!mounted) return;
    setState(() {
      _history = history;
      _schedule = schedule;
    });
  }

  Future<void> _saveSchedule() async {
    final retention = int.tryParse(_retentionController.text.trim()) ?? 7;
    setState(() {
      _isLoading = true;
      _loadingAction = 'schedule';
    });
    try {
      final saved = await _service.saveDatabaseBackupSchedule({
        'enabled': _scheduleEnabled,
        'frequency': _frequency,
        'hour': _hour,
        'weekday': _weekday,
        'retention_count': retention,
        'storage_config_id': _scheduleDestinationId.isEmpty ? null : _scheduleDestinationId,
      });
      if (!mounted) return;
      setState(() => _applySchedule(saved));
      SnackBarHelper.showSuccess(context, message: appL10n().save);
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: ErrorExtractor.extractErrorMessage(e, appL10n()),
        );
      }
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
          _loadingAction = null;
        });
      }
    }
  }

  Future<void> _downloadBackup(Map<String, dynamic> item) async {
    final id = item['id'] as String?;
    final filename = item['filename'] as String? ?? 'hesabix_db_backup.sql.gz';
    if (id == null) return;
    setState(() {
      _isLoading = true;
      _loadingAction = 'download';
    });
    try {
      final bytes = await _service.downloadStoredDatabaseBackup(id);
      final result = await BytesExportService.export(
        bytes: bytes,
        filename: filename,
        mimeType: 'application/gzip',
      );
      if (mounted) {
        BytesExportService.showFeedback(
          context,
          result,
          successOverride: appL10n().aDatabaseBackupPageBackupDownloaded,
        );
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: ErrorExtractor.extractErrorMessage(e, appL10n()),
        );
      }
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
          _loadingAction = null;
        });
      }
    }
  }

  Future<void> _deleteBackup(Map<String, dynamic> item) async {
    final id = item['id'] as String?;
    if (id == null) return;
    try {
      await _service.deleteDatabaseBackup(id);
      await _refreshHistory();
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: ErrorExtractor.extractErrorMessage(e, appL10n()),
        );
      }
    }
  }

  Future<void> _pickRestoreFile() async {
    final picked = await pickSingleLocalFile(
      type: FileType.custom,
      allowedExtensions: ['sql', 'gz'],
    );
    if (picked != null) {
      final bytes = picked.bytes;
      final name = picked.name;
      if (bytes != null && bytes.isNotEmpty && name.isNotEmpty) {
        final lower = name.toLowerCase();
        if (lower.endsWith('.sql') || lower.endsWith('.sql.gz') || lower.endsWith('.gz')) {
          setState(() {
            _restoreFileBytes = bytes;
            _restoreFilename = name;
            _restoreJobId = null;
            _restoreJobStatus = null;
          });
        } else if (mounted) {
          SnackBarHelper.showError(context, message: appL10n().aDatabaseBackupPageFileMustBeSqlOrSql);
        }
      } else if (mounted) {
        SnackBarHelper.showError(context, message: appL10n().aDatabaseBackupPageCouldNotReadTheFile);
      }
    }
  }

  void _pollRestoreJob() {
    if (_restoreJobId == null) return;
    _service.getJobStatus(_restoreJobId!).then((status) {
      if (!mounted) return;
      setState(() => _restoreJobStatus = status);
      final state = status['state'] as String?;
      if (state == 'succeeded' || state == 'failed') {
        _restoreJobTimer?.cancel();
        _restoreJobTimer = null;
        if (state == 'succeeded') {
          SnackBarHelper.showSuccess(context, message: appL10n().aDatabaseBackupPageRestoreCompleted);
        } else {
          final err = status['error'] as String? ?? appL10n().errorUnknown;
          SnackBarHelper.showError(context, message: '${appL10n().aDatabaseBackupPageRestoreFailed}: $err');
        }
      }
    }).catchError((_) {
      if (mounted) _restoreJobTimer?.cancel();
    });
  }

  Future<void> _startRestore() async {
    final bytes = _restoreFileBytes;
    final filename = _restoreFilename;
    final confirmation = _restoreConfirmationController.text.trim();
    if (bytes == null || bytes.isEmpty || filename == null || filename.isEmpty) {
      SnackBarHelper.showError(context, message: appL10n().aDatabaseBackupPageChooseABackupFileFirst);
      return;
    }
    if (confirmation != 'بازیابی' && confirmation != 'RESTORE') {
      setState(() => _restorePhraseError = appL10n().aDatabaseBackupPageTypeOrRestoreToConfirm);
      return;
    }
    setState(() => _restorePhraseError = null);
    setState(() {
      _isLoading = true;
      _loadingAction = 'restore';
    });
    try {
      final jobId = await _service.startDatabaseRestore(
        fileBytes: bytes,
        filename: filename,
        confirmation: confirmation,
      );
      if (mounted) {
        setState(() {
          _restoreJobId = jobId;
          _restoreJobStatus = {'state': 'queued', 'message': appL10n().aDatabaseBackupPageQueued};
          _restoreJobTimer = Timer.periodic(const Duration(seconds: 2), (_) => _pollRestoreJob());
        });
        _pollRestoreJob();
        SnackBarHelper.showSuccess(context, message: appL10n().aDatabaseBackupPageRestoreStartedInTheBackground);
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: '${appL10n().aDatabaseBackupPageCouldNotStartRestore}: ${ErrorExtractor.extractErrorMessage(e, appL10n())}',
        );
      }
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
          _loadingAction = null;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final hub = context.settingsHub;
    return AdminCompactScaffold(
      title: appL10n().settingsDatabaseBackup,
      actions: [
        IconButton(
          tooltip: appL10n().reload,
          onPressed: _loadingPage ? null : _reload,
          icon: const Icon(Icons.refresh, size: 20),
        ),
      ],
      body: _loadingPage
          ? const Center(child: CircularProgressIndicator())
          : SingleChildScrollView(
              padding: hub.pagePadding,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  _buildInfoCard(theme),
                  const SizedBox(height: 10),
                  _buildStatusCard(theme),
                  const SizedBox(height: 10),
                  _buildBackupNowCard(theme),
                  const SizedBox(height: 10),
                  _buildScheduleCard(theme),
                  const SizedBox(height: 10),
                  _buildHistoryCard(theme),
                  const SizedBox(height: 10),
                  _buildRestoreSection(theme),
                ],
              ),
            ),
    );
  }

  Widget _card({required Widget child}) {
    return Card(
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(color: Theme.of(context).colorScheme.outlineVariant),
      ),
      child: Padding(padding: const EdgeInsets.all(12), child: child),
    );
  }

  Widget _buildInfoCard(ThemeData theme) {
    final hub = context.settingsHub;
    return _card(
      child: Row(
        children: [
          Icon(Icons.storage, color: theme.colorScheme.primary, size: 20),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  appL10n().aDatabaseBackupPageFullDatabaseBackup,
                  style: hub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface),
                ),
                const SizedBox(height: 2),
                Text(
                  appL10n().aDatabaseBackupPageBackUpThePostgresqlDatabaseThen,
                  style: hub.cardSubtitleStyle(
                    theme.textTheme,
                    color: theme.colorScheme.onSurface.withValues(alpha: 0.7),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildStatusCard(ThemeData theme) {
    final t = appL10n();
    Map<String, dynamic>? lastSuccess;
    Map<String, dynamic>? lastFailed;
    for (final item in _history) {
      if (lastSuccess == null && item['status'] == 'succeeded') lastSuccess = item;
      if (lastFailed == null && item['status'] == 'failed') lastFailed = item;
    }
    final nextRun = _schedule['next_run_at'] as String?;
    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(t.aDatabaseBackupPageStatus, style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface)),
          const SizedBox(height: 8),
          Text('${t.aDatabaseBackupPageLastSuccess}: ${lastSuccess == null ? t.aDatabaseBackupPageNoBackupYet : '${lastSuccess['filename']} · ${_formatSize(lastSuccess['size_bytes'] as num?)}'}'),
          const SizedBox(height: 4),
          Text('${t.aDatabaseBackupPageNextRun}: ${nextRun ?? t.aDatabaseBackupPageScheduleOff}'),
          if (lastFailed != null) ...[
            const SizedBox(height: 4),
            Text(
              '${t.aDatabaseBackupPageLastError}: ${lastFailed['error_message'] ?? t.aDatabaseBackupPageFailed}',
              style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.error),
            ),
          ],
          if (_backupJobStatus != null) ...[
            const SizedBox(height: 8),
            _buildJobStatusWidget(theme, _backupJobStatus!['state'] as String?, _backupJobStatus!, backup: true),
          ],
        ],
      ),
    );
  }

  Widget _destinationDropdown({
    required String value,
    required ValueChanged<String?> onChanged,
  }) {
    final items = <DropdownMenuItem<String>>[
      DropdownMenuItem(value: '', child: Text(appL10n().aDatabaseBackupPageLocalDisk)),
      ..._storageConfigs.map(
        (config) => DropdownMenuItem(
          value: config['id'] as String,
          child: Text(_destinationLabel(config)),
        ),
      ),
    ];
    final known = items.any((item) => item.value == value);
    return DropdownButtonFormField<String>(
      value: known ? value : '',
      decoration: InputDecoration(
        labelText: appL10n().aDatabaseBackupPageDestination,
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
      ),
      items: items,
      onChanged: _isLoading ? null : onChanged,
    );
  }

  Widget _buildBackupNowCard(ThemeData theme) {
    final busy = _backupJobStatus?['state'] == 'queued' || _backupJobStatus?['state'] == 'running';
    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(appL10n().aDatabaseBackupPageBackupNow, style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface)),
          const SizedBox(height: 6),
          Text(appL10n().aDatabaseBackupPageBackupNowHint, style: theme.textTheme.bodySmall),
          const SizedBox(height: 6),
          Text(appL10n().aDatabaseBackupPageUseS3ForObjectStorage, style: theme.textTheme.bodySmall),
          const SizedBox(height: 12),
          _destinationDropdown(
            value: _destinationId,
            onChanged: (value) => setState(() => _destinationId = value ?? ''),
          ),
          const SizedBox(height: 12),
          SizedBox(
            width: double.infinity,
            child: FilledButton.icon(
              onPressed: _isLoading || busy ? null : _startBackup,
              icon: _loadingAction == 'backup'
                  ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                  : const Icon(Icons.backup_outlined),
              label: Text(busy ? appL10n().aDatabaseBackupPageRunning : appL10n().aDatabaseBackupPageBackupNow),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildScheduleCard(ThemeData theme) {
    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(appL10n().aDatabaseBackupPageSchedule, style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface)),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            value: _scheduleEnabled,
            onChanged: _isLoading ? null : (value) => setState(() => _scheduleEnabled = value),
            title: Text(appL10n().aDatabaseBackupPageScheduleEnabled),
          ),
          DropdownButtonFormField<String>(
            value: _frequency,
            decoration: InputDecoration(
              labelText: appL10n().aDatabaseBackupPageSchedule,
              border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
            ),
            items: [
              DropdownMenuItem(value: 'daily', child: Text(appL10n().aDatabaseBackupPageDaily)),
              DropdownMenuItem(value: 'weekly', child: Text(appL10n().aDatabaseBackupPageWeekly)),
            ],
            onChanged: _isLoading ? null : (value) => setState(() => _frequency = value ?? 'daily'),
          ),
          const SizedBox(height: 8),
          DropdownButtonFormField<int>(
            value: _hour,
            decoration: InputDecoration(
              labelText: appL10n().aDatabaseBackupPageHour,
              border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
            ),
            items: [
              for (var hour = 0; hour < 24; hour++)
                DropdownMenuItem(value: hour, child: Text(hour.toString().padLeft(2, '0'))),
            ],
            onChanged: _isLoading ? null : (value) => setState(() => _hour = value ?? 3),
          ),
          if (_frequency == 'weekly') ...[
            const SizedBox(height: 8),
            DropdownButtonFormField<int>(
              value: _weekday,
              decoration: InputDecoration(
                labelText: appL10n().aDatabaseBackupPageWeekday,
                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
              ),
              items: [
                for (var day = 0; day < 7; day++)
                  DropdownMenuItem(value: day, child: Text(_weekdayLabel(day))),
              ],
              onChanged: _isLoading ? null : (value) => setState(() => _weekday = value ?? 4),
            ),
          ],
          const SizedBox(height: 8),
          TextField(
            controller: _retentionController,
            keyboardType: TextInputType.number,
            decoration: InputDecoration(
              labelText: appL10n().aDatabaseBackupPageRetention,
              border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
            ),
          ),
          const SizedBox(height: 8),
          _destinationDropdown(
            value: _scheduleDestinationId,
            onChanged: (value) => setState(() => _scheduleDestinationId = value ?? ''),
          ),
          const SizedBox(height: 12),
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: FilledButton(
              onPressed: _isLoading ? null : _saveSchedule,
              child: Text(appL10n().save),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildHistoryCard(ThemeData theme) {
    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(appL10n().aDatabaseBackupPageHistory, style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.onSurface)),
          const SizedBox(height: 8),
          if (_history.isEmpty)
            Text(appL10n().aDatabaseBackupPageHistoryEmpty)
          else
            ..._history.map((item) {
              final busy = item['status'] == 'queued' || item['status'] == 'running';
              return ListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(item['filename'] as String? ?? ''),
                subtitle: Text(
                  '${_statusLabel(item['status'] as String?)} · ${item['destination_type'] ?? ''} · ${_formatSize(item['size_bytes'] as num?)}'
                  '${item['error_message'] != null ? '\n${item['error_message']}' : ''}',
                ),
                trailing: Wrap(
                  spacing: 4,
                  children: [
                    if (item['downloadable'] == true)
                      IconButton(
                        tooltip: appL10n().aDatabaseBackupPageDownloadFile,
                        onPressed: _isLoading ? null : () => _downloadBackup(item),
                        icon: const Icon(Icons.download),
                      ),
                    if (!busy)
                      IconButton(
                        tooltip: appL10n().delete,
                        onPressed: _isLoading ? null : () => _deleteBackup(item),
                        icon: const Icon(Icons.delete_outline),
                      ),
                  ],
                ),
              );
            }),
        ],
      ),
    );
  }

  Widget _buildRestoreSection(ThemeData theme) {
    final jobStatus = _restoreJobStatus;
    final state = jobStatus?['state'] as String?;
    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.restore, color: theme.colorScheme.error),
              const SizedBox(width: 12),
              Text(
                appL10n().aDatabaseBackupPageRestoreDatabase,
                style: context.settingsHub.cardTitleStyle(theme.textTheme, color: theme.colorScheme.error),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: theme.colorScheme.errorContainer.withValues(alpha: 0.3),
              borderRadius: BorderRadius.circular(12),
            ),
            child: Text(
              appL10n().aDatabaseBackupPageRestoreDeletesCurrentDataAndReplaces,
              style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onErrorContainer),
            ),
          ),
          const SizedBox(height: 16),
          OutlinedButton.icon(
            onPressed: _isLoading ? null : _pickRestoreFile,
            icon: const Icon(Icons.upload_file),
            label: Text(_restoreFilename ?? appL10n().aDatabaseBackupPageChooseABackupFileSqlOr),
            style: OutlinedButton.styleFrom(
              minimumSize: const Size(double.infinity, 48),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            ),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _restoreConfirmationController,
            decoration: InputDecoration(
              labelText: appL10n().aDatabaseBackupPageTypeOrRestoreToConfirm2,
              hintText: appL10n().businessesHubRestore,
              errorText: _restorePhraseError,
              border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
              prefixIcon: const Icon(Icons.warning_amber),
            ),
          ),
          const SizedBox(height: 12),
          if (jobStatus != null) ...[
            _buildJobStatusWidget(theme, state, jobStatus),
            const SizedBox(height: 12),
          ],
          SizedBox(
            width: double.infinity,
            child: ElevatedButton.icon(
              onPressed: _isLoading || state == 'running' || state == 'queued' ? null : _startRestore,
              style: ElevatedButton.styleFrom(
                backgroundColor: theme.colorScheme.error,
                foregroundColor: theme.colorScheme.onError,
                padding: const EdgeInsets.symmetric(vertical: 16),
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
              ),
              icon: _loadingAction == 'restore'
                  ? const SizedBox(
                      width: 20,
                      height: 20,
                      child: CircularProgressIndicator(
                        strokeWidth: 2,
                        valueColor: AlwaysStoppedAnimation<Color>(Colors.white),
                      ),
                    )
                  : const Icon(Icons.restore),
              label: Text(_loadingAction == 'restore' ? appL10n().aiStatusSending : appL10n().jobStartingRestore),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildJobStatusWidget(
    ThemeData theme,
    String? state,
    Map<String, dynamic> jobStatus, {
    bool backup = false,
  }) {
    final meta = jobStatus['meta'] as Map<String, dynamic>?;
    final result = jobStatus['result'] as Map<String, dynamic>?;
    final message = (result?['message'] ?? meta?['message'] ?? jobStatus['message']) as String? ?? '';
    final progress = (meta?['progress'] ?? jobStatus['progress']) as num? ?? 0;
    final errVal = jobStatus['error'];
    final error = errVal is Map ? (errVal['message'] as String?) ?? errVal.toString() : errVal as String?;

    Color color = theme.colorScheme.primary;
    IconData icon = Icons.hourglass_empty;
    if (state == 'succeeded') {
      icon = Icons.check_circle;
    } else if (state == 'failed') {
      color = theme.colorScheme.error;
      icon = Icons.error;
    } else if (state == 'running' || state == 'queued') {
      color = theme.colorScheme.secondary;
      icon = Icons.sync;
    }

    final title = backup
        ? _statusLabel(state)
        : state == 'succeeded'
            ? appL10n().aDatabaseBackupPageRestoreSucceeded
            : state == 'failed'
                ? appL10n().aDatabaseBackupPageRestoreFailed2
                : appL10n().businessesHubRestoring;

    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.1),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: color.withValues(alpha: 0.3)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, color: color, size: 20),
              const SizedBox(width: 8),
              Text(title, style: theme.textTheme.titleSmall?.copyWith(color: color, fontWeight: FontWeight.bold)),
            ],
          ),
          if (message.isNotEmpty) ...[
            const SizedBox(height: 4),
            Text(message, style: theme.textTheme.bodySmall),
          ],
          if (state == 'running' || state == 'queued') ...[
            const SizedBox(height: 8),
            LinearProgressIndicator(value: progress > 0 ? progress / 100 : null),
          ],
          if (error != null && error.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text(error, style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.error)),
          ],
        ],
      ),
    );
  }
}
