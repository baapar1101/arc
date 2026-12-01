import 'dart:async';
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:go_router/go_router.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/services/business_storage_service.dart';
import 'package:hesabix_ui/utils/number_formatters.dart';
import 'package:hesabix_ui/utils/date_formatters.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:file_picker/file_picker.dart';
import 'package:dio/dio.dart';
import '../../utils/snackbar_helper.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/services/bytes_export/bytes_export_service.dart';
import 'package:hesabix_ui/core/hesabix_back.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

/// صفحه مدیریت فایل‌های کسب‌وکار
class StorageFilesPage extends StatefulWidget {
  final int businessId;

  const StorageFilesPage({
    super.key,
    required this.businessId,
  });

  @override
  State<StorageFilesPage> createState() => _StorageFilesPageState();
}

class _StorageFilesPageState extends State<StorageFilesPage> with SingleTickerProviderStateMixin {
  late final ApiClient _apiClient;
  late final BusinessStorageService _storageService;
  late final TabController _tabController;
  late final ScrollController _scrollController;
  late final TextEditingController _searchController;
  
  bool _loading = true;
  bool _loadingMore = false;
  String? _error;
  List<Map<String, dynamic>> _files = const <Map<String, dynamic>>[];
  Map<String, dynamic>? _usageInfo;
  String? _selectedModuleContext;
  String? _searchQuery;
  String _sortBy = 'created_at'; // created_at, file_size, original_name
  bool _sortAscending = false;
  bool _uploading = false;
  
  // Pagination
  int _currentPage = 1;
  int _totalPages = 1;
  int _totalCount = 0;
  bool _hasMore = true;
  
  Timer? _searchDebounce;

  List<Map<String, dynamic>> _activeSubscriptions = const <Map<String, dynamic>>[];
  List<Map<String, dynamic>> _availablePlans = const <Map<String, dynamic>>[];
  List<Map<String, dynamic>> _invoices = const <Map<String, dynamic>>[];
  bool _loadingPlans = false;
  bool _loadingInvoices = false;
  
  // Selection for bulk operations
  Set<String> _selectedFileIds = {};

  CalendarController? _calendarController;

  void _onCalendarChanged() {
    if (mounted) setState(() {});
  }

  @override
  void initState() {
    super.initState();
    _calendarController = ApiClient.getCalendarController();
    _calendarController?.addListener(_onCalendarChanged);
    _apiClient = ApiClient();
    _storageService = BusinessStorageService(_apiClient);
    _tabController = TabController(length: 3, vsync: this);
    _scrollController = ScrollController();
    _searchController = TextEditingController();
    
    _tabController.addListener(() {
      if (!_tabController.indexIsChanging) {
        if (_tabController.index == 1 && _availablePlans.isEmpty) {
          _loadPlans();
        } else if (_tabController.index == 2 && _invoices.isEmpty) {
          _loadInvoices();
        }
      }
    });
    
    _scrollController.addListener(_onScroll);
    _searchController.addListener(_onSearchChanged);
    
    _load();
  }
  
  @override
  void dispose() {
    _searchDebounce?.cancel();
    _calendarController?.removeListener(_onCalendarChanged);
    _searchController.removeListener(_onSearchChanged);
    _tabController.dispose();
    _scrollController.dispose();
    _searchController.dispose();
    super.dispose();
  }
  
  void _onScroll() {
    if (!_scrollController.hasClients) return;
    
    final maxScroll = _scrollController.position.maxScrollExtent;
    final currentScroll = _scrollController.position.pixels;
    final delta = 200.0; // فاصله از انتها برای بارگذاری
    
    if (currentScroll >= (maxScroll - delta)) {
      if (!_loadingMore && _hasMore && _tabController.index == 0) {
        _loadMore();
      }
    }
  }
  
  void _onSearchChanged() {
    _searchDebounce?.cancel();
    _searchDebounce = Timer(const Duration(milliseconds: 400), () {
      if (!mounted) return;
      final query = _searchController.text.trim();
      final next = query.isEmpty ? null : query;
      if (next == _searchQuery) return;
      _searchQuery = next;
      _load();
    });
  }

  Future<void> _load({bool reset = true}) async {
    if (reset) {
      setState(() {
        _loading = true;
        _error = null;
        _currentPage = 1;
        _files = [];
        _selectedFileIds.clear();
      });
    }
    
    try {
      final usageInfo = await _storageService.getUsageInfo(widget.businessId);
      final subscriptions = await _storageService.getActiveSubscriptions(widget.businessId);
      
      final result = await _storageService.listFilesWithPagination(
        businessId: widget.businessId,
        page: _currentPage,
        limit: 50,
        moduleContext: _selectedModuleContext,
      );
      
      List<Map<String, dynamic>> files = (result['items'] as List?)
              ?.map<Map<String, dynamic>>((e) => Map<String, dynamic>.from(e as Map))
              .toList() ??
          [];
      
      // Apply search filter
      if (_searchQuery != null && _searchQuery!.isNotEmpty) {
        files = files.where((file) {
          final name = (file['original_name'] ?? '').toString().toLowerCase();
          return name.contains(_searchQuery!.toLowerCase());
        }).toList();
      }
      
      // Apply sorting
      files = _sortFiles(files);
      
      final pagination = result['pagination'] as Map<String, dynamic>? ?? {};
      final totalCount = (pagination['total_count'] as num?)?.toInt() ?? 0;
      final totalPages = (pagination['total_pages'] as num?)?.toInt() ?? 1;
      
      setState(() {
        _usageInfo = usageInfo;
        _activeSubscriptions = subscriptions;
        _files = files;
        _totalCount = totalCount;
        _totalPages = totalPages;
        _hasMore = _currentPage < totalPages;
        _loading = false;
      });
    } catch (e) {
      setState(() {
        _error = ErrorExtractor.forContext(e, context);
        _loading = false;
      });
    }
  }
  
  Future<void> _loadMore() async {
    if (_loadingMore || !_hasMore) return;
    
    setState(() => _loadingMore = true);
    
    try {
      _currentPage++;
      final result = await _storageService.listFilesWithPagination(
        businessId: widget.businessId,
        page: _currentPage,
        limit: 50,
        moduleContext: _selectedModuleContext,
      );
      
      List<Map<String, dynamic>> newFiles = (result['items'] as List?)
              ?.map<Map<String, dynamic>>((e) => Map<String, dynamic>.from(e as Map))
              .toList() ??
          [];
      
      // Apply search filter
      if (_searchQuery != null && _searchQuery!.isNotEmpty) {
        newFiles = newFiles.where((file) {
          final name = (file['original_name'] ?? '').toString().toLowerCase();
          return name.contains(_searchQuery!.toLowerCase());
        }).toList();
      }
      
      // Apply sorting
      newFiles = _sortFiles(newFiles);
      
      final pagination = result['pagination'] as Map<String, dynamic>? ?? {};
      final totalPages = (pagination['total_pages'] as num?)?.toInt() ?? 1;
      
      setState(() {
        _files = [..._files, ...newFiles];
        _totalPages = totalPages;
        _hasMore = _currentPage < totalPages;
        _loadingMore = false;
      });
    } catch (e) {
      setState(() {
        _currentPage--;
        _loadingMore = false;
      });
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message:
              AppLocalizations.of(context).storageFilesErrorLoadingMoreP0('${ErrorExtractor.forContext(e, context)}'),
        );
      }
    }
  }
  
  List<Map<String, dynamic>> _sortFiles(List<Map<String, dynamic>> files) {
    files.sort((a, b) {
      int comparison = 0;
      
      switch (_sortBy) {
        case 'original_name':
          final nameA = (a['original_name'] ?? '').toString().toLowerCase();
          final nameB = (b['original_name'] ?? '').toString().toLowerCase();
          comparison = nameA.compareTo(nameB);
          break;
        case 'file_size':
          final sizeA = (a['file_size'] as num?)?.toInt() ?? 0;
          final sizeB = (b['file_size'] as num?)?.toInt() ?? 0;
          comparison = sizeA.compareTo(sizeB);
          break;
        case 'created_at':
        default:
          final dateA = a['created_at'] as String? ?? '';
          final dateB = b['created_at'] as String? ?? '';
          comparison = dateA.compareTo(dateB);
          break;
      }
      
      return _sortAscending ? comparison : -comparison;
    });
    
    return files;
  }
  
  Future<void> _loadPlans() async {
    setState(() => _loadingPlans = true);
    try {
      final plans = await _storageService.getAvailablePlans(widget.businessId);
      setState(() {
        _availablePlans = plans;
        _loadingPlans = false;
      });
    } catch (e) {
      setState(() => _loadingPlans = false);
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message:
              AppLocalizations.of(context).storageFilesErrorLoadingPlansP0('${ErrorExtractor.forContext(e, context)}'),
        );
      }
    }
  }
  
  Future<void> _loadInvoices() async {
    setState(() => _loadingInvoices = true);
    try {
      final result = await _storageService.listInvoices(businessId: widget.businessId);
      setState(() {
        _invoices = (result['items'] as List?)?.map((e) => Map<String, dynamic>.from(e as Map)).toList() ?? [];
        _loadingInvoices = false;
      });
    } catch (e) {
      setState(() => _loadingInvoices = false);
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message:
              AppLocalizations.of(context).storageFilesErrorLoadingInvoicesP0('${ErrorExtractor.forContext(e, context)}'),
        );
      }
    }
  }
  
  Future<void> _subscribeToPlan(int planId) async {
    try {
      final result = await _storageService.subscribeToPlan(
        businessId: widget.businessId,
        planId: planId,
      );
      final invoice = (result['invoice'] as Map?)?.cast<String, dynamic>();
      final invoiceStatus = invoice?['status']?.toString().toLowerCase();
      final bool isPaid = invoiceStatus == 'paid';
      
      if (mounted) {
        final message = isPaid
            ? AppLocalizations.of(context).storageFilesThePlanWasPurchasedAndPaid
            : AppLocalizations.of(context).storageFilesTheSubscriptionWasCreatedPleasePay;
        SnackBarHelper.showSuccess(context, message: message);
        _load();
        _loadInvoices();
        if (!isPaid) {
          _tabController.animateTo(2); // رفتن به تب صورتحساب‌ها برای مشاهده پرداخت دستی
        }
      }
    } on DioException catch (e) {
      if (mounted) {
        String errorMessage = AppLocalizations.of(context).storageFilesSubscriptionError;
        if (e.response?.data is Map) {
          final data = e.response!.data as Map<String, dynamic>;
          if (data.containsKey('error') && data['error'] is Map) {
            final error = data['error'] as Map;
            if (error['code'] == 'FREE_PLAN_ALREADY_ACTIVE') {
              errorMessage = error['message'] as String? ?? AppLocalizations.of(context).storageFilesThisFreePlanIsAlreadyActive;
            } else if (error['code'] == 'INSUFFICIENT_WALLET_FUNDS') {
              errorMessage = error['message'] as String? ?? AppLocalizations.of(context).storageFilesWalletBalanceIsNotEnough;
            } else if (error.containsKey('message')) {
              errorMessage = error['message'] as String;
            }
          }
        }
        SnackBarHelper.showError(context, message: errorMessage);
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: AppLocalizations.of(context).storageFilesErrorSubscribingP0('${ErrorExtractor.forContext(e, context)}'),
        );
      }
    }
  }
  
  Future<void> _payInvoice(int invoiceId) async {
    try {
      await _storageService.payInvoice(
        businessId: widget.businessId,
        invoiceId: invoiceId,
      );
      
      if (mounted) {
        SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).storageFilesInvoicePaidSuccessfully);
        _loadInvoices();
        _load();
      }
    } catch (e) {
      if (mounted) {
        String errorMessage = AppLocalizations.of(context).storageFilesPaymentFailed;
        if (e.toString().contains('insufficient_funds')) {
          errorMessage = AppLocalizations.of(context).storageFilesWalletBalanceIsNotEnough;
        }
        SnackBarHelper.showError(context, message: errorMessage);
      }
    }
  }

  Future<void> _uploadFile() async {
    try {
      final result = await FilePicker.platform.pickFiles(
        type: FileType.any,
        withData: true,
      );

      if (result == null || result.files.isEmpty) return;

      final file = result.files.first;
      if (file.bytes == null) return;

      setState(() => _uploading = true);

      try {
        await _storageService.uploadFile(
          businessId: widget.businessId,
          fileBytes: file.bytes!,
          filename: file.name,
          moduleContext: _selectedModuleContext ?? 'accounting',
        );

        if (mounted) {
          SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).storageFilesFileUploadedSuccessfully);
          _load();
        }
      } on DioException catch (e) {
        if (mounted) {
          await _handleUploadError(e);
        }
      } catch (e) {
        if (mounted) {
          SnackBarHelper.showError(
            context,
            message:
                AppLocalizations.of(context).storageFilesErrorUploadingFileP0('${ErrorExtractor.forContext(e, context)}'),
          );
        }
      } finally {
        if (mounted) {
          setState(() => _uploading = false);
        }
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(context, message: AppLocalizations.of(context).storageFilesErrorP0('${ErrorExtractor.forContext(e, context)}'));
        setState(() => _uploading = false);
      }
    }
  }
  
  Future<void> _handleUploadError(DioException e) async {
    final response = e.response;
    if (response != null && response.data is Map) {
      final data = response.data as Map<String, dynamic>;
      final error = data['error'];
      
      if (error is Map && error['code'] == 'STORAGE_LIMIT_EXCEEDED') {
        await _showStorageLimitDialog(Map<String, dynamic>.from(error));
        return;
      }
    }
    
    String errorMessage = AppLocalizations.of(context).storageFilesErrorUploadingFile;
    if (response?.data is Map) {
      final data = response!.data as Map<String, dynamic>;
      if (data.containsKey('message')) {
        errorMessage = data['message'] as String;
      } else if (data.containsKey('error') && data['error'] is Map) {
        final errorMap = data['error'] as Map;
        if (errorMap.containsKey('message')) {
          errorMessage = errorMap['message'] as String;
        }
      }
    }
    
    SnackBarHelper.showError(context, message: errorMessage);
  }
  
  Future<void> _showStorageLimitDialog(Map<String, dynamic> error) async {
    final totalLimit = (error['total_limit_gb'] as num?)?.toDouble() ?? 0.0;
    final currentUsage = (error['current_usage_gb'] as num?)?.toDouble() ?? 0.0;
    final available = (error['available_gb'] as num?)?.toDouble() ?? 0.0;
    final overUsage = (error['over_usage_gb'] as num?)?.toDouble() ?? 0.0;
    final required = (error['required_gb'] as num?)?.toDouble() ?? 0.0;
    
    final theme = Theme.of(context);
    
    await showDialog(
      context: context,
      builder: (context) => AlertDialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
        title: Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: [
                const Color(0xFFFF9800).withValues(alpha: 0.15),
                const Color(0xFFFF9800).withValues(alpha: 0.05),
              ],
            ),
            borderRadius: BorderRadius.circular(12),
          ),
          child: Row(
            children: [
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: const Color(0xFFFF9800).withValues(alpha: 0.2),
                  shape: BoxShape.circle,
                ),
                child: const Icon(
                  Icons.warning_amber_rounded,
                  color: Color(0xFFFF9800),
                  size: 32,
                ),
              ),
              const SizedBox(width: 16),
              Expanded(
                child: Text(
                  AppLocalizations.of(context).storageFilesStorageLimit,
                  style: TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: 20,
                  ),
                ),
              ),
            ],
          ),
        ),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                error['message'] as String? ?? AppLocalizations.of(context).storageFilesTheFileExceedsTheStorageLimit,
                style: theme.textTheme.bodyLarge?.copyWith(
                  height: 1.6,
                  color: theme.colorScheme.onSurface,
                ),
              ),
              const SizedBox(height: 24),
              Container(
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topLeft,
                    end: Alignment.bottomRight,
                    colors: [
                      theme.colorScheme.primaryContainer.withValues(alpha: 0.3),
                      theme.colorScheme.primaryContainer.withValues(alpha: 0.1),
                    ],
                  ),
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(
                    color: theme.colorScheme.primary.withValues(alpha: 0.2),
                  ),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    _buildInfoRow(AppLocalizations.of(context).storageFilesTotalLimit, '${totalLimit.toStringAsFixed(3)} GB', theme),
                    const SizedBox(height: 12),
                    _buildInfoRow(AppLocalizations.of(context).storageFilesUsed, '${currentUsage.toStringAsFixed(3)} GB', theme),
                    const SizedBox(height: 12),
                    _buildInfoRow(AppLocalizations.of(context).storageFilesAvailable, '${available.toStringAsFixed(3)} GB', theme),
                    const Padding(
                      padding: EdgeInsets.symmetric(vertical: 16),
                      child: Divider(),
                    ),
                    _buildInfoRow(AppLocalizations.of(context).storageFilesRequiredSize, '${required.toStringAsFixed(3)} GB', theme, isHighlight: true),
                    const SizedBox(height: 12),
                    _buildInfoRow(AppLocalizations.of(context).storageFilesExtraSize, '${overUsage.toStringAsFixed(3)} GB', theme, isHighlight: true, isError: true),
                  ],
                ),
              ),
              const SizedBox(height: 20),
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.5),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Row(
                  children: [
                    Icon(
                      Icons.lightbulb_outline_rounded,
                      color: theme.colorScheme.primary,
                      size: 24,
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        AppLocalizations.of(context).storageFilesUpgradeYourStoragePlanToUpload,
                        style: theme.textTheme.bodyMedium?.copyWith(
                          color: theme.colorScheme.onSurface.withValues(alpha: 0.8),
                          height: 1.5,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            style: TextButton.styleFrom(
              padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
            ),
            child: Text(AppLocalizations.of(context).storageFilesGotIt),
          ),
          FilledButton.icon(
            onPressed: () {
              Navigator.pop(context);
              _tabController.animateTo(1);
            },
            icon: const Icon(Icons.upgrade_rounded),
            label: Text(AppLocalizations.of(context).storageFilesViewPlans),
            style: FilledButton.styleFrom(
              padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
              elevation: 2,
            ),
          ),
        ],
      ),
    );
  }
  
  Widget _buildInfoRow(String label, String value, ThemeData theme, {bool isHighlight = false, bool isError = false}) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Row(
          children: [
            Container(
              width: 8,
              height: 8,
              decoration: BoxDecoration(
                color: isError
                    ? const Color(0xFFEF5350)
                    : isHighlight
                        ? theme.colorScheme.primary
                        : theme.colorScheme.onSurface.withValues(alpha: 0.4),
                shape: BoxShape.circle,
              ),
            ),
            const SizedBox(width: 10),
            Text(
              label,
              style: theme.textTheme.bodyMedium?.copyWith(
                color: theme.colorScheme.onSurface.withValues(alpha: 0.8),
                fontWeight: FontWeight.w500,
              ),
            ),
          ],
        ),
        Text(
          value,
          style: theme.textTheme.bodyLarge?.copyWith(
            fontWeight: isHighlight ? FontWeight.w700 : FontWeight.w600,
            color: isError
                ? const Color(0xFFEF5350)
                : isHighlight
                    ? theme.colorScheme.primary
                    : theme.colorScheme.onSurface,
          ),
        ),
      ],
    );
  }

  Future<void> _downloadZip() async {
    try {
      // نمایش پیغام در حال دانلود
      if (mounted) {
        SnackBarHelper.show(context, message: AppLocalizations.of(context).storageFilesPreparingZipFile);
      }

      final baseUrl = '/api/v1/business/${widget.businessId}/storage/export-zip';
      final queryParams = _selectedModuleContext != null 
          ? {'module_context': _selectedModuleContext}
          : null;

      final response = await _apiClient.get<List<int>>(
        baseUrl,
        query: queryParams,
        responseType: ResponseType.bytes,
        options: Options(
          headers: {
            'Accept': 'application/zip',
          },
        ),
      );

      if (response.statusCode == 200 && response.data != null) {
        final result = await BytesExportService.export(
          bytes: response.data!,
          filename: 'hesabix_files_${widget.businessId}.zip',
          mimeType: 'application/zip',
        );
        if (mounted) {
          BytesExportService.showFeedback(
            context,
            result,
            successOverride: AppLocalizations.of(context).storageFilesZipFileDownloaded,
          );
        }
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: AppLocalizations.of(context).storageFilesErrorDownloadingP0('${ErrorExtractor.forContext(e, context)}'),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isMobile = MediaQuery.of(context).size.width < 600;

    return Scaffold(
      appBar: AppBar(
        title: Text(AppLocalizations.of(context).storageFilesStorage),
        backgroundColor: theme.colorScheme.primary,
        foregroundColor: theme.colorScheme.onPrimary,
        elevation: 0,
        leading: hesabixBackAppBarLeading(context, businessId: widget.businessId),
        actions: [
          if (isMobile && _tabController.index == 0)
            IconButton(
              onPressed: _uploading ? null : _uploadFile,
              icon: _uploading
                  ? SizedBox(
                      width: 20,
                      height: 20,
                      child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                    )
                  : const Icon(Icons.cloud_upload_rounded),
              tooltip: AppLocalizations.of(context).storageFilesUploadFile,
            ),
          IconButton(
            onPressed: _load,
            icon: const Icon(Icons.refresh),
            tooltip: AppLocalizations.of(context).storageFilesRefresh,
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Icon(Icons.error_outline, size: 64, color: SemanticColorResolver.negative(context)),
                      const SizedBox(height: 16),
                      Padding(
                        padding: const EdgeInsets.symmetric(horizontal: 32),
                        child: Text(_error!, textAlign: TextAlign.center),
                      ),
                      const SizedBox(height: 16),
                      FilledButton(
                        onPressed: _load,
                        child: Text(AppLocalizations.of(context).storageFilesRetry),
                      ),
                    ],
                  ),
                )
              : TabBarView(
                  controller: _tabController,
                  children: [
                    _buildFilesTab(theme),
                    _buildPlansTab(theme),
                    _buildInvoicesTab(theme),
                  ],
                ),
      floatingActionButton: !isMobile && _tabController.index == 0
          ? FloatingActionButton.extended(
              onPressed: _uploading ? null : _uploadFile,
              icon: _uploading
                  ? const SizedBox(
                      width: 22,
                      height: 22,
                      child: CircularProgressIndicator(strokeWidth: 2.5, color: Colors.white),
                    )
                  : const Icon(Icons.cloud_upload_rounded, size: 24),
              label: Text(
                _uploading ? AppLocalizations.of(context).storageFilesUploading : AppLocalizations.of(context).storageFilesUploadFile,
                style: const TextStyle(
                  fontWeight: FontWeight.w600,
                  fontSize: 15,
                  letterSpacing: 0.5,
                ),
              ),
              backgroundColor: _uploading
                  ? theme.colorScheme.primary.withValues(alpha: 0.7)
                  : theme.colorScheme.primary,
              foregroundColor: Colors.white,
              elevation: _uploading ? 2 : 6,
              extendedPadding: const EdgeInsets.symmetric(horizontal: 24),
            )
          : null,
    );
  }

  Widget _buildHeader(ThemeData theme, {required bool isMobile}) {
    if (_usageInfo == null) return const SizedBox.shrink();
    
    final totalLimit = (_usageInfo!['total_limit_gb'] as num?)?.toDouble() ?? 0.0;
    final currentUsage = (_usageInfo!['current_usage_gb'] as num?)?.toDouble() ?? 0.0;
    final usagePercent = totalLimit > 0 ? (currentUsage / totalLimit * 100).clamp(0.0, 100.0) : 0.0;
    final available = totalLimit - currentUsage;

    // رنگ‌های بهبود یافته بر اساس درصد استفاده
    Color progressColor;
    IconData statusIcon;
    
    if (usagePercent > 90) {
      progressColor = const Color(0xFFEF5350);
      statusIcon = Icons.warning_rounded;
    } else if (usagePercent > 70) {
      progressColor = const Color(0xFFFF9800);
      statusIcon = Icons.info_rounded;
    } else {
      progressColor = const Color(0xFF66BB6A);
      statusIcon = Icons.check_circle_rounded;
    }

    return Container(
      decoration: BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topRight,
          end: Alignment.bottomLeft,
          colors: [
            theme.colorScheme.primary,
            theme.colorScheme.primary.withValues(alpha: 0.9),
            theme.colorScheme.primaryContainer,
          ],
        ),
        boxShadow: [
          BoxShadow(
            color: theme.colorScheme.primary.withValues(alpha: 0.2),
            blurRadius: 8,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      child: Padding(
        padding: EdgeInsets.all(isMobile ? 8 : 12),
        child: Column(
          children: [
            Row(
              children: [
                Icon(
                  Icons.cloud_circle_rounded,
                  color: theme.colorScheme.onPrimary,
                  size: isMobile ? 20 : 24,
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${currentUsage.toStringAsFixed(1)} / ${totalLimit.toStringAsFixed(1)} GB',
                        style: theme.textTheme.titleMedium?.copyWith(
                          color: theme.colorScheme.onPrimary,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        AppLocalizations.of(context).storageFilesP0Used('${usagePercent.toStringAsFixed(0)}'),
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: theme.colorScheme.onPrimary.withValues(alpha: 0.9),
                          fontSize: 11,
                        ),
                      ),
                    ],
                  ),
                ),
                Container(
                  padding: EdgeInsets.symmetric(
                    horizontal: isMobile ? 10 : 12,
                    vertical: isMobile ? 6 : 8,
                  ),
                  decoration: BoxDecoration(
                    color: theme.colorScheme.onPrimary,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(statusIcon, color: progressColor, size: isMobile ? 14 : 16),
                      const SizedBox(width: 6),
                      Text(
                        '${usagePercent.toStringAsFixed(0)}%',
                        style: theme.textTheme.bodyMedium?.copyWith(
                          color: theme.colorScheme.primary,
                          fontWeight: FontWeight.w700,
                          fontSize: isMobile ? 12 : 14,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Stack(
              children: [
                Container(
                  height: isMobile ? 6 : 8,
                  decoration: BoxDecoration(
                    color: theme.colorScheme.onPrimary.withValues(alpha: 0.25),
                    borderRadius: BorderRadius.circular(4),
                  ),
                ),
                FractionallySizedBox(
                  widthFactor: usagePercent / 100,
                  child: Container(
                    height: isMobile ? 6 : 8,
                    decoration: BoxDecoration(
                      color: progressColor,
                      borderRadius: BorderRadius.circular(4),
                    ),
                  ),
                ),
              ],
            ),
            if (!isMobile) ...[
              const SizedBox(height: 8),
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  _buildHeaderInfoChip(
                    theme,
                    Icons.check_circle_outline_rounded,
                    AppLocalizations.of(context).storageFilesAvailable2,
                    '${available.toStringAsFixed(1)} GB',
                    isMobile: false,
                  ),
                  if (_activeSubscriptions.isNotEmpty)
                    _buildHeaderInfoChip(
                      theme,
                      Icons.workspace_premium_rounded,
                      AppLocalizations.of(context).storageFilesSubscription,
                      '${_activeSubscriptions.length}',
                      isMobile: false,
                    ),
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildHeaderInfoChip(ThemeData theme, IconData icon, String label, String value, {bool isMobile = false}) {
    return Container(
      padding: EdgeInsets.symmetric(
        horizontal: isMobile ? 8 : 10,
        vertical: isMobile ? 6 : 6,
      ),
      decoration: BoxDecoration(
        color: theme.colorScheme.onPrimary.withValues(alpha: 0.15),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(
          color: theme.colorScheme.onPrimary.withValues(alpha: 0.2),
        ),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, color: theme.colorScheme.onPrimary, size: isMobile ? 14 : 16),
          const SizedBox(width: 6),
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                label,
                style: theme.textTheme.bodySmall?.copyWith(
                  color: theme.colorScheme.onPrimary.withValues(alpha: 0.8),
                  fontSize: isMobile ? 9 : 10,
                ),
              ),
              Text(
                value,
                style: theme.textTheme.bodySmall?.copyWith(
                  color: theme.colorScheme.onPrimary,
                  fontWeight: FontWeight.bold,
                  fontSize: isMobile ? 11 : 12,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildFilesTab(ThemeData theme) {
    final isMobile = MediaQuery.of(context).size.width < 600;
    
    return SingleChildScrollView(
      controller: _scrollController,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Header با اطلاعات استفاده (compact)
          _buildHeader(theme, isMobile: isMobile),
          // تب‌ها
          Container(
            color: theme.colorScheme.surface,
            child: TabBar(
              controller: _tabController,
              isScrollable: isMobile,
              tabs: [
                Tab(
                  icon: Icon(Icons.folder),
                  text: isMobile ? null : AppLocalizations.of(context).storageFilesFiles,
                ),
                Tab(
                  icon: Icon(Icons.storage),
                  text: isMobile ? null : AppLocalizations.of(context).storageFilesPlans,
                ),
                Tab(
                  icon: const Icon(Icons.receipt),
                  text: isMobile ? null : AppLocalizations.of(context).storageFilesInvoices,
                ),
              ],
            ),
          ),
          // فیلترها و actions با طراحی بهبود یافته
          Container(
            padding: EdgeInsets.all(isMobile ? 12 : 20),
            decoration: BoxDecoration(
              color: theme.colorScheme.surface,
              border: Border(
                bottom: BorderSide(
                  color: theme.colorScheme.outline.withValues(alpha: 0.2),
                ),
              ),
              boxShadow: [
                BoxShadow(
                  color: Colors.black.withValues(alpha: 0.04),
                  blurRadius: 8,
                  offset: const Offset(0, 2),
                ),
              ],
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
              // Bulk actions
              if (_selectedFileIds.isNotEmpty)
                Container(
                  padding: const EdgeInsets.all(12),
                  margin: const EdgeInsets.only(bottom: 12),
                  decoration: BoxDecoration(
                    color: theme.colorScheme.primaryContainer.withValues(alpha: 0.3),
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(
                      color: theme.colorScheme.primary.withValues(alpha: 0.3),
                    ),
                  ),
                  child: Row(
                    children: [
                      Icon(
                        Icons.check_circle,
                        color: theme.colorScheme.primary,
                        size: 20,
                      ),
                      const SizedBox(width: 8),
                      Text(
                        AppLocalizations.of(context).storageFilesP0FilesSelected('${_selectedFileIds.length}'),
                        style: theme.textTheme.bodyMedium?.copyWith(
                          fontWeight: FontWeight.w600,
                          color: theme.colorScheme.primary,
                        ),
                      ),
                      const Spacer(),
                      TextButton.icon(
                        onPressed: _downloadSelectedFiles,
                        icon: const Icon(Icons.download_rounded, size: 18),
                        label: Text(AppLocalizations.of(context).storageFilesDownload),
                      ),
                      const SizedBox(width: 8),
                      TextButton.icon(
                        onPressed: _deleteSelectedFiles,
                        icon: const Icon(Icons.delete_rounded, size: 18),
                        label: Text(AppLocalizations.of(context).storageFilesDelete),
                        style: TextButton.styleFrom(
                          foregroundColor: SemanticColorResolver.negative(context),
                        ),
                      ),
                      const SizedBox(width: 8),
                      IconButton(
                        icon: const Icon(Icons.close),
                        onPressed: () => setState(() => _selectedFileIds.clear()),
                        tooltip: AppLocalizations.of(context).storageFilesClearSelection,
                      ),
                    ],
                  ),
                ),
              // Search bar
              Row(
                crossAxisAlignment: CrossAxisAlignment.center,
                children: [
                  Expanded(
                    child: TextField(
                      controller: _searchController,
                      decoration: InputDecoration(
                        hintText: AppLocalizations.of(context).storageFilesSearchFiles,
                        prefixIcon: const Icon(Icons.search_rounded),
                        border: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(12),
                        ),
                        filled: true,
                        fillColor: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.3),
                      ),
                    ),
                  ),
                  SizedBox(
                    width: 48,
                    child: ListenableBuilder(
                      listenable: _searchController,
                      builder: (context, _) {
                        if (_searchController.text.isEmpty) {
                          return const SizedBox.shrink();
                        }
                        return IconButton(
                          icon: const Icon(Icons.clear),
                          onPressed: () => _searchController.clear(),
                        );
                      },
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              // Filters and actions
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  // Dropdown filter
                  SizedBox(
                    width: isMobile ? double.infinity : 200,
                    child: DropdownButtonFormField<String?>(
                      value: _selectedModuleContext,
                      decoration: InputDecoration(
                        labelText: AppLocalizations.of(context).storageFilesSection,
                        prefixIcon: Icon(
                          Icons.category_rounded,
                          color: theme.colorScheme.primary,
                          size: 20,
                        ),
                        border: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(12),
                        ),
                        isDense: true,
                        filled: true,
                        fillColor: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.3),
                      ),
                      items: [
                        DropdownMenuItem(value: null, child: Text(AppLocalizations.of(context).storageFilesAllSections)),
                        DropdownMenuItem(value: 'accounting', child: Text(AppLocalizations.of(context).storageFilesAccounting)),
                        DropdownMenuItem(value: 'tickets', child: Text(AppLocalizations.of(context).storageFilesTickets)),
                        DropdownMenuItem(value: 'business_logo', child: Text(AppLocalizations.of(context).storageFilesBusinessLogo)),
                      ],
                      onChanged: (v) {
                        setState(() => _selectedModuleContext = v);
                        _load();
                      },
                    ),
                  ),
                  // Sort dropdown
                  SizedBox(
                    width: isMobile ? double.infinity : 180,
                    child: DropdownButtonFormField<String>(
                      value: _sortBy,
                      decoration: InputDecoration(
                        labelText: AppLocalizations.of(context).storageFilesSort,
                        prefixIcon: Icon(
                          Icons.sort_rounded,
                          color: theme.colorScheme.primary,
                          size: 20,
                        ),
                        border: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(12),
                        ),
                        isDense: true,
                        filled: true,
                        fillColor: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.3),
                      ),
                      items: [
                        DropdownMenuItem(value: 'created_at', child: Text(AppLocalizations.of(context).storageFilesCreatedDate)),
                        DropdownMenuItem(value: 'original_name', child: Text(AppLocalizations.of(context).storageFilesFileName)),
                        DropdownMenuItem(value: 'file_size', child: Text(AppLocalizations.of(context).storageFilesFileSize)),
                      ],
                      onChanged: (v) {
                        if (v != null) {
                          setState(() => _sortBy = v);
                          _load();
                        }
                      },
                    ),
                  ),
                  // Sort direction
                  IconButton(
                    icon: Icon(
                      _sortAscending ? Icons.arrow_upward : Icons.arrow_downward,
                    ),
                    onPressed: () {
                      setState(() => _sortAscending = !_sortAscending);
                      _load();
                    },
                    tooltip: _sortAscending ? AppLocalizations.of(context).storageFilesAscending : AppLocalizations.of(context).storageFilesDescending,
                  ),
                  // Select all
                  IconButton(
                    icon: Icon(
                      _selectedFileIds.length == _files.length && _files.isNotEmpty
                          ? Icons.deselect
                          : Icons.select_all,
                    ),
                    onPressed: _selectAllFiles,
                    tooltip: AppLocalizations.of(context).storageFilesSelectAll,
                  ),
                  // دکمه دانلود ZIP
                  if (!isMobile)
                    OutlinedButton.icon(
                      onPressed: _downloadZip,
                      icon: const Icon(Icons.download_rounded, size: 18),
                      label: Text(AppLocalizations.of(context).storageFilesDownloadZip),
                      style: OutlinedButton.styleFrom(
                        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                      ),
                    ),
                  // دکمه فایل منیجر
                  if (!isMobile)
                    FilledButton.icon(
                      onPressed: () {
                        context.go('/business/${widget.businessId}/storage-files/file-manager');
                      },
                      icon: const Icon(Icons.folder_open_rounded, size: 18),
                      label: Text(AppLocalizations.of(context).storageFilesFileManager),
                      style: FilledButton.styleFrom(
                        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                      ),
                    ),
                ],
              ),
            ],
          ),
        ),
        // لیست فایل‌ها
        if (_files.isEmpty)
          Container(
            padding: const EdgeInsets.all(64),
            margin: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.3),
              borderRadius: BorderRadius.circular(20),
              border: Border.all(
                color: theme.colorScheme.outline.withValues(alpha: 0.1),
                width: 2,
              ),
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Container(
                  padding: const EdgeInsets.all(24),
                  decoration: BoxDecoration(
                    color: theme.colorScheme.primaryContainer.withValues(alpha: 0.3),
                    shape: BoxShape.circle,
                  ),
                  child: Icon(
                    Icons.cloud_upload_rounded,
                    size: 64,
                    color: theme.colorScheme.primary,
                  ),
                ),
                const SizedBox(height: 24),
                Text(
                  AppLocalizations.of(context).storageFilesNoFilesFound,
                  style: theme.textTheme.headlineSmall?.copyWith(
                    fontWeight: FontWeight.w700,
                    color: theme.colorScheme.onSurface,
                  ),
                ),
                const SizedBox(height: 12),
                Text(
                  AppLocalizations.of(context).storageFilesUploadYourFirstFileToGet,
                  style: theme.textTheme.bodyLarge?.copyWith(
                    color: theme.colorScheme.onSurface.withValues(alpha: 0.6),
                  ),
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 24),
                OutlinedButton.icon(
                  onPressed: _uploadFile,
                  icon: const Icon(Icons.add_circle_outline_rounded),
                  label: Text(AppLocalizations.of(context).storageFilesUploadFile),
                  style: OutlinedButton.styleFrom(
                    padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 16),
                    side: BorderSide(color: theme.colorScheme.primary, width: 2),
                  ),
                ),
              ],
            ),
          )
        else
          Padding(
            padding: const EdgeInsets.all(16),
            child: isMobile
                ? _buildMobileFileList(theme)
                : _buildDesktopFileGrid(theme),
          ),
          // Loading indicator برای infinite scroll
          if (_loadingMore)
            const Padding(
              padding: EdgeInsets.all(16),
              child: Center(child: CircularProgressIndicator()),
            ),
        ],
      ),
    );
  }

  Widget _buildMobileFileList(ThemeData theme) {
    return ListView.builder(
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      padding: const EdgeInsets.all(12),
      itemCount: _files.length,
      itemBuilder: (context, index) {
        return Padding(
          padding: const EdgeInsets.only(bottom: 12),
          child: _buildFileCard(theme, _files[index], isMobile: true),
        );
      },
    );
  }

  Widget _buildDesktopFileGrid(ThemeData theme) {
    final width = MediaQuery.of(context).size.width;
    final crossAxisCount = width > 1200 ? 4 : width > 800 ? 3 : 2;
    
    return GridView.builder(
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
        crossAxisCount: crossAxisCount,
        childAspectRatio: 1.2,
        crossAxisSpacing: 16,
        mainAxisSpacing: 16,
      ),
      itemCount: _files.length,
      itemBuilder: (context, index) {
        return _buildFileCard(theme, _files[index], isMobile: false);
      },
    );
  }

  Widget _buildFileCard(ThemeData theme, Map<String, dynamic> file, {required bool isMobile}) {
    final fileId = file['id'] as String;
    final mimeType = (file['mime_type'] ?? '').toString();
    final isImage = mimeType.startsWith('image/');
    final fileName = file['original_name'] ?? '-';
    final fileSize = file['file_size'] ?? 0;
    final moduleContext = file['module_context'] ?? '-';
    final createdAt = file['created_at'] as String?;
    final isSelected = _selectedFileIds.contains(fileId);
    
    // رنگ بر اساس نوع فایل
    Color fileColor;
    IconData fileIcon = _getFileIcon(mimeType);
    
    if (isImage) {
      fileColor = const Color(0xFF42A5F5);
    } else if (mimeType.contains('pdf')) {
      fileColor = const Color(0xFFEF5350);
    } else if (mimeType.contains('word') || mimeType.contains('document')) {
      fileColor = const Color(0xFF42A5F5);
    } else if (mimeType.contains('excel') || mimeType.contains('spreadsheet')) {
      fileColor = const Color(0xFF66BB6A);
    } else if (mimeType.startsWith('video/')) {
      fileColor = const Color(0xFF9C27B0);
    } else {
      fileColor = const Color(0xFF78909C);
    }

    return GestureDetector(
      onLongPress: () => _toggleFileSelection(fileId),
      child: Container(
        decoration: BoxDecoration(
          color: theme.colorScheme.surface,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(
            color: isSelected
                ? theme.colorScheme.primary
                : theme.colorScheme.outline.withValues(alpha: 0.2),
            width: isSelected ? 2 : 1,
          ),
          boxShadow: [
            BoxShadow(
              color: Colors.black.withValues(alpha: 0.05),
              blurRadius: 8,
              offset: const Offset(0, 2),
            ),
          ],
        ),
        child: ClipRRect(
          borderRadius: BorderRadius.circular(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // هدر فایل
              Stack(
                children: [
                  Container(
                    padding: const EdgeInsets.all(20),
                    decoration: BoxDecoration(
                      gradient: LinearGradient(
                        begin: Alignment.topLeft,
                        end: Alignment.bottomRight,
                        colors: [
                          fileColor.withValues(alpha: 0.15),
                          fileColor.withValues(alpha: 0.05),
                        ],
                      ),
                    ),
                    child: Column(
                      children: [
                        // Checkbox
                        Row(
                          mainAxisAlignment: MainAxisAlignment.end,
                          children: [
                            Checkbox(
                              value: isSelected,
                              onChanged: (v) => _toggleFileSelection(fileId),
                            ),
                          ],
                        ),
                        Container(
                          padding: const EdgeInsets.all(16),
                          decoration: BoxDecoration(
                            color: fileColor.withValues(alpha: 0.15),
                            shape: BoxShape.circle,
                            border: Border.all(
                              color: fileColor.withValues(alpha: 0.3),
                              width: 2,
                            ),
                          ),
                          child: Icon(
                            fileIcon,
                            color: fileColor,
                            size: isMobile ? 24 : 32,
                          ),
                        ),
                        const SizedBox(height: 12),
                        Text(
                          fileName,
                          style: theme.textTheme.bodyLarge?.copyWith(
                            fontWeight: FontWeight.w600,
                            color: theme.colorScheme.onSurface,
                          ),
                          maxLines: isMobile ? 1 : 2,
                          overflow: TextOverflow.ellipsis,
                          textAlign: TextAlign.center,
                        ),
                      ],
                    ),
                  ),
                ],
              ),
              // اطلاعات فایل
              Expanded(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          _buildFileInfoRow(
                            theme,
                            Icons.data_usage_rounded,
                            _formatFileSize(fileSize),
                          ),
                          const SizedBox(height: 6),
                          _buildFileInfoRow(
                            theme,
                            Icons.category_rounded,
                            moduleContext,
                          ),
                          if (createdAt != null) ...[
                            const SizedBox(height: 6),
                            _buildFileInfoRow(
                              theme,
                              Icons.calendar_today_rounded,
                              DateFormatters.formatRelativeOrAbsoluteDateTime(createdAt),
                            ),
                          ],
                        ],
                      ),
                      // دکمه‌های عملیات
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        alignment: WrapAlignment.center,
                        children: [
                          if (isImage || mimeType.contains('pdf'))
                            IconButton(
                              icon: const Icon(Icons.preview_rounded, size: 18),
                              onPressed: () => _previewFile(file),
                              tooltip: AppLocalizations.of(context).storageFilesPreview,
                              color: theme.colorScheme.primary,
                            ),
                          IconButton(
                            icon: const Icon(Icons.download_rounded, size: 18),
                            onPressed: () => _downloadFile(file),
                            tooltip: AppLocalizations.of(context).storageFilesDownload,
                            color: theme.colorScheme.primary,
                          ),
                          IconButton(
                            icon: const Icon(Icons.delete_outline_rounded, size: 18),
                            onPressed: () => _deleteFile(file),
                            tooltip: AppLocalizations.of(context).storageFilesDelete,
                            color: const Color(0xFFEF5350),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildFileInfoRow(ThemeData theme, IconData icon, String text) {
    return Row(
      children: [
        Icon(
          icon,
          size: 14,
          color: theme.colorScheme.onSurface.withValues(alpha: 0.6),
        ),
        const SizedBox(width: 6),
        Expanded(
          child: Text(
            text,
            style: theme.textTheme.bodySmall?.copyWith(
              color: theme.colorScheme.onSurface.withValues(alpha: 0.7),
            ),
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
        ),
      ],
    );
  }

  Widget _buildPlansTab(ThemeData theme) {
    final isMobile = MediaQuery.of(context).size.width < 600;
    
    if (_loadingPlans) {
      return const Center(child: CircularProgressIndicator());
    }
    
    return SingleChildScrollView(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _buildHeader(theme, isMobile: isMobile),
          Container(
            color: theme.colorScheme.surface,
            child: TabBar(
              controller: _tabController,
              isScrollable: isMobile,
              tabs: [
                Tab(
                  icon: const Icon(Icons.folder),
                  text: isMobile ? null : AppLocalizations.of(context).storageFilesFiles,
                ),
                Tab(
                  icon: const Icon(Icons.storage),
                  text: isMobile ? null : AppLocalizations.of(context).storageFilesPlans,
                ),
                Tab(
                  icon: const Icon(Icons.receipt),
                  text: isMobile ? null : AppLocalizations.of(context).storageFilesInvoices,
                ),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (_availablePlans.isEmpty)
            Container(
              padding: const EdgeInsets.all(64),
              decoration: BoxDecoration(
                color: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.3),
                borderRadius: BorderRadius.circular(20),
                border: Border.all(
                  color: theme.colorScheme.outline.withValues(alpha: 0.1),
                  width: 2,
                ),
              ),
              child: Center(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      padding: const EdgeInsets.all(24),
                      decoration: BoxDecoration(
                        gradient: LinearGradient(
                          begin: Alignment.topLeft,
                          end: Alignment.bottomRight,
                          colors: [
                            theme.colorScheme.primaryContainer.withValues(alpha: 0.5),
                            theme.colorScheme.primaryContainer.withValues(alpha: 0.2),
                          ],
                        ),
                        shape: BoxShape.circle,
                      ),
                      child: Icon(
                        Icons.inventory_2_rounded,
                        size: 64,
                        color: theme.colorScheme.primary,
                      ),
                    ),
                    const SizedBox(height: 24),
                    Text(
                      AppLocalizations.of(context).storageFilesNoPlansAreAvailable,
                      style: theme.textTheme.headlineSmall?.copyWith(
                        fontWeight: FontWeight.w700,
                        color: theme.colorScheme.onSurface,
                      ),
                    ),
                    const SizedBox(height: 12),
                    Text(
                      AppLocalizations.of(context).storageFilesNoNewStoragePlanIsAvailable,
                      style: theme.textTheme.bodyLarge?.copyWith(
                        color: theme.colorScheme.onSurface.withValues(alpha: 0.6),
                      ),
                      textAlign: TextAlign.center,
                    ),
                  ],
                ),
              ),
            )
          else
            ..._availablePlans.map((plan) {
              final planId = (plan['id'] as num?)?.toInt() ?? 0;
              final planName = plan['name'] ?? AppLocalizations.of(context).storageFilesUnknown;
              final storageLimit = (plan['storage_limit_gb'] as num?)?.toDouble() ?? 0.0;
              final price = (plan['price'] as num?)?.toDouble() ?? 0.0;
              final isFree = plan['is_free'] == true;
              final period = plan['period'] ?? 'monthly';
              final periodMonths = plan['period_months'] as int?;
              final currencyCode = plan['currency_code'] ?? 'IRR';
              final description = plan['description'] as String?;
              
              // بررسی اینکه آیا این پلن رایگان قبلاً فعال شده
              final isAlreadyActive = _activeSubscriptions.any((sub) => sub['plan_id'] == planId);
              
              String periodText = '';
              if (period == 'lifetime') {
                periodText = AppLocalizations.of(context).storageFilesLifetime;
              } else if (period == 'monthly') {
                periodText = periodMonths != null ? AppLocalizations.of(context).storageFilesP0Month('${periodMonths}') : AppLocalizations.of(context).storageFilesMonthly;
              } else if (period == 'yearly') {
                periodText = periodMonths != null ? AppLocalizations.of(context).storageFilesP0Year('${(periodMonths / 12).toStringAsFixed(0)}') : AppLocalizations.of(context).storageFilesYearly;
              }
              
              // طراحی بهبود یافته کارت پلن
              final bool isPopular = storageLimit >= 50.0 && !isFree;
              
              return Container(
                margin: const EdgeInsets.only(bottom: 20),
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(20),
                  gradient: isAlreadyActive
                      ? LinearGradient(
                          begin: Alignment.topLeft,
                          end: Alignment.bottomRight,
                          colors: [
                            const Color(0xFF66BB6A).withValues(alpha: 0.1),
                            const Color(0xFF4CAF50).withValues(alpha: 0.05),
                          ],
                        )
                      : (isFree
                          ? LinearGradient(
                              begin: Alignment.topLeft,
                              end: Alignment.bottomRight,
                              colors: [
                                theme.colorScheme.surfaceContainerHighest,
                                theme.colorScheme.surfaceContainer,
                              ],
                            )
                          : LinearGradient(
                              begin: Alignment.topLeft,
                              end: Alignment.bottomRight,
                              colors: [
                                theme.colorScheme.primaryContainer.withValues(alpha: 0.3),
                                theme.colorScheme.surface,
                              ],
                            )),
                  border: Border.all(
                    color: isAlreadyActive
                        ? const Color(0xFF66BB6A)
                        : (isPopular
                            ? theme.colorScheme.primary.withValues(alpha: 0.5)
                            : theme.colorScheme.outline.withValues(alpha: 0.2)),
                    width: isAlreadyActive || isPopular ? 2 : 1,
                  ),
                  boxShadow: [
                    BoxShadow(
                      color: (isAlreadyActive || isPopular)
                          ? theme.colorScheme.primary.withValues(alpha: 0.15)
                          : Colors.black.withValues(alpha: 0.05),
                      blurRadius: isAlreadyActive || isPopular ? 16 : 8,
                      offset: const Offset(0, 4),
                    ),
                  ],
                ),
                child: Stack(
                  children: [
                    Padding(
                      padding: const EdgeInsets.all(24),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          // هدر کارت با آیکون و badge
                          Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              // آیکون بزرگ و زیبا
                              Container(
                                padding: const EdgeInsets.all(16),
                                decoration: BoxDecoration(
                                  gradient: LinearGradient(
                                    begin: Alignment.topLeft,
                                    end: Alignment.bottomRight,
                                    colors: isFree
                                        ? [
                                            const Color(0xFF66BB6A),
                                            const Color(0xFF4CAF50),
                                          ]
                                        : [
                                            theme.colorScheme.primary,
                                            theme.colorScheme.primary.withValues(alpha: 0.7),
                                          ],
                                  ),
                                  borderRadius: BorderRadius.circular(16),
                                  boxShadow: [
                                    BoxShadow(
                                      color: (isFree ? const Color(0xFF66BB6A) : theme.colorScheme.primary)
                                          .withValues(alpha: 0.3),
                                      blurRadius: 12,
                                      offset: const Offset(0, 4),
                                    ),
                                  ],
                                ),
                                child: Icon(
                                  isFree ? Icons.card_giftcard_rounded : Icons.cloud_upload_rounded,
                                  color: Colors.white,
                                  size: 32,
                                ),
                              ),
                              const SizedBox(width: 16),
                              // نام و جزئیات پلن
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      planName,
                                      style: theme.textTheme.headlineSmall?.copyWith(
                                        fontWeight: FontWeight.w700,
                                        color: theme.colorScheme.onSurface,
                                      ),
                                    ),
                                    const SizedBox(height: 6),
                                    Row(
                                      children: [
                                        Icon(
                                          Icons.storage_rounded,
                                          size: 16,
                                          color: theme.colorScheme.primary,
                                        ),
                                        const SizedBox(width: 4),
                                        Text(
                                          '${storageLimit.toStringAsFixed(0)} GB',
                                          style: theme.textTheme.titleMedium?.copyWith(
                                            fontWeight: FontWeight.w600,
                                            color: theme.colorScheme.primary,
                                          ),
                                        ),
                                        const SizedBox(width: 12),
                                        Icon(
                                          Icons.schedule_rounded,
                                          size: 16,
                                          color: theme.colorScheme.onSurface.withValues(alpha: 0.6),
                                        ),
                                        const SizedBox(width: 4),
                                        Text(
                                          periodText,
                                          style: theme.textTheme.bodyMedium?.copyWith(
                                            color: theme.colorScheme.onSurface.withValues(alpha: 0.7),
                                          ),
                                        ),
                                      ],
                                    ),
                                  ],
                                ),
                              ),
                            ],
                          ),
                          
                          // قیمت با طراحی جذاب
                          if (!isFree) ...[
                            const SizedBox(height: 20),
                            Container(
                              padding: const EdgeInsets.all(16),
                              decoration: BoxDecoration(
                                color: theme.colorScheme.primaryContainer.withValues(alpha: 0.3),
                                borderRadius: BorderRadius.circular(12),
                                border: Border.all(
                                  color: theme.colorScheme.primary.withValues(alpha: 0.2),
                                ),
                              ),
                              child: Row(
                                mainAxisAlignment: MainAxisAlignment.center,
                                crossAxisAlignment: CrossAxisAlignment.baseline,
                                textBaseline: TextBaseline.alphabetic,
                                children: [
                                  Text(
                                    formatWithThousands(price.toInt()),
                                    style: theme.textTheme.headlineLarge?.copyWith(
                                      fontWeight: FontWeight.w700,
                                      color: theme.colorScheme.primary,
                                    ),
                                  ),
                                  const SizedBox(width: 6),
                                  Text(
                                    currencyCode,
                                    style: theme.textTheme.titleMedium?.copyWith(
                                      color: theme.colorScheme.onSurface.withValues(alpha: 0.7),
                                      fontWeight: FontWeight.w500,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ],

                          // توضیحات
                          if (description != null && description.isNotEmpty) ...[
                            const SizedBox(height: 16),
                            Container(
                              padding: const EdgeInsets.all(12),
                              decoration: BoxDecoration(
                                color: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.5),
                                borderRadius: BorderRadius.circular(10),
                              ),
                              child: Row(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Icon(
                                    Icons.info_outline_rounded,
                                    size: 18,
                                    color: theme.colorScheme.primary,
                                  ),
                                  const SizedBox(width: 8),
                                  Expanded(
                                    child: Text(
                                      description,
                                      style: theme.textTheme.bodyMedium?.copyWith(
                                        color: theme.colorScheme.onSurface.withValues(alpha: 0.8),
                                        height: 1.5,
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ],

                          const SizedBox(height: 20),

                          // دکمه action یا status
                          if (isAlreadyActive)
                            Container(
                              padding: const EdgeInsets.all(16),
                              decoration: BoxDecoration(
                                gradient: const LinearGradient(
                                  colors: [Color(0xFF66BB6A), Color(0xFF4CAF50)],
                                ),
                                borderRadius: BorderRadius.circular(12),
                                boxShadow: [
                                  BoxShadow(
                                    color: const Color(0xFF66BB6A).withValues(alpha: 0.3),
                                    blurRadius: 12,
                                    offset: const Offset(0, 4),
                                  ),
                                ],
                              ),
                              child: Row(
                                mainAxisAlignment: MainAxisAlignment.center,
                                children: [
                                  const Icon(Icons.check_circle_rounded, color: Colors.white, size: 24),
                                  const SizedBox(width: 12),
                                  Text(
                                    AppLocalizations.of(context).storageFilesYourActivePlan,
                                    style: theme.textTheme.titleMedium?.copyWith(
                                      color: Colors.white,
                                      fontWeight: FontWeight.w700,
                                      letterSpacing: 0.5,
                                    ),
                                  ),
                                ],
                              ),
                            )
                          else
                            FilledButton.icon(
                              onPressed: () => _subscribeToPlan(planId),
                              icon: Icon(isFree ? Icons.card_giftcard_rounded : Icons.shopping_cart_rounded),
                              label: Text(
                                isFree ? AppLocalizations.of(context).storageFilesGetFree : AppLocalizations.of(context).storageFilesBuyPlan,
                                style: const TextStyle(
                                  fontWeight: FontWeight.w600,
                                  fontSize: 16,
                                  letterSpacing: 0.5,
                                ),
                              ),
                              style: FilledButton.styleFrom(
                                minimumSize: const Size(double.infinity, 56),
                                backgroundColor: isFree ? const Color(0xFF66BB6A) : theme.colorScheme.primary,
                                foregroundColor: Colors.white,
                                elevation: 4,
                                shadowColor: (isFree ? const Color(0xFF66BB6A) : theme.colorScheme.primary)
                                    .withValues(alpha: 0.4),
                                shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(12),
                                ),
                              ),
                            ),
                        ],
                      ),
                    ),
                    // Badge برای محبوب یا رایگان
                    if (isPopular && !isAlreadyActive)
                      Positioned(
                        top: 12,
                        left: 12,
                        child: Container(
                          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                          decoration: BoxDecoration(
                            gradient: LinearGradient(
                              colors: [
                                theme.colorScheme.primary,
                                theme.colorScheme.primary.withValues(alpha: 0.8),
                              ],
                            ),
                            borderRadius: BorderRadius.circular(20),
                            boxShadow: [
                              BoxShadow(
                                color: theme.colorScheme.primary.withValues(alpha: 0.3),
                                blurRadius: 8,
                                offset: const Offset(0, 2),
                              ),
                            ],
                          ),
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              const Icon(Icons.star_rounded, color: Colors.white, size: 16),
                              const SizedBox(width: 4),
                              Text(
                                AppLocalizations.of(context).storageFilesPopular,
                                style: theme.textTheme.labelMedium?.copyWith(
                                  color: Colors.white,
                                  fontWeight: FontWeight.bold,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    if (isFree && !isAlreadyActive)
                      Positioned(
                        top: 12,
                        left: 12,
                        child: Container(
                          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                          decoration: BoxDecoration(
                            gradient: const LinearGradient(
                              colors: [Color(0xFF66BB6A), Color(0xFF4CAF50)],
                            ),
                            borderRadius: BorderRadius.circular(20),
                            boxShadow: [
                              BoxShadow(
                                color: const Color(0xFF66BB6A).withValues(alpha: 0.3),
                                blurRadius: 8,
                                offset: const Offset(0, 2),
                              ),
                            ],
                          ),
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              const Icon(Icons.card_giftcard_rounded, color: Colors.white, size: 16),
                              const SizedBox(width: 4),
                              Text(
                                AppLocalizations.of(context).storageFilesFree,
                                style: theme.textTheme.labelMedium?.copyWith(
                                  color: Colors.white,
                                  fontWeight: FontWeight.bold,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                  ],
                ),
              );
            }),
              ],
            ),
          ),
        ],
      ),
    );
  }
  
  Widget _buildInvoicesTab(ThemeData theme) {
    final isMobile = MediaQuery.of(context).size.width < 600;
    
    if (_loadingInvoices) {
      return const Center(child: CircularProgressIndicator());
    }
    
    return SingleChildScrollView(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _buildHeader(theme, isMobile: isMobile),
          Container(
            color: theme.colorScheme.surface,
            child: TabBar(
              controller: _tabController,
              isScrollable: isMobile,
              tabs: [
                Tab(
                  icon: const Icon(Icons.folder),
                  text: isMobile ? null : AppLocalizations.of(context).storageFilesFiles,
                ),
                Tab(
                  icon: const Icon(Icons.storage),
                  text: isMobile ? null : AppLocalizations.of(context).storageFilesPlans,
                ),
                Tab(
                  icon: const Icon(Icons.receipt),
                  text: isMobile ? null : AppLocalizations.of(context).storageFilesInvoices,
                ),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
          if (_invoices.isEmpty)
            Container(
              padding: const EdgeInsets.all(64),
              decoration: BoxDecoration(
                color: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.3),
                borderRadius: BorderRadius.circular(20),
                border: Border.all(
                  color: theme.colorScheme.outline.withValues(alpha: 0.1),
                  width: 2,
                ),
              ),
              child: Center(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      padding: const EdgeInsets.all(24),
                      decoration: BoxDecoration(
                        gradient: LinearGradient(
                          begin: Alignment.topLeft,
                          end: Alignment.bottomRight,
                          colors: [
                            const Color(0xFF66BB6A).withValues(alpha: 0.2),
                            const Color(0xFF66BB6A).withValues(alpha: 0.05),
                          ],
                        ),
                        shape: BoxShape.circle,
                      ),
                      child: Icon(
                        Icons.receipt_long_rounded,
                        size: 64,
                        color: const Color(0xFF66BB6A),
                      ),
                    ),
                    const SizedBox(height: 24),
                    Text(
                      AppLocalizations.of(context).storageFilesThereAreNoInvoices,
                      style: theme.textTheme.headlineSmall?.copyWith(
                        fontWeight: FontWeight.w700,
                        color: theme.colorScheme.onSurface,
                      ),
                    ),
                    const SizedBox(height: 12),
                    Text(
                      AppLocalizations.of(context).storageFilesAllYourInvoicesArePaid,
                      style: theme.textTheme.bodyLarge?.copyWith(
                        color: theme.colorScheme.onSurface.withValues(alpha: 0.6),
                      ),
                      textAlign: TextAlign.center,
                    ),
                  ],
                ),
              ),
            )
          else
            ..._invoices.map((invoice) {
              final invoiceId = (invoice['id'] as num?)?.toInt() ?? 0;
              final invoiceType = invoice['invoice_type'] ?? 'unknown';
              final total = (invoice['total'] as num?)?.toDouble() ?? 0.0;
              final status = invoice['status'] ?? 'pending';
              final createdAt = invoice['created_at'] ?? '';
              final currencyCode = invoice['currency_code'] ?? 'IRR';
              
              String typeText = '';
              IconData typeIcon = Icons.receipt;
              if (invoiceType == 'subscription') {
                typeText = AppLocalizations.of(context).storageFilesSubscription;
                typeIcon = Icons.storage;
              } else if (invoiceType == 'over_usage') {
                typeText = AppLocalizations.of(context).storageFilesOverage;
                typeIcon = Icons.warning;
              } else if (invoiceType == 'renewal') {
                typeText = AppLocalizations.of(context).storageFilesRenewal;
                typeIcon = Icons.refresh;
              }
              
              Color statusColor = SemanticColorResolver.warning(context);
              String statusText = AppLocalizations.of(context).storageFilesAwaitingPayment;
              if (status == 'paid') {
                statusColor = SemanticColorResolver.positive(context);
                statusText = AppLocalizations.of(context).storageFilesPaid;
              } else if (status == 'cancelled') {
                statusColor = SemanticColorResolver.negative(context);
                statusText = AppLocalizations.of(context).storageFilesCancelled;
              }
              
              // طراحی بهبود یافته کارت صورتحساب
              Color borderColor;
              if (status == 'paid') {
                borderColor = const Color(0xFF66BB6A);
              } else if (status == 'cancelled') {
                borderColor = const Color(0xFFEF5350);
              } else {
                borderColor = const Color(0xFFFF9800);
              }

              return Container(
                margin: const EdgeInsets.only(bottom: 16),
                decoration: BoxDecoration(
                  color: theme.colorScheme.surface,
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(
                    color: theme.colorScheme.outline.withValues(alpha: 0.2),
                  ),
                  boxShadow: [
                    BoxShadow(
                      color: Colors.black.withValues(alpha: 0.05),
                      blurRadius: 8,
                      offset: const Offset(0, 2),
                    ),
                  ],
                ),
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(16),
                  child: Stack(
                    children: [
                      // نوار رنگی سمت راست
                      Positioned(
                        top: 0,
                        bottom: 0,
                        right: 0,
                        child: Container(
                          width: 5,
                          decoration: BoxDecoration(
                            gradient: LinearGradient(
                              begin: Alignment.topCenter,
                              end: Alignment.bottomCenter,
                              colors: [
                                borderColor,
                                borderColor.withValues(alpha: 0.6),
                              ],
                            ),
                          ),
                        ),
                      ),
                      Padding(
                        padding: const EdgeInsets.all(20),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              children: [
                                // آیکون با container زیبا
                                Container(
                                  padding: const EdgeInsets.all(12),
                                  decoration: BoxDecoration(
                                    gradient: LinearGradient(
                                      begin: Alignment.topLeft,
                                      end: Alignment.bottomRight,
                                      colors: [
                                        borderColor.withValues(alpha: 0.2),
                                        borderColor.withValues(alpha: 0.1),
                                      ],
                                    ),
                                    borderRadius: BorderRadius.circular(12),
                                    border: Border.all(
                                      color: borderColor.withValues(alpha: 0.3),
                                      width: 1.5,
                                    ),
                                  ),
                                  child: Icon(
                                    typeIcon,
                                    color: borderColor,
                                    size: 24,
                                  ),
                                ),
                                const SizedBox(width: 16),
                                // اطلاعات اصلی
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Text(
                                        typeText,
                                        style: theme.textTheme.titleLarge?.copyWith(
                                          fontWeight: FontWeight.w700,
                                          color: theme.colorScheme.onSurface,
                                        ),
                                      ),
                                      const SizedBox(height: 6),
                                      Row(
                                        children: [
                                          Icon(
                                            Icons.calendar_today_rounded,
                                            size: 14,
                                            color: theme.colorScheme.onSurface.withValues(alpha: 0.6),
                                          ),
                                          const SizedBox(width: 4),
                                          Text(
                                            createdAt,
                                            style: theme.textTheme.bodySmall?.copyWith(
                                              color: theme.colorScheme.onSurface.withValues(alpha: 0.7),
                                            ),
                                          ),
                                        ],
                                      ),
                                    ],
                                  ),
                                ),
                                // Status badge بهبود یافته
                                Container(
                                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                                  decoration: BoxDecoration(
                                    gradient: LinearGradient(
                                      colors: [
                                        borderColor,
                                        borderColor.withValues(alpha: 0.8),
                                      ],
                                    ),
                                    borderRadius: BorderRadius.circular(20),
                                    boxShadow: [
                                      BoxShadow(
                                        color: borderColor.withValues(alpha: 0.3),
                                        blurRadius: 8,
                                        offset: const Offset(0, 2),
                                      ),
                                    ],
                                  ),
                                  child: Row(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      Icon(
                                        status == 'paid'
                                            ? Icons.check_circle_rounded
                                            : status == 'cancelled'
                                                ? Icons.cancel_rounded
                                                : Icons.schedule_rounded,
                                        color: Colors.white,
                                        size: 16,
                                      ),
                                      const SizedBox(width: 6),
                                      Text(
                                        statusText,
                                        style: theme.textTheme.labelLarge?.copyWith(
                                          color: Colors.white,
                                          fontWeight: FontWeight.w700,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 16),
                            // قیمت با طراحی جذاب
                            Container(
                              padding: const EdgeInsets.all(16),
                              decoration: BoxDecoration(
                                color: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.5),
                                borderRadius: BorderRadius.circular(12),
                                border: Border.all(
                                  color: theme.colorScheme.outline.withValues(alpha: 0.1),
                                ),
                              ),
                              child: Row(
                                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                children: [
                                  Row(
                                    children: [
                                      Icon(
                                        Icons.payments_rounded,
                                        color: theme.colorScheme.primary,
                                        size: 20,
                                      ),
                                      const SizedBox(width: 8),
                                      Text(
                                        AppLocalizations.of(context).storageFilesAmount,
                                        style: theme.textTheme.bodyLarge?.copyWith(
                                          color: theme.colorScheme.onSurface.withValues(alpha: 0.7),
                                          fontWeight: FontWeight.w500,
                                        ),
                                      ),
                                    ],
                                  ),
                                  Row(
                                    crossAxisAlignment: CrossAxisAlignment.baseline,
                                    textBaseline: TextBaseline.alphabetic,
                                    children: [
                                      Text(
                                        formatWithThousands(total.toInt()),
                                        style: theme.textTheme.headlineSmall?.copyWith(
                                          fontWeight: FontWeight.w700,
                                          color: theme.colorScheme.primary,
                                        ),
                                      ),
                                      const SizedBox(width: 4),
                                      Text(
                                        currencyCode,
                                        style: theme.textTheme.bodyMedium?.copyWith(
                                          color: theme.colorScheme.onSurface.withValues(alpha: 0.7),
                                        ),
                                      ),
                                    ],
                                  ),
                                ],
                              ),
                            ),
                            // دکمه پرداخت برای صورتحساب‌های pending
                            if (status == 'pending') ...[
                              const SizedBox(height: 16),
                              FilledButton.icon(
                                onPressed: () => _payInvoice(invoiceId),
                                icon: const Icon(Icons.account_balance_wallet_rounded),
                                label: Text(
                                  AppLocalizations.of(context).storageFilesPayFromWallet,
                                  style: TextStyle(
                                    fontWeight: FontWeight.w600,
                                    fontSize: 15,
                                  ),
                                ),
                                style: FilledButton.styleFrom(
                                  minimumSize: const Size(double.infinity, 50),
                                  backgroundColor: const Color(0xFF66BB6A),
                                  foregroundColor: Colors.white,
                                  elevation: 3,
                                  shadowColor: const Color(0xFF66BB6A).withValues(alpha: 0.4),
                                  shape: RoundedRectangleBorder(
                                    borderRadius: BorderRadius.circular(12),
                                  ),
                                ),
                              ),
                            ],
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
              );
            }),
              ],
            ),
          ),
        ],
      ),
    );
  }

  IconData _getFileIcon(String mimeType) {
    if (mimeType.startsWith('image/')) return Icons.image;
    if (mimeType.startsWith('video/')) return Icons.video_file;
    if (mimeType.contains('pdf')) return Icons.picture_as_pdf;
    if (mimeType.contains('word') || mimeType.contains('document')) return Icons.description;
    if (mimeType.contains('excel') || mimeType.contains('spreadsheet')) return Icons.table_chart;
    return Icons.insert_drive_file;
  }

  String _formatFileSize(int bytes) {
    if (bytes < 1024) return '$bytes B';
    if (bytes < 1024 * 1024) return '${(bytes / 1024).toStringAsFixed(1)} KB';
    if (bytes < 1024 * 1024 * 1024) return '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB';
    return '${(bytes / (1024 * 1024 * 1024)).toStringAsFixed(2)} GB';
  }

  Future<void> _deleteFile(Map<String, dynamic> file) async {
    final confirmed = await _showDeleteConfirmation(file);
    if (confirmed != true) return;

    try {
      await _storageService.deleteFile(
        businessId: widget.businessId,
        fileId: file['id'] as String,
      );
      if (mounted) {
        _load();
        SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).storageFilesFileDeletedSuccessfully);
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(context, message: AppLocalizations.of(context).storageFilesErrorP0('${ErrorExtractor.forContext(e, context)}'));
      }
    }
  }

  Future<bool?> _showDeleteConfirmation(Map<String, dynamic> file) async {
    List<Map<String, dynamic>> dependencies = <Map<String, dynamic>>[];
    String? usageError;
    try {
      final usage = await _storageService.getFileUsage(
        businessId: widget.businessId,
        fileId: file['id'] as String,
      );
      dependencies = (usage['dependencies'] as List?)
              ?.map<Map<String, dynamic>>((e) => Map<String, dynamic>.from(e as Map))
              .toList() ??
          <Map<String, dynamic>>[];
    } catch (e) {
      usageError = ErrorExtractor.userMessage(e);
    }

    if (!mounted) return false;

    final theme = Theme.of(context);

    return showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(AppLocalizations.of(context).storageFilesDeleteFile),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              AppLocalizations.of(context).storageFilesDeleteP0('${file['original_name'] ?? ''}'),
              style: theme.textTheme.bodyMedium,
            ),
            SizedBox(height: 16),
            if (usageError != null)
              Text(
                AppLocalizations.of(context).storageFilesErrorLoadingDependenciesP0('${usageError}'),
                style: theme.textTheme.bodySmall?.copyWith(color: SemanticColorResolver.negative(context)),
              )
            else if (dependencies.isEmpty)
              Text(
                AppLocalizations.of(context).storageFilesThisFileIsNotUsedIn,
                style: theme.textTheme.bodySmall,
              )
            else ...[
              Text(
                AppLocalizations.of(context).storageFilesThisFileIsUsedInThe,
                style: theme.textTheme.bodySmall?.copyWith(fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 8),
              SizedBox(
                height: 150,
                child: ListView.builder(
                  itemCount: dependencies.length,
                  itemBuilder: (context, index) {
                    final dep = dependencies[index];
                    return ListTile(
                      dense: true,
                      contentPadding: EdgeInsets.zero,
                      leading: Icon(Icons.link, color: theme.colorScheme.primary, size: 20),
                      title: Text(dep['description'] as String? ?? '-', style: theme.textTheme.bodyMedium),
                      subtitle: Text(
                        '${dep['module'] ?? ''} • ${dep['entity_type'] ?? ''} • ${dep['entity_id'] ?? ''}',
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: theme.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    );
                  },
                ),
              ),
              SizedBox(height: 8),
              Text(
                AppLocalizations.of(context).storageFilesDeletingTheFileWillRemoveThe,
                style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
              ),
            ],
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(AppLocalizations.of(context).storageFilesCancel),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            style: FilledButton.styleFrom(backgroundColor: SemanticColorResolver.negative(context)),
            child: Text(AppLocalizations.of(context).storageFilesDelete),
          ),
        ],
      ),
    );
  }

  Future<void> _downloadFile(Map<String, dynamic> file) async {
    try {
      if (mounted) {
        SnackBarHelper.show(context, message: AppLocalizations.of(context).storageFilesDownloadingFile);
      }

      final fileBytes = await _storageService.downloadFile(
        businessId: widget.businessId,
        fileId: file['id'] as String,
      );

      final fileName = file['original_name'] ?? 'file';
      final result = await BytesExportService.export(
        bytes: fileBytes,
        filename: fileName.toString(),
        mimeType: (file['mime_type'] ?? 'application/octet-stream').toString(),
      );
      if (mounted) {
        BytesExportService.showFeedback(
          context,
          result,
          successOverride: AppLocalizations.of(context).storageFilesFileDownloaded,
        );
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message:
              AppLocalizations.of(context).storageFilesErrorDownloadingFileP0('${ErrorExtractor.forContext(e, context)}'),
        );
      }
    }
  }

  Future<void> _previewFile(Map<String, dynamic> file) async {
    final mimeType = (file['mime_type'] ?? '').toString();
    final isImage = mimeType.startsWith('image/');
    final isPdf = mimeType.contains('pdf');

    if (!isImage && !isPdf) {
      if (mounted) {
        SnackBarHelper.show(context, message: AppLocalizations.of(context).storageFilesPreviewIsNotAvailableForThis);
      }
      return;
    }

    if (!mounted) return;

    showDialog(
      context: context,
      builder: (context) => Dialog(
        backgroundColor: Colors.transparent,
        insetPadding: const EdgeInsets.all(16),
        child: Stack(
          children: [
            Container(
              decoration: BoxDecoration(
                color: Theme.of(context).colorScheme.surface,
                borderRadius: BorderRadius.circular(16),
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  // Header
                  Container(
                    padding: const EdgeInsets.all(16),
                    decoration: BoxDecoration(
                      color: Theme.of(context).colorScheme.primaryContainer,
                      borderRadius: const BorderRadius.only(
                        topLeft: Radius.circular(16),
                        topRight: Radius.circular(16),
                      ),
                    ),
                    child: Row(
                      children: [
                        Expanded(
                          child: Text(
                            file['original_name'] ?? AppLocalizations.of(context).storageFilesPreview,
                            style: Theme.of(context).textTheme.titleMedium?.copyWith(
                                  fontWeight: FontWeight.bold,
                                ),
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                        IconButton(
                          icon: const Icon(Icons.close),
                          onPressed: () => Navigator.pop(context),
                        ),
                      ],
                    ),
                  ),
                  // Content
                  Flexible(
                    child: Container(
                      constraints: BoxConstraints(
                        maxHeight: MediaQuery.of(context).size.height * 0.7,
                      ),
                      child: isImage
                          ? FutureBuilder<List<int>>(
                              future: _storageService.downloadFile(
                                businessId: widget.businessId,
                                fileId: file['id'] as String,
                              ),
                              builder: (context, snapshot) {
                                if (snapshot.connectionState == ConnectionState.waiting) {
                                  return const Center(child: CircularProgressIndicator());
                                }
                                if (snapshot.hasError) {
                                  return Center(
                                    child: Text(AppLocalizations.of(context).storageFilesErrorP0('${snapshot.error}')),
                                  );
                                }
                                if (snapshot.hasData) {
                                  return InteractiveViewer(
                                    child: Image.memory(
                                      Uint8List.fromList(snapshot.data!),
                                      fit: BoxFit.contain,
                                    ),
                                  );
                                }
                                return Center(child: Text(AppLocalizations.of(context).storageFilesFileNotFound));
                              },
                            )
                          : Center(
                              child: Text(
                                AppLocalizations.of(context).storageFilesPdfPreviewIsNotAvailableYet,
                                style: Theme.of(context).textTheme.bodyLarge,
                              ),
                            ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _deleteSelectedFiles() async {
    if (_selectedFileIds.isEmpty) return;

    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(AppLocalizations.of(context).storageFilesDeleteSelectedFiles),
        content: Text(
          AppLocalizations.of(context).storageFilesDeleteP0Files('${_selectedFileIds.length}'),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(AppLocalizations.of(context).storageFilesCancel),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            style: FilledButton.styleFrom(backgroundColor: SemanticColorResolver.negative(context)),
            child: Text(AppLocalizations.of(context).storageFilesDelete),
          ),
        ],
      ),
    );

    if (confirmed != true) return;

    int successCount = 0;
    int failCount = 0;

    for (final fileId in _selectedFileIds) {
      try {
        await _storageService.deleteFile(
          businessId: widget.businessId,
          fileId: fileId,
        );
        successCount++;
      } catch (e) {
        failCount++;
      }
    }

    if (mounted) {
      _selectedFileIds.clear();
      _load();
      if (failCount == 0) {
        SnackBarHelper.showSuccess(
          context,
          message: AppLocalizations.of(context).storageFilesP0FilesDeletedSuccessfully('${successCount}'),
        );
      } else {
        SnackBarHelper.showError(
          context,
          message: AppLocalizations.of(context).storageFilesP0FilesDeletedP1FilesFailed('${successCount}', '${failCount}'),
        );
      }
    }
  }

  Future<void> _downloadSelectedFiles() async {
    if (_selectedFileIds.isEmpty) return;

    if (mounted) {
      SnackBarHelper.show(context, message: AppLocalizations.of(context).storageFilesDownloadingP0Files('${_selectedFileIds.length}'));
    }

    int successCount = 0;
    int failCount = 0;

    for (final fileId in _selectedFileIds) {
      try {
        final file = _files.firstWhere((f) => f['id'] == fileId);
        final fileBytes = await _storageService.downloadFile(
          businessId: widget.businessId,
          fileId: fileId,
        );

        final fileName = file['original_name'] ?? 'file';
        final result = await BytesExportService.export(
          bytes: fileBytes,
          filename: fileName.toString(),
          mimeType: (file['mime_type'] ?? 'application/octet-stream').toString(),
        );
        if (result.isSuccess) {
          successCount++;
        } else if (!result.isCancelled) {
          failCount++;
        }
      } catch (e) {
        failCount++;
      }
    }

    if (mounted) {
      if (failCount == 0) {
        SnackBarHelper.showSuccess(
          context,
          message: AppLocalizations.of(context).storageFilesP0FilesDownloadedSuccessfully('${successCount}'),
        );
      } else {
        SnackBarHelper.showError(
          context,
          message: AppLocalizations.of(context).storageFilesP0FilesDownloadedP1FilesFailed('${successCount}', '${failCount}'),
        );
      }
    }
  }

  void _toggleFileSelection(String fileId) {
    setState(() {
      if (_selectedFileIds.contains(fileId)) {
        _selectedFileIds.remove(fileId);
      } else {
        _selectedFileIds.add(fileId);
      }
    });
  }

  void _selectAllFiles() {
    setState(() {
      if (_selectedFileIds.length == _files.length) {
        _selectedFileIds.clear();
      } else {
        _selectedFileIds = _files.map((f) => f['id'] as String).toSet();
      }
    });
  }
}
