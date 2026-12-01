import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/core/api_client.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/models/project_model.dart';
import 'package:hesabix_ui/services/project_service.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/widgets/project/project_form_dialog.dart';
import 'package:hesabix_ui/widgets/invoice/invoice_form_layout.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

/// ویجت انتخاب پروژه (کمبوباکس)
class ProjectSelectorWidget extends StatefulWidget {
  final int businessId;
  final ApiClient apiClient;
  final int? selectedProjectId;
  final Function(int?) onChanged;
  final bool allowNull;
  final String? labelText;
  final bool enabled;
  final AuthStore? authStore; // برای بررسی دسترسی‌ها
  final CalendarController? calendarController; // برای دیالوگ ایجاد پروژه
  final bool isDense;

  const ProjectSelectorWidget({
    Key? key,
    required this.businessId,
    required this.apiClient,
    this.selectedProjectId,
    required this.onChanged,
    this.allowNull = true,
    this.labelText,
    this.enabled = true,
    this.authStore,
    this.calendarController,
    this.isDense = false,
  }) : super(key: key);

  @override
  State<ProjectSelectorWidget> createState() => _ProjectSelectorWidgetState();
}

class _ProjectSelectorWidgetState extends State<ProjectSelectorWidget> {
  List<ProjectModel> _projects = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadProjects();
  }

  Future<void> _loadProjects() async {
    try {
      setState(() {
        _loading = true;
        _error = null;
      });

      final projectService = ProjectService(widget.apiClient);
      final projects = await projectService.listActiveProjects(widget.businessId);

      if (mounted) {
        setState(() {
          _projects = projects;
          _loading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = ErrorExtractor.forContext(e, context);
          _loading = false;
        });
      }
    }
  }

  ButtonStyle _suffixIconButtonStyle() {
    return IconButton.styleFrom(
      tapTargetSize: MaterialTapTargetSize.shrinkWrap,
      visualDensity: VisualDensity.compact,
      minimumSize: const Size(32, 32),
      padding: const EdgeInsets.all(4),
    );
  }

  @override
  Widget build(BuildContext context) {
    return DropdownButtonFormField<int?>(
      value: _loading ? null : widget.selectedProjectId,
      isDense: widget.isDense,
      decoration: widget.isDense
          ? InvoiceFormFieldMetrics.mergeDecoration(
              context,
              InputDecoration(
                labelText: widget.labelText ?? AppLocalizations.of(context).documentProject,
                errorText: _error != null ? AppLocalizations.of(context).projSelErrorLoadingProjects : null,
                suffixIcon: _buildSuffixIcon(),
                suffixIconConstraints: InvoiceFormFieldMetrics.suffixIconConstraints,
              ),
            )
          : InputDecoration(
              labelText: widget.labelText ?? AppLocalizations.of(context).documentProject,
              border: const OutlineInputBorder(),
              errorText: _error != null ? AppLocalizations.of(context).projSelErrorLoadingProjects : null,
              suffixIcon: _buildSuffixIcon(),
              suffixIconConstraints: BoxConstraints(
                minWidth: 40,
                maxWidth: 120,
                minHeight: 40,
                maxHeight: 48,
              ),
            ),
      isExpanded: true,
      items: [
        if (widget.allowNull)
          const DropdownMenuItem<int?>(
            value: null,
            child: Text(AppLocalizations.of(context).projSelNoProject),
          ),
        ..._projects.map((project) {
          return DropdownMenuItem<int?>(
            value: project.id,
            child: Row(
              children: [
                Expanded(
                  child: Text(
                    '${project.code} - ${project.name}',
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                if (project.status != 'active')
                  Container(
                    margin: const EdgeInsets.only(right: 8),
                    padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                    decoration: BoxDecoration(
                      color: _getStatusColor(project.status).withOpacity(0.2),
                      borderRadius: BorderRadius.circular(4),
                    ),
                    child: Text(
                      project.statusName,
                      style: TextStyle(
                        fontSize: 10,
                        color: _getStatusColor(project.status),
                      ),
                    ),
                  ),
              ],
            ),
          );
        }).toList(),
      ],
      onChanged: (widget.enabled && !_loading) ? widget.onChanged : null,
      validator: (value) {
        // می‌توان اعتبارسنجی اضافه کرد
        return null;
      },
    );
  }

  Color _getStatusColor(String status) {
    switch (status) {
      case 'active':
        return SemanticColorResolver.positive(context);
      case 'completed':
        return SemanticColorResolver.info(context);
      case 'on_hold':
        return SemanticColorResolver.warning(context);
      case 'cancelled':
        return SemanticColorResolver.negative(context);
      default:
        return Colors.grey;
    }
  }

  /// همان کنترلر تقویم اپ یا بارگذاری از تنظیمات محلی (مثل سایر فرم‌ها).
  Future<CalendarController> _resolveCalendarController() async {
    final fromWidget = widget.calendarController;
    if (fromWidget != null) return fromWidget;
    final fromApi = ApiClient.getCalendarController();
    if (fromApi != null) return fromApi;
    return CalendarController.load();
  }

  Future<void> _showQuickCreateDialog() async {
    final calendarController = await _resolveCalendarController();

    // ذخیره تعداد پروژه‌های فعلی برای تشخیص پروژه جدید
    final projectsCountBefore = _projects.length;

    final result = await showDialog<bool>(
      context: context,
      builder: (context) => ProjectFormDialog(
        businessId: widget.businessId,
        calendarController: calendarController,
        onSuccess: () async {
          // بارگذاری مجدد لیست پروژه‌ها
          await _loadProjects();
          
          // اگر پروژه جدیدی اضافه شده، آن را انتخاب می‌کنیم
          if (mounted && _projects.length > projectsCountBefore) {
            // آخرین پروژه در لیست (که احتمالاً همان پروژه جدید است)
            final newProject = _projects.last;
            widget.onChanged(newProject.id);
          }
        },
      ),
    );

    // اگر دیالوگ با موفقیت بسته شد، لیست را refresh می‌کنیم
    if (result == true && mounted) {
      await _loadProjects();
    }
  }

  /// بررسی دسترسی کاربر به ایجاد پروژه
  /// کاربر باید دسترسی به settings با action join یا write داشته باشد
  bool _canCreateProject() {
    // اگر AuthStore موجود نباشد، برای سازگاری با کدهای قدیمی، اجازه می‌دهیم
    if (widget.authStore == null) {
      return true;
    }

    // مالک کسب و کار همیشه دسترسی دارد
    if (widget.authStore!.currentBusiness?.isOwner == true) {
      return true;
    }

    // بررسی دسترسی به settings با action join یا write
    final hasJoin = widget.authStore!.hasBusinessPermission('settings', 'join');
    final hasWrite = widget.authStore!.hasBusinessPermission('settings', 'write');
    
    return hasJoin || hasWrite;
  }

  Widget _buildSuffixIcon() {
    final canCreate = _canCreateProject();
    
    // اگر در حال بارگذاری است، آیکون loading نمایش داده می‌شود
    if (_loading) {
      return const SizedBox(
        width: 20,
        height: 20,
        child: Center(
          child: SizedBox(
            width: 16,
            height: 16,
            child: CircularProgressIndicator(strokeWidth: 2),
          ),
        ),
      );
    }

    // اگر خطا وجود دارد، دکمه refresh و در صورت داشتن دسترسی، دکمه + نمایش داده می‌شود
    if (_error != null) {
      return Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (canCreate)
            IconButton(
              style: _suffixIconButtonStyle(),
              icon: Icon(Icons.add_circle, color: SemanticColorResolver.info(context)),
              onPressed: widget.enabled ? _showQuickCreateDialog : null,
              tooltip: AppLocalizations.of(context).projSelCreateProject,
              iconSize: 20,
            ),
          IconButton(
            style: _suffixIconButtonStyle(),
            icon: const Icon(Icons.refresh),
            onPressed: _loadProjects,
            tooltip: AppLocalizations.of(context).loanFacilityRetry,
            iconSize: 20,
          ),
        ],
      );
    }

    // در حالت عادی، دکمه + و در صورت خالی بودن لیست، آیکون warning
    if (_projects.isEmpty) {
      return Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (canCreate)
            IconButton(
              style: _suffixIconButtonStyle(),
              icon: Icon(Icons.add_circle, color: SemanticColorResolver.info(context)),
              onPressed: widget.enabled ? _showQuickCreateDialog : null,
              tooltip: AppLocalizations.of(context).projSelCreateProject,
              iconSize: 20,
            ),
          Icon(Icons.warning_amber, color: SemanticColorResolver.warning(context), size: 20),
        ],
      );
    }

    // در حالت عادی، فقط دکمه + (اگر دسترسی داشته باشد)
    if (canCreate) {
      return IconButton(
        style: _suffixIconButtonStyle(),
        icon: Icon(Icons.add_circle, color: SemanticColorResolver.info(context)),
        onPressed: widget.enabled ? _showQuickCreateDialog : null,
        tooltip: AppLocalizations.of(context).projSelCreateProject,
        iconSize: 20,
      );
    }

    // اگر دسترسی نداشته باشد، هیچ آیکونی نمایش داده نمی‌شود
    return const SizedBox.shrink();
  }
}

