import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/models/ai_stream_event.dart';

/// برچسب ابزار AI از کلید l10n (هماهنگ با بک‌اند).
String aiToolLabel(AppLocalizations l10n, String toolName, {String? toolKey}) {
  final key = toolKey ?? _toolNameToKey(toolName);
  switch (key) {
    case 'aiToolGetBusinessInfo':
      return l10n.aiToolGetBusinessInfo;
    case 'aiToolSearchInvoices':
      return l10n.aiToolSearchInvoices;
    case 'aiToolGetInvoiceDetails':
      return l10n.aiToolGetInvoiceDetails;
    case 'aiToolGetInvoicesCount':
      return l10n.aiToolGetInvoicesCount;
    case 'aiToolCreateInvoice':
      return l10n.aiToolCreateInvoice;
    case 'aiToolSearchProducts':
      return l10n.aiToolSearchProducts;
    case 'aiToolGetProductInfo':
      return l10n.aiToolGetProductInfo;
    case 'aiToolGetInventoryStatus':
      return l10n.aiToolGetInventoryStatus;
    case 'aiToolGetProductKardex':
      return l10n.aiToolGetProductKardex;
    case 'aiToolGetCustomerInfo':
      return l10n.aiToolGetCustomerInfo;
    case 'aiToolSearchPersons':
      return l10n.aiToolSearchPersons;
    case 'aiToolGetPersonBalance':
      return l10n.aiToolGetPersonBalance;
    case 'aiToolCreatePerson':
      return l10n.aiToolCreatePerson;
    case 'aiToolUpdatePerson':
      return l10n.aiToolUpdatePerson;
    case 'aiToolGetFinancialSummary':
      return l10n.aiToolGetFinancialSummary;
    case 'aiToolGetDebtorsReport':
      return l10n.aiToolGetDebtorsReport;
    case 'aiToolGetCreditorsReport':
      return l10n.aiToolGetCreditorsReport;
    case 'aiToolSearchReceiptsPayments':
      return l10n.aiToolSearchReceiptsPayments;
    case 'aiToolCreateReceiptPayment':
      return l10n.aiToolCreateReceiptPayment;
    case 'aiToolGetSalesReport':
      return l10n.aiToolGetSalesReport;
    case 'aiToolGetPurchaseReport':
      return l10n.aiToolGetPurchaseReport;
    case 'aiToolGetInventoryValuation':
      return l10n.aiToolGetInventoryValuation;
    case 'aiToolGetCashFlow':
      return l10n.aiToolGetCashFlow;
    case 'aiToolSearchLeads':
      return l10n.aiToolSearchLeads;
    case 'aiToolGetLeadDetails':
      return l10n.aiToolGetLeadDetails;
    case 'aiToolSearchDeals':
      return l10n.aiToolSearchDeals;
    case 'aiToolGetDealDetails':
      return l10n.aiToolGetDealDetails;
    case 'aiToolSearchActivities':
      return l10n.aiToolSearchActivities;
    case 'aiToolGetCrmSummary':
      return l10n.aiToolGetCrmSummary;
    case 'aiToolGetPipelineReport':
      return l10n.aiToolGetPipelineReport;
    case 'aiToolGetLeadFunnelReport':
      return l10n.aiToolGetLeadFunnelReport;
    case 'aiToolInvokeConnector':
      return l10n.aiToolInvokeConnector;
    case 'aiToolQueryBusinessData':
      return l10n.aiToolQueryBusinessData;
    case 'aiToolSearchWarehouseDocuments':
      return l10n.aiToolSearchWarehouseDocuments;
    case 'aiToolGetWarehouseDocumentDetails':
      return l10n.aiToolGetWarehouseDocumentDetails;
    case 'aiToolListWarehouses':
      return l10n.aiToolListWarehouses;
    case 'aiToolGetWarehouseStockSummary':
      return l10n.aiToolGetWarehouseStockSummary;
    case 'aiToolListInventoryLots':
      return l10n.aiToolListInventoryLots;
    case 'aiToolGetExpiryStockReport':
      return l10n.aiToolGetExpiryStockReport;
    case 'aiToolSearchChecks':
      return l10n.aiToolSearchChecks;
    case 'aiToolGetCheckDetails':
      return l10n.aiToolGetCheckDetails;
    case 'aiToolSearchTransfers':
      return l10n.aiToolSearchTransfers;
    case 'aiToolSearchExpenseIncome':
      return l10n.aiToolSearchExpenseIncome;
    case 'aiToolSearchDocuments':
      return l10n.aiToolSearchDocuments;
    case 'aiToolGetDocumentDetails':
      return l10n.aiToolGetDocumentDetails;
    case 'aiToolListBankAccounts':
      return l10n.aiToolListBankAccounts;
    case 'aiToolListCashRegisters':
      return l10n.aiToolListCashRegisters;
    case 'aiToolListFiscalYears':
      return l10n.aiToolListFiscalYears;
    case 'aiToolGetCurrentFiscalYear':
      return l10n.aiToolGetCurrentFiscalYear;
    case 'aiToolGetBusinessDashboard':
      return l10n.aiToolGetBusinessDashboard;
    case 'aiToolGetPersonTransactions':
      return l10n.aiToolGetPersonTransactions;
    case 'aiToolSearchProjects':
      return l10n.aiToolSearchProjects;
    case 'aiToolGetProjectSummary':
      return l10n.aiToolGetProjectSummary;
    case 'aiToolListBoms':
      return l10n.aiToolListBoms;
    case 'aiToolGetBomDetails':
      return l10n.aiToolGetBomDetails;
    case 'aiToolSearchProductionDocuments':
      return l10n.aiToolSearchProductionDocuments;
    case 'aiToolSearchRepairOrders':
      return l10n.aiToolSearchRepairOrders;
    case 'aiToolGetRepairOrderDetails':
      return l10n.aiToolGetRepairOrderDetails;
    case 'aiToolGetTaxSettings':
      return l10n.aiToolGetTaxSettings;
    case 'aiToolSearchTaxWorkspace':
      return l10n.aiToolSearchTaxWorkspace;
    case 'aiToolGetTaxDataQuality':
      return l10n.aiToolGetTaxDataQuality;
    case 'aiToolListWorkflows':
      return l10n.aiToolListWorkflows;
    case 'aiToolListWorkflowExecutions':
      return l10n.aiToolListWorkflowExecutions;
    case 'aiToolListDistributionRoutes':
      return l10n.aiToolListDistributionRoutes;
    case 'aiToolSearchWarrantyCodes':
      return l10n.aiToolSearchWarrantyCodes;
    case 'aiToolListPettyCash':
      return l10n.aiToolListPettyCash;
    case 'aiToolGetCustomerClubSettings':
      return l10n.aiToolGetCustomerClubSettings;
    case 'aiToolListCustomerClubTiers':
      return l10n.aiToolListCustomerClubTiers;
    case 'aiToolListCustomerClubLedger':
      return l10n.aiToolListCustomerClubLedger;
    case 'aiToolGetCustomerClubRfmSummary':
      return l10n.aiToolGetCustomerClubRfmSummary;
    case 'aiToolSearchCustomerClubRfmPersons':
      return l10n.aiToolSearchCustomerClubRfmPersons;
    case 'aiToolGetQuickSalesSettings':
      return l10n.aiToolGetQuickSalesSettings;
    case 'aiToolListPriceLists':
      return l10n.aiToolListPriceLists;
    case 'aiToolSearchActivityLogs':
      return l10n.aiToolSearchActivityLogs;
    case 'aiToolGetOpeningBalance':
      return l10n.aiToolGetOpeningBalance;
    case 'aiToolGetBusinessCreditSettings':
      return l10n.aiToolGetBusinessCreditSettings;
    case 'aiToolListCreditInstallmentPlans':
      return l10n.aiToolListCreditInstallmentPlans;
    case 'aiToolGetPersonCredit':
      return l10n.aiToolGetPersonCredit;
    case 'aiToolListWooCommerceOrders':
      return l10n.aiToolListWooCommerceOrders;
    case 'aiToolListWooCommerceProducts':
      return l10n.aiToolListWooCommerceProducts;
    case 'aiToolListBasalamSyncedInvoices':
      return l10n.aiToolListBasalamSyncedInvoices;
    case 'aiToolListBasalamProductConflicts':
      return l10n.aiToolListBasalamProductConflicts;
    case 'aiToolSpawnSubagent':
      return l10n.aiToolSpawnSubagent;
    case 'aiToolListChatAttachments':
      return l10n.aiToolListChatAttachments;
    case 'aiToolSendChatFile':
      return l10n.aiToolSendChatFile;
    case 'aiToolAwaitSubagent':
      return l10n.aiToolAwaitSubagent;
    case 'aiToolCancelSubagent':
      return l10n.aiToolCancelSubagent;
    case 'aiToolWebSearch':
      return l10n.aiToolWebSearch;
    case 'aiToolWebFetch':
      return l10n.aiToolWebFetch;
    default:
      return _extraToolLabel(l10n, toolName) ?? l10n.aiToolGeneric;
  }
}

String _toolNameToKey(String name) {
  const map = {
    'get_business_info': 'aiToolGetBusinessInfo',
    'search_invoices': 'aiToolSearchInvoices',
    'get_invoice_details': 'aiToolGetInvoiceDetails',
    'get_invoices_count': 'aiToolGetInvoicesCount',
    'create_invoice': 'aiToolCreateInvoice',
    'search_products': 'aiToolSearchProducts',
    'get_product_info': 'aiToolGetProductInfo',
    'get_inventory_status': 'aiToolGetInventoryStatus',
    'get_product_kardex': 'aiToolGetProductKardex',
    'get_customer_info': 'aiToolGetCustomerInfo',
    'search_persons': 'aiToolSearchPersons',
    'get_person_balance': 'aiToolGetPersonBalance',
    'create_person': 'aiToolCreatePerson',
    'update_person': 'aiToolUpdatePerson',
    'get_financial_summary': 'aiToolGetFinancialSummary',
    'get_debtors_report': 'aiToolGetDebtorsReport',
    'get_creditors_report': 'aiToolGetCreditorsReport',
    'search_receipts_payments': 'aiToolSearchReceiptsPayments',
    'create_receipt_payment': 'aiToolCreateReceiptPayment',
    'get_sales_report': 'aiToolGetSalesReport',
    'get_purchase_report': 'aiToolGetPurchaseReport',
    'get_inventory_valuation': 'aiToolGetInventoryValuation',
    'get_cash_flow': 'aiToolGetCashFlow',
    'search_leads': 'aiToolSearchLeads',
    'get_lead_details': 'aiToolGetLeadDetails',
    'search_deals': 'aiToolSearchDeals',
    'get_deal_details': 'aiToolGetDealDetails',
    'search_activities': 'aiToolSearchActivities',
    'get_crm_summary': 'aiToolGetCrmSummary',
    'get_pipeline_report': 'aiToolGetPipelineReport',
    'get_lead_funnel_report': 'aiToolGetLeadFunnelReport',
    'invoke_business_connector': 'aiToolInvokeConnector',
    'query_business_data': 'aiToolQueryBusinessData',
    'search_warehouse_documents': 'aiToolSearchWarehouseDocuments',
    'get_warehouse_document_details': 'aiToolGetWarehouseDocumentDetails',
    'list_warehouses': 'aiToolListWarehouses',
    'get_warehouse_stock_summary': 'aiToolGetWarehouseStockSummary',
    'list_inventory_lots': 'aiToolListInventoryLots',
    'get_expiry_stock_report': 'aiToolGetExpiryStockReport',
    'search_checks': 'aiToolSearchChecks',
    'get_check_details': 'aiToolGetCheckDetails',
    'search_transfers': 'aiToolSearchTransfers',
    'search_expense_income': 'aiToolSearchExpenseIncome',
    'search_documents': 'aiToolSearchDocuments',
    'get_document_details': 'aiToolGetDocumentDetails',
    'list_bank_accounts': 'aiToolListBankAccounts',
    'list_cash_registers': 'aiToolListCashRegisters',
    'list_fiscal_years': 'aiToolListFiscalYears',
    'get_current_fiscal_year': 'aiToolGetCurrentFiscalYear',
    'get_business_dashboard': 'aiToolGetBusinessDashboard',
    'get_person_transactions': 'aiToolGetPersonTransactions',
    'search_projects': 'aiToolSearchProjects',
    'get_project_summary': 'aiToolGetProjectSummary',
    'list_boms': 'aiToolListBoms',
    'get_bom_details': 'aiToolGetBomDetails',
    'search_production_documents': 'aiToolSearchProductionDocuments',
    'search_repair_orders': 'aiToolSearchRepairOrders',
    'get_repair_order_details': 'aiToolGetRepairOrderDetails',
    'get_tax_settings': 'aiToolGetTaxSettings',
    'search_tax_workspace': 'aiToolSearchTaxWorkspace',
    'get_tax_data_quality': 'aiToolGetTaxDataQuality',
    'list_workflows': 'aiToolListWorkflows',
    'list_workflow_executions': 'aiToolListWorkflowExecutions',
    'list_distribution_routes': 'aiToolListDistributionRoutes',
    'search_warranty_codes': 'aiToolSearchWarrantyCodes',
    'list_petty_cash': 'aiToolListPettyCash',
    'get_customer_club_settings': 'aiToolGetCustomerClubSettings',
    'list_customer_club_tiers': 'aiToolListCustomerClubTiers',
    'list_customer_club_ledger': 'aiToolListCustomerClubLedger',
    'get_customer_club_rfm_summary': 'aiToolGetCustomerClubRfmSummary',
    'search_customer_club_rfm_persons': 'aiToolSearchCustomerClubRfmPersons',
    'get_quick_sales_settings': 'aiToolGetQuickSalesSettings',
    'list_price_lists': 'aiToolListPriceLists',
    'search_activity_logs': 'aiToolSearchActivityLogs',
    'get_opening_balance': 'aiToolGetOpeningBalance',
    'get_business_credit_settings': 'aiToolGetBusinessCreditSettings',
    'list_credit_installment_plans': 'aiToolListCreditInstallmentPlans',
    'get_person_credit': 'aiToolGetPersonCredit',
    'list_woocommerce_orders': 'aiToolListWooCommerceOrders',
    'list_woocommerce_products': 'aiToolListWooCommerceProducts',
    'list_basalam_synced_invoices': 'aiToolListBasalamSyncedInvoices',
    'list_basalam_product_conflicts': 'aiToolListBasalamProductConflicts',
    'batch_query_business_data': 'aiToolBatchQueryBusinessData',
    'get_report': 'aiToolGetReport',
    'search_categories': 'aiToolSearchCategories',
    'list_person_groups': 'aiToolListPersonGroups',
    'list_currencies': 'aiToolListCurrencies',
    'delete_person': 'aiToolDeletePerson',
    'create_product': 'aiToolCreateProduct',
    'update_product': 'aiToolUpdateProduct',
    'create_check': 'aiToolCreateCheck',
    'create_transfer': 'aiToolCreateTransfer',
    'create_expense_income': 'aiToolCreateExpenseIncome',
    'update_invoice': 'aiToolUpdateInvoice',
    'delete_invoice': 'aiToolDeleteInvoice',
    'create_lead': 'aiToolCreateLead',
    'execute_workflow': 'aiToolExecuteWorkflow',
    'list_workflow_trigger_catalog': 'aiToolGeneric',
    'list_workflow_action_catalog': 'aiToolGeneric',
    'list_workflow_builtin_nodes': 'aiToolGeneric',
    'get_workflow_component_schema': 'aiToolGeneric',
    'get_workflow_design_rules': 'aiToolGeneric',
    'validate_workflow_draft': 'aiToolGeneric',
    'get_workflow': 'aiToolGeneric',
    'create_workflow': 'aiToolGeneric',
    'update_workflow': 'aiToolGeneric',
    'delete_workflow': 'aiToolGeneric',
    'test_workflow': 'aiToolGeneric',
    'get_workflow_execution_debug': 'aiToolGeneric',
    'poll_workflow_execution': 'aiToolGeneric',
    'export_business_data': 'aiToolExportBusinessData',
    'list_queryable_fields': 'aiToolListQueryableFields',
    'list_available_reports': 'aiToolListAvailableReports',
    'list_report_templates': 'aiToolListReportTemplates',
    'get_report_template': 'aiToolGetReportTemplate',
    'get_report_template_scope_catalog': 'aiToolGetReportTemplateScopeCatalog',
    'set_default_report_template': 'aiToolSetDefaultReportTemplate',
    'publish_report_template': 'aiToolPublishReportTemplate',
    'list_marketplace_plugins': 'aiToolListMarketplacePlugins',
    'list_business_plugins': 'aiToolListBusinessPlugins',
    'get_basalam_overview': 'aiToolGetBasalamOverview',
    'list_basalam_dead_letter': 'aiToolListBasalamDeadLetter',
    'adjust_customer_club_points': 'aiToolAdjustCustomerClubPoints',
    'recalculate_customer_club_rfm': 'aiToolRecalculateCustomerClubRfm',
    'update_customer_club_settings': 'aiToolUpdateCustomerClubSettings',
    'spawn_subagent': 'aiToolSpawnSubagent',
    'list_chat_attachments': 'aiToolListChatAttachments',
    'send_chat_file': 'aiToolSendChatFile',
    'await_subagent': 'aiToolAwaitSubagent',
    'cancel_subagent': 'aiToolCancelSubagent',
    'webSearch': 'aiToolWebSearch',
    'webFetch': 'aiToolWebFetch',
    'web_search': 'aiToolWebSearch',
    'web_fetch': 'aiToolWebFetch',
    'web_search_tool_call': 'aiToolWebSearch',
    'web_fetch_tool_call': 'aiToolWebFetch',
    'get_user_memory': 'aiToolGeneric',
    'update_user_memory': 'aiToolGeneric',
    'list_memory_items': 'aiToolGeneric',
    'upsert_memory_item': 'aiToolGeneric',
    'delete_memory_item': 'aiToolGeneric',
    'read_memory': 'aiToolGeneric',
    'upsert_memory_entry': 'aiToolGeneric',
    'delete_memory_entry': 'aiToolGeneric',
  };
  return map[name] ?? 'aiToolGeneric';
}

String? _extraToolLabel(AppLocalizations l10n, String toolName) {
  switch (toolName) {
    case 'batch_query_business_data':
      return l10n.aiToolBatchQueryBusinessData;
    case 'get_report':
      return l10n.aiToolGetReport;
    case 'search_categories':
      return l10n.aiToolSearchCategories;
    case 'list_person_groups':
      return l10n.aiToolListPersonGroups;
    case 'list_currencies':
      return l10n.aiToolListCurrencies;
    case 'delete_person':
      return l10n.aiToolDeletePerson;
    case 'create_product':
      return l10n.aiToolCreateProduct;
    case 'update_product':
      return l10n.aiToolUpdateProduct;
    case 'create_check':
      return l10n.aiToolCreateCheck;
    case 'create_transfer':
      return l10n.aiToolCreateTransfer;
    case 'create_expense_income':
      return l10n.aiToolCreateExpenseIncome;
    case 'update_invoice':
      return l10n.aiToolUpdateInvoice;
    case 'delete_invoice':
      return l10n.aiToolDeleteInvoice;
    case 'create_lead':
      return l10n.aiToolCreateLead;
    case 'execute_workflow':
      return l10n.aiToolExecuteWorkflow;
    case 'list_workflow_trigger_catalog':
      return l10n.aiToolListWorkflowTriggerCatalog;
    case 'list_workflow_action_catalog':
      return l10n.aiToolListWorkflowActionCatalog;
    case 'list_workflow_builtin_nodes':
      return l10n.aiToolListWorkflowBuiltinNodes;
    case 'get_workflow_component_schema':
      return l10n.aiToolGetWorkflowComponentSchema;
    case 'get_workflow_design_rules':
      return l10n.aiToolGetWorkflowDesignRules;
    case 'validate_workflow_draft':
      return l10n.aiToolValidateWorkflowDraft;
    case 'get_workflow':
      return l10n.aiToolGetWorkflow;
    case 'create_workflow':
      return l10n.aiToolCreateWorkflow;
    case 'update_workflow':
      return l10n.aiToolUpdateWorkflow;
    case 'delete_workflow':
      return l10n.aiToolDeleteWorkflow;
    case 'test_workflow':
      return l10n.aiToolTestWorkflow;
    case 'get_workflow_execution_debug':
      return l10n.aiToolGetWorkflowExecutionDebug;
    case 'poll_workflow_execution':
      return l10n.aiToolPollWorkflowExecution;
    case 'export_business_data':
      return l10n.aiToolExportBusinessData;
    case 'list_queryable_fields':
      return l10n.aiToolListQueryableFields2;
    case 'list_available_reports':
      return l10n.aiToolListAvailableReports;
    case 'list_report_templates':
      return l10n.aiToolListReportTemplates;
    case 'get_report_template':
      return l10n.aiToolGetReportTemplate;
    case 'get_report_template_scope_catalog':
      return l10n.aiToolGetReportTemplateScopeCatalog;
    case 'set_default_report_template':
      return l10n.aiToolSetDefaultReportTemplate;
    case 'publish_report_template':
      return l10n.aiToolPublishReportTemplate;
    case 'list_marketplace_plugins':
      return l10n.aiToolListMarketplacePlugins;
    case 'list_business_plugins':
      return l10n.aiToolListBusinessPlugins;
    case 'get_basalam_overview':
      return l10n.aiToolGetBasalamOverview;
    case 'list_basalam_dead_letter':
      return l10n.aiToolListBasalamDeadLetter;
    case 'adjust_customer_club_points':
      return l10n.aiToolAdjustCustomerClubPoints;
    case 'recalculate_customer_club_rfm':
      return l10n.aiToolRecalculateCustomerClubRfm;
    case 'update_customer_club_settings':
      return l10n.aiToolUpdateCustomerClubSettings;
    case 'get_user_memory':
      return l10n.aiToolGetUserMemory;
    case 'update_user_memory':
      return l10n.aiToolUpdateUserMemory;
    case 'list_memory_items':
      return l10n.aiToolListMemoryItems;
    case 'upsert_memory_item':
      return l10n.aiToolUpsertMemoryItem;
    case 'delete_memory_item':
      return l10n.aiToolDeleteMemoryItem;
    case 'read_memory':
      return l10n.aiToolReadMemory;
    case 'search_business_knowledge':
      return l10n.aiToolSearchBusinessKnowledge;
    case 'search_ui_locations':
      return l10n.aiToolSearchUiLocations;
    case 'guide_user':
      return l10n.aiToolGuideUser;
    case 'upsert_memory_entry':
      return l10n.aiToolUpsertMemoryEntry;
    case 'delete_memory_entry':
      return l10n.aiToolDeleteMemoryEntry;
    case 'get_oa_dashboard':
      return l10n.aiToolGetOaDashboard;
    case 'get_oa_settings':
      return l10n.aiToolGetOaSettings;
    case 'update_oa_settings':
      return l10n.aiToolUpdateOaSettings;
    case 'list_oa_org_units':
      return l10n.aiToolListOaOrgUnits;
    case 'create_oa_org_unit':
      return l10n.aiToolCreateOaOrgUnit;
    case 'update_oa_org_unit':
      return l10n.aiToolUpdateOaOrgUnit;
    case 'list_oa_positions':
      return l10n.aiToolListOaPositions;
    case 'create_oa_position':
      return l10n.aiToolCreateOaPosition;
    case 'update_oa_position':
      return l10n.aiToolUpdateOaPosition;
    case 'list_my_oa_positions':
      return l10n.aiToolListMyOaPositions;
    case 'list_oa_position_holders':
      return l10n.aiToolListOaPositionHolders;
    case 'assign_oa_position_holder':
      return l10n.aiToolAssignOaPositionHolder;
    case 'end_oa_position_holder':
      return l10n.aiToolEndOaPositionHolder;
    case 'list_oa_delegations':
      return l10n.aiToolListOaDelegations;
    case 'create_oa_delegation':
      return l10n.aiToolCreateOaDelegation;
    case 'end_oa_delegation':
      return l10n.aiToolEndOaDelegation;
    case 'list_oa_cartable':
      return l10n.aiToolListOaCartable;
    case 'get_oa_letter':
      return l10n.aiToolGetOaLetter;
    case 'get_oa_letter_print':
      return l10n.aiToolGetOaLetterPrint;
    case 'create_oa_letter_draft':
      return l10n.aiToolCreateOaLetterDraft;
    case 'update_oa_letter_draft':
      return l10n.aiToolUpdateOaLetterDraft;
    case 'delete_oa_letter_draft':
      return l10n.aiToolDeleteOaLetterDraft;
    case 'register_oa_letter':
      return l10n.aiToolRegisterOaLetter;
    case 'refer_oa_letter':
      return l10n.aiToolReferOaLetter;
    case 'complete_oa_referral':
      return l10n.aiToolCompleteOaReferral;
    case 'return_oa_referral':
      return l10n.aiToolReturnOaReferral;
    case 'add_oa_paraph':
      return l10n.aiToolAddOaParaph;
    case 'add_oa_letter_attachment':
      return l10n.aiToolAddOaLetterAttachment;
    case 'remove_oa_letter_attachment':
      return l10n.aiToolRemoveOaLetterAttachment;
    case 'archive_oa_letter':
      return l10n.aiToolArchiveOaLetter;
    case 'set_oa_follow_up':
      return l10n.aiToolSetOaFollowUp;
    case 'link_oa_letters':
      return l10n.aiToolLinkOaLetters;
    default:
      return null;
  }
}


/// خلاصهٔ بودجه agent برای نمایش در استریم.
String aiAgentBudgetSummary(
  AppLocalizations l10n, {
  required AIStreamAgentBudget budget,
}) {
  final parts = <String>[];
  final used = budget.tokensUsed;
  final maxTok = budget.maxTotalTokens;
  if (used != null && maxTok != null && maxTok > 0) {
    parts.add('${formatCompactInt(used)}/${formatCompactInt(maxTok)} tok');
  }
  final elapsed = budget.elapsedSec;
  if (elapsed != null) {
    parts.add('${elapsed.toStringAsFixed(0)}s');
  }
  final effort = budget.reasoningEffort;
  if (effort != null && effort.isNotEmpty) {
    parts.add('reasoning: $effort');
  }
  if (budget.stopReason != null && budget.stopReason!.isNotEmpty) {
    parts.add(budget.stopMessageFa ?? budget.stopReason!);
  }
  return parts.join(' · ');
}

String formatCompactInt(int value) {
  if (value >= 1000000) return '${(value / 1000000).toStringAsFixed(1)}M';
  if (value >= 1000) return '${(value / 1000).toStringAsFixed(1)}k';
  return value.toString();
}

/// متن وضعیت استریم AI از phase/step.
String aiStreamStatusLabel(
  AppLocalizations l10n, {
  required String phase,
  String? step,
  String? toolKey,
  String? toolName,
  int? iteration,
  int? maxIterations,
}) {
  if (phase == 'agent_progress' &&
      iteration != null &&
      maxIterations != null) {
    return l10n.aiStatusAgentProgress(iteration, maxIterations);
  }
  switch (phase) {
    case 'sending':
      return l10n.aiStatusSending;
    case 'connecting':
      return l10n.aiStatusConnecting;
    case 'thinking':
      return l10n.aiStatusThinking;
    case 'planning_tools':
      return l10n.aiStatusPlanningTools;
    case 'writing':
      return l10n.aiStatusWriting;
    case 'saving':
      return l10n.aiStatusSaving;
    case 'agent_progress':
      if (step != null && step.contains('/')) {
        final parts = step.split('/');
        final it = int.tryParse(parts.first);
        final mx = int.tryParse(parts.length > 1 ? parts[1] : '');
        if (it != null && mx != null) {
          return l10n.aiStatusAgentProgress(it, mx);
        }
      }
      return l10n.aiStatusThinking;
    case 'running_tool':
      final label = aiToolLabel(
        l10n,
        toolName ?? '',
        toolKey: toolKey,
      );
      return l10n.aiStatusRunningTool(label);
    case 'awaiting_approval':
      return l10n.aiStatusAwaitingApproval;
    case 'preparing_context':
      switch (step) {
        case 'loading_prompt':
          return l10n.aiStatusLoadingPrompt;
        case 'loading_insights':
          return l10n.aiStatusLoadingInsights;
        case 'loading_memory':
          return l10n.aiStatusLoadingMemory;
        case 'loading_attachments':
          return l10n.aiStatusLoadingAttachments;
        case 'loading_knowledge':
          return l10n.aiStatusLoadingKnowledge;
        case 'loading_connectors':
          return l10n.aiStatusLoadingConnectors;
        default:
          return l10n.aiStatusPreparingContext;
      }
    default:
      return l10n.aiStatusThinking;
  }
}

/// عنوان گام trace از کلید l10n.
String aiTraceStepTitle(AppLocalizations l10n, AIAgentTraceStep step) {
  final params = step.titleParams ?? {};
  switch (step.titleKey) {
    case 'aiTracePlanningAction':
      return l10n.aiTracePlanningAction;
    case 'aiTracePlanningNext':
      return l10n.aiTracePlanningNext;
    case 'aiTraceRetrying':
      return l10n.aiTraceRetrying(
        params['attempt'] as String? ?? '1',
        params['max'] as String? ?? '3',
      );
    case 'aiTraceNeedMoreExploration':
      return l10n.aiTraceNeedMoreExploration;
    case 'aiTraceRunningTool':
      final name = params['toolName'] as String? ??
          aiToolLabel(l10n, step.tool ?? '', toolKey: step.toolKey);
      return l10n.aiTraceRunningTool(name);
    case 'aiTraceObservation':
      final name = params['toolName'] as String? ??
          aiToolLabel(l10n, step.tool ?? '', toolKey: step.toolKey);
      return l10n.aiTraceObservation(name);
    case 'aiTraceComposingAnswer':
      return l10n.aiTraceComposingAnswer;
    case 'aiTraceExploring':
      return l10n.aiTraceExploring;
    case 'aiTraceExploringDone':
      return l10n.aiTraceExploringDone;
    case 'aiTraceExploringTarget':
      return l10n.aiTraceExploringTarget(
        params['target'] as String? ?? step.exploreTarget ?? '…',
      );
    case 'aiTraceExploredTarget':
      return l10n.aiTraceExploredTarget(
        params['target'] as String? ?? step.exploreTarget ?? '…',
      );
    case 'aiTraceExplored':
      return l10n.aiTraceExplored(
        params['title'] as String? ?? '…',
        params['count'] as String? ?? '${step.resultCount ?? 0}',
      );
    case 'aiTraceThought':
      return l10n.aiTraceThought(
        params['count'] as String? ?? '${step.findingsCount ?? 0}',
      );
    case 'aiStatusThinking':
      return l10n.aiStatusThinking;
    case 'aiTraceReasoning':
      return l10n.aiTraceReasoning;
    case 'aiTraceSubagent':
      final goal = (params['goal'] as String?)?.trim() ?? '';
      return goal.isEmpty
          ? l10n.aiSubagentLabel
          : '${l10n.aiSubagentLabel}: $goal';
    case 'aiStatusLoadingPrompt':
      return l10n.aiStatusLoadingPrompt;
    case 'aiStatusLoadingInsights':
      return l10n.aiStatusLoadingInsights;
    case 'aiStatusLoadingMemory':
      return l10n.aiStatusLoadingMemory;
    case 'aiStatusLoadingAttachments':
      return l10n.aiStatusLoadingAttachments;
    case 'aiStatusLoadingKnowledge':
      return l10n.aiStatusLoadingKnowledge;
    case 'aiStatusLoadingConnectors':
      return l10n.aiStatusLoadingConnectors;
    case 'aiStatusPreparingContext':
      return l10n.aiStatusPreparingContext;
    default:
      if (step.kind == 'narrative') {
        return l10n.aiStatusThinking;
      }
      if (step.kind == 'plan') {
        return l10n.aiTracePlanningAction;
      }
      if (step.kind == 'explore') {
        return step.exploreTarget != null
            ? l10n.aiTraceExploringTarget(step.exploreTarget!)
            : l10n.aiTraceExploring;
      }
      if (step.kind == 'explored') {
        return l10n.aiTraceExplored('…', '${step.resultCount ?? 0}');
      }
      if (step.kind == 'thought') {
        return l10n.aiTraceThought('${step.findingsCount ?? 0}');
      }
      if (step.kind == 'approval') {
        return l10n.aiStatusAwaitingApproval;
      }
      if (step.kind == 'subagent') {
        final goal = params['goal'] as String? ??
            step.bodyMarkdown ??
            '';
        final trimmed = goal.trim();
        return trimmed.isEmpty
            ? l10n.aiSubagentLabel
            : '${l10n.aiSubagentLabel}: $trimmed';
      }
      if (step.tool != null) {
        return aiToolLabel(l10n, step.tool!, toolKey: step.toolKey);
      }
      return l10n.aiStatusThinking;
  }
}

String aiSessionPlanDefaultTitle(AppLocalizations l10n) =>
    l10n.aiSessionPlanDefaultTitle;

String aiSessionPlanReasoningTitle(AppLocalizations l10n) =>
    l10n.aiSessionPlanReasoningTitle;

String aiSessionPlanProgressLabel(
  AppLocalizations l10n, {
  required int completed,
  required int total,
}) =>
    l10n.aiSessionPlanProgressLabel(completed, total);

String aiSessionPlanSkipLabel(AppLocalizations l10n) =>
    l10n.aiSessionPlanSkipLabel;

String aiSessionPlanConfirmLabel(AppLocalizations l10n) =>
    l10n.aiSessionPlanConfirmLabel;

String aiSessionPlanLinkedToolLabel(AppLocalizations l10n, String tool) =>
    l10n.aiSessionPlanLinkedToolLabel(tool);

String aiStatusLoadingSessionPlan(AppLocalizations l10n) =>
    l10n.aiStatusLoadingSessionPlan;

String aiCitationSourcesLabel(AppLocalizations l10n) =>
    l10n.aiCitationSourcesLabel;

String aiCitationUngroundedWarning(AppLocalizations l10n) =>
    l10n.aiCitationUngroundedWarning;

String aiActivatedSkillsLabel(AppLocalizations l10n) =>
    l10n.aiActivatedSkillsLabel;
