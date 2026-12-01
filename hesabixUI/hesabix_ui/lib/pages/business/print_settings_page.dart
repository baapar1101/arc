import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart';
import 'package:printing/printing.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/services/business_api_service.dart';
import 'package:hesabix_ui/services/pdf_output_service.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import '../../widgets/business_subpage_back_leading.dart';

class BusinessPrintSettingsPage extends StatefulWidget {
  final int businessId;

  const BusinessPrintSettingsPage({super.key, required this.businessId});

  @override
  State<BusinessPrintSettingsPage> createState() => _BusinessPrintSettingsPageState();
}

class _BusinessPrintSettingsPageState extends State<BusinessPrintSettingsPage> {
  bool _loading = true;
  bool _saving = false;
  bool _loadingOutputSettings = true;
  bool _savingOutputSettings = false;
  bool _loadingPrinters = false;
  String? _error;
  String? _outputSettingsError;
  PdfOutputPreferences _outputPreferences = const PdfOutputPreferences();
  List<Printer> _availablePrinters = const [];

  final Map<String, _PrintConfig> _configs = {};
  String _selectedDocType = 'all';

  List<_DocTypeDef> _docTypes(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return [
      _DocTypeDef('all', AppLocalizations.of(context).prnSetGeneralSettingsAllInvoices),
      _DocTypeDef('invoice_sales', l10n.basalamSyncInvoiceTypeSales),
      _DocTypeDef('invoice_sales_return', l10n.invoiceTypeSalesReturn),
      _DocTypeDef('invoice_purchase', l10n.fixedAssetsViewInvoice),
      _DocTypeDef('invoice_purchase_return', l10n.invoiceTypePurchaseReturn),
      _DocTypeDef('invoice_direct_consumption', l10n.invoiceTypeDirectConsumption),
      _DocTypeDef('invoice_production', l10n.invoiceTypeProduction),
      _DocTypeDef('invoice_waste', l10n.invoiceTypeWaste),
    ];
  }

  final _footerController = TextEditingController();

  @override
  void initState() {
    super.initState();
    _load();
    _loadOutputSettings();
  }

  Future<void> _loadOutputSettings() async {
    try {
      final preferences = await PdfOutputService.loadPreferences(businessId: widget.businessId);
      if (!mounted) return;
      setState(() {
        _outputPreferences = preferences;
      });
    } catch (e) {
      if (mounted) setState(() => _outputSettingsError = e.toString());
    } finally {
      if (mounted) setState(() { _loadingOutputSettings = false; });
    }
  }

  Future<void> _refreshPrinters() async {
    setState(() {
      _loadingPrinters = true;
      _outputSettingsError = null;
    });
    try {
      final printers = await PdfOutputService.listAvailablePrinters();
      if (!mounted) return;
      setState(() => _availablePrinters = printers);
    } catch (e) {
      if (mounted) setState(() => _outputSettingsError = e.toString());
    } finally {
      if (mounted) setState(() => _loadingPrinters = false);
    }
  }

  Future<void> _saveOutputSettings() async {
    setState(() => _savingOutputSettings = true);
    try {
      await PdfOutputService.savePreferences(_outputPreferences, businessId: widget.businessId);
      if (!mounted) return;
      SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).printDeviceSettingsSaved);
    } catch (e) {
      if (mounted) setState(() => _outputSettingsError = e.toString());
    } finally {
      if (mounted) setState(() => _savingOutputSettings = false);
    }
  }

  void _setPrinterForPaper(String paper, String? url) {
    final printers = Map<String, PdfPrinterChoice>.from(_outputPreferences.printersByPaper);
    final key = PdfOutputPreferences.normalizePaperKey(paper);
    if (url == null) {
      printers.remove(key);
    } else {
      for (final printer in _availablePrinters) {
        if (printer.url == url) {
          printers[key] = PdfPrinterChoice(url: printer.url, name: printer.name);
          break;
        }
      }
    }
    setState(() => _outputPreferences = _outputPreferences.copyWith(printersByPaper: printers));
  }

  String? _availablePrinterUrl(String paper) {
    final configuredUrl = _outputPreferences.printerFor(paper)?.url;
    if (configuredUrl == null) return null;
    for (final printer in _availablePrinters) {
      if (printer.url == configuredUrl) return configuredUrl;
    }
    return null;
  }

  @override
  void dispose() {
    _footerController.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await BusinessApiService.getPrintSettings(widget.businessId);
      _configs.clear();

      final defaultJson = (data['default'] as Map?)?.cast<String, dynamic>() ?? const <String, dynamic>{};
      _configs['all'] = _PrintConfig.fromJson(defaultJson);

      final perTypeJson = (data['per_type'] as Map?)?.cast<String, dynamic>() ?? const <String, dynamic>{};
      perTypeJson.forEach((key, value) {
        if (value is Map) {
          _configs[key] = _PrintConfig.fromJson(value.cast<String, dynamic>());
        }
      });

      _selectedDocType = 'all';
      _syncFormWithConfig();
    } catch (e) {
      if (!mounted) return;
      _error = ErrorExtractor.forContext(e, context);
    } finally {
      if (!mounted) return;
      setState(() {
        _loading = false;
      });
    }
  }

  _PrintConfig _currentConfig() {
    return _configs[_selectedDocType] ?? _configs['all'] ?? _PrintConfig.initial();
  }

  bool _hasCustomConfigForCurrentType() {
    if (_selectedDocType == 'all') return true;
    return _configs.containsKey(_selectedDocType);
  }

  void _syncFormWithConfig() {
    final cfg = _currentConfig();
    _footerController.text = cfg.footerNote ?? '';
  }

  void _updateCurrentConfig(_PrintConfig cfg) {
    if (_selectedDocType == 'all') {
      final previousGeneral = _configs['all'];
      _configs['all'] = cfg;
      // تنظیمات عمومی باید روی انواعی که هنوز همان مقدار قبلی عمومی را دارند اعمال شود؛
      // وگرنه فلگ‌های جدید (مثل نماد ارز) فقط روی ردیف all ذخیره می‌شوند و فاکتور فروش چاپ‌شده بدون نماد می‌ماند.
      if (previousGeneral != null) {
        for (final key in _configs.keys.toList()) {
          if (key == 'all') continue;
          _configs[key] = _configs[key]!.inheritChangedGeneral(previousGeneral, cfg);
        }
      }
    } else {
      // اگر برای این نوع تنظیم اختصاصی نداریم، آن را ایجاد می‌کنیم
      _configs[_selectedDocType] = cfg;
    }
  }

  Future<void> _save() async {
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      // آخرین تغییرات فیلد متن را روی مدل اعمال کنیم
      final current = _currentConfig().copyWith(
        footerNote: _footerController.text.trim().isEmpty ? null : _footerController.text.trim(),
      );
      _updateCurrentConfig(current);

      final defaultCfg = _configs['all'] ?? _PrintConfig.initial();

      final Map<String, dynamic> payload = {
        'default': defaultCfg.toJson(),
        'per_type': <String, dynamic>{},
      };

      final perType = payload['per_type'] as Map<String, dynamic>;
      _configs.forEach((key, value) {
        if (key == 'all') return;
        perType[key] = value.toJson();
      });

      final saved = await BusinessApiService.updatePrintSettings(widget.businessId, payload);

      // بعد از ذخیره، از پاسخ سرور دوباره هم‌خوان‌سازی می‌کنیم
      final defaultJson = (saved['default'] as Map?)?.cast<String, dynamic>() ?? const <String, dynamic>{};
      final perTypeJson = (saved['per_type'] as Map?)?.cast<String, dynamic>() ?? const <String, dynamic>{};

      _configs.clear();
      _configs['all'] = _PrintConfig.fromJson(defaultJson);
      perTypeJson.forEach((key, value) {
        if (value is Map) {
          _configs[key] = _PrintConfig.fromJson(value.cast<String, dynamic>());
        }
      });

      _syncFormWithConfig();

      if (!mounted) return;
      final t = AppLocalizations.of(context);
      SnackBarHelper.show(context, message: t.savedSuccessfully);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = ErrorExtractor.forContext(e, context);
      });
    } finally {
      if (!mounted) return;
      setState(() {
        _saving = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final cs = Theme.of(context).colorScheme;

    return Scaffold(
      appBar: AppBar(
        title: Text(t.printSettings),
        leading: businessSubpageBackLeading(context, widget.businessId),
        backgroundColor: cs.surface,
        foregroundColor: cs.onSurface,
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(child: Text(_error!))
              : Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        t.printDocuments,
                        style: TextStyle(
                          fontWeight: FontWeight.w600,
                          color: cs.onSurface,
                        ),
                      ),
                      const SizedBox(height: 8),
                      DropdownButtonFormField<String>(
                        value: _selectedDocType,
                        decoration: const InputDecoration(
                          border: OutlineInputBorder(),
                        ),
                        items: _docTypes(context)
                            .map(
                              (d) => DropdownMenuItem<String>(
                                value: d.key,
                                child: Text(d.label),
                              ),
                            )
                            .toList(),
                        onChanged: (val) {
                          if (val == null) return;
                          setState(() {
                            // قبل از سوییچ، متن فوتر را روی کانفیگ قبلی ذخیره کنیم
                            final prev = _currentConfig().copyWith(
                              footerNote: _footerController.text.trim().isEmpty
                                  ? null
                                  : _footerController.text.trim(),
                            );
                            _updateCurrentConfig(prev);

                            _selectedDocType = val;
                            _syncFormWithConfig();
                          });
                        },
                      ),
                      const SizedBox(height: 16),
                      if (_selectedDocType != 'all') ...[
                        SwitchListTile(
                          title: Text(t.printSettings),
                          subtitle: Text(
                            AppLocalizations.of(context).prnSetWhenOffGeneralSettingsAllInvoices,
                          ),
                          value: _hasCustomConfigForCurrentType(),
                          onChanged: (v) {
                            setState(() {
                              if (v) {
                                // ساخت تنظیم اختصاصی بر اساس عمومی
                                _configs[_selectedDocType] = _configs[_selectedDocType] ?? _configs['all'] ?? _PrintConfig.initial();
                              } else {
                                // حذف تنظیم اختصاصی → استفاده از عمومی
                                _configs.remove(_selectedDocType);
                              }
                              _syncFormWithConfig();
                            });
                          },
                        ),
                        const Divider(),
                      ],
                      Expanded(
                        child: SingleChildScrollView(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              _buildDeviceOutputSettings(context),
                              AbsorbPointer(
                                absorbing: _selectedDocType != 'all' && !_hasCustomConfigForCurrentType(),
                                child: _buildConfigForm(context),
                              ),
                            ],
                          ),
                        ),
                      ),
                      const SizedBox(height: 12),
                      Row(
                        children: [
                          ElevatedButton.icon(
                            onPressed: _saving ? null : _save,
                            icon: _saving
                                ? const SizedBox(
                                    width: 16,
                                    height: 16,
                                    child: CircularProgressIndicator(strokeWidth: 2),
                                  )
                                : const Icon(Icons.save),
                            label: Text(t.save),
                          ),
                          const SizedBox(width: 8),
                          TextButton.icon(
                            onPressed: _loading ? null : _load,
                            icon: const Icon(Icons.refresh),
                            label: Text(t.reload),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
    );
  }

  Widget _buildDeviceOutputSettings(BuildContext context) {
    if (kIsWeb) return const SizedBox.shrink();
    final t = AppLocalizations.of(context);
    final isWindows = defaultTargetPlatform == TargetPlatform.windows;
    final title = t.printOutputAndPrinters;
    if (_loadingOutputSettings) {
      return Card(
        child: ListTile(
          title: Text(title),
          trailing: const SizedBox.square(dimension: 20, child: CircularProgressIndicator(strokeWidth: 2)),
        ),
      );
    }
    return Card(
      margin: const EdgeInsets.only(bottom: 16),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(title, style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 8),
            Text(t.printDeviceSettingsHint, style: Theme.of(context).textTheme.bodySmall),
            const SizedBox(height: 12),
            DropdownButtonFormField<PdfOutputAction>(
              initialValue: _outputPreferences.action,
              decoration: InputDecoration(
                labelText: t.printDefaultPrintAction,
                border: const OutlineInputBorder(),
              ),
              items: [
                DropdownMenuItem(value: PdfOutputAction.print, child: Text(t.printOpenPrinter)),
                DropdownMenuItem(value: PdfOutputAction.save, child: Text(t.printSaveOrDownloadPdf)),
                DropdownMenuItem(value: PdfOutputAction.ask, child: Text(t.printAskEveryTime)),
              ],
              onChanged: (value) {
                if (value != null) setState(() => _outputPreferences = _outputPreferences.copyWith(action: value));
              },
            ),
            const SizedBox(height: 12),
            if (isWindows) ...[
              Text(t.printDefaultPrinterByPaper, style: Theme.of(context).textTheme.titleSmall),
              Align(
                alignment: AlignmentDirectional.centerEnd,
                child: TextButton.icon(
                  onPressed: _loadingPrinters ? null : _refreshPrinters,
                  icon: _loadingPrinters
                      ? const SizedBox.square(dimension: 16, child: CircularProgressIndicator(strokeWidth: 2))
                      : const Icon(Icons.refresh),
                  label: Text(t.printFindPrinters),
                ),
              ),
              const SizedBox(height: 8),
              for (final paper in const ['A4', 'A5', 'A6', '60mm', '80mm', '100mm'])
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: DropdownButtonFormField<String?>(
                    initialValue: _availablePrinterUrl(paper),
                    isExpanded: true,
                    decoration: InputDecoration(labelText: paper, border: const OutlineInputBorder(), isDense: true),
                    items: [
                      DropdownMenuItem<String?>(value: null, child: Text(t.printChooseInDialog)),
                      ..._availablePrinters.map((printer) => DropdownMenuItem<String?>(
                        value: printer.url,
                        child: Text(printer.name, overflow: TextOverflow.ellipsis),
                      )),
                    ],
                    onChanged: (url) => _setPrinterForPaper(paper, url),
                  ),
                ),
              if (_availablePrinters.isEmpty && !_loadingPrinters)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Text(t.printFindPrintersHint, style: Theme.of(context).textTheme.bodySmall),
                ),
            ] else if (defaultTargetPlatform == TargetPlatform.android) ...[
              Text(t.printAndroidPrinterHint, style: Theme.of(context).textTheme.bodySmall),
            ] else ...[
              Text(t.printSystemDialogPrinterHint, style: Theme.of(context).textTheme.bodySmall),
            ],
            if (_outputSettingsError != null) ...[
              const SizedBox(height: 8),
              Text(_outputSettingsError!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
            ],
            const SizedBox(height: 8),
            Align(
              alignment: AlignmentDirectional.centerEnd,
              child: FilledButton.icon(
                onPressed: _savingOutputSettings ? null : _saveOutputSettings,
                icon: _savingOutputSettings
                    ? const SizedBox.square(dimension: 16, child: CircularProgressIndicator(strokeWidth: 2))
                    : const Icon(Icons.save_outlined),
                label: Text(t.printSaveDeviceSettings),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildConfigForm(BuildContext context) {
    final cfg = _currentConfig();
    final t = AppLocalizations.of(context);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SwitchListTile(
          title: Text(t.printDocuments),
          subtitle: Text(AppLocalizations.of(context).prnSetShowTheBusinessLogoAtThe),
          value: cfg.showLogo,
          onChanged: (v) {
            setState(() {
              _updateCurrentConfig(cfg.copyWith(showLogo: v));
            });
          },
        ),
        SwitchListTile(
          title: Text(AppLocalizations.of(context).prnSetShowCompanyStampSignature),
          subtitle: Text(AppLocalizations.of(context).prnSetInsertTheSavedStampAndSignature),
          value: cfg.showStamp,
          onChanged: (v) {
            setState(() {
              _updateCurrentConfig(cfg.copyWith(showStamp: v));
            });
          },
        ),
          if (cfg.showStamp) ...[
          const SizedBox(height: 4),
          Padding(
            padding: const EdgeInsetsDirectional.only(start: 16, end: 8),
            child: Text(
              AppLocalizations.of(context).prnSetStampSizeInPdf,
              style: Theme.of(context).textTheme.titleSmall,
            ),
          ),
          const SizedBox(height: 4),
          Padding(
            padding: const EdgeInsetsDirectional.only(start: 8, end: 8),
            child: _ScalePresetRow(
              value: cfg.stampScalePercent,
              onChanged: (v) {
                setState(() {
                  final current = _currentConfig();
                  _updateCurrentConfig(current.copyWith(stampScalePercent: v));
                });
              },
            ),
          ),
          if (_isCustomScale(cfg.stampScalePercent))
            Padding(
              padding: const EdgeInsetsDirectional.only(start: 8, end: 8),
              child: _ScaleSlider(
                label: AppLocalizations.of(context).prnSetStampScale,
                value: cfg.stampScalePercent,
                onChanged: (v) {
                  setState(() {
                    final current = _currentConfig();
                    _updateCurrentConfig(current.copyWith(stampScalePercent: v));
                  });
                },
              ),
            ),
          const SizedBox(height: 8),
          Padding(
            padding: const EdgeInsetsDirectional.only(start: 16, end: 8),
            child: Text(
              AppLocalizations.of(context).prnSetSignatureSizeInPdf,
              style: Theme.of(context).textTheme.titleSmall,
            ),
          ),
          const SizedBox(height: 4),
          Padding(
            padding: const EdgeInsetsDirectional.only(start: 8, end: 8),
            child: _ScalePresetRow(
              value: cfg.signatureScalePercent,
              onChanged: (v) {
                setState(() {
                  final current = _currentConfig();
                  _updateCurrentConfig(current.copyWith(signatureScalePercent: v));
                });
              },
            ),
          ),
          if (_isCustomScale(cfg.signatureScalePercent))
            Padding(
              padding: const EdgeInsetsDirectional.only(start: 8, end: 8),
              child: _ScaleSlider(
                label: AppLocalizations.of(context).prnSetSignatureScale,
                value: cfg.signatureScalePercent,
                onChanged: (v) {
                  setState(() {
                    final current = _currentConfig();
                    _updateCurrentConfig(current.copyWith(signatureScalePercent: v));
                  });
                },
              ),
            ),
          const SizedBox(height: 8),
        ],
        SwitchListTile(
          title: Text(AppLocalizations.of(context).prnSetShowSellerSignatureStampBlock),
          subtitle: Text(AppLocalizations.of(context).prnSetTheWholeSellerSignatureSectionAt),
          value: cfg.showSellerSignatureArea,
          onChanged: (v) {
            setState(() {
              _updateCurrentConfig(cfg.copyWith(showSellerSignatureArea: v));
            });
          },
        ),
        SwitchListTile(
          title: Text(AppLocalizations.of(context).prnSetShowBuyerSignatureBlock),
          subtitle: Text(AppLocalizations.of(context).prnSetEmptyBuyerSignatureFrameAtThe),
          value: cfg.showBuyerSignatureArea,
          onChanged: (v) {
            setState(() {
              _updateCurrentConfig(cfg.copyWith(showBuyerSignatureArea: v));
            });
          },
        ),
        SwitchListTile(
          title: Text(AppLocalizations.of(context).prnSetShowTheDocumentPartyAccountBalance),
          subtitle: Text(
            AppLocalizations.of(context).prnSetForAProformaCurrentAndProjected,
          ),
          value: cfg.showCustomerBalance,
          onChanged: (v) {
            setState(() {
              _updateCurrentConfig(cfg.copyWith(showCustomerBalance: v));
            });
          },
        ),
        SwitchListTile(
          title: Text(AppLocalizations.of(context).prnSetShowTheCurrencySymbolNextTo),
          subtitle: Text(
            AppLocalizations.of(context).prnSetShowTheInvoiceCurrencySymbolNext,
          ),
          value: cfg.showCurrencySymbol,
          onChanged: (v) => setState(() {
            _updateCurrentConfig(cfg.copyWith(showCurrencySymbol: v));
          }),
        ),
        SwitchListTile(
          title: Text(AppLocalizations.of(context).prnSetShowRelatedPaymentTransactions),
          subtitle: Text(AppLocalizations.of(context).prnSetTableOfReceiptsPaymentsLinkedTo),
          value: cfg.showPayments,
          onChanged: (v) {
            setState(() {
              _updateCurrentConfig(cfg.copyWith(showPayments: v));
            });
          },
        ),
        SwitchListTile(
          title: Text(AppLocalizations.of(context).prnSetShowInstallmentSchedule),
          subtitle: Text(AppLocalizations.of(context).prnSetForInstallmentSalesPrintTheInstallment),
          value: cfg.showInstallmentPlan,
          onChanged: (v) {
            setState(() {
              _updateCurrentConfig(cfg.copyWith(showInstallmentPlan: v));
            });
          },
        ),
        SwitchListTile(
          title: Text(AppLocalizations.of(context).invLeftQrForOnlineViewValidation),
          subtitle: Text(AppLocalizations.of(context).prnSetAllowAQrCodeOnThe),
          value: cfg.showShareQr,
          onChanged: (v) {
            setState(() {
              _updateCurrentConfig(cfg.copyWith(showShareQr: v));
            });
          },
        ),
        SwitchListTile(
          title: Text(AppLocalizations.of(context).prnSetShowPrintTimeInThePdf),
          subtitle: Text(AppLocalizations.of(context).prnSetThePrintTimeTextInThe),
          value: cfg.showFooterPrintTime,
          onChanged: (v) {
            setState(() {
              _updateCurrentConfig(cfg.copyWith(showFooterPrintTime: v));
            });
          },
        ),
        SwitchListTile(
          title: Text(AppLocalizations.of(context).prnSetShowTheAuthorInThePdf),
          subtitle: Text(AppLocalizations.of(context).prnSetTheUsernameWhoSavedTheInvoice),
          value: cfg.showFooterPreparer,
          onChanged: (v) {
            setState(() {
              _updateCurrentConfig(cfg.copyWith(showFooterPreparer: v));
            });
          },
        ),
        const SizedBox(height: 16),
        Text(
          AppLocalizations.of(context).prnSetShowTaxAndDiscountAmounts,
          style: Theme.of(context).textTheme.titleMedium,
        ),
        const SizedBox(height: 4),
        Text(
          AppLocalizations.of(context).prnSetSmartModeIfTheRelatedAmount,
          style: Theme.of(context).textTheme.bodySmall,
        ),
        const SizedBox(height: 8),
        _TaxDiscountDisplayModeTile(
          title: AppLocalizations.of(context).prnSetDiscountColumnItemTable,
          value: cfg.lineDiscountDisplay,
          onChanged: (v) => setState(() {
            _updateCurrentConfig(cfg.copyWith(lineDiscountDisplay: v));
          }),
        ),
        _TaxDiscountDisplayModeTile(
          title: AppLocalizations.of(context).prnSetTaxColumnItemTable,
          value: cfg.lineTaxDisplay,
          onChanged: (v) => setState(() {
            _updateCurrentConfig(cfg.copyWith(lineTaxDisplay: v));
          }),
        ),
        _TaxDiscountDisplayModeTile(
          title: AppLocalizations.of(context).prnSetAmountBeforeDiscountColumnItemTable,
          value: cfg.lineAmountBeforeDiscountDisplay,
          onChanged: (v) => setState(() {
            _updateCurrentConfig(cfg.copyWith(lineAmountBeforeDiscountDisplay: v));
          }),
        ),
        _TaxDiscountDisplayModeTile(
          title: AppLocalizations.of(context).prnSetAmountBeforeTaxColumnItemTable,
          value: cfg.lineAmountBeforeTaxDisplay,
          onChanged: (v) => setState(() {
            _updateCurrentConfig(cfg.copyWith(lineAmountBeforeTaxDisplay: v));
          }),
        ),
        _TaxDiscountDisplayModeTile(
          title: AppLocalizations.of(context).prnSetDiscountRowFinancialSummary,
          value: cfg.summaryDiscountDisplay,
          onChanged: (v) => setState(() {
            _updateCurrentConfig(cfg.copyWith(summaryDiscountDisplay: v));
          }),
        ),
        _TaxDiscountDisplayModeTile(
          title: AppLocalizations.of(context).prnSetAmountBeforeTaxRowFinancialSummary,
          value: cfg.summaryAmountWithoutTaxDisplay,
          onChanged: (v) => setState(() {
            _updateCurrentConfig(cfg.copyWith(summaryAmountWithoutTaxDisplay: v));
          }),
        ),
        _TaxDiscountDisplayModeTile(
          title: AppLocalizations.of(context).prnSetTaxRowFinancialSummary,
          value: cfg.summaryTaxDisplay,
          onChanged: (v) => setState(() {
            _updateCurrentConfig(cfg.copyWith(summaryTaxDisplay: v));
          }),
        ),
        const SizedBox(height: 12),
        TextFormField(
          controller: _footerController,
          maxLines: 4,
          decoration: InputDecoration(
            labelText: AppLocalizations.of(context).prnSetFixedTextAtTheEndOf,
            hintText: AppLocalizations.of(context).prnSetExampleThisInvoiceIsIssuedUnder,
            border: OutlineInputBorder(),
          ),
        ),
      ],
    );
  }
}

class _PrintConfig {
  static const String displaySmart = 'smart';
  static const String displayAlways = 'always';
  static const String displayNever = 'never';

  final bool showLogo;
  final bool showStamp;
  final bool showSellerSignatureArea;
  final bool showBuyerSignatureArea;
  final bool showCustomerBalance;
  final bool showCurrencySymbol;
  final bool showPayments;
  final bool showInstallmentPlan;
  final bool showShareQr;
  final bool showFooterPrintTime;
  final bool showFooterPreparer;
  final String? footerNote;
  /// مقیاس مهر نسبت به اندازه پایه قالب (۵۰ تا ۲۰۰؛ ۱۰۰ = پیش‌فرض)
  final int stampScalePercent;
  /// مقیاس امضا نسبت به اندازه پایه قالب (۵۰ تا ۲۰۰؛ ۱۰۰ = پیش‌فرض)
  final int signatureScalePercent;
  final String lineDiscountDisplay;
  final String lineTaxDisplay;
  final String lineAmountBeforeDiscountDisplay;
  final String lineAmountBeforeTaxDisplay;
  final String summaryDiscountDisplay;
  final String summaryTaxDisplay;
  final String summaryAmountWithoutTaxDisplay;

  const _PrintConfig({
    required this.showLogo,
    required this.showStamp,
    required this.showSellerSignatureArea,
    required this.showBuyerSignatureArea,
    required this.showCustomerBalance,
    required this.showCurrencySymbol,
    required this.showPayments,
    required this.showInstallmentPlan,
    required this.showShareQr,
    required this.showFooterPrintTime,
    required this.showFooterPreparer,
    required this.footerNote,
    required this.stampScalePercent,
    required this.signatureScalePercent,
    required this.lineDiscountDisplay,
    required this.lineTaxDisplay,
    required this.lineAmountBeforeDiscountDisplay,
    required this.lineAmountBeforeTaxDisplay,
    required this.summaryDiscountDisplay,
    required this.summaryTaxDisplay,
    required this.summaryAmountWithoutTaxDisplay,
  });

  factory _PrintConfig.initial() {
    return const _PrintConfig(
      showLogo: true,
      showStamp: true,
      showSellerSignatureArea: true,
      showBuyerSignatureArea: true,
      showCustomerBalance: true,
      showCurrencySymbol: false,
      showPayments: true,
      showInstallmentPlan: true,
      showShareQr: false,
      showFooterPrintTime: true,
      showFooterPreparer: true,
      footerNote: null,
      stampScalePercent: 100,
      signatureScalePercent: 100,
      lineDiscountDisplay: displaySmart,
      lineTaxDisplay: displaySmart,
      lineAmountBeforeDiscountDisplay: displaySmart,
      lineAmountBeforeTaxDisplay: displaySmart,
      summaryDiscountDisplay: displaySmart,
      summaryTaxDisplay: displaySmart,
      summaryAmountWithoutTaxDisplay: displaySmart,
    );
  }

  static String _displayMode(String? raw, {String fallback = displaySmart}) {
    final mode = (raw ?? '').trim().toLowerCase();
    if (mode == displayAlways || mode == displayNever || mode == displaySmart) {
      return mode;
    }
    return fallback;
  }

  factory _PrintConfig.fromJson(Map<String, dynamic> json) {
    bool _b(String key, bool def) {
      final v = json[key];
      if (v is bool) return v;
      if (v is num) return v != 0;
      if (v is String) {
        final s = v.trim().toLowerCase();
        if (s == 'true' || s == '1' || s == 'yes' || s == 'on') return true;
        if (s == 'false' || s == '0' || s == 'no' || s == 'off') return false;
      }
      return def;
    }

    return _PrintConfig(
      showLogo: _b('show_logo', true),
      showStamp: _b('show_stamp', true),
      showSellerSignatureArea: _b('show_seller_signature_area', true),
      showBuyerSignatureArea: _b('show_buyer_signature_area', true),
      showCustomerBalance: _b('show_customer_balance', true),
      showCurrencySymbol: _b('show_currency_symbol', false),
      showPayments: _b('show_payments', true),
      showInstallmentPlan: _b('show_installment_plan', true),
      showShareQr: _b('show_share_qr', false),
      showFooterPrintTime: _b('show_footer_print_time', true),
      showFooterPreparer: _b('show_footer_preparer', true),
      footerNote: (json['footer_note'] as String?)?.trim().isEmpty == true
          ? null
          : json['footer_note'] as String?,
      stampScalePercent: _clampScale(json['stamp_scale_percent'], 100),
      signatureScalePercent: _clampScale(json['signature_scale_percent'], 100),
      lineDiscountDisplay: _displayMode(json['line_discount_display'] as String?),
      lineTaxDisplay: _displayMode(json['line_tax_display'] as String?),
      lineAmountBeforeDiscountDisplay:
          _displayMode(json['line_amount_before_discount_display'] as String?),
      lineAmountBeforeTaxDisplay:
          _displayMode(json['line_amount_before_tax_display'] as String?),
      summaryDiscountDisplay: _displayMode(json['summary_discount_display'] as String?),
      summaryTaxDisplay: _displayMode(json['summary_tax_display'] as String?),
      summaryAmountWithoutTaxDisplay:
          _displayMode(json['summary_amount_without_tax_display'] as String?),
    );
  }

  _PrintConfig inheritChangedGeneral(_PrintConfig previousGeneral, _PrintConfig nextGeneral) {
    return copyWith(
      showLogo: showLogo == previousGeneral.showLogo ? nextGeneral.showLogo : showLogo,
      showStamp: showStamp == previousGeneral.showStamp ? nextGeneral.showStamp : showStamp,
      showSellerSignatureArea: showSellerSignatureArea == previousGeneral.showSellerSignatureArea
          ? nextGeneral.showSellerSignatureArea
          : showSellerSignatureArea,
      showBuyerSignatureArea: showBuyerSignatureArea == previousGeneral.showBuyerSignatureArea
          ? nextGeneral.showBuyerSignatureArea
          : showBuyerSignatureArea,
      showCustomerBalance: showCustomerBalance == previousGeneral.showCustomerBalance
          ? nextGeneral.showCustomerBalance
          : showCustomerBalance,
      showCurrencySymbol: showCurrencySymbol == previousGeneral.showCurrencySymbol
          ? nextGeneral.showCurrencySymbol
          : showCurrencySymbol,
      showPayments: showPayments == previousGeneral.showPayments ? nextGeneral.showPayments : showPayments,
      showInstallmentPlan: showInstallmentPlan == previousGeneral.showInstallmentPlan
          ? nextGeneral.showInstallmentPlan
          : showInstallmentPlan,
      showShareQr: showShareQr == previousGeneral.showShareQr ? nextGeneral.showShareQr : showShareQr,
      showFooterPrintTime: showFooterPrintTime == previousGeneral.showFooterPrintTime
          ? nextGeneral.showFooterPrintTime
          : showFooterPrintTime,
      showFooterPreparer: showFooterPreparer == previousGeneral.showFooterPreparer
          ? nextGeneral.showFooterPreparer
          : showFooterPreparer,
      footerNote: footerNote == previousGeneral.footerNote ? nextGeneral.footerNote : footerNote,
      stampScalePercent: stampScalePercent == previousGeneral.stampScalePercent
          ? nextGeneral.stampScalePercent
          : stampScalePercent,
      signatureScalePercent: signatureScalePercent == previousGeneral.signatureScalePercent
          ? nextGeneral.signatureScalePercent
          : signatureScalePercent,
      lineDiscountDisplay: lineDiscountDisplay == previousGeneral.lineDiscountDisplay
          ? nextGeneral.lineDiscountDisplay
          : lineDiscountDisplay,
      lineTaxDisplay: lineTaxDisplay == previousGeneral.lineTaxDisplay
          ? nextGeneral.lineTaxDisplay
          : lineTaxDisplay,
      lineAmountBeforeDiscountDisplay:
          lineAmountBeforeDiscountDisplay == previousGeneral.lineAmountBeforeDiscountDisplay
              ? nextGeneral.lineAmountBeforeDiscountDisplay
              : lineAmountBeforeDiscountDisplay,
      lineAmountBeforeTaxDisplay: lineAmountBeforeTaxDisplay == previousGeneral.lineAmountBeforeTaxDisplay
          ? nextGeneral.lineAmountBeforeTaxDisplay
          : lineAmountBeforeTaxDisplay,
      summaryDiscountDisplay: summaryDiscountDisplay == previousGeneral.summaryDiscountDisplay
          ? nextGeneral.summaryDiscountDisplay
          : summaryDiscountDisplay,
      summaryTaxDisplay: summaryTaxDisplay == previousGeneral.summaryTaxDisplay
          ? nextGeneral.summaryTaxDisplay
          : summaryTaxDisplay,
      summaryAmountWithoutTaxDisplay:
          summaryAmountWithoutTaxDisplay == previousGeneral.summaryAmountWithoutTaxDisplay
              ? nextGeneral.summaryAmountWithoutTaxDisplay
              : summaryAmountWithoutTaxDisplay,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'show_logo': showLogo,
      'show_stamp': showStamp,
      'show_seller_signature_area': showSellerSignatureArea,
      'show_buyer_signature_area': showBuyerSignatureArea,
      'show_customer_balance': showCustomerBalance,
      'show_currency_symbol': showCurrencySymbol,
      'show_payments': showPayments,
      'show_installment_plan': showInstallmentPlan,
      'show_share_qr': showShareQr,
      'show_footer_print_time': showFooterPrintTime,
      'show_footer_preparer': showFooterPreparer,
      'footer_note': footerNote,
      'stamp_scale_percent': stampScalePercent,
      'signature_scale_percent': signatureScalePercent,
      'line_discount_display': lineDiscountDisplay,
      'line_tax_display': lineTaxDisplay,
      'line_amount_before_discount_display': lineAmountBeforeDiscountDisplay,
      'line_amount_before_tax_display': lineAmountBeforeTaxDisplay,
      'summary_discount_display': summaryDiscountDisplay,
      'summary_tax_display': summaryTaxDisplay,
      'summary_amount_without_tax_display': summaryAmountWithoutTaxDisplay,
    };
  }

  _PrintConfig copyWith({
    bool? showLogo,
    bool? showStamp,
    bool? showSellerSignatureArea,
    bool? showBuyerSignatureArea,
    bool? showCustomerBalance,
    bool? showCurrencySymbol,
    bool? showPayments,
    bool? showInstallmentPlan,
    bool? showShareQr,
    bool? showFooterPrintTime,
    bool? showFooterPreparer,
    String? footerNote,
    int? stampScalePercent,
    int? signatureScalePercent,
    String? lineDiscountDisplay,
    String? lineTaxDisplay,
    String? lineAmountBeforeDiscountDisplay,
    String? lineAmountBeforeTaxDisplay,
    String? summaryDiscountDisplay,
    String? summaryTaxDisplay,
    String? summaryAmountWithoutTaxDisplay,
  }) {
    return _PrintConfig(
      showLogo: showLogo ?? this.showLogo,
      showStamp: showStamp ?? this.showStamp,
      showSellerSignatureArea: showSellerSignatureArea ?? this.showSellerSignatureArea,
      showBuyerSignatureArea: showBuyerSignatureArea ?? this.showBuyerSignatureArea,
      showCustomerBalance: showCustomerBalance ?? this.showCustomerBalance,
      showCurrencySymbol: showCurrencySymbol ?? this.showCurrencySymbol,
      showPayments: showPayments ?? this.showPayments,
      showInstallmentPlan: showInstallmentPlan ?? this.showInstallmentPlan,
      showShareQr: showShareQr ?? this.showShareQr,
      showFooterPrintTime: showFooterPrintTime ?? this.showFooterPrintTime,
      showFooterPreparer: showFooterPreparer ?? this.showFooterPreparer,
      footerNote: footerNote ?? this.footerNote,
      stampScalePercent: stampScalePercent ?? this.stampScalePercent,
      signatureScalePercent: signatureScalePercent ?? this.signatureScalePercent,
      lineDiscountDisplay: lineDiscountDisplay ?? this.lineDiscountDisplay,
      lineTaxDisplay: lineTaxDisplay ?? this.lineTaxDisplay,
      lineAmountBeforeDiscountDisplay:
          lineAmountBeforeDiscountDisplay ?? this.lineAmountBeforeDiscountDisplay,
      lineAmountBeforeTaxDisplay:
          lineAmountBeforeTaxDisplay ?? this.lineAmountBeforeTaxDisplay,
      summaryDiscountDisplay: summaryDiscountDisplay ?? this.summaryDiscountDisplay,
      summaryTaxDisplay: summaryTaxDisplay ?? this.summaryTaxDisplay,
      summaryAmountWithoutTaxDisplay:
          summaryAmountWithoutTaxDisplay ?? this.summaryAmountWithoutTaxDisplay,
    );
  }
}

class _TaxDiscountDisplayModeTile extends StatelessWidget {
  final String title;
  final String value;
  final ValueChanged<String> onChanged;

  const _TaxDiscountDisplayModeTile({
    required this.title,
    required this.value,
    required this.onChanged,
  });

  Map<String, String> _labels(BuildContext context) => {
    _PrintConfig.displaySmart: AppLocalizations.of(context).prnSetSmart,
    _PrintConfig.displayAlways: AppLocalizations.of(context).prnSetAlways,
    _PrintConfig.displayNever: AppLocalizations.of(context).prnSetNever,
  };

  @override
  Widget build(BuildContext context) {
    final labels = _labels(context);
    return ListTile(
      contentPadding: const EdgeInsetsDirectional.only(start: 8, end: 8),
      title: Text(title),
      trailing: DropdownButton<String>(
        value: labels.containsKey(value) ? value : _PrintConfig.displaySmart,
        underline: const SizedBox.shrink(),
        items: labels.entries
            .map(
              (e) => DropdownMenuItem<String>(
                value: e.key,
                child: Text(e.value),
              ),
            )
            .toList(),
        onChanged: (v) {
          if (v != null) onChanged(v);
        },
      ),
    );
  }
}

bool _isCustomScale(int value) => value != 70 && value != 100 && value != 140;

int _clampScale(dynamic raw, int fallback) {
  int n = fallback;
  if (raw is int) {
    n = raw;
  } else if (raw is num) {
    n = raw.round();
  } else if (raw is String) {
    n = int.tryParse(raw.trim()) ?? fallback;
  }
  if (n < 50) return 50;
  if (n > 200) return 200;
  return n;
}

class _ScalePresetRow extends StatelessWidget {
  final int value;
  final ValueChanged<int> onChanged;

  const _ScalePresetRow({
    required this.value,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context) {
    final selected = _isCustomScale(value)
        ? 'custom'
        : (value == 70
            ? 'small'
            : (value == 140 ? 'large' : 'medium'));

    return Wrap(
      spacing: 8,
      runSpacing: 8,
      children: [
        ChoiceChip(
          label: Text(AppLocalizations.of(context).prnSetSmall),
          selected: selected == 'small',
          onSelected: (_) => onChanged(70),
        ),
        ChoiceChip(
          label: Text(AppLocalizations.of(context).medium),
          selected: selected == 'medium',
          onSelected: (_) => onChanged(100),
        ),
        ChoiceChip(
          label: Text(AppLocalizations.of(context).prnSetLarge),
          selected: selected == 'large',
          onSelected: (_) => onChanged(140),
        ),
        ChoiceChip(
          label: Text(_isCustomScale(value) ? AppLocalizations.of(context).prnSetCustomP0('${value}') : AppLocalizations.of(context).productCommercialInsightsPresetCustom),
          selected: selected == 'custom',
          onSelected: (_) {
            if (!_isCustomScale(value)) {
              onChanged(120);
            }
          },
        ),
      ],
    );
  }
}

class _ScaleSlider extends StatelessWidget {
  final String label;
  final int value;
  final ValueChanged<int> onChanged;

  const _ScaleSlider({
    required this.label,
    required this.value,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(child: Text(AppLocalizations.of(context).prnSetP0P1('${label}', '${value}'))),
          ],
        ),
        Slider(
          value: value.toDouble().clamp(50, 200),
          min: 50,
          max: 200,
          divisions: 30,
          label: AppLocalizations.of(context).crmEntLeftP0('${value}'),
          onChanged: (v) => onChanged(v.round()),
        ),
      ],
    );
  }
}

class _DocTypeDef {
  final String key;
  final String label;
  const _DocTypeDef(this.key, this.label);
}


