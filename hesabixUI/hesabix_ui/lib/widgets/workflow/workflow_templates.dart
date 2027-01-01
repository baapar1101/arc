import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import '../../l10n/app_localizations.dart';

/// کلاس برای مدیریت Workflow Templates
class WorkflowTemplates {
  /// دریافت لیست templateهای موجود (localized)
  static List<WorkflowTemplate> getLocalizedTemplates(AppLocalizations t) {
    return _buildTemplates(
      (id) => _localizedName(id, t),
      (id) => _localizedDesc(id, t),
      (id) => _localizedCategory(id, t),
    );
  }

  static String _localizedName(String id, AppLocalizations t) {
    switch (id) {
      case 'invoice_sales_notification': return t.workflowTemplateInvoiceSalesName;
      case 'inventory_low_alert': return t.workflowTemplateInventoryLowName;
      case 'receipt_payment_log': return t.workflowTemplateReceiptPaymentName;
      case 'person_welcome': return t.workflowTemplatePersonWelcomeName;
      case 'crm_new_lead_notify': return t.workflowTemplateCrmNewLeadNotifyName;
      case 'crm_deal_won_log': return t.workflowTemplateCrmDealWonLogName;
      case 'receipt_payment_updated_notify': return t.workflowTemplateReceiptUpdatedNotifyName;
      case 'invoice_amount_branch': return t.workflowTemplateInvoiceAmountBranchName;
      default: return t.workflowTemplateDefault;
    }
  }

  static String _localizedDesc(String id, AppLocalizations t) {
    switch (id) {
      case 'invoice_sales_notification': return t.workflowTemplateInvoiceSalesDesc;
      case 'inventory_low_alert': return t.workflowTemplateInventoryLowDesc;
      case 'receipt_payment_log': return t.workflowTemplateReceiptPaymentDesc;
      case 'person_welcome': return t.workflowTemplatePersonWelcomeDesc;
      case 'crm_new_lead_notify': return t.workflowTemplateCrmNewLeadNotifyDesc;
      case 'crm_deal_won_log': return t.workflowTemplateCrmDealWonLogDesc;
      case 'receipt_payment_updated_notify': return t.workflowTemplateReceiptUpdatedNotifyDesc;
      case 'invoice_amount_branch': return t.workflowTemplateInvoiceAmountBranchDesc;
      default: return '';
    }
  }

  static String _localizedCategory(String id, AppLocalizations t) {
    switch (id) {
      case 'invoice_sales_notification': return t.workflowCategoryInvoice;
      case 'inventory_low_alert': return t.workflowCategoryInventory;
      case 'receipt_payment_log': return t.workflowCategoryFinancial;
      case 'person_welcome': return t.workflowCategoryPersons;
      case 'crm_new_lead_notify':
      case 'crm_deal_won_log':
        return t.workflowCategoryCrm;
      case 'receipt_payment_updated_notify':
        return t.workflowCategoryFinancial;
      case 'invoice_amount_branch':
        return t.workflowCategoryInvoice;
      default: return t.workflowTemplateDefault;
    }
  }

  static List<WorkflowTemplate> _buildTemplates(
    String Function(String id) nameFn,
    String Function(String id) descFn,
    String Function(String id) categoryFn,
  ) {
    return [
      WorkflowTemplate(
        id: 'invoice_sales_notification',
        name: nameFn('invoice_sales_notification'),
        description: descFn('invoice_sales_notification'),
        triggerType: 'invoice.sales.created',
        category: categoryFn('invoice_sales_notification'),
        icon: Icons.receipt,
        workflowData: {
          'nodes': [
            {
              'id': 'trigger_1',
              'type': 'trigger',
              'label': 'ایجاد فاکتور فروش',
              'key': 'invoice.sales.created',
              'position': {'x': 100, 'y': 100},
              'config': {
                'trigger_type': 'invoice.sales.created',
                'enabled': true,
                'min_amount': null,
                'status_filter': ['confirmed'],
              },
            },
            {
              'id': 'action_1',
              'type': 'action',
              'label': appL10n().workflowSendEmailActionName,
              'key': 'send_email',
              'position': {'x': 100, 'y': 250},
              'config': {
                'action_type': 'send_email',
                'to': '\$trigger_1.person_email',
                'subject': 'فاکتور فروش شماره \$trigger_1.invoice_number',
                'body': 'فاکتور فروش شما با مبلغ \$trigger_1.total_amount ایجاد شد.',
              },
            },
            {
              'id': 'action_2',
              'type': 'action',
              'label': 'ارسال تلگرام',
              'key': 'send_telegram',
              'position': {'x': 100, 'y': 400},
              'config': {
                'action_type': 'send_telegram',
                'user_id': '\$trigger_1.user_id',
                'message': 'فاکتور فروش شما ایجاد شد. شماره: \$trigger_1.invoice_number',
              },
            },
          ],
          'connections': [
            {'source': 'trigger_1', 'target': 'action_1'},
            {'source': 'action_1', 'target': 'action_2'},
          ],
        },
      ),
      WorkflowTemplate(
        id: 'inventory_low_alert',
        name: nameFn('inventory_low_alert'),
        description: descFn('inventory_low_alert'),
        triggerType: 'inventory.low',
        category: categoryFn('inventory_low_alert'),
        icon: Icons.inventory_2,
        workflowData: {
          'nodes': [
            {
              'id': 'trigger_1',
              'type': 'trigger',
              'label': 'موجودی کم',
              'key': 'inventory.low',
              'position': {'x': 100, 'y': 100},
              'config': {
                'trigger_type': 'inventory.low',
                'enabled': true,
                'threshold_type': 'fixed',
                'threshold_value': 10,
              },
            },
            {
              'id': 'action_1',
              'type': 'action',
              'label': 'ایجاد Notification',
              'key': 'create_notification',
              'position': {'x': 100, 'y': 250},
              'config': {
                'action_type': 'create_notification',
                'event_key': 'inventory.low',
                'title': appL10n().workflowTemplateInventoryLowName,
                'message': 'موجودی محصول \$trigger_1.product_name به \$trigger_1.current_quantity رسیده است.',
                'channels': ['inapp', 'email'],
                'priority': 'high',
              },
            },
          ],
          'connections': [
            {'source': 'trigger_1', 'target': 'action_1'},
          ],
        },
      ),
      WorkflowTemplate(
        id: 'receipt_payment_log',
        name: nameFn('receipt_payment_log'),
        description: descFn('receipt_payment_log'),
        triggerType: 'receipt_payment.created',
        category: categoryFn('receipt_payment_log'),
        icon: Icons.payment,
        workflowData: {
          'nodes': [
            {
              'id': 'trigger_1',
              'type': 'trigger',
              'label': 'ایجاد دریافت/پرداخت',
              'key': 'receipt_payment.created',
              'position': {'x': 100, 'y': 100},
              'config': {
                'trigger_type': 'receipt_payment.created',
                'enabled': true,
                'min_amount': 1000000, // فقط برای مبالغ بالای 1 میلیون
              },
            },
            {
              'id': 'action_1',
              'type': 'action',
              'label': 'ثبت لاگ',
              'key': 'log',
              'position': {'x': 100, 'y': 250},
              'config': {
                'action_type': 'log',
                'level': 'info',
                'message': 'دریافت/پرداخت ثبت شد: \$trigger_1.amount',
                'include_context': true,
              },
            },
          ],
          'connections': [
            {'source': 'trigger_1', 'target': 'action_1'},
          ],
        },
      ),
      WorkflowTemplate(
        id: 'person_welcome',
        name: nameFn('person_welcome'),
        description: descFn('person_welcome'),
        triggerType: 'person.created',
        category: categoryFn('person_welcome'),
        icon: Icons.person_add,
        workflowData: {
          'nodes': [
            {
              'id': 'trigger_1',
              'type': 'trigger',
              'label': appL10n().aiToolCreatePerson,
              'key': 'person.created',
              'position': {'x': 100, 'y': 100},
              'config': {
                'trigger_type': 'person.created',
                'enabled': true,
                'person_type': 'customer',
              },
            },
            {
              'id': 'action_1',
              'type': 'action',
              'label': 'ارسال ایمیل خوش‌آمدگویی',
              'key': 'send_email',
              'position': {'x': 100, 'y': 250},
              'config': {
                'action_type': 'send_email',
                'to': '\$trigger_1.email',
                'subject': 'خوش آمدید به سیستم ما',
                'body': 'سلام \$trigger_1.name، به سیستم ما خوش آمدید!',
              },
            },
          ],
          'connections': [
            {'source': 'trigger_1', 'target': 'action_1'},
          ],
        },
      ),
      WorkflowTemplate(
        id: 'crm_new_lead_notify',
        name: nameFn('crm_new_lead_notify'),
        description: descFn('crm_new_lead_notify'),
        triggerType: 'crm.lead.created',
        category: categoryFn('crm_new_lead_notify'),
        icon: Icons.campaign,
        workflowData: {
          'nodes': [
            {
              'id': 'trigger_1',
              'type': 'trigger',
              'label': appL10n().crmLdNewLead,
              'key': 'crm.lead.created',
              'position': {'x': 100, 'y': 100},
              'config': {
                'trigger_type': 'crm.lead.created',
                'enabled': true,
              },
            },
            {
              'id': 'action_1',
              'type': 'action',
              'label': 'اعلان داخلی',
              'key': 'create_notification',
              'position': {'x': 100, 'y': 260},
              'config': {
                'action_type': 'create_notification',
                'event_key': 'crm.lead.created',
                'title': 'سرنخ جدید: \$trigger_1.name',
                'message': 'سرنخ \$trigger_1.name ثبت شد. کد: \$trigger_1.lead_code',
                'channels': ['inapp'],
                'priority': 'normal',
              },
            },
          ],
          'connections': [
            {'source': 'trigger_1', 'target': 'action_1'},
          ],
        },
      ),
      WorkflowTemplate(
        id: 'crm_deal_won_log',
        name: nameFn('crm_deal_won_log'),
        description: descFn('crm_deal_won_log'),
        triggerType: 'crm.deal.closed',
        category: categoryFn('crm_deal_won_log'),
        icon: Icons.emoji_events_outlined,
        workflowData: {
          'nodes': [
            {
              'id': 'trigger_1',
              'type': 'trigger',
              'label': 'بستن معامله (برنده)',
              'key': 'crm.deal.closed',
              'position': {'x': 100, 'y': 100},
              'config': {
                'trigger_type': 'crm.deal.closed',
                'enabled': true,
                'won_only': true,
              },
            },
            {
              'id': 'action_1',
              'type': 'action',
              'label': 'ثبت لاگ',
              'key': 'log',
              'position': {'x': 100, 'y': 260},
              'config': {
                'action_type': 'log',
                'level': 'info',
                'message': 'معامله برنده بسته شد: \$trigger_1.title مبلغ \$trigger_1.amount',
                'include_context': true,
              },
            },
          ],
          'connections': [
            {'source': 'trigger_1', 'target': 'action_1'},
          ],
        },
      ),
      WorkflowTemplate(
        id: 'receipt_payment_updated_notify',
        name: nameFn('receipt_payment_updated_notify'),
        description: descFn('receipt_payment_updated_notify'),
        triggerType: 'receipt_payment.updated',
        category: categoryFn('receipt_payment_updated_notify'),
        icon: Icons.edit_note,
        workflowData: {
          'nodes': [
            {
              'id': 'trigger_1',
              'type': 'trigger',
              'label': 'ویرایش دریافت/پرداخت',
              'key': 'receipt_payment.updated',
              'position': {'x': 100, 'y': 100},
              'config': {
                'trigger_type': 'receipt_payment.updated',
                'enabled': true,
              },
            },
            {
              'id': 'action_1',
              'type': 'action',
              'label': 'اعلان ویرایش',
              'key': 'create_notification',
              'position': {'x': 100, 'y': 280},
              'config': {
                'action_type': 'create_notification',
                'event_key': 'receipt_payment.updated',
                'title': 'ویرایش دریافت/پرداخت',
                'message': r'سند ویرایش شد. مبلغ: $trigger_1.amount',
                'channels': ['inapp'],
                'priority': 'normal',
              },
            },
          ],
          'connections': [
            {'source': 'trigger_1', 'target': 'action_1'},
          ],
        },
      ),
      WorkflowTemplate(
        id: 'invoice_amount_branch',
        name: nameFn('invoice_amount_branch'),
        description: descFn('invoice_amount_branch'),
        triggerType: 'invoice.sales.created',
        category: categoryFn('invoice_amount_branch'),
        icon: Icons.account_tree,
        workflowData: {
          'nodes': [
            {
              'id': 'trigger_1',
              'type': 'trigger',
              'label': 'فاکتور فروش جدید',
              'key': 'invoice.sales.created',
              'position': {'x': 100, 'y': 60},
              'config': {
                'trigger_type': 'invoice.sales.created',
                'enabled': true,
                'status_filter': ['confirmed'],
              },
            },
            {
              'id': 'cond_1',
              'type': 'condition',
              'key': 'condition.if',
              'label': r'مبلغ ≥ ۱۰ میلیون تومان؟',
              'position': {'x': 100, 'y': 200},
              'config': {
                'condition_type': 'simple',
                'left_value': r'$trigger_1.total_amount',
                'operator': '>=',
                'right_value': 10000000,
              },
            },
            {
              'id': 'action_high',
              'type': 'action',
              'label': 'اعلان مبلغ بالا',
              'key': 'create_notification',
              'position': {'x': 320, 'y': 360},
              'config': {
                'action_type': 'create_notification',
                'event_key': 'invoice.high_amount',
                'title': 'فاکتور پرمبلغ',
                'message': r'فاکتور فروش با مبلغ $trigger_1.total_amount ثبت شد.',
                'channels': ['inapp'],
                'priority': 'high',
              },
            },
            {
              'id': 'action_low',
              'type': 'action',
              'label': 'ثبت لاگ',
              'key': 'log',
              'position': {'x': 80, 'y': 360},
              'config': {
                'action_type': 'log',
                'level': 'info',
                'message': r'فاکتور عادی: $trigger_1.invoice_number',
                'include_context': false,
              },
            },
          ],
          'connections': [
            {'source': 'trigger_1', 'target': 'cond_1'},
            {'source': 'cond_1', 'target': 'action_high', 'sourceHandle': 'true'},
            {'source': 'cond_1', 'target': 'action_low', 'sourceHandle': 'false'},
          ],
        },
      ),
    ];
  }

  static Map<String, String> get _fallbackNames => {
    'invoice_sales_notification': appL10n().workflowTemplateInvoiceSalesName,
    'inventory_low_alert': appL10n().workflowTemplateInventoryLowName,
    'receipt_payment_log': appL10n().workflowTemplateReceiptPaymentName,
    'person_welcome': appL10n().workflowTemplatePersonWelcomeName,
    'crm_new_lead_notify': appL10n().workflowTemplateCrmNewLeadNotifyName,
    'crm_deal_won_log': appL10n().workflowTemplateCrmDealWonLogName,
    'receipt_payment_updated_notify': appL10n().workflowTemplateReceiptUpdatedNotifyName,
    'invoice_amount_branch': 'فاکتور فروش: شاخه مبلغ',
  };
  static Map<String, String> get _fallbackDescs => {
    'invoice_sales_notification': appL10n().workflowTemplateInvoiceSalesDesc,
    'inventory_low_alert': appL10n().workflowTemplateInventoryLowDesc,
    'receipt_payment_log': appL10n().workflowTemplateReceiptPaymentDesc,
    'person_welcome': appL10n().workflowTemplatePersonWelcomeDesc,
    'crm_new_lead_notify': appL10n().workflowTemplateCrmNewLeadNotifyDesc,
    'crm_deal_won_log': appL10n().workflowTemplateCrmDealWonLogDesc,
    'receipt_payment_updated_notify': 'بعد از ویرایش دریافت/پرداخت اعلان درون‌برنامه',
    'invoice_amount_branch': 'با شرط ساده: مبلغ بالا یا پایین',
  };
  static Map<String, String> get _fallbackCategories => {
    'invoice_sales_notification': appL10n().invoice,
    'inventory_low_alert': appL10n().inventory,
    'receipt_payment_log': appL10n().workflowCategoryFinancial,
    'person_welcome': appL10n().people,
    'crm_new_lead_notify': 'CRM',
    'crm_deal_won_log': 'CRM',
    'receipt_payment_updated_notify': appL10n().workflowCategoryFinancial,
    'invoice_amount_branch': appL10n().invoice,
  };

  /// دریافت لیست templateهای موجود (fallback - ترجیحاً getLocalizedTemplates استفاده شود)
  static List<WorkflowTemplate> getTemplates() {
    return _buildTemplates(
      (id) => _fallbackNames[id] ?? appL10n().workflowTemplateDefault,
      (id) => _fallbackDescs[id] ?? '',
      (id) => _fallbackCategories[id] ?? appL10n().workflowTemplateDefault,
    );
  }

  /// دریافت template بر اساس ID
  static WorkflowTemplate? getTemplateById(String id) {
    return getTemplates().firstWhere(
      (template) => template.id == id,
      orElse: () => throw StateError('Template not found'),
    );
  }

  /// دریافت templateهای یک دسته
  static List<WorkflowTemplate> getTemplatesByCategory(String category) {
    return getTemplates().where((t) => t.category == category).toList();
  }

  /// دریافت دسته‌های موجود
  static List<String> getCategories() {
    return getTemplates().map((t) => t.category).toSet().toList();
  }
}

/// مدل یک Workflow Template
class WorkflowTemplate {
  final String id;
  final String name;
  final String description;
  final String triggerType;
  final String category;
  final IconData icon;
  final Map<String, dynamic> workflowData;

  const WorkflowTemplate({
    required this.id,
    required this.name,
    required this.description,
    required this.triggerType,
    required this.category,
    required this.icon,
    required this.workflowData,
  });
}

