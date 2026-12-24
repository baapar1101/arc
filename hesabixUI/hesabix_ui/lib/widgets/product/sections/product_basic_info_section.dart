import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import '../../category/category_picker_field.dart';
import '../../../models/product_form_data.dart';
import '../../../models/product_measurement.dart';
import '../../../utils/number_normalizer.dart';
import '../../../utils/product_form_validator.dart';
import '../../../controllers/product_form_controller.dart';
import '../../../core/auth_store.dart';
import '../../../utils/responsive_helper.dart';
import '../product_variant_inventory_section.dart';
import '../product_media_editor.dart';
import '../../quick_sales/quick_sales_personal_pin_toggle.dart';


class ProductBasicInfoSection extends StatefulWidget {
  final int businessId;
  final ProductFormData formData;
  final ValueChanged<ProductFormData> onChanged;
  final List<Map<String, dynamic>> categories;
  final List<Map<String, dynamic>> attributes;
  final ProductFormController? controller;
  final AuthStore? authStore;
  final int? productId;
  
  const ProductBasicInfoSection({
    super.key,
    required this.businessId,
    required this.formData,
    required this.onChanged,
    required this.categories,
    required this.attributes,
    this.controller,
    this.authStore,
    this.productId,
  });

  @override
  State<ProductBasicInfoSection> createState() => _ProductBasicInfoSectionState();
}

class _ProductBasicInfoSectionState extends State<ProductBasicInfoSection> {
  late final TextEditingController _codeController;

  @override
  void initState() {
    super.initState();
    _codeController = TextEditingController(
      text: widget.formData.autoGenerateCode ? '' : (widget.formData.code ?? ''),
    );
  }

  @override
  void dispose() {
    _codeController.dispose();
    super.dispose();
  }

  @override
  void didUpdateWidget(ProductBasicInfoSection oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.formData.autoGenerateCode) {
      if (_codeController.text.isNotEmpty) {
        _codeController.clear();
      }
      return;
    }
    final next = widget.formData.code ?? '';
    if (next != _codeController.text) {
      _codeController.value = TextEditingValue(
        text: next,
        selection: TextSelection.collapsed(offset: next.length),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final isMobile = ResponsiveHelper.isMobile(context);
    final isDesktop = ResponsiveHelper.isDesktop(context);
    final spacing = ResponsiveHelper.getGridSpacing(context);
    
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (isDesktop) ...[
          // دو ستون برای صفحه‌های بزرگ
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(
                  children: [
                    _buildItemTypeSelector(context),
                    SizedBox(height: spacing),
                    _buildProductCodeBlock(context, spacing),
                    SizedBox(height: spacing),
                    
                    TextFormField(
                      initialValue: widget.formData.name,
                      decoration: InputDecoration(labelText: t.title),
                      validator: (value) => ProductFormValidator.validateName(value, t),
                      onChanged: (value) => _updateFormData(widget.formData.copyWith(name: value)),
                    ),
                    SizedBox(height: spacing),
                    _buildUnitsSection(context),
                  ],
                ),
              ),
              SizedBox(width: spacing),
              Expanded(
                child: Column(
                  children: [
                    _buildImagePicker(context),
                    SizedBox(height: spacing),
                    TextFormField(
                      initialValue: widget.formData.description,
                      decoration: InputDecoration(labelText: t.description),
                      onChanged: (value) => _updateFormData(widget.formData.copyWith(description: value.trim().isEmpty ? null : value)),
                      maxLines: 4,
                    ),
                    SizedBox(height: spacing),
                    TextFormField(
                      initialValue: widget.formData.generalBarcodes ?? '',
                      decoration: InputDecoration(
                        labelText: t.productGeneralBarcodes,
                        helperText: t.productGeneralBarcodesHint,
                      ),
                      minLines: 1,
                      maxLines: 3,
                      onChanged: (value) => _updateFormData(
                        widget.formData.copyWith(
                          generalBarcodes: value.trim().isEmpty ? null : value,
                        ),
                      ),
                    ),
                    SizedBox(height: spacing),
                    
                    CategoryPickerField(
                      businessId: widget.businessId,
                      categoriesTree: widget.categories,
                      initialValue: widget.formData.categoryId,
                      label: t.categories,
                      authStore: widget.authStore,
                      onChanged: (value) => _updateFormData(widget.formData.copyWith(categoryId: value)),
                      onCategoriesUpdated: (updatedCategories) {
                        widget.controller?.refreshCategories();
                      },
                    ),
                  ],
                ),
              ),
            ],
          ),
        ] else ...[
          // یک ستون برای موبایل و تبلت
          _buildItemTypeSelector(context),
          SizedBox(height: spacing),
          _buildProductCodeBlock(context, spacing),
          SizedBox(height: spacing),
          
          TextFormField(
            initialValue: widget.formData.name,
            decoration: InputDecoration(labelText: t.title),
            validator: (value) => ProductFormValidator.validateName(value, t),
            onChanged: (value) => _updateFormData(widget.formData.copyWith(name: value)),
          ),
          SizedBox(height: spacing),
          
          _buildImagePicker(context),
          SizedBox(height: spacing),
          
          TextFormField(
            initialValue: widget.formData.description,
            decoration: InputDecoration(labelText: t.description),
            onChanged: (value) => _updateFormData(widget.formData.copyWith(description: value.trim().isEmpty ? null : value)),
            maxLines: 3,
          ),
          SizedBox(height: spacing),

          TextFormField(
            initialValue: widget.formData.generalBarcodes ?? '',
            decoration: InputDecoration(
              labelText: t.productGeneralBarcodes,
              helperText: t.productGeneralBarcodesHint,
            ),
            minLines: 1,
            maxLines: 3,
            onChanged: (value) => _updateFormData(
              widget.formData.copyWith(
                generalBarcodes: value.trim().isEmpty ? null : value,
              ),
            ),
          ),
          SizedBox(height: spacing),
          
          CategoryPickerField(
            businessId: widget.businessId,
            categoriesTree: widget.categories,
            initialValue: widget.formData.categoryId,
            label: t.categories,
            authStore: widget.authStore,
            onChanged: (value) => _updateFormData(widget.formData.copyWith(categoryId: value)),
            onCategoriesUpdated: (updatedCategories) {
              widget.controller?.refreshCategories();
            },
          ),
          SizedBox(height: spacing),
          _buildUnitsSection(context),
        ],
        if (widget.formData.itemType == appL10n().product && widget.controller != null) ...[
          SizedBox(height: spacing * 2),
          Text(appL10n().prodPgPhysicalSpecifications, style: Theme.of(context).textTheme.titleSmall),
          SizedBox(height: spacing),
          _buildMeasurements(widget.controller!, spacing),
        ],
        if (widget.productId != null) ...[
          SizedBox(height: spacing),
          QuickSalesPersonalPinToggle(
            businessId: widget.businessId,
            productId: widget.productId!,
            authStore: widget.authStore,
          ),
        ],
        
        if (widget.attributes.isNotEmpty) ...[
          SizedBox(height: spacing * 2),
          Text(t.productAttributes, style: Theme.of(context).textTheme.titleSmall),
          SizedBox(height: spacing),
          Wrap(
            spacing: spacing,
            runSpacing: spacing,
            children: widget.attributes.map((attr) {
              final id = (attr['id'] as num).toInt();
              final title = (attr['title'] ?? appL10n().prodBasAttributeP0('${attr['id']}')).toString();
              final selected = widget.formData.selectedAttributeIds.contains(id);
              return FilterChip(
                label: Text(title),
                selected: selected,
                onSelected: (value) {
                  final newIds = Set<int>.from(widget.formData.selectedAttributeIds);
                  final dimIds = Set<int>.from(widget.formData.inventoryDimensionAttributeIds);
                  if (value) {
                    newIds.add(id);
                  } else {
                    newIds.remove(id);
                    dimIds.remove(id);
                  }
                  _updateFormData(widget.formData.copyWith(
                    selectedAttributeIds: newIds,
                    inventoryDimensionAttributeIds: dimIds,
                  ));
                },
              );
            }).toList(),
          ),
          ProductVariantInventorySection(
            businessId: widget.businessId,
            productId: widget.productId,
            formData: widget.formData,
            attributes: widget.attributes,
            onChanged: widget.onChanged,
            warehouses: widget.controller?.warehouses ?? const [],
          ),
        ],
      ],
    );
  }

  void _updateFormData(ProductFormData newData) {
    widget.onChanged(newData);
  }

  Widget _buildMeasurements(ProductFormController controller, double spacing) {
    if (controller.measurementUnit(ProductMeasurement.length) == null) {
      return Text(appL10n().prodBasProductUnitsWereNotLoadedReopen);
    }
    return LayoutBuilder(
      builder: (context, constraints) {
        final columns = constraints.maxWidth >= 520 ? 2 : 1;
        final width = (constraints.maxWidth - (columns - 1) * spacing) / columns;
        return Wrap(
          spacing: spacing,
          runSpacing: spacing,
          children: [
            for (final field in ProductMeasurement.values)
              SizedBox(
                width: width,
                child: _measurementField(controller, field),
              ),
          ],
        );
      },
    );
  }

  Widget _measurementField(
    ProductFormController controller,
    ProductMeasurement field,
  ) {
    final unit = controller.measurementUnit(field)!;
    return TextFormField(
      key: ValueKey(field.apiKey),
      initialValue: controller.measurementInput(field),
      decoration: InputDecoration(
        labelText: '${field.localizedLabel(appL10n())} (${unit.localizedLabel(appL10n())})',
        helperText: controller.isMeasurementApproximate(field)
            ? appL10n().prodBasApproximateDisplay
            : null,
      ),
      textDirection: TextDirection.ltr,
      keyboardType: const TextInputType.numberWithOptions(decimal: true),
      inputFormatters: const [EnglishDigitsFormatter()],
      onChanged: (value) => controller.updateMeasurement(field, value),
      validator: (value) => controller.measurementError(field, value ?? ''),
    );
  }

  Widget _buildProductCodeBlock(BuildContext context, double spacing) {
    final t = appL10n();
    final editing = widget.controller?.isEditingProduct == true;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (!editing) ...[
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            value: widget.formData.autoGenerateCode,
            onChanged: (v) {
              if (v) {
                _updateFormData(widget.formData.copyWith(
                  autoGenerateCode: true,
                  code: null,
                ));
              } else {
                _updateFormData(widget.formData.copyWith(autoGenerateCode: false));
              }
            },
            title: Text(appL10n().whFrmGenerateCodeAutomatically),
            subtitle: Text(appL10n().prodBasTheProductCodeIsGeneratedUniquely),
          ),
          SizedBox(height: spacing),
        ],
        TextFormField(
          controller: _codeController,
          enabled: !widget.formData.autoGenerateCode,
          decoration: InputDecoration(
            labelText: appL10n().prodBasP0Optional('${t.code}'),
            hintText: widget.formData.autoGenerateCode ? appL10n().prodBasTheCodeIsGeneratedAutomaticallyAfter : null,
            filled: widget.formData.autoGenerateCode,
          ),
          validator: (value) {
            if (widget.formData.autoGenerateCode) return null;
            return ProductFormValidator.validateCode(value, t);
          },
          onChanged: (value) {
            if (widget.formData.autoGenerateCode) return;
            final trimmed = value.trim();
            _updateFormData(widget.formData.copyWith(
              code: trimmed.isEmpty ? null : trimmed,
            ));
          },
        ),
      ],
    );
  }

  Widget _buildUnitsSection(BuildContext context) {
    final t = appL10n();
    final isMobile = ResponsiveHelper.isMobile(context);
    final spacing = ResponsiveHelper.getGridSpacing(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(t.unitsTitle, style: Theme.of(context).textTheme.titleSmall),
        SizedBox(height: spacing),
        if (isMobile)
          Column(
            children: [
              TextFormField(
                initialValue: widget.formData.mainUnit ?? '',
                decoration: InputDecoration(labelText: t.mainUnit),
                validator: (v) => (v == null || v.trim().isEmpty) ? t.required : null,
                onChanged: (text) {
                  _updateFormData(widget.formData.copyWith(
                    mainUnit: text.trim().isEmpty ? null : text.trim(),
                  ));
                },
              ),
              SizedBox(height: spacing),
              TextFormField(
                initialValue: widget.formData.secondaryUnit ?? '',
                decoration: InputDecoration(labelText: t.secondaryUnit),
                onChanged: (text) {
                  _updateFormData(widget.formData.copyWith(
                    secondaryUnit: text.trim().isEmpty ? null : text.trim(),
                  ));
                },
              ),
              SizedBox(height: spacing),
              TextFormField(
                initialValue: widget.formData.unitConversionFactor.toString(),
                decoration: InputDecoration(
                  labelText: t.unitConversionFactor,
                  helperText: appL10n().prodBas1MainUnitFactorXSubunit,
                ),
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                inputFormatters: [
                  const EnglishDigitsFormatter(),
                  FilteringTextInputFormatter.allow(RegExp(r'[0-9\.]')),
                ],
                validator: (value) {
                  final hasSecondary = widget.formData.secondaryUnit?.trim().isNotEmpty == true;
                  if (hasSecondary && (value == null || value.trim().isEmpty)) {
                    return t.required;
                  }
                  return ProductFormValidator.validateConversionFactor(value, t);
                },
                onChanged: (value) => _updateFormData(widget.formData.copyWith(unitConversionFactor: num.tryParse(value))),
              ),
            ],
          )
        else
          Row(
            children: [
              Expanded(
                child: TextFormField(
                  initialValue: widget.formData.mainUnit ?? '',
                  decoration: InputDecoration(labelText: t.mainUnit),
                  validator: (v) => (v == null || v.trim().isEmpty) ? t.required : null,
                  onChanged: (text) {
                    _updateFormData(widget.formData.copyWith(
                      mainUnit: text.trim().isEmpty ? null : text.trim(),
                    ));
                  },
                ),
              ),
              SizedBox(width: spacing),
              Expanded(
                child: TextFormField(
                  initialValue: widget.formData.secondaryUnit ?? '',
                  decoration: InputDecoration(labelText: t.secondaryUnit),
                  onChanged: (text) {
                    _updateFormData(widget.formData.copyWith(
                      secondaryUnit: text.trim().isEmpty ? null : text.trim(),
                    ));
                  },
                ),
              ),
              SizedBox(width: spacing),
              Expanded(
                child: TextFormField(
                  initialValue: widget.formData.unitConversionFactor.toString(),
                  decoration: InputDecoration(
                    labelText: t.unitConversionFactor,
                    helperText: appL10n().prodBas1MainUnitFactorXSubunit,
                  ),
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  inputFormatters: [
                    const EnglishDigitsFormatter(),
                    FilteringTextInputFormatter.allow(RegExp(r'[0-9\.]')),
                  ],
                  validator: (value) {
                    final hasSecondary = widget.formData.secondaryUnit?.trim().isNotEmpty == true;
                    if (hasSecondary && (value == null || value.trim().isEmpty)) {
                      return t.required;
                    }
                    return ProductFormValidator.validateConversionFactor(value, t);
                  },
                  onChanged: (value) => _updateFormData(widget.formData.copyWith(unitConversionFactor: num.tryParse(value))),
                ),
              ),
            ],
          ),
      ],
    );
  }


  Widget _buildItemTypeSelector(BuildContext context) {
    final t = appL10n();
    final isMobile = ResponsiveHelper.isMobile(context);
    final spacing = ResponsiveHelper.getGridSpacing(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          t.itemType,
          style: Theme.of(context).textTheme.titleSmall?.copyWith(
            fontWeight: FontWeight.w600,
          ),
        ),
        SizedBox(height: spacing),
        Row(
          children: [
            Expanded(
              child: _buildItemTypeCard(
                context: context,
                title: t.product,
                subtitle: t.productPhysicalDesc,
                icon: Icons.inventory_2_outlined,
                value: appL10n().product,
                isSelected: widget.formData.itemType == appL10n().product,
              ),
            ),
            SizedBox(width: spacing),
            Expanded(
              child: _buildItemTypeCard(
                context: context,
                title: t.services,
                subtitle: t.serviceDesc,
                icon: Icons.handyman_outlined,
                value: appL10n().serviceType,
                isSelected: widget.formData.itemType == appL10n().serviceType,
              ),
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildItemTypeCard({
    required BuildContext context,
    required String title,
    required String subtitle,
    required IconData icon,
    required String value,
    required bool isSelected,
  }) {
    return InkWell(
      onTap: () {
        // اگر نوع کالا به "خدمت" تغییر کرد، کنترل موجودی را غیرفعال کن
        final newData = widget.formData.copyWith(
          itemType: value,
          trackInventory: value == appL10n().serviceType ? false : widget.formData.trackInventory,
          defaultWarehouseId: value == appL10n().serviceType ? null : widget.formData.defaultWarehouseId,
        );
        _updateFormData(newData);
      },
      borderRadius: BorderRadius.circular(12),
      child: Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(12),
          border: Border.all(
            color: isSelected 
                ? Theme.of(context).primaryColor 
                : Theme.of(context).dividerColor,
            width: isSelected ? 2 : 1,
          ),
          color: isSelected 
              ? Theme.of(context).primaryColor.withValues(alpha: 0.05)
              : Theme.of(context).cardColor,
        ),
        child: Column(
          children: [
            Icon(
              icon,
              size: 32,
              color: isSelected 
                  ? Theme.of(context).primaryColor 
                  : Theme.of(context).iconTheme.color,
            ),
            const SizedBox(height: 8),
            Text(
              title,
              style: Theme.of(context).textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.w600,
                color: isSelected 
                    ? Theme.of(context).primaryColor 
                    : null,
              ),
            ),
            const SizedBox(height: 4),
            Text(
              subtitle,
              style: Theme.of(context).textTheme.bodySmall?.copyWith(
                color: Theme.of(context).textTheme.bodySmall?.color?.withValues(alpha: 0.7),
              ),
              textAlign: TextAlign.center,
            ),
          ],
        ),
      ),
    );
  }
  
  Widget _buildImagePicker(BuildContext context) {
    return ProductMediaEditor(
      businessId: widget.businessId,
      items: widget.formData.productMedia,
      onChanged: (items) {
        final primary = items.where((e) => e.isPrimary).map((e) => e.fileId).firstOrNull;
        _updateFormData(widget.formData.copyWith(
          productMedia: items,
          imageFileId: primary,
          imageUrl: primary == null
              ? null
              : '/api/v1/business/${widget.businessId}/storage/files/$primary/download',
        ));
      },
    );
  }

}
