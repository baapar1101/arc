import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:flutter/services.dart';
import '../../models/warehouse_model.dart';
import '../../services/warehouse_service.dart';
import '../../utils/snackbar_helper.dart';
import '../../utils/error_extractor.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

class WarehouseFormDialog extends StatefulWidget {
  final int businessId;
  final Warehouse? warehouse; // null برای افزودن، مقدار برای ویرایش
  final VoidCallback? onSuccess;
  final bool _useDialogChrome;

  const WarehouseFormDialog({
    super.key,
    required this.businessId,
    this.warehouse,
    this.onSuccess,
    bool useDialogChrome = true,
  }) : _useDialogChrome = useDialogChrome;

  /// باز کردن فرم به‌صورت ریسپانسیو:
  /// - موبایل: bottom sheet اسکرول‌پذیر
  /// - دسکتاپ/تبلت: دیالوگ وسط با اندازه محدود
  static Future<bool?> show(
    BuildContext context, {
    required int businessId,
    Warehouse? warehouse,
    VoidCallback? onSuccess,
  }) async {
    final width = MediaQuery.of(context).size.width;
    final isMobile = width < 700;

    if (isMobile) {
      return showModalBottomSheet<bool>(
        context: context,
        isScrollControlled: true,
        backgroundColor: Colors.transparent,
        builder: (bottomSheetContext) {
          final bottomInset = MediaQuery.of(bottomSheetContext).viewInsets.bottom;
          return Padding(
            padding: EdgeInsets.only(bottom: bottomInset),
            child: FractionallySizedBox(
              heightFactor: 0.95,
              child: ClipRRect(
                borderRadius: const BorderRadius.vertical(top: Radius.circular(16)),
                child: Material(
                  child: WarehouseFormDialog(
                    businessId: businessId,
                    warehouse: warehouse,
                    onSuccess: onSuccess,
                    useDialogChrome: false,
                  ),
                ),
              ),
            ),
          );
        },
      );
    }

    return showDialog<bool>(
      context: context,
      builder: (_) => WarehouseFormDialog(
        businessId: businessId,
        warehouse: warehouse,
        onSuccess: onSuccess,
      ),
    );
  }

  @override
  State<WarehouseFormDialog> createState() => _WarehouseFormDialogState();
}

class _WarehouseFormDialogState extends State<WarehouseFormDialog> {
  final _formKey = GlobalKey<FormState>();
  final _warehouseService = WarehouseService();
  bool _isLoading = false;
  String? _errorMessage;

  // Code controls
  final _codeController = TextEditingController();
  bool _autoGenerateCode = true;

  // Controllers
  final _nameController = TextEditingController();
  final _descriptionController = TextEditingController();
  final _warehouseKeeperController = TextEditingController();
  final _phoneController = TextEditingController();
  final _addressController = TextEditingController();
  final _postalCodeController = TextEditingController();

  bool _isDefault = false;

  @override
  void initState() {
    super.initState();
    _initializeForm();
  }

  void _initializeForm() {
    if (widget.warehouse != null) {
      final warehouse = widget.warehouse!;
      _codeController.text = warehouse.code;
      _autoGenerateCode = false; // در حالت ویرایش، کد همیشه دستی است
      _nameController.text = warehouse.name;
      _descriptionController.text = warehouse.description ?? '';
      _warehouseKeeperController.text = warehouse.warehouseKeeper ?? '';
      _phoneController.text = warehouse.phone ?? '';
      _addressController.text = warehouse.address ?? '';
      _postalCodeController.text = warehouse.postalCode ?? '';
      _isDefault = warehouse.isDefault;
    }
  }

  @override
  void dispose() {
    _codeController.dispose();
    _nameController.dispose();
    _descriptionController.dispose();
    _warehouseKeeperController.dispose();
    _phoneController.dispose();
    _addressController.dispose();
    _postalCodeController.dispose();
    super.dispose();
  }

  Future<void> _saveWarehouse() async {
    if (!_formKey.currentState!.validate()) return;

    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });

    try {
      final warehouseData = {
        'code': _autoGenerateCode ? null : (_codeController.text.trim().isEmpty ? null : _codeController.text.trim()),
        'name': _nameController.text.trim(),
        'description': _descriptionController.text.trim().isEmpty ? null : _descriptionController.text.trim(),
        'warehouse_keeper': _warehouseKeeperController.text.trim().isEmpty ? null : _warehouseKeeperController.text.trim(),
        'phone': _phoneController.text.trim().isEmpty ? null : _phoneController.text.trim(),
        'address': _addressController.text.trim().isEmpty ? null : _addressController.text.trim(),
        'postal_code': _postalCodeController.text.trim().isEmpty ? null : _postalCodeController.text.trim(),
        'is_default': _isDefault,
      };

      if (widget.warehouse == null) {
        // Create new warehouse
        await _warehouseService.createWarehouse(
          businessId: widget.businessId,
          payload: warehouseData,
        );
      } else {
        // Update existing warehouse
        await _warehouseService.updateWarehouse(
          businessId: widget.businessId,
          warehouseId: widget.warehouse!.id!,
          payload: warehouseData,
        );
      }

      if (mounted) {
        final msg = widget.warehouse == null ? AppLocalizations.of(context).whFrmTheWarehouseWasCreated : AppLocalizations.of(context).whFrmTheWarehouseWasUpdated;
        // SnackBarHelper با navigatorKey/overlay کار می‌کند و روی دیالوگ/باتم‌شیت هم نمایش داده می‌شود.
        SnackBarHelper.showSuccess(context, message: msg);
        Navigator.of(context).pop(true);
        widget.onSuccess?.call();
      }
    } catch (e) {
      if (mounted) {
        final errorStr = e.toString();
        if (errorStr.contains('DUPLICATE_WAREHOUSE_CODE') || errorStr.contains(AppLocalizations.of(context).whFrmDuplicate)) {
          setState(() {
            _errorMessage = AppLocalizations.of(context).whFrmThatWarehouseCodeIsAlreadyUsed;
          });
        } else {
          setState(() {
            _errorMessage = AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.userMessage(e)}');
          });
        }
        SnackBarHelper.showError(context, message: AppLocalizations.of(context).docDlgErrorP0('${ErrorExtractor.forContext(e, context)}'));
      }
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isEditing = widget.warehouse != null;
    final media = MediaQuery.of(context);
    final screenWidth = media.size.width;
    final screenHeight = media.size.height;
    final isDesktop = screenWidth > 900;
    final isCompact = screenWidth < 700;
    
    return PopScope(
      canPop: !_isLoading,
      child: widget._useDialogChrome
          ? Dialog(
              insetPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 24),
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(isDesktop ? 16 : 12),
              ),
              child: ConstrainedBox(
                constraints: BoxConstraints(
                  // در دسکتاپ/تبلت: دیالوگ وسط با اندازه محدود
                  maxWidth: isDesktop ? 760 : 680,
                  maxHeight: isCompact ? screenHeight * 0.92 : screenHeight * 0.9,
                ),
                child: _buildContent(theme: theme, isEditing: isEditing, isDesktop: isDesktop),
              ),
            )
          : SafeArea(
              child: _buildContent(theme: theme, isEditing: isEditing, isDesktop: isDesktop),
            ),
    );
  }

  Widget _buildContent({
    required ThemeData theme,
    required bool isEditing,
    required bool isDesktop,
  }) {
    return Column(
      mainAxisSize: MainAxisSize.max,
      children: [
        // Header
        Container(
          padding: const EdgeInsets.all(24),
          decoration: BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: [
                theme.colorScheme.primary,
                theme.colorScheme.primary.withValues(alpha: 0.8),
              ],
            ),
            borderRadius: widget._useDialogChrome
                ? BorderRadius.vertical(top: Radius.circular(isDesktop ? 16 : 12))
                : BorderRadius.zero,
          ),
          child: Row(
            children: [
              Icon(
                isEditing ? Icons.edit : Icons.add,
                color: theme.colorScheme.onPrimary,
                size: 28,
              ),
              SizedBox(width: 12),
              Expanded(
                child: Text(
                  isEditing ? AppLocalizations.of(context).whFrmEditWarehouse : AppLocalizations.of(context).addWarehouse,
                  style: theme.textTheme.headlineSmall?.copyWith(
                    color: theme.colorScheme.onPrimary,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
              IconButton(
                onPressed: _isLoading ? null : () => Navigator.of(context).pop(),
                icon: Icon(Icons.close),
                color: theme.colorScheme.onPrimary,
              ),
            ],
          ),
        ),

        // Form
        Expanded(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: Form(
              key: _formKey,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  // کد انبار با سویچ تولید خودکار/دستی
                  _buildCodeSection(theme, isDesktop),
                  const SizedBox(height: 20),

                  // اطلاعات پایه
                  _buildBasicInfoSection(theme, isDesktop),
                  const SizedBox(height: 20),

                  // اطلاعات تماس
                  _buildContactInfoSection(theme, isDesktop),
                  const SizedBox(height: 20),

                  // تنظیمات
                  _buildSettingsSection(theme, isDesktop),

                  if (_errorMessage != null) ...[
                    const SizedBox(height: 16),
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
          ),
        ),

        // Footer (دکمه‌ها)
        Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: theme.colorScheme.surfaceVariant.withValues(alpha: 0.3),
          ),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.end,
            children: [
              TextButton(
                onPressed: _isLoading ? null : () => Navigator.of(context).pop(),
                child: Text(AppLocalizations.of(context).cancel),
              ),
              const SizedBox(width: 12),
              FilledButton(
                onPressed: _isLoading ? null : _saveWarehouse,
                child: _isLoading
                    ? const SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : Text(AppLocalizations.of(context).save),
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _buildCodeSection(ThemeData theme, bool isDesktop) {
    if (isDesktop) {
      return Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            flex: 2,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  AppLocalizations.of(context).warehouseCode,
                  style: theme.textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 12),
                SwitchListTile(
                  value: _autoGenerateCode,
                  onChanged: widget.warehouse != null
                      ? null
                      : (value) {
                          setState(() {
                            _autoGenerateCode = value;
                            if (value) {
                              _codeController.clear();
                            }
                          });
                        },
                  title: Text(AppLocalizations.of(context).whFrmGenerateCodeAutomatically),
                  subtitle: Text(AppLocalizations.of(context).crmActTheCodeIsGeneratedAutomatically),
                  contentPadding: EdgeInsets.zero,
                ),
              ],
            ),
          ),
          const SizedBox(width: 16),
          Expanded(
            flex: 3,
            child: TextFormField(
              controller: _codeController,
              enabled: !_autoGenerateCode || widget.warehouse != null,
              decoration: InputDecoration(
                labelText: AppLocalizations.of(context).code,
                hintText: _autoGenerateCode ? AppLocalizations.of(context).crmActTheCodeIsGeneratedAutomatically : AppLocalizations.of(context).whFrmEnterTheWarehouseCode,
                prefixIcon: const Icon(Icons.qr_code),
                border: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(12),
                ),
                filled: _autoGenerateCode,
                fillColor: theme.colorScheme.surfaceVariant.withValues(alpha: 0.3),
              ),
              keyboardType: TextInputType.number,
              inputFormatters: [
                FilteringTextInputFormatter.digitsOnly,
              ],
              validator: (value) {
                if (!_autoGenerateCode && (value == null || value.trim().isEmpty)) {
                  return AppLocalizations.of(context).whFrmPleaseEnterTheWarehouseCode;
                }
                return null;
              },
            ),
          ),
        ],
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          AppLocalizations.of(context).warehouseCode,
          style: theme.textTheme.titleMedium?.copyWith(
            fontWeight: FontWeight.bold,
          ),
        ),
        const SizedBox(height: 12),
        // سویچ تولید خودکار/دستی
        Row(
          children: [
            Expanded(
              child: SwitchListTile(
                value: _autoGenerateCode,
                onChanged: widget.warehouse != null
                    ? null // در حالت ویرایش غیرفعال
                    : (value) {
                        setState(() {
                          _autoGenerateCode = value;
                          if (value) {
                            _codeController.clear();
                          }
                        });
                      },
                title: Text(AppLocalizations.of(context).whFrmGenerateCodeAutomatically),
                subtitle: Text(AppLocalizations.of(context).crmActTheCodeIsGeneratedAutomatically),
                contentPadding: EdgeInsets.zero,
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        // فیلد کد
        TextFormField(
          controller: _codeController,
          enabled: !_autoGenerateCode || widget.warehouse != null,
          decoration: InputDecoration(
            labelText: AppLocalizations.of(context).code,
            hintText: _autoGenerateCode ? AppLocalizations.of(context).crmActTheCodeIsGeneratedAutomatically : AppLocalizations.of(context).whFrmEnterTheWarehouseCode,
            prefixIcon: const Icon(Icons.qr_code),
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
            ),
            filled: _autoGenerateCode,
            fillColor: theme.colorScheme.surfaceVariant.withValues(alpha: 0.3),
          ),
          keyboardType: TextInputType.number,
          inputFormatters: [
            FilteringTextInputFormatter.digitsOnly,
          ],
          validator: (value) {
            if (!_autoGenerateCode && (value == null || value.trim().isEmpty)) {
              return AppLocalizations.of(context).whFrmPleaseEnterTheWarehouseCode;
            }
            return null;
          },
        ),
      ],
    );
  }

  Widget _buildBasicInfoSection(ThemeData theme, bool isDesktop) {
    if (isDesktop) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            AppLocalizations.of(context).adminStorageFormSectionBasic,
            style: theme.textTheme.titleMedium?.copyWith(
              fontWeight: FontWeight.bold,
            ),
          ),
          const SizedBox(height: 12),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: TextFormField(
                  controller: _nameController,
                  decoration: InputDecoration(
                    labelText: AppLocalizations.of(context).whFrmWarehouseName,
                    prefixIcon: const Icon(Icons.warehouse),
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12),
                    ),
                  ),
                  validator: (value) {
                    if (value == null || value.trim().isEmpty) {
                      return AppLocalizations.of(context).whFrmPleaseEnterTheWarehouseName;
                    }
                    return null;
                  },
                ),
              ),
              const SizedBox(width: 16),
              Expanded(
                child: TextFormField(
                  controller: _descriptionController,
                  decoration: InputDecoration(
                    labelText: AppLocalizations.of(context).reportTemplateFieldDescription,
                    prefixIcon: const Icon(Icons.description),
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12),
                    ),
                  ),
                  maxLines: 3,
                ),
              ),
            ],
          ),
        ],
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          AppLocalizations.of(context).adminStorageFormSectionBasic,
          style: theme.textTheme.titleMedium?.copyWith(
            fontWeight: FontWeight.bold,
          ),
        ),
        const SizedBox(height: 12),
        TextFormField(
          controller: _nameController,
          decoration: InputDecoration(
            labelText: AppLocalizations.of(context).whFrmWarehouseName,
            prefixIcon: const Icon(Icons.warehouse),
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
            ),
          ),
          validator: (value) {
            if (value == null || value.trim().isEmpty) {
              return AppLocalizations.of(context).whFrmPleaseEnterTheWarehouseName;
            }
            return null;
          },
        ),
        const SizedBox(height: 16),
        TextFormField(
          controller: _descriptionController,
          decoration: InputDecoration(
            labelText: AppLocalizations.of(context).reportTemplateFieldDescription,
            prefixIcon: const Icon(Icons.description),
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
            ),
          ),
          maxLines: 3,
        ),
      ],
    );
  }

  Widget _buildContactInfoSection(ThemeData theme, bool isDesktop) {
    if (isDesktop) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            AppLocalizations.of(context).businessContactInfo,
            style: theme.textTheme.titleMedium?.copyWith(
              fontWeight: FontWeight.bold,
            ),
          ),
          const SizedBox(height: 12),
          // ردیف اول: انباردار و تلفن
          Row(
            children: [
              Expanded(
                child: TextFormField(
                  controller: _warehouseKeeperController,
                  decoration: InputDecoration(
                    labelText: AppLocalizations.of(context).whFrmWarehouseKeeper,
                    prefixIcon: const Icon(Icons.person),
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12),
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 16),
              Expanded(
                child: TextFormField(
                  controller: _phoneController,
                  decoration: InputDecoration(
                    labelText: AppLocalizations.of(context).userPhone,
                    prefixIcon: const Icon(Icons.phone),
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12),
                    ),
                  ),
                  keyboardType: TextInputType.phone,
                  inputFormatters: [
                    FilteringTextInputFormatter.digitsOnly,
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          // ردیف دوم: آدرس و کد پستی
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                flex: 2,
                child: TextFormField(
                  controller: _addressController,
                  decoration: InputDecoration(
                    labelText: AppLocalizations.of(context).address,
                    prefixIcon: const Icon(Icons.location_on),
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12),
                    ),
                  ),
                  maxLines: 3,
                ),
              ),
              const SizedBox(width: 16),
              Expanded(
                child: TextFormField(
                  controller: _postalCodeController,
                  decoration: InputDecoration(
                    labelText: AppLocalizations.of(context).postalCode,
                    prefixIcon: const Icon(Icons.markunread_mailbox),
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12),
                    ),
                  ),
                  keyboardType: TextInputType.number,
                  inputFormatters: [
                    FilteringTextInputFormatter.digitsOnly,
                    LengthLimitingTextInputFormatter(10),
                  ],
                ),
              ),
            ],
          ),
        ],
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          AppLocalizations.of(context).businessContactInfo,
          style: theme.textTheme.titleMedium?.copyWith(
            fontWeight: FontWeight.bold,
          ),
        ),
        const SizedBox(height: 12),
        TextFormField(
          controller: _warehouseKeeperController,
          decoration: InputDecoration(
            labelText: AppLocalizations.of(context).whFrmWarehouseKeeper,
            prefixIcon: const Icon(Icons.person),
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
            ),
          ),
        ),
        const SizedBox(height: 16),
        TextFormField(
          controller: _phoneController,
          decoration: InputDecoration(
            labelText: AppLocalizations.of(context).userPhone,
            prefixIcon: const Icon(Icons.phone),
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
            ),
          ),
          keyboardType: TextInputType.phone,
          inputFormatters: [
            FilteringTextInputFormatter.digitsOnly,
          ],
        ),
        const SizedBox(height: 16),
        TextFormField(
          controller: _addressController,
          decoration: InputDecoration(
            labelText: AppLocalizations.of(context).address,
            prefixIcon: const Icon(Icons.location_on),
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
            ),
          ),
          maxLines: 3,
        ),
        const SizedBox(height: 16),
        TextFormField(
          controller: _postalCodeController,
          decoration: InputDecoration(
            labelText: AppLocalizations.of(context).postalCode,
            prefixIcon: const Icon(Icons.markunread_mailbox),
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
            ),
          ),
          keyboardType: TextInputType.number,
          inputFormatters: [
            FilteringTextInputFormatter.digitsOnly,
            LengthLimitingTextInputFormatter(10),
          ],
        ),
      ],
    );
  }

  Widget _buildSettingsSection(ThemeData theme, bool isDesktop) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          AppLocalizations.of(context).settings,
          style: theme.textTheme.titleMedium?.copyWith(
            fontWeight: FontWeight.bold,
          ),
        ),
        const SizedBox(height: 12),
        Card(
          elevation: 0,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(12),
            side: BorderSide(color: theme.colorScheme.outline.withValues(alpha: 0.2)),
          ),
          child: CheckboxListTile(
            value: _isDefault,
            onChanged: (value) {
              setState(() {
                _isDefault = value ?? false;
              });
            },
            title: Text(AppLocalizations.of(context).prInvDefaultWarehouse),
            subtitle: Text(AppLocalizations.of(context).whFrmThisWarehouseWillBeTheDefault),
            controlAffinity: ListTileControlAffinity.leading,
          ),
        ),
      ],
    );
  }
}

