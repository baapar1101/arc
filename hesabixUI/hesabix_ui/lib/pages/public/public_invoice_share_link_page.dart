import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:flutter/services.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';
import 'package:url_launcher/url_launcher.dart';

import 'package:hesabix_ui/config/app_config.dart';
import 'package:hesabix_ui/config/brand_config.dart';
import 'package:hesabix_ui/core/date_utils.dart';
import 'package:hesabix_ui/models/invoice_type_model.dart';
import 'package:hesabix_ui/services/public_invoice_share_service.dart';
import 'package:hesabix_ui/utils/api_datetime_display.dart';
import 'package:hesabix_ui/utils/error_extractor.dart';
import 'package:hesabix_ui/utils/number_normalizer.dart'
    show EnglishDigitsFormatter, ThousandsSeparatorInputFormatter, formatNumberForInput, parseFormattedDouble;
import 'package:hesabix_ui/utils/invoice_payable_total.dart';
import 'package:hesabix_ui/utils/snackbar_helper.dart';
import 'package:hesabix_ui/widgets/invoice/invoice_fx_dual_totals_banner.dart';
import 'package:hesabix_ui/services/bytes_export/bytes_export_service.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

class PublicInvoiceShareLinkPage extends StatefulWidget {
  final String code;
  /// پارامترهای بازگشت از درگاه (?payment_status=...)
  final Map<String, String> paymentReturnQuery;

  const PublicInvoiceShareLinkPage({
    super.key,
    required this.code,
    this.paymentReturnQuery = const {},
  });

  @override
  State<PublicInvoiceShareLinkPage> createState() => _PublicInvoiceShareLinkPageState();
}

class _PublicInvoiceShareLinkPageState extends State<PublicInvoiceShareLinkPage> {
  final _service = PublicInvoiceShareService();
  final ScrollController _linesTableHorizontalScroll = ScrollController();
  bool _loading = true;
  String? _error;
  Map<String, dynamic>? _payload;
  /// نمایش عمومی: پیش‌فرض شمسی
  bool _useJalaliCalendar = true;
  bool _payBusy = false;

  @override
  void initState() {
    super.initState();
    _bootstrap();
  }

  Future<void> _bootstrap() async {
    await _fetch();
    await _handlePaymentReturnIfNeeded();
  }

  Future<void> _handlePaymentReturnIfNeeded() async {
    final ps = widget.paymentReturnQuery['payment_status'];
    if (ps != 'success' && ps != 'failed') return;
    if (!mounted) return;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      if (ps == 'success') {
        SnackBarHelper.showSuccess(context, message: AppLocalizations.of(context).pubSharePaymentWasRecorded);
      } else {
        SnackBarHelper.showError(context, message: AppLocalizations.of(context).pubSharePaymentFailedOrWasNotConfirmed);
      }
      if (!mounted) return;
      final clean = '/public/invoice-link/${Uri.encodeComponent(widget.code)}';
      context.go(clean);
    });
  }

  @override
  void dispose() {
    _linesTableHorizontalScroll.dispose();
    super.dispose();
  }

  Future<void> _fetch() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final r = await _service.fetchByCode(widget.code);
      if (!mounted) return;
      setState(() {
        _payload = r;
        _loading = false;
      });
    } on DioException catch (e) {
      if (!mounted) return;
      setState(() {
        _error = ErrorExtractor.userMessage(e);
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = ErrorExtractor.userMessage(e);
        _loading = false;
      });
    }
  }

  NumberFormat _intFmt() => NumberFormat('#,##0', 'fa_IR');
  NumberFormat _decFmt() => NumberFormat('#,##0.##', 'fa_IR');

  String _formatInt(num? n) {
    if (n == null) return '—';
    return _intFmt().format(n);
  }

  String _formatAmount(num? n) {
    if (n == null) return '—';
    if (n == n.roundToDouble()) {
      return _intFmt().format(n);
    }
    return _decFmt().format(n);
  }

  String _formatDateField(dynamic raw) {
    if (raw == null) return '—';
    final s = raw.toString();
    if (s.isEmpty) return '—';
    final dt = DateTime.tryParse(s);
    if (dt == null) return s;
    return HesabixDateUtils.formatForDisplay(dt.toLocal(), _useJalaliCalendar);
  }

  String _formatDateTimeField(dynamic raw, {Map<String, dynamic>? map, String key = 'registered_at'}) {
    if (map != null) {
      final display = resolveApiDateTimeDisplay(map, key);
      if (display.isNotEmpty) return display;
    }
    if (raw == null) return '—';
    final s = raw.toString();
    if (s.isEmpty) return '—';
    if (RegExp(r'^\d{4}/').hasMatch(s.trim())) return s;
    try {
      final dt = s.endsWith('Z') ? DateTime.parse(s).toLocal() : DateTime.parse(s);
      return HesabixDateUtils.formatDateTime(dt, _useJalaliCalendar);
    } catch (_) {
      return s;
    }
  }

  String _documentTypeLabel(String? type) {
    if (type == null || type.isEmpty) return '—';
    final parsed = InvoiceType.fromValue(type);
    if (parsed != null) return parsed.label;
    return type;
  }

  String? _currencySuffix(String? code) {
    final t = code?.trim();
    if (t == null || t.isEmpty) return null;
    return t;
  }

  Future<void> _openPhone(String? raw) async {
    final s = (raw ?? '').replaceAll(RegExp(r'[^0-9+]'), '');
    if (s.isEmpty) return;
    final uri = Uri(scheme: 'tel', path: s);
    if (await canLaunchUrl(uri)) {
      await launchUrl(uri);
    }
  }

  Future<void> _copyToClipboard(String text) async {
    if (text.isEmpty) return;
    await Clipboard.setData(ClipboardData(text: text));
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(AppLocalizations.of(context).pubShareCopied)),
    );
  }

  Future<void> _exportPdf() async {
    try {
      final bytes = await _service.fetchPdfByCode(
        widget.code,
        calendarType: _useJalaliCalendar ? 'jalali' : 'gregorian',
      );
      if (bytes.isEmpty) return;
      final name = 'invoice_${widget.code}.pdf';
      final result = await BytesExportService.export(
        bytes: bytes,
        filename: name,
        mimeType: 'application/pdf',
        mode: BytesExportMode.share,
      );
      if (!mounted) return;
      BytesExportService.showFeedback(
        context,
        result,
        successOverride: AppLocalizations.of(context).pubSharePdfIsReady,
      );
    } on DioException catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(ErrorExtractor.userMessage(e))),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(ErrorExtractor.userMessage(e))),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      backgroundColor: theme.colorScheme.surface,
      appBar: AppBar(
        title: Text(AppLocalizations.of(context).pubShareViewInvoice),
        actions: [
          IconButton(
            onPressed: _fetch,
            icon: const Icon(Icons.refresh),
            tooltip: AppLocalizations.of(context).pubShareReload,
          ),
        ],
      ),
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 1024),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 16),
              child: _buildBody(theme),
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildBody(ThemeData theme) {
    if (_loading) {
      return Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          CircularProgressIndicator(),
          SizedBox(height: 16),
          Text(AppLocalizations.of(context).pubShareLoading),
        ],
      );
    }
    if (_error != null) {
      return Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(Icons.error_outline, size: 64, color: theme.colorScheme.error),
          const SizedBox(height: 12),
          Text(
            _error!,
            textAlign: TextAlign.center,
            style: TextStyle(color: theme.colorScheme.error),
          ),
          const SizedBox(height: 16),
          FilledButton.icon(
            onPressed: _fetch,
            icon: const Icon(Icons.refresh),
            label: Text(AppLocalizations.of(context).pubShareTryAgain),
          ),
        ],
      );
    }
    final data = _payload;
    if (data == null) {
      return Center(child: Text(AppLocalizations.of(context).pubShareNoData));
    }
    final business = data['business'] as Map<String, dynamic>?;
    final invoice = data['invoice'] as Map<String, dynamic>?;
    final installments = data['installments'] as Map<String, dynamic>?;
    final auth = data['authenticity'] as Map<String, dynamic>?;
    final shareLink = data['share_link'] as Map<String, dynamic>?;
    if (invoice == null) {
      return Center(child: Text(AppLocalizations.of(context).pubShareInvoiceNotFound));
    }

    final lines = (invoice['product_lines'] as List<dynamic>?) ?? const [];
    final extra = (invoice['extra_info'] as Map<String, dynamic>?) ?? const {};
    final totals = (extra['totals'] as Map<String, dynamic>?) ?? const {};
    final adjustmentsRaw = extra['invoice_adjustments'];
    final adjustments = adjustmentsRaw is List
        ? adjustmentsRaw
            .whereType<Map>()
            .map((e) => Map<String, dynamic>.from(e))
            .toList()
        : const <Map<String, dynamic>>[];
    final currency = invoice['currency_code']?.toString();
    final curSuffix = _currencySuffix(currency);

    return LayoutBuilder(
      builder: (context, constraints) {
        return SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              _buildCalendarToggle(theme),
              const SizedBox(height: 12),
              if (auth != null) _buildAuthenticityCard(theme, auth),
              if (auth != null) const SizedBox(height: 16),
              if (shareLink != null) _buildShareLinkCard(theme, shareLink),
              if (shareLink != null) const SizedBox(height: 16),
              if (business != null) _buildBusinessCard(theme, business),
              if (business != null) const SizedBox(height: 16),
              _buildInvoiceHeaderCard(theme, invoice, curSuffix),
              const SizedBox(height: 16),
              _buildMetaRows(theme, invoice, extra),
              const SizedBox(height: 16),
              _buildLinesSection(
                theme: theme,
                lines: lines,
                currencySuffix: curSuffix,
              ),
              if (adjustments.isNotEmpty) ...[
                const SizedBox(height: 16),
                _buildAdjustmentsSection(theme, adjustments),
              ],
              const SizedBox(height: 16),
              _buildTotalsCard(theme, totals, curSuffix, adjustments: adjustments),
              if (_fxDualBanner(business, invoice) != null) ...[
                const SizedBox(height: 8),
                _fxDualBanner(business, invoice)!,
              ],
              if (_showOnlinePayment(data)) ...[
                const SizedBox(height: 16),
                _buildOnlinePaymentCard(theme, data, curSuffix),
              ],
              if ((installments?['has_installments'] == true)) ...[
                const SizedBox(height: 16),
                _buildInstallmentsCard(theme, installments!, curSuffix),
              ],
              const SizedBox(height: 32),
              Align(
                alignment: Alignment.center,
                child: Text(
                  AppLocalizations.of(context).pubShareThisPageOnlyShowsTheInvoice,
                  style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.outline),
                  textAlign: TextAlign.center,
                ),
              ),
            ],
          ),
        );
      },
    );
  }

  Widget _buildCalendarToggle(ThemeData theme) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final narrow = constraints.maxWidth < 520;
        final calendar = SegmentedButton<bool>(
          segments: [
            ButtonSegment<bool>(
              value: true,
              label: Text(AppLocalizations.of(context).pubShareJalali),
              icon: Icon(Icons.calendar_month, size: 18),
            ),
            ButtonSegment<bool>(
              value: false,
              label: Text(AppLocalizations.of(context).pubShareGregorian),
              icon: Icon(Icons.event, size: 18),
            ),
          ],
          selected: {_useJalaliCalendar},
          onSelectionChanged: (set) {
            setState(() => _useJalaliCalendar = set.first);
          },
        );
        final invoiceBtn = FilledButton.icon(
          onPressed: _loading ? null : _exportPdf,
          icon: const Icon(Icons.picture_as_pdf_outlined, size: 20),
          label: Text(AppLocalizations.of(context).pubShareGetInvoice),
        );
        if (narrow) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              calendar,
              const SizedBox(height: 12),
              invoiceBtn,
            ],
          );
        }
        return Row(
          crossAxisAlignment: CrossAxisAlignment.center,
          children: [
            Expanded(child: Align(alignment: AlignmentDirectional.centerStart, child: invoiceBtn)),
            const SizedBox(width: 12),
            calendar,
          ],
        );
      },
    );
  }

  Widget _buildAuthenticityCard(ThemeData theme, Map<String, dynamic> auth) {
    return Card(
      color: theme.colorScheme.primaryContainer.withValues(alpha: 0.4),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.verified_outlined, color: theme.colorScheme.primary, size: 28),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                BrandConfig.rebrand(
                  auth['message_fa']?.toString() ??
                      AppLocalizations.of(context).pubShareThisInvoiceIsRecordedInHesabix,
                ),
                style: theme.textTheme.bodyLarge?.copyWith(
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildShareLinkCard(ThemeData theme, Map<String, dynamic> share) {
    final shortUrl = share['short_url']?.toString();
    final status = share['status']?.toString();
    final expires = share['expires_at']?.toString();
    final remaining = share['remaining_hours'];
    final views = share['view_count'];
    final maxViews = share['max_view_count'];
    final lastView = share['last_view_at']?.toString();

    String? expLine;
    if (expires != null && expires.isNotEmpty) {
      final dt = DateTime.tryParse(expires);
      if (dt != null) {
        final label = HesabixDateUtils.formatDateTime(dt.toLocal(), _useJalaliCalendar);
        if (remaining is num) {
          final h = _formatInt(remaining.round());
          expLine = AppLocalizations.of(context).pubShareLinkExpiresP0AboutP1Hours('${label}', '${h}');
        } else {
          expLine = AppLocalizations.of(context).pubShareLinkExpiresP0('${label}');
        }
      }
    } else {
      expLine = AppLocalizations.of(context).pubShareLinkExpiryUnlimited;
    }

    return Card(
      elevation: 1,
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              AppLocalizations.of(context).pubShareShareLink,
              style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.bold),
            ),
            if (status != null && status.isNotEmpty) ...[
              const SizedBox(height: 4),
              Text(AppLocalizations.of(context).pubShareStatusP0('${status}'), style: theme.textTheme.bodySmall),
            ],
            if (expLine != null) ...[
              const SizedBox(height: 4),
              Text(expLine, style: theme.textTheme.bodySmall),
            ],
            if (views != null) ...[
              const SizedBox(height: 4),
              Text(
                maxViews != null
                    ? AppLocalizations.of(context).pubShareViewsP0OfP1('${_formatInt(_asNum(views) ?? 0)}', '${_formatInt(_asNum(maxViews) ?? 0)}')
                    : AppLocalizations.of(context).pubShareViewsP0('${_formatInt(_asNum(views) ?? 0)}'),
                style: theme.textTheme.bodySmall,
              ),
            ],
            if (lastView != null && lastView.isNotEmpty) ...[
              const SizedBox(height: 4),
              Text(
                AppLocalizations.of(context).pubShareLastViewP0('${_formatDateTimeField(lastView)}'),
                style: theme.textTheme.bodySmall,
              ),
            ],
            if (shortUrl != null && shortUrl.isNotEmpty) ...[
              const SizedBox(height: 8),
              SelectableText(
                shortUrl,
                style: theme.textTheme.bodySmall?.copyWith(
                  color: theme.colorScheme.secondary,
                  fontWeight: FontWeight.w500,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  num? _asNum(dynamic v) {
    if (v is num) return v;
    return num.tryParse(v.toString());
  }

  bool _businessHasLogo(Map<String, dynamic> b) => b['has_logo'] == true;

  String _invoiceShareLogoImageUrl() {
    final base = AppConfig.apiBaseUrl.replaceAll(RegExp(r'/+$'), '');
    final c = Uri.encodeComponent(widget.code);
    return '$base/api/v1/public/invoice-links/$c/business-logo';
  }

  Widget _buildBusinessCard(ThemeData theme, Map<String, dynamic> b) {
    final name = b['name']?.toString() ?? '—';
    final address = b['address']?.toString();
    final phone = b['phone']?.toString();
    final mobile = b['mobile']?.toString();
    final showLogo = _businessHasLogo(b);

    return Card(
      elevation: 1,
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (showLogo) ...[
              Center(
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(8),
                  child: Image.network(
                    _invoiceShareLogoImageUrl(),
                    height: 76,
                    fit: BoxFit.contain,
                    errorBuilder: (_, __, ___) => Icon(
                      Icons.storefront_outlined,
                      size: 56,
                      color: theme.colorScheme.primary,
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 14),
            ],
            Text(
              AppLocalizations.of(context).pubShareBusiness,
              style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 12),
            _businessInfoRow(
              theme,
              Icons.storefront_outlined,
              name,
              onCopy: () => _copyToClipboard(name),
            ),
            if (address != null && address.isNotEmpty)
              _businessInfoRow(
                theme,
                Icons.location_on_outlined,
                address,
                onCopy: () => _copyToClipboard(address),
              ),
            if (phone != null && phone.isNotEmpty)
              _businessInfoRow(
                theme,
                Icons.phone_outlined,
                phone,
                onTap: () => _openPhone(phone),
                onCopy: () => _copyToClipboard(phone),
              ),
            if (mobile != null && mobile.isNotEmpty)
              _businessInfoRow(
                theme,
                Icons.smartphone_outlined,
                mobile,
                onTap: () => _openPhone(mobile),
                onCopy: () => _copyToClipboard(mobile),
              ),
          ],
        ),
      ),
    );
  }

  Widget _businessInfoRow(
    ThemeData theme,
    IconData icon,
    String value, {
    VoidCallback? onTap,
    VoidCallback? onCopy,
  }) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 20, color: theme.colorScheme.primary),
          const SizedBox(width: 8),
          Expanded(
            child: InkWell(
              onTap: onTap,
              child: Text(value, style: theme.textTheme.bodyMedium),
            ),
          ),
          if (onCopy != null)
            IconButton(
              icon: const Icon(Icons.copy, size: 18),
              tooltip: AppLocalizations.of(context).pubShareCopy,
              onPressed: onCopy,
            ),
        ],
      ),
    );
  }

  Widget _buildInvoiceHeaderCard(
    ThemeData theme,
    Map<String, dynamic> inv,
    String? curSuffix,
  ) {
    final code = inv['code']?.toString() ?? '—';
    final docType = _documentTypeLabel(inv['document_type']?.toString());
    return Card(
      elevation: 2,
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              AppLocalizations.of(context).pubShareInvoiceP0('${code}'),
              style: theme.textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 6),
            Text(
              docType,
              style: theme.textTheme.titleMedium?.copyWith(color: theme.colorScheme.primary),
            ),
            if (curSuffix != null) ...[
              const SizedBox(height: 4),
              Text(AppLocalizations.of(context).pubShareCurrencyP0('${curSuffix}'), style: theme.textTheme.bodySmall),
            ],
            if (inv['is_proforma'] == true) ...[
              const SizedBox(height: 6),
              Chip(
                label: Text(AppLocalizations.of(context).pubShareProforma),
                visualDensity: VisualDensity.compact,
                materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _buildMetaRows(
    ThemeData theme,
    Map<String, dynamic> inv,
    Map<String, dynamic> extra,
  ) {
    final rows = <_MetaPair>[
      _MetaPair(AppLocalizations.of(context).pubShareDocumentDate, _formatDateField(inv['document_date'])),
      _MetaPair(AppLocalizations.of(context).pubShareRecordedAt, _formatDateTimeField(inv['registered_at'], map: inv, key: 'registered_at')),
    ];

    final due = extra['due_date'];
    if (due != null && due.toString().isNotEmpty) {
      rows.add(_MetaPair(AppLocalizations.of(context).pubShareDueDate, _formatDateField(due)));
    }

    final desc = inv['description']?.toString();
    if (desc != null && desc.isNotEmpty) {
      rows.add(_MetaPair(AppLocalizations.of(context).pubShareDescription, desc));
    }

    final project = inv['project_name']?.toString();
    if (project != null && project.isNotEmpty) {
      rows.add(_MetaPair(AppLocalizations.of(context).pubShareProject, project));
    }

    final createdBy = inv['created_by_name']?.toString();
    if (createdBy != null && createdBy.isNotEmpty) {
      rows.add(_MetaPair(AppLocalizations.of(context).pubShareCreatedBy, createdBy));
    }

    final tags = inv['tags'] as List<dynamic>?;
    if (tags != null && tags.isNotEmpty) {
      rows.add(_MetaPair(AppLocalizations.of(context).pubShareTags, tags.map((e) => e.toString()).join('، ')));
    }

    return Card(
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Column(
          children: [
            for (final p in rows)
              ListTile(
                title: Text(
                  p.label,
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: theme.colorScheme.onSurfaceVariant,
                  ),
                ),
                subtitle: Text(
                  p.value,
                  style: theme.textTheme.bodyLarge?.copyWith(
                    fontWeight: FontWeight.w500,
                  ),
                ),
                isThreeLine: p.value.length > 80,
              ),
          ],
        ),
      ),
    );
  }

  Widget _buildLinesSection({
    required ThemeData theme,
    required List<dynamic> lines,
    String? currencySuffix,
  }) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(AppLocalizations.of(context).pubShareInvoiceItems, style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold)),
        const SizedBox(height: 8),
        if (lines.isEmpty)
          Card(
            child: Padding(
              padding: const EdgeInsets.all(20),
              child: Text(AppLocalizations.of(context).pubShareNoItemsRecorded, style: theme.textTheme.bodyMedium),
            ),
          )
        else
          _buildLinesTable(theme, lines, currencySuffix),
      ],
    );
  }

  Widget _buildLinesTable(ThemeData theme, List<dynamic> lines, String? currencySuffix) {
    return Card(
      clipBehavior: Clip.antiAlias,
      child: Scrollbar(
        controller: _linesTableHorizontalScroll,
        thumbVisibility: true,
        child: SingleChildScrollView(
          controller: _linesTableHorizontalScroll,
          scrollDirection: Axis.horizontal,
          primary: false,
          child: DataTable(
            headingRowColor: WidgetStatePropertyAll(theme.colorScheme.surfaceContainerHighest),
            columns: [
              DataColumn(label: Text(AppLocalizations.of(context).pubShareRow, style: theme.textTheme.labelLarge)),
              DataColumn(label: Text(AppLocalizations.of(context).pubShareCode, style: theme.textTheme.labelLarge)),
              DataColumn(label: Text(AppLocalizations.of(context).pubShareDescriptionProduct, style: theme.textTheme.labelLarge)),
              DataColumn(
                label: Text(AppLocalizations.of(context).pubShareQtyUnit, style: theme.textTheme.labelLarge),
              ),
              DataColumn(
                label: Text(AppLocalizations.of(context).pubShareUnitPrice, textAlign: TextAlign.end),
                numeric: true,
              ),
              DataColumn(
                label: Text(AppLocalizations.of(context).pubShareDiscount, textAlign: TextAlign.end),
                numeric: true,
              ),
              DataColumn(
                label: Text(AppLocalizations.of(context).pubShareTax, textAlign: TextAlign.end),
                numeric: true,
              ),
              DataColumn(
                label: Text(AppLocalizations.of(context).pubShareLineAmount, textAlign: TextAlign.end),
                numeric: true,
              ),
            ],
            rows: [
              for (var i = 0; i < lines.length; i++)
                if (lines[i] is Map)
                  _dataRow(
                    lines[i] as Map<dynamic, dynamic>,
                    i + 1,
                    currencySuffix,
                  ),
            ],
          ),
        ),
      ),
    );
  }

  DataRow _dataRow(Map<dynamic, dynamic> row, int index, String? currencySuffix) {
    final name = (row['product_name'] ?? row['description'] ?? '-').toString();
    final code = (row['product_code']?.toString() ?? '—');
    final unit = (row['product_main_unit']?.toString() ?? '').trim();
    final qty = _asNum(row['quantity']);
    final qtyText = unit.isNotEmpty ? '${_formatAmount(qty)} $unit' : _formatAmount(qty);
    final up = _asNum(row['unit_price']);
    final disc = _asNum(row['line_discount']);
    final tax = _asNum(row['tax_amount']);
    final lineTotal = _asNum(row['line_total']);
    return DataRow(
      cells: [
        DataCell(Text(_formatInt(index))),
        DataCell(Text(code)),
        DataCell(
          SizedBox(
            width: 200,
            child: Text(
              name,
              maxLines: 3,
              overflow: TextOverflow.ellipsis,
            ),
          ),
        ),
        DataCell(Text(qtyText)),
        DataCell(
          Text(
            up != null ? _formatAmount(up) : '—',
            textAlign: TextAlign.end,
          ),
        ),
        DataCell(
          Text(
            disc != null ? _formatAmount(disc) : '—',
            textAlign: TextAlign.end,
          ),
        ),
        DataCell(
          Text(
            tax != null ? _formatAmount(tax) : '—',
            textAlign: TextAlign.end,
          ),
        ),
        DataCell(
          Text(
            lineTotal != null ? _formatAmount(lineTotal) : '—',
            textAlign: TextAlign.end,
            style: const TextStyle(fontWeight: FontWeight.w600),
          ),
        ),
      ],
    );
  }

  Widget _buildAdjustmentsSection(
    ThemeData theme,
    List<Map<String, dynamic>> rows,
  ) {
    final addBg = SemanticColorResolver.positive(context).withValues(alpha: 0.12);
    final dedBg = SemanticColorResolver.negative(context).withValues(alpha: 0.12);
    final addAccent = SemanticColorResolver.positive(context);
    final dedAccent = SemanticColorResolver.negative(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          AppLocalizations.of(context).pubShareInvoiceAdditionsAndDeductions,
          style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold),
        ),
        const SizedBox(height: 8),
        Card(
          clipBehavior: Clip.antiAlias,
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                for (var i = 0; i < rows.length; i++) ...[
                  _adjustmentRow(
                    theme: theme,
                    row: rows[i],
                    index: i + 1,
                    addBg: addBg,
                    dedBg: dedBg,
                    addAccent: addAccent,
                    dedAccent: dedAccent,
                  ),
                  if (i < rows.length - 1) const SizedBox(height: 8),
                ],
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _adjustmentRow({
    required ThemeData theme,
    required Map<String, dynamic> row,
    required int index,
    required Color addBg,
    required Color dedBg,
    required Color addAccent,
    required Color dedAccent,
  }) {
    final kind = (row['kind']?.toString() ?? '').toLowerCase();
    final isAdd = kind != 'deduction';
    final bg = isAdd ? addBg : dedBg;
    final accent = isAdd ? addAccent : dedAccent;
    final label = isAdd ? AppLocalizations.of(context).pubShareAddition : AppLocalizations.of(context).pubShareDeduction;
    final sign = isAdd ? '+' : '−';

    final amount = _asNum(row['amount']) ?? 0;
    final taxRate = _asNum(row['tax_rate']) ?? 0;
    final taxAmount = _asNum(row['tax_amount']) ?? 0;
    final total = _asNum(row['total']) ?? (amount + taxAmount);
    final accountName = (row['account_name']?.toString() ?? '').trim();
    final accountCode = (row['account_code']?.toString() ?? '').trim();
    final description = (row['description']?.toString() ?? '').trim();
    final accountText = accountName.isEmpty
        ? '—'
        : (accountCode.isEmpty ? accountName : '$accountCode - $accountName');

    return Container(
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: accent.withValues(alpha: 0.35)),
      ),
      padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Text(
                '#$index',
                style: theme.textTheme.labelMedium?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
              const SizedBox(width: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                decoration: BoxDecoration(
                  color: accent.withValues(alpha: 0.15),
                  borderRadius: BorderRadius.circular(999),
                  border: Border.all(color: accent),
                ),
                child: Text(
                  '$sign $label',
                  style: theme.textTheme.labelSmall?.copyWith(
                    color: accent,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
              const Spacer(),
              Text(
                '$sign${_formatAmount(total)}',
                style: theme.textTheme.titleSmall?.copyWith(
                  fontWeight: FontWeight.w700,
                  color: accent,
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Wrap(
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: 16,
            runSpacing: 4,
            children: [
              _adjustmentKv(theme, AppLocalizations.of(context).pubShareAccount, accountText),
              _adjustmentKv(theme, AppLocalizations.of(context).pubShareNetAmount, _formatAmount(amount)),
              if (taxRate > 0)
                _adjustmentKv(theme, AppLocalizations.of(context).pubShareTaxRate, '${_formatAmount(taxRate)}%'),
              if (taxAmount > 0)
                _adjustmentKv(theme, AppLocalizations.of(context).pubShareTax, _formatAmount(taxAmount)),
            ],
          ),
          if (description.isNotEmpty) ...[
            const SizedBox(height: 6),
            Text(
              AppLocalizations.of(context).pubShareDescriptionP0('${description}'),
              style: theme.textTheme.bodySmall?.copyWith(
                color: theme.colorScheme.onSurfaceVariant,
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _adjustmentKv(ThemeData theme, String key, String value) {
    return RichText(
      text: TextSpan(
        style: theme.textTheme.bodySmall,
        children: [
          TextSpan(
            text: '$key: ',
            style: TextStyle(color: theme.colorScheme.onSurfaceVariant),
          ),
          TextSpan(
            text: value,
            style: const TextStyle(fontWeight: FontWeight.w600),
          ),
        ],
      ),
    );
  }

  String _suffix(String? c) => c != null && c.isNotEmpty ? ' ($c)' : '';

  Widget? _fxDualBanner(
    Map<String, dynamic>? business,
    Map<String, dynamic> invoice,
  ) {
    final isMc = business?['is_multi_currency'] == true;
    final fxTotals = invoice['fx_totals'] is Map
        ? Map<String, dynamic>.from(invoice['fx_totals'] as Map)
        : null;
    final baseCurrency = invoice['base_currency'] is Map
        ? Map<String, dynamic>.from(invoice['base_currency'] as Map)
        : null;
    final foreignLabel = invoice['currency_code']?.toString() ??
        invoice['currency_symbol']?.toString() ??
        '';
    final foreignDp = (invoice['currency_decimal_places'] as num?)?.toInt() ?? 0;
    return InvoiceFxDualTotalsBanner.fromInvoicePayload(
      isMultiCurrency: isMc || (fxTotals?['show_dual'] == true),
      fxTotals: fxTotals,
      baseCurrency: baseCurrency,
      foreignCurrencyLabel: foreignLabel,
      foreignDecimalPlaces: foreignDp,
    );
  }

  Widget _buildTotalsCard(
    ThemeData theme,
    Map<String, dynamic> totals,
    String? curSuffix, {
    List<Map<String, dynamic>> adjustments = const [],
  }) {
    final s = _suffix(curSuffix);

    num additionsTotal = 0;
    num deductionsTotal = 0;
    num adjustmentsNet = 0;
    num adjustmentsTax = 0;
    for (final r in adjustments) {
      final kind = (r['kind']?.toString() ?? '').toLowerCase();
      final amt = _asNum(r['amount']) ?? 0;
      final taxAmt = _asNum(r['tax_amount']) ?? 0;
      final total = _asNum(r['total']) ?? (amt + taxAmt);
      final sign = kind == 'deduction' ? -1 : 1;
      adjustmentsNet += amt * sign;
      adjustmentsTax += taxAmt * sign;
      if (kind == 'deduction') {
        deductionsTotal += total;
      } else {
        additionsTotal += total;
      }
    }
    final netRaw = _asNum(totals['net']);
    final hasAdjustments = adjustments.isNotEmpty;
    final num? finalPayable = (netRaw != null)
        ? (netRaw + adjustmentsNet + adjustmentsTax)
        : null;

    return Card(
      elevation: 1,
      color: theme.colorScheme.surfaceContainerLow,
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(AppLocalizations.of(context).pubShareAmountSummary, style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold)),
            if (curSuffix != null) ...[
              SizedBox(height: 4),
              Text(AppLocalizations.of(context).pubShareCurrencyP02('${curSuffix}'), style: theme.textTheme.bodySmall),
            ],
            const SizedBox(height: 8),
            if (totals['gross'] != null) _totRow(AppLocalizations.of(context).pubShareSubtotalP0('${s != '' ? s : ''}'), totals['gross'], theme, negate: false),
            if (totals['discount'] != null) _totRow(AppLocalizations.of(context).pubShareDiscountP0('${s != '' ? s : ''}'), totals['discount'], theme, negate: true),
            if (totals['tax'] != null) _totRow(AppLocalizations.of(context).pubShareTaxP0('${s != '' ? s : ''}'), totals['tax'], theme),
            if (hasAdjustments) ...[
              if (totals.isNotEmpty)
                Divider(
                  color: theme.colorScheme.outlineVariant,
                  height: 16,
                  thickness: 1,
                ),
              if (additionsTotal > 0)
                _totRow(
                  AppLocalizations.of(context).pubShareAdditionsInclTaxP0('${s != '' ? s : ''}'),
                  additionsTotal,
                  theme,
                  color: SemanticColorResolver.positive(context),
                  prefix: '+',
                ),
              if (deductionsTotal > 0)
                _totRow(
                  AppLocalizations.of(context).pubShareDeductionsInclTaxP0('${s != '' ? s : ''}'),
                  deductionsTotal,
                  theme,
                  color: SemanticColorResolver.negative(context),
                  prefix: '−',
                ),
              Divider(
                color: theme.colorScheme.outlineVariant,
                height: 16,
                thickness: 1,
              ),
            ],
            if (finalPayable != null)
              _totRow(
                AppLocalizations.of(context).pubShareAmountDueP0('${s != '' ? s : ''}'),
                finalPayable,
                theme,
                strong: true,
              )
            else if (totals['net'] != null)
              _totRow(
                AppLocalizations.of(context).pubShareAmountDueP0('${s != '' ? s : ''}'),
                invoicePayableTotalFromTotals(Map<String, dynamic>.from(totals)) ?? totals['net'],
                theme,
                strong: true,
              ),
            if (totals.isEmpty && !hasAdjustments)
              Text(AppLocalizations.of(context).pubShareNoTotalsRecorded),
          ],
        ),
      ),
    );
  }

  Widget _totRow(
    String label,
    dynamic value,
    ThemeData theme, {
    bool strong = false,
    bool negate = false,
    Color? color,
    String? prefix,
  }) {
    num? n;
    if (value is num) {
      n = value;
    } else {
      n = num.tryParse(value.toString());
    }
    if (negate && n != null) {
      n = -n;
    }
    final amountText = n != null ? _formatAmount(n) : value.toString();
    final prefixed = (prefix != null && prefix.isNotEmpty)
        ? '$prefix$amountText'
        : amountText;
    final labelStyle = TextStyle(
      fontWeight: strong ? FontWeight.w700 : FontWeight.w400,
      color: color,
    );
    final valueStyle = strong
        ? theme.textTheme.titleSmall?.copyWith(
            fontWeight: FontWeight.bold,
            color: color,
          )
        : (color != null ? TextStyle(color: color) : null);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label, style: labelStyle),
          Text(
            prefixed,
            textAlign: TextAlign.end,
            style: valueStyle,
          ),
        ],
      ),
    );
  }

  String _statusLabel(String? status) {
    switch ((status ?? '').toLowerCase()) {
      case 'paid':
        return AppLocalizations.of(context).pubSharePaid;
      case 'partial':
        return AppLocalizations.of(context).pubSharePartial;
      case 'overdue':
        return AppLocalizations.of(context).pubShareOverdue;
      case 'pending':
      default:
        return AppLocalizations.of(context).pubSharePending;
    }
  }

  bool _showOnlinePayment(Map<String, dynamic> data) {
    final op = data['online_payment'];
    if (op is! Map) return false;
    if (op['enabled'] != true) return false;
    if (op['gateway_configured'] != true) return false;
    final rem = (_asNum(op['remaining']) ?? 0).toDouble();
    return rem > 0.009;
  }

  Widget _buildOnlinePaymentCard(ThemeData theme, Map<String, dynamic> data, String? curSuffix) {
    final op = Map<String, dynamic>.from(data['online_payment'] as Map? ?? {});
    final rem = (_asNum(op['remaining']) ?? 0).toDouble();
    final feePct = (_asNum(op['fee_percent']) ?? 0).toDouble();
    final s = _suffix(curSuffix);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              AppLocalizations.of(context).pubSharePayOnline,
              style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            Text(AppLocalizations.of(context).pubShareAmountDueP0P1('${_formatInt(rem)}', '${s}'), style: theme.textTheme.bodyLarge),
            if (feePct > 0)
              Padding(
                padding: const EdgeInsets.only(top: 4),
                child: Text(
                  AppLocalizations.of(context).pubShareGatewayFeePostedOnTheReceipt('${feePct.toStringAsFixed(feePct.truncateToDouble() == feePct ? 0 : 2)}'),
                  style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.outline),
                ),
              ),
            const SizedBox(height: 12),
            FilledButton.icon(
              onPressed: _payBusy ? null : () => _onOnlinePay(rem, curSuffix),
              icon: _payBusy
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.payment),
              label: Text(_payBusy ? AppLocalizations.of(context).pubShareConnecting : AppLocalizations.of(context).pubSharePayOnline),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _onOnlinePay(double maxRemaining, String? currencyCode) async {
    if (maxRemaining <= 0 || !mounted) return;
    final currency = currencyCode?.trim();
    final currencyLabel = currency != null && currency.isNotEmpty ? ' ($currency)' : '';
    final maxFormatted = _formatInt(maxRemaining);
    final maxHint = currency != null && currency.isNotEmpty ? '$maxFormatted $currency' : maxFormatted;
    final ctrl = TextEditingController(text: formatNumberForInput(maxRemaining.round()));
    double? amount;
    try {
      amount = await showDialog<double>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text(AppLocalizations.of(context).pubSharePaymentAmountP0('${currencyLabel}')),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                AppLocalizations.of(context).pubShareAmountDueP02('${maxHint}'),
                style: Theme.of(ctx).textTheme.bodyMedium,
              ),
              const SizedBox(height: 12),
              TextField(
                controller: ctrl,
                autofocus: true,
                keyboardType: const TextInputType.numberWithOptions(decimal: false),
                inputFormatters: const [
                  EnglishDigitsFormatter(),
                  ThousandsSeparatorInputFormatter(allowDecimal: false),
                ],
                decoration: InputDecoration(
                  labelText: AppLocalizations.of(context).pubShareAmount,
                  hintText: AppLocalizations.of(context).pubShareMaximumP0('${maxHint}'),
                  suffixText: currency,
                ),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: Text(AppLocalizations.of(context).pubShareCancel)),
            FilledButton(
              onPressed: () {
                final v = parseFormattedDouble(ctrl.text);
                if (v == null || v <= 0) {
                  ScaffoldMessenger.of(ctx).showSnackBar(
                    SnackBar(content: Text(AppLocalizations.of(context).pubShareEnterAValidAmount)),
                  );
                  return;
                }
                if (v - maxRemaining > 0.01) {
                  ScaffoldMessenger.of(ctx).showSnackBar(
                    SnackBar(content: Text(AppLocalizations.of(context).pubShareAmountCannotExceedTheBalanceP0('${maxHint}'))),
                  );
                  return;
                }
                Navigator.pop(ctx, v);
              },
              child: Text(AppLocalizations.of(context).pubShareContinueToGateway),
            ),
          ],
        ),
      );
    } finally {
      ctrl.dispose();
    }
    if (amount == null || !mounted) return;
    setState(() => _payBusy = true);
    try {
      final res = await _service.startOnlinePayment(widget.code, amount);
      final url = res['payment_url']?.toString();
      if (url == null || url.isEmpty) {
        throw Exception(AppLocalizations.of(context).pubShareGatewayLinkWasNotReceived);
      }
      final uri = Uri.parse(url);
      if (await canLaunchUrl(uri)) {
        await launchUrl(uri, mode: LaunchMode.externalApplication);
      } else {
        throw Exception(AppLocalizations.of(context).pubShareTheGatewayLinkCouldNotBe);
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(ErrorExtractor.userMessage(e)),
            backgroundColor: Theme.of(context).colorScheme.error,
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _payBusy = false);
    }
  }

  Widget _buildInstallmentsCard(
    ThemeData theme,
    Map<String, dynamic> installments,
    String? curSuffix,
  ) {
    final summary = installments['summary'] as Map<String, dynamic>?;
    final schedule = (installments['schedule'] as List<dynamic>?) ?? const [];
    final s = _suffix(curSuffix);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              AppLocalizations.of(context).pubShareInstallmentDetails,
              style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            if (summary != null) ...[
              _totRow(AppLocalizations.of(context).pubShareInstallments, summary['installment_count'], theme),
              _totRow(AppLocalizations.of(context).pubSharePaidCount, summary['paid_count'], theme),
              _totRow(AppLocalizations.of(context).pubShareOverdueCount, summary['overdue_count'], theme),
              _totRow(AppLocalizations.of(context).pubShareDownPaymentP0('${s != '' ? s : ''}'), summary['down_payment'], theme),
              _totRow(AppLocalizations.of(context).pubSharePrincipalTotalP0('${s != '' ? s : ''}'), summary['principal_total'], theme),
              _totRow(AppLocalizations.of(context).pubShareInterestTotalP0('${s != '' ? s : ''}'), summary['interest_total'], theme),
              _totRow(AppLocalizations.of(context).pubShareGrandTotalP0('${s != '' ? s : ''}'), summary['grand_total'], theme),
              _totRow(AppLocalizations.of(context).pubSharePaidP0('${s != '' ? s : ''}'), summary['paid_total'], theme),
              _totRow(AppLocalizations.of(context).pubShareBalanceP0('${s != '' ? s : ''}'), summary['remaining_total'], theme, strong: true),
              const Divider(height: 24),
            ],
            if (schedule.isEmpty)
              Text(AppLocalizations.of(context).pubShareNoInstallmentScheduleIsRecorded)
            else
              SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: DataTable(
                  columns: [
                    DataColumn(label: Text(AppLocalizations.of(context).pubShareInstallment)),
                    DataColumn(label: Text(AppLocalizations.of(context).pubShareDueDate)),
                    DataColumn(label: Text(AppLocalizations.of(context).pubSharePrincipal), numeric: true),
                    DataColumn(label: Text(AppLocalizations.of(context).pubShareInterest), numeric: true),
                    DataColumn(label: Text(AppLocalizations.of(context).pubShareAmount), numeric: true),
                    DataColumn(label: Text(AppLocalizations.of(context).pubSharePayment), numeric: true),
                    DataColumn(label: Text(AppLocalizations.of(context).pubShareBalance), numeric: true),
                    DataColumn(label: Text(AppLocalizations.of(context).pubShareStatus)),
                  ],
                  rows: [
                    for (final raw in schedule)
                      if (raw is Map)
                        DataRow(
                          cells: [
                            DataCell(Text(_formatInt(_asNum(raw['seq'])))),
                            DataCell(Text(_formatDateField(raw['due_date']))),
                            DataCell(Text(_formatAmount(_asNum(raw['principal'])))),
                            DataCell(Text(_formatAmount(_asNum(raw['interest'])))),
                            DataCell(Text(_formatAmount(_asNum(raw['total'])))),
                            DataCell(Text(_formatAmount(_asNum(raw['paid_amount'])))),
                            DataCell(Text(_formatAmount(_asNum(raw['remaining'])))),
                            DataCell(Text(_statusLabel(raw['status']?.toString()))),
                          ],
                        ),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _MetaPair {
  const _MetaPair(this.label, this.value);
  final String label;
  final String value;
}
