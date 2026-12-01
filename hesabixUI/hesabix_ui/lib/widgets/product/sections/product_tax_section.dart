import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';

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

    final selected = await showModalBottomSheet<Map<String, dynamic>>(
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
      return AppLocalizations.of(context).productTaxLoadingCodeDetails;
    }
    if (_taxCodeDescription != null && _taxCodeDescription!.isNotEmpty) {
      return _taxCodeDescription;
    }
    if (widget.formData.taxCode?.isNotEmpty == true) {
      return AppLocalizations.of(context).productTaxTheEnteredCodeWillBeSaved;
    }
    return AppLocalizations.of(context).productTaxUseSearchForAMorePrecise;
  }

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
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
    final t = AppLocalizations.of(context);
    final hasSelection = widget.formData.taxCode?.isNotEmpty == true;
    final displayText = hasSelection
        ? '${widget.formData.taxCode}'
        : AppLocalizations.of(context).productTaxUseSearchToSelect;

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
                  tooltip: AppLocalizations.of(context).productTaxClearSelection,
                  onPressed: () => _openTaxCodeSearch(clearSelection: true),
                ),
              IconButton(
                icon: const Icon(Icons.search),
                tooltip: AppLocalizations.of(context).productTaxSearchTaxCode,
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
    final t = AppLocalizations.of(context);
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
    final t = AppLocalizations.of(context);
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
    final t = AppLocalizations.of(context);
    final List<Map<String, dynamic>> effectiveTaxTypes = widget.taxTypes.isNotEmpty ? widget.taxTypes : _fallbackTaxTypes();
    return DropdownButtonFormField<int?>(
      value: widget.formData.taxTypeId,
      items: [
        DropdownMenuItem<int?>(
          value: null,
          child: Text(AppLocalizations.of(context).productTaxSelectP0('${t.taxType}')),
        ),
        ...effectiveTaxTypes
            .map((taxType) => DropdownMenuItem<int?>(
                  value: (taxType['id'] as num).toInt(),
                  child: Text((taxType['title'] ?? taxType['name'] ?? AppLocalizations.of(context).productTaxTypeP0('${taxType['id']}')).toString()),
                )),
      ],
      onChanged: (value) => widget.onChanged(widget.formData.copyWith(taxTypeId: value)),
      decoration: InputDecoration(
        labelText: t.taxType,
        suffixIcon: widget.formData.taxTypeId != null
            ? IconButton(
                icon: const Icon(Icons.close),
                tooltip: AppLocalizations.of(context).productTaxClearSelection,
                onPressed: () => widget.onChanged(widget.formData.copyWith(taxTypeId: null)),
              )
            : null,
      ),
    );
  }

  Widget _buildTaxUnitDropdown(BuildContext context) {
    final List<Map<String, dynamic>> effectiveTaxUnits = widget.taxUnits.isNotEmpty ? widget.taxUnits : _fallbackTaxUnits();
    if (effectiveTaxUnits.isNotEmpty) {
      final t = AppLocalizations.of(context);
      return DropdownButtonFormField<int?>(
        value: widget.formData.taxUnitId,
        items: [
          DropdownMenuItem<int?>(
            value: null,
            child: Text(AppLocalizations.of(context).productTaxSelectP0('${t.taxUnit}')),
          ),
          ...effectiveTaxUnits
              .map((taxUnit) => DropdownMenuItem<int?>(
                    value: (taxUnit['id'] as num).toInt(),
                    child: Text((taxUnit['title'] ?? taxUnit['name'] ?? AppLocalizations.of(context).productTaxUnitP0('${taxUnit['id']}')).toString()),
                  )),
        ],
        onChanged: (value) => widget.onChanged(widget.formData.copyWith(taxUnitId: value)),
        decoration: InputDecoration(
          labelText: t.taxUnit,
          suffixIcon: widget.formData.taxUnitId != null
              ? IconButton(
                  icon: const Icon(Icons.close),
                  tooltip: AppLocalizations.of(context).productTaxClearSelection,
                  onPressed: () => widget.onChanged(widget.formData.copyWith(taxUnitId: null)),
                )
              : null,
        ),
      );
    } else {
      final t = AppLocalizations.of(context);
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
      AppLocalizations.of(context).productTax1Medicine,
      AppLocalizations.of(context).productTax2Tobacco,
      AppLocalizations.of(context).productTax3MobilePhones,
      AppLocalizations.of(context).productTax4ElectricalHomeAppliances,
      AppLocalizations.of(context).productTax5VehicleSpareParts,
      AppLocalizations.of(context).productTax6PetroleumGasAndPetrochemicalProducts,
      AppLocalizations.of(context).productTax7GoldIncludingBullionCoinsAnd,
      AppLocalizations.of(context).productTax8TextilesAndClothing,
      AppLocalizations.of(context).productTax9Toys,
      AppLocalizations.of(context).productTax10LivestockPoultryAndRedMeat,
      AppLocalizations.of(context).productTax11BasicAgriculturalProducts,
      AppLocalizations.of(context).productTax12OtherGoods,
    ];
    return List.generate(titles.length, (i) => {
          'id': i + 1,
          'title': titles[i],
        });
  }

  List<Map<String, dynamic>> _fallbackTaxUnits() {
    final titles = [
      AppLocalizations.of(context).productTaxBankeh, AppLocalizations.of(context).productTaxSheet, AppLocalizations.of(context).productTaxPack, AppLocalizations.of(context).productTaxBarrel, AppLocalizations.of(context).productTaxBottle, AppLocalizations.of(context).productTaxBundle, AppLocalizations.of(context).productTaxEnvelope, AppLocalizations.of(context).productTaxPallet,
      AppLocalizations.of(context).productTaxTanker, AppLocalizations.of(context).productTaxBoard, AppLocalizations.of(context).productTaxTon, AppLocalizations.of(context).productTaxTonKilometer, AppLocalizations.of(context).productTaxBolt, AppLocalizations.of(context).productTaxTube, AppLocalizations.of(context).productTaxSecond, AppLocalizations.of(context).productTaxThawb,
      AppLocalizations.of(context).productTaxPane, AppLocalizations.of(context).productTaxBox, AppLocalizations.of(context).productTaxPair, AppLocalizations.of(context).productTaxVolume, AppLocalizations.of(context).productTaxKeg, AppLocalizations.of(context).productTaxTin, AppLocalizations.of(context).productTaxRingRoll, AppLocalizations.of(context).productTaxRingDisc,
      AppLocalizations.of(context).productTaxRingRim, AppLocalizations.of(context).productTaxJerrycan, AppLocalizations.of(context).productTaxSetDast, AppLocalizations.of(context).productTaxDevice, AppLocalizations.of(context).productTaxMinute, AppLocalizations.of(context).productTaxDozen, AppLocalizations.of(context).productTaxDay, AppLocalizations.of(context).productTaxRoll,
      AppLocalizations.of(context).productTaxSachet, AppLocalizations.of(context).productTaxHour, AppLocalizations.of(context).productTaxYear, AppLocalizations.of(context).productTaxCentimeter, AppLocalizations.of(context).productTaxSquareCentimeter, AppLocalizations.of(context).productTaxBasket, AppLocalizations.of(context).productTaxSet, AppLocalizations.of(context).productTaxBucket,
      AppLocalizations.of(context).productTaxCylinder, AppLocalizations.of(context).productTaxBranch, AppLocalizations.of(context).productTaxTray, AppLocalizations.of(context).productTaxBurner, AppLocalizations.of(context).productTaxSheet2, AppLocalizations.of(context).productTaxPage, AppLocalizations.of(context).productTaxBoltOfCloth, AppLocalizations.of(context).productTaxTughra, AppLocalizations.of(context).productTaxPiece,
      AppLocalizations.of(context).productTaxBale, AppLocalizations.of(context).productTaxUnpackaged, AppLocalizations.of(context).productTaxVessel, AppLocalizations.of(context).productTaxSquareFoot, AppLocalizations.of(context).productTaxMold, AppLocalizations.of(context).productTaxGross, AppLocalizations.of(context).productTaxBundle2,
      AppLocalizations.of(context).productTaxSpool, AppLocalizations.of(context).productTaxPart, AppLocalizations.of(context).productTaxCan, AppLocalizations.of(context).productTaxCarat, AppLocalizations.of(context).productTaxCarton, AppLocalizations.of(context).productTaxMasterCarton, AppLocalizations.of(context).productTaxCoil, AppLocalizations.of(context).productTaxCapsule,
      AppLocalizations.of(context).productTaxBag, AppLocalizations.of(context).productTaxKilogram, AppLocalizations.of(context).productTaxKilometer, AppLocalizations.of(context).productTaxKilowattHour, AppLocalizations.of(context).productTaxGallon, AppLocalizations.of(context).productTaxGram, AppLocalizations.of(context).productTaxGigabytePerSecond,
      AppLocalizations.of(context).productTaxHalfPair, AppLocalizations.of(context).productTaxLiter, AppLocalizations.of(context).productTaxCup, AppLocalizations.of(context).productTaxMonth, AppLocalizations.of(context).productTaxMeter, AppLocalizations.of(context).productTaxSquareMeter, AppLocalizations.of(context).productTaxCubicMeter, AppLocalizations.of(context).productTaxTank,
      AppLocalizations.of(context).productTaxMegawattHour, AppLocalizations.of(context).productTaxMilligram, AppLocalizations.of(context).productTaxMilliliter, AppLocalizations.of(context).productTaxMillimeter, AppLocalizations.of(context).productTaxThread, AppLocalizations.of(context).productTaxCopyVolume,
      AppLocalizations.of(context).productTaxPerson, AppLocalizations.of(context).productTaxPersonHour, AppLocalizations.of(context).productTaxTurn, AppLocalizations.of(context).productTaxHalfDozen, AppLocalizations.of(context).productTaxUnit, AppLocalizations.of(context).productTaxSheet3, AppLocalizations.of(context).productTaxVial
    ];
    // Generate predictable ids starting from 1
    return List.generate(titles.length, (i) => {
      'id': i + 1,
      'title': titles[i],
    });
  }

}
