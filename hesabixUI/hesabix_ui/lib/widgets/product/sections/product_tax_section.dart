import 'package:hesabix_ui/theme/glass.dart';
import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import '../../../models/product_form_data.dart';
import '../../../services/tax_product_code_service.dart';
import '../../../utils/number_normalizer.dart';
import '../../../utils/product_form_validator.dart';
import '../tax_code_search_sheet.dart';
import '../../../utils/responsive_helper.dart';

class ProductTaxSection extends StatefulWidget {
  final ProductFormData formData;
  final ValueChanged<ProductFormData> onChanged;
  final List<Map<String, dynamic>> taxTypes;
  final List<Map<String, dynamic>> taxUnits;

  const ProductTaxSection({
    super.key,
    required this.formData,
    required this.onChanged,
    required this.taxTypes,
    required this.taxUnits,
  });

  @override
  State<ProductTaxSection> createState() => _ProductTaxSectionState();
}

class _ProductTaxSectionState extends State<ProductTaxSection> {
  late final TextEditingController _taxCodeController;
  final TaxProductCodeService _taxCodeService = TaxProductCodeService();
  Timer? _taxCodeDebounce;
  String? _taxCodeDescription;
  bool _isFetchingTaxCode = false;

  @override
  void initState() {
    super.initState();
    _taxCodeController = TextEditingController(text: widget.formData.taxCode ?? '');
    if ((widget.formData.taxCode ?? '').isNotEmpty) {
      _fetchTaxCodeDescription(widget.formData.taxCode!);
    }
  }

  @override
  void didUpdateWidget(covariant ProductTaxSection oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.formData.taxCode != oldWidget.formData.taxCode) {
      _taxCodeController.text = widget.formData.taxCode ?? '';
      if ((widget.formData.taxCode ?? '').isNotEmpty) {
        _fetchTaxCodeDescription(widget.formData.taxCode!);
      } else {
        setState(() {
          _taxCodeDescription = null;
        });
      }
    }
  }

  @override
  void dispose() {
    _taxCodeDebounce?.cancel();
    _taxCodeController.dispose();
    super.dispose();
  }

  Future<void> _fetchTaxCodeDescription(String code) async {
    setState(() {
      _isFetchingTaxCode = true;
    });
    try {
      final info = await _taxCodeService.getTaxCodeByCode(code);
      if (!mounted) return;
      setState(() {
        _taxCodeDescription = info?['description']?.toString();
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _taxCodeDescription = null;
      });
    } finally {
      if (mounted) {
        setState(() {
          _isFetchingTaxCode = false;
        });
      }
    }
  }

  Future<void> _openTaxCodeSearch({bool clearSelection = false}) async {
    if (clearSelection) {
      _taxCodeController.clear();
      widget.onChanged(widget.formData.copyWith(taxCode: null));
      setState(() {
        _taxCodeDescription = null;
      });
      return;
    }

    final selected = await showGlassModalBottomSheet<Map<String, dynamic>>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => TaxCodeSearchSheet(service: _taxCodeService),
    );
    if (selected != null && mounted) {
      final code = selected['code']?.toString();
      if (code != null && code.isNotEmpty) {
        _taxCodeController.text = code;
        widget.onChanged(widget.formData.copyWith(taxCode: code));
        setState(() {
          _taxCodeDescription = selected['description']?.toString();
        });
      }
    }
  }

  String? _buildTaxCodeHelperText() {
    if (_isFetchingTaxCode) {
      return appL10n().productTaxLoadingCodeDetails;
    }
    if (_taxCodeDescription != null && _taxCodeDescription!.isNotEmpty) {
      return _taxCodeDescription;
    }
    if (widget.formData.taxCode?.isNotEmpty == true) {
      return appL10n().productTaxTheEnteredCodeWillBeSaved;
    }
    return appL10n().productTaxUseSearchForAMorePrecise;
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(t.taxTitle, style: Theme.of(context).textTheme.titleSmall),
        const SizedBox(height: 16),
        _buildTaxCodeTypeUnitRow(context),
        const SizedBox(height: 24),
        _buildSalesTaxSection(context),
        const SizedBox(height: 24),
        _buildPurchaseTaxSection(context),
      ],
    );
  }

  Widget _buildTaxCodeTypeUnitRow(BuildContext context) {
    final isMobile = ResponsiveHelper.isMobile(context);
    final spacing = ResponsiveHelper.getGridSpacing(context);
    if (isMobile) {
      return Column(
        children: [
          _buildTaxCodeField(context),
          SizedBox(height: spacing),
          _buildTaxTypeDropdown(context),
          SizedBox(height: spacing),
          _buildTaxUnitDropdown(context),
        ],
      );
    }
    return Row(
      children: [
        Expanded(child: _buildTaxCodeField(context)),
        SizedBox(width: spacing),
        Expanded(child: _buildTaxTypeDropdown(context)),
        SizedBox(width: spacing),
        Expanded(child: _buildTaxUnitDropdown(context)),
      ],
    );
  }

  Widget _buildTaxCodeField(BuildContext context) {
    final t = appL10n();
    final hasSelection = widget.formData.taxCode?.isNotEmpty == true;
    final displayText = hasSelection
        ? '${widget.formData.taxCode}'
        : appL10n().productTaxUseSearchToSelect;

    return GestureDetector(
      onTap: () => _openTaxCodeSearch(),
      child: InputDecorator(
        decoration: InputDecoration(
          labelText: t.taxCode,
          helperText: _buildTaxCodeHelperText(),
          suffixIcon: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (hasSelection)
                IconButton(
                  icon: const Icon(Icons.clear),
                  tooltip: appL10n().productTaxClearSelection,
                  onPressed: () => _openTaxCodeSearch(clearSelection: true),
                ),
              IconButton(
                icon: const Icon(Icons.search),
                tooltip: appL10n().productTaxSearchTaxCode,
                onPressed: () => _openTaxCodeSearch(),
              ),
            ],
          ),
        ),
        child: Row(
          children: [
            Expanded(
              child: Text(
                displayText,
                style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                      color: hasSelection
                          ? Theme.of(context).colorScheme.onSurface
                          : Theme.of(context).hintColor,
                    ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSalesTaxSection(BuildContext context) {
    final t = appL10n();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SwitchListTile(
          value: widget.formData.isSalesTaxable,
          onChanged: (value) => widget.onChanged(widget.formData.copyWith(isSalesTaxable: value)),
          title: Text(t.isSalesTaxable),
        ),
        if (widget.formData.isSalesTaxable) ...[
          const SizedBox(height: 16),
          TextFormField(
            initialValue: widget.formData.salesTaxRate?.toString(),
            decoration: InputDecoration(labelText: t.salesTaxRate),
            keyboardType: TextInputType.number,
            inputFormatters: [
              const EnglishDigitsFormatter(),
              FilteringTextInputFormatter.digitsOnly,
            ],
            validator: (value) => ProductFormValidator.validateTaxRate(value, t, fieldName: t.salesTaxRate),
            onChanged: (value) => widget.onChanged(widget.formData.copyWith(salesTaxRate: num.tryParse(value))),
          ),
        ],
      ],
    );
  }

  Widget _buildPurchaseTaxSection(BuildContext context) {
    final t = appL10n();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SwitchListTile(
          value: widget.formData.isPurchaseTaxable,
          onChanged: (value) => widget.onChanged(widget.formData.copyWith(isPurchaseTaxable: value)),
          title: Text(t.isPurchaseTaxable),
        ),
        if (widget.formData.isPurchaseTaxable) ...[
          const SizedBox(height: 16),
          TextFormField(
            initialValue: widget.formData.purchaseTaxRate?.toString(),
            decoration: InputDecoration(labelText: t.purchaseTaxRate),
            keyboardType: TextInputType.number,
            inputFormatters: [
              const EnglishDigitsFormatter(),
              FilteringTextInputFormatter.digitsOnly,
            ],
            validator: (value) => ProductFormValidator.validateTaxRate(value, t, fieldName: t.purchaseTaxRate),
            onChanged: (value) => widget.onChanged(widget.formData.copyWith(purchaseTaxRate: num.tryParse(value))),
          ),
        ],
      ],
    );
  }

  Widget _buildTaxTypeDropdown(BuildContext context) {
    final t = appL10n();
    final List<Map<String, dynamic>> effectiveTaxTypes = widget.taxTypes.isNotEmpty ? widget.taxTypes : _fallbackTaxTypes();
    return DropdownButtonFormField<int?>(
      value: widget.formData.taxTypeId,
      items: [
        DropdownMenuItem<int?>(
          value: null,
          child: Text(appL10n().productTaxSelectP0('${t.taxType}')),
        ),
        ...effectiveTaxTypes
            .map((taxType) => DropdownMenuItem<int?>(
                  value: (taxType['id'] as num).toInt(),
                  child: Text((taxType['title'] ?? taxType['name'] ?? appL10n().productTaxTypeP0('${taxType['id']}')).toString()),
                )),
      ],
      onChanged: (value) => widget.onChanged(widget.formData.copyWith(taxTypeId: value)),
      decoration: InputDecoration(
        labelText: t.taxType,
        suffixIcon: widget.formData.taxTypeId != null
            ? IconButton(
                icon: const Icon(Icons.close),
                tooltip: appL10n().productTaxClearSelection,
                onPressed: () => widget.onChanged(widget.formData.copyWith(taxTypeId: null)),
              )
            : null,
      ),
    );
  }

  Widget _buildTaxUnitDropdown(BuildContext context) {
    final List<Map<String, dynamic>> effectiveTaxUnits = widget.taxUnits.isNotEmpty ? widget.taxUnits : _fallbackTaxUnits();
    if (effectiveTaxUnits.isNotEmpty) {
      final t = appL10n();
      return DropdownButtonFormField<int?>(
        value: widget.formData.taxUnitId,
        items: [
          DropdownMenuItem<int?>(
            value: null,
            child: Text(appL10n().productTaxSelectP0('${t.taxUnit}')),
          ),
          ...effectiveTaxUnits
              .map((taxUnit) => DropdownMenuItem<int?>(
                    value: (taxUnit['id'] as num).toInt(),
                    child: Text((taxUnit['title'] ?? taxUnit['name'] ?? appL10n().productTaxUnitP0('${taxUnit['id']}')).toString()),
                  )),
        ],
        onChanged: (value) => widget.onChanged(widget.formData.copyWith(taxUnitId: value)),
        decoration: InputDecoration(
          labelText: t.taxUnit,
          suffixIcon: widget.formData.taxUnitId != null
              ? IconButton(
                  icon: const Icon(Icons.close),
                  tooltip: appL10n().productTaxClearSelection,
                  onPressed: () => widget.onChanged(widget.formData.copyWith(taxUnitId: null)),
                )
              : null,
        ),
      );
    } else {
      final t = appL10n();
      return TextFormField(
        initialValue: widget.formData.taxUnitId?.toString(),
        decoration: InputDecoration(labelText: t.taxUnitId),
        keyboardType: TextInputType.number,
        onChanged: (value) => widget.onChanged(widget.formData.copyWith(taxUnitId: int.tryParse(value))),
      );
    }
  }

  List<Map<String, dynamic>> _fallbackTaxTypes() {
    final titles = [
      appL10n().productTax1Medicine,
      appL10n().productTax2Tobacco,
      appL10n().productTax3MobilePhones,
      appL10n().productTax4ElectricalHomeAppliances,
      appL10n().productTax5VehicleSpareParts,
      appL10n().productTax6PetroleumGasAndPetrochemicalProducts,
      appL10n().productTax7GoldIncludingBullionCoinsAnd,
      appL10n().productTax8TextilesAndClothing,
      appL10n().productTax9Toys,
      appL10n().productTax10LivestockPoultryAndRedMeat,
      appL10n().productTax11BasicAgriculturalProducts,
      appL10n().productTax12OtherGoods,
    ];
    return List.generate(titles.length, (i) => {
          'id': i + 1,
          'title': titles[i],
        });
  }

  List<Map<String, dynamic>> _fallbackTaxUnits() {
    final titles = [
      appL10n().productTaxBankeh, appL10n().productTaxSheet, appL10n().productTaxPack, appL10n().productTaxBarrel, appL10n().productTaxBottle, appL10n().productTaxBundle, appL10n().productTaxEnvelope, appL10n().productTaxPallet,
      appL10n().productTaxTanker, appL10n().productTaxBoard, appL10n().productTaxTon, appL10n().productTaxTonKilometer, appL10n().productTaxBolt, appL10n().productTaxTube, appL10n().productTaxSecond, appL10n().productTaxThawb,
      appL10n().productTaxPane, appL10n().productTaxBox, appL10n().productTaxPair, appL10n().productTaxVolume, appL10n().productTaxKeg, appL10n().productTaxTin, appL10n().productTaxRingRoll, appL10n().productTaxRingDisc,
      appL10n().productTaxRingRim, appL10n().productTaxJerrycan, appL10n().productTaxSetDast, appL10n().productTaxDevice, appL10n().productTaxMinute, appL10n().productTaxDozen, appL10n().productTaxDay, appL10n().productTaxRoll,
      appL10n().productTaxSachet, appL10n().productTaxHour, appL10n().productTaxYear, appL10n().productTaxCentimeter, appL10n().productTaxSquareCentimeter, appL10n().productTaxBasket, appL10n().productTaxSet, appL10n().productTaxBucket,
      appL10n().productTaxCylinder, appL10n().productTaxBranch, appL10n().productTaxTray, appL10n().productTaxBurner, appL10n().productTaxSheet2, appL10n().productTaxPage, appL10n().productTaxBoltOfCloth, appL10n().productTaxTughra, appL10n().productTaxPiece,
      appL10n().productTaxBale, appL10n().productTaxUnpackaged, appL10n().productTaxVessel, appL10n().productTaxSquareFoot, appL10n().productTaxMold, appL10n().productTaxGross, appL10n().productTaxBundle2,
      appL10n().productTaxSpool, appL10n().productTaxPart, appL10n().productTaxCan, appL10n().productTaxCarat, appL10n().productTaxCarton, appL10n().productTaxMasterCarton, appL10n().productTaxCoil, appL10n().productTaxCapsule,
      appL10n().productTaxBag, appL10n().productTaxKilogram, appL10n().productTaxKilometer, appL10n().productTaxKilowattHour, appL10n().productTaxGallon, appL10n().productTaxGram, appL10n().productTaxGigabytePerSecond,
      appL10n().productTaxHalfPair, appL10n().productTaxLiter, appL10n().productTaxCup, appL10n().productTaxMonth, appL10n().productTaxMeter, appL10n().productTaxSquareMeter, appL10n().productTaxCubicMeter, appL10n().productTaxTank,
      appL10n().productTaxMegawattHour, appL10n().productTaxMilligram, appL10n().productTaxMilliliter, appL10n().productTaxMillimeter, appL10n().productTaxThread, appL10n().productTaxCopyVolume,
      appL10n().productTaxPerson, appL10n().productTaxPersonHour, appL10n().productTaxTurn, appL10n().productTaxHalfDozen, appL10n().productTaxUnit, appL10n().productTaxSheet3, appL10n().productTaxVial
    ];
    // Generate predictable ids starting from 1
    return List.generate(titles.length, (i) => {
      'id': i + 1,
      'title': titles[i],
    });
  }

}
