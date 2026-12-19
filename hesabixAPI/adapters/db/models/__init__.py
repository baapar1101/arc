from adapters.db.session import Base  # re-export Base for Alembic

# Import models to register with SQLAlchemy metadata
from .user import User  # noqa: F401
from .user_ui_preferences import UserUiPreferences  # noqa: F401
from .business_user_menu_preferences import BusinessUserMenuPreference  # noqa: F401
from .api_key import ApiKey  # noqa: F401
from .ai_mcp_oauth import (  # noqa: F401
	McpOAuthClient, McpOAuthAuthorizationRequest, McpOAuthAuthorizationCode, McpOAuthRefreshToken,
)
from .captcha import Captcha  # noqa: F401
from .auth_security_event import AuthSecurityEvent  # noqa: F401
from .sms_destination_send_log import SmsDestinationSendLog  # noqa: F401
from .firewall_rule import FirewallRule, FirewallRequestLog, FirewallAuditLog  # noqa: F401
from .admin_audit_log import AdminAuditLog  # noqa: F401
from .firewall_rate_policy import FirewallRatePolicy  # noqa: F401
from .password_reset import PasswordReset  # noqa: F401
from .email_verification import EmailVerificationToken  # noqa: F401
from .mobile_verification import MobileVerificationToken  # noqa: F401
from .otp_login_session import OtpLoginSession  # noqa: F401
from .business import Business  # noqa: F401
from .business_frequent_description import BusinessFrequentDescription  # noqa: F401
from .business_dashboard_layout import (  # noqa: F401
	BusinessUserDashboardLayout,
	BusinessDashboardDefaultLayout,
)
from .profile_dashboard_layout import ProfileUserDashboardLayout  # noqa: F401
from .business_user_quick_links import BusinessUserQuickLink  # noqa: F401
from .data_table_user_column_settings import DataTableUserColumnSettings  # noqa: F401
from .business_print_settings import BusinessPrintSettings  # noqa: F401
from .business_permission import BusinessPermission  # noqa: F401
from .person import Person, PersonBankAccount, PersonSocialContact  # noqa: F401
from .person_group import PersonGroup  # noqa: F401
from .person_share_link import PersonShareLink  # noqa: F401
from .document_share_link import DocumentShareLink  # noqa: F401
# Business user models removed - using business_permissions instead

# Import support models
from .support import *  # noqa: F401, F403

# Import file storage models
from .file_storage import *

# Import email config models
from .email_config import EmailConfig  # noqa: F401, F403


# Accounting / Fiscal models
from .fiscal_year import FiscalYear  # noqa: F401

# Currency models
from .currency import Currency, BusinessCurrency  # noqa: F401
from .business_currency_rate import BusinessCurrencyRate  # noqa: F401
from .fx_rate_provider import FxRateProvider, FxGlobalRate  # noqa: F401
from .business_fx_auto_sync import BusinessFxAutoSyncSettings, BusinessFxAutoSyncCurrencyRule  # noqa: F401

# Documents
from .document import Document  # noqa: F401
from .document_invoice_tag import DocumentInvoiceTag, DocumentInvoiceTagLink  # noqa: F401
from .report_template import ReportTemplate  # noqa: F401
from .report_template_status_event import ReportTemplateStatusEvent  # noqa: F401
from .document_line import DocumentLine  # noqa: F401
from .invoice_item_line import InvoiceItemLine  # noqa: F401
# Models used by accounting, CRM and system configuration services.
from .credit import BusinessCreditSetting, InstallmentPlanTemplate  # noqa: F401
from .document_numbering import (  # noqa: F401
    BusinessDocumentNumberingSetting, DocumentNumberCounter, DocumentCodeReservation,
)
from .quick_sales_settings import QuickSalesSetting  # noqa: F401
from .system_setting import SystemSetting  # noqa: F401
from .account import Account  # noqa: F401
from .category import BusinessCategory  # noqa: F401
from .product_attribute import ProductAttribute  # noqa: F401
from .product_attribute_option import ProductAttributeOption  # noqa: F401
from .business_catalog_spec_field import BusinessCatalogSpecField  # noqa: F401
from .product import Product  # noqa: F401
from .product_variant import ProductVariantDimension, ProductVariant, ProductVariantValue  # noqa: F401
from .product_variant_allocation import (  # noqa: F401
	InvoiceItemLineVariantAllocation,
	WarehouseLineVariantAllocation,
)
from .inventory_variant_balance import InventoryVariantBalance  # noqa: F401
from .inventory_lot import (  # noqa: F401
	InventoryLot,
	InvoiceItemLineLotAllocation,
	WarehouseLineLotAllocation,
)
from .product_bundle import ProductBundle, ProductBundleItem  # noqa: F401
from .product_supplier import ProductSupplier, ProductSupplierSocialContact  # noqa: F401
from .public_catalog_contact_message import PublicCatalogContactMessage  # noqa: F401
from .product_general_barcode_alias import ProductGeneralBarcodeAlias  # noqa: F401
from .product_instance import ProductInstance  # noqa: F401
from .label_template import LabelTemplate, LabelTemplateRevision  # noqa: F401
from .barcode_label_settings import BarcodeLabelSettings  # noqa: F401
from .price_list import PriceList, PriceItem  # noqa: F401
from .product_attribute_link import ProductAttributeLink  # noqa: F401
from .tax_unit import TaxUnit  # noqa: F401
from .product_tax_code import ProductTaxCode  # noqa: F401
from .tax_type import TaxType  # noqa: F401
from .tax_setting import TaxSetting  # noqa: F401
from .tax_provider import TaxProviderCredential, BusinessTaxProviderAccount  # noqa: F401
from .bank_account import BankAccount  # noqa: F401
from .cash_register import CashRegister  # noqa: F401
from .petty_cash import PettyCash  # noqa: F401
from .received_loan_facility import (  # noqa: F401
	ReceivedLoanFacility,
	ReceivedLoanInstallment,
	ReceivedLoanInstallmentPayment,
)
from .fixed_asset import (  # noqa: F401
	FixedAssetSettings,
	FixedAssetClass,
	FixedAssetLocation,
	FixedAsset,
	FixedAssetDocumentLink,
	FixedAssetDepreciationRun,
	FixedAssetDepreciationRunLine,
	FixedAssetSubsequentExpenditure,
	FixedAssetEstimateChange,
)
from .check import Check  # noqa: F401
from .warehouse import Warehouse  # noqa: F401
from .warehouse_location import WarehouseLocation  # noqa: F401
from .warehouse_product_placement import WarehouseProductPlacement  # noqa: F401
from .warehouse_document import WarehouseDocument  # noqa: F401
from .warehouse_document_line import WarehouseDocumentLine  # noqa: F401
from .goods_expense_income import GoodsExpenseIncomeDocument, GoodsExpenseIncomeLine  # noqa: F401
from .inventory_discrepancy import InventoryDiscrepancyCase, InventoryDiscrepancyLine  # noqa: F401
from .quick_sales_payment_button import QuickSalesPaymentButton  # noqa: F401
from .quick_sale_invoice_job import QuickSaleInvoiceJob  # noqa: F401
from .hscript_report import HScriptReport, HScriptReportVersion, HScriptReportRun, HScriptReportSchedule  # noqa: F401
from .product_bom import ProductBOM, ProductBOMItem, ProductBOMOutput, ProductBOMOperation  # noqa: F401
from .production_order import (  # noqa: F401
	ProductionOrder,
	ProductionOrderMaterial,
	ProductionOrderOperation,
	ProductionOrderOutput,
)
from .advanced_production import (  # noqa: F401
	AdvancedProductionDowntime,
	AdvancedProductionInspection,
	AdvancedProductionLabor,
	AdvancedProductionLine,
	AdvancedProductionMaintenance,
	AdvancedProductionMachine,
	AdvancedProductionLineReturn,
	AdvancedProductionOrderHold,
	AdvancedProductionOrderLine,
	AdvancedProductionRework,
	AdvancedProductionWipCount,
	AdvancedProductionOutputLog,
	AdvancedProductionScrapEvent,
	AdvancedProductionScrapReason,
	AdvancedProductionSettings,
	AdvancedProductionStageTransfer,
	AdvancedProductionShift,
	AdvancedProductionWorkCenter,
)
from .ping_pong_score import PingPongScore  # noqa: F401
from .storage_plan import StoragePlan, BusinessStorageSubscription, StorageInvoice, StorageUsageTransaction  # noqa: F401
from .document_monetization import (  # noqa: F401
	DocumentSubscriptionPlan,
	BusinessDocumentSubscription,
	DocumentUsagePolicy,
	DocumentUsageCharge,
	DocumentUsagePeriod,
	DocumentUsageCursor,
)
# Wallet models
from .wallet import WalletAccount, WalletTransaction, WalletPayout, WalletSetting  # noqa: F401
from .payment_gateway import PaymentGateway  # noqa: F401
from .business_pay_page import (  # noqa: F401
	BusinessPayPage,
	BusinessPayPageRequest,
	BusinessPayPageUsernameHistory,
	PublicPayPageAbuseReport,
	PublicPayPageReceipt,
)
from .business_backup_import_log import BusinessBackupImportLog  # noqa: F401
# AI models
from .ai_config import AIConfig, AIProvider  # noqa: F401
from .ai_model import AIModel  # noqa: F401
from .ai_provider_credential import AIProviderCredential  # noqa: F401
from .business_ai_provider_config import BusinessAIProviderConfig  # noqa: F401
from .ai_plan import AIPlan, AIPlanType  # noqa: F401
from .ai_subscription import UserAISubscription, SubscriptionType  # noqa: F401
from .ai_invoice import AIInvoice, AIInvoiceType, AIInvoiceStatus  # noqa: F401
from .ai_usage_log import AIUsageLog, PaymentMethod  # noqa: F401
from .ai_chat_session import AIChatSession  # noqa: F401
from .ai_chat_message import AIChatMessage, MessageRole  # noqa: F401
from .ai_session_todo import AISessionTodo  # noqa: F401
from .ai_agent_run import AIAgentRun  # noqa: F401
from .ai_subagent_run import AISubagentRun  # noqa: F401
from .ai_business_memory import AIBusinessMemory  # noqa: F401
from .ai_chat_attachment import AIChatAttachment  # noqa: F401
from .ai_knowledge_document import AIKnowledgeDocument  # noqa: F401
from .ai_knowledge_chunk import AIKnowledgeChunk  # noqa: F401
from .ai_eval_case import AIEvalCase  # noqa: F401
from .ai_eval_run import AIEvalRun  # noqa: F401
from .ai_eval_result import AIEvalResult  # noqa: F401
from .ai_connector import AIConnector  # noqa: F401
from .ai_message_feedback import AIMessageFeedback  # noqa: F401
from .ai_eval_schedule import AIEvalSchedule  # noqa: F401
from .ai_prompt import AIPrompt, PromptRole, PromptType  # noqa: F401
from .ai_skill import (  # noqa: F401
    AISkillInstall,
    AISkillPackage,
    AISkillPurchase,
    AISkillReview,
    AISkillSourceType,
    AISkillVisibility,
)
from .ai_voice_interaction import AIVoiceInteraction  # noqa: F401
from .ai_voice_model import AIVoiceModel, AIVoicePolicy, BusinessAIVoiceSettings  # noqa: F401
# Activity Log models
from .activity_log import ActivityLog  # noqa: F401
from .admin_script_run import AdminScriptRun, AdminScriptRunLog  # noqa: F401
# Workflow models
from .workflow import (  # noqa: F401
    Workflow,
    WorkflowStatus,
    WorkflowExecution,
    WorkflowExecutionStatus,
    WorkflowLog,
    WorkflowLogLevel,
    WorkflowNodeType,
)
from .workflow_marketplace import (  # noqa: F401
    WorkflowMarketplacePackage,
    WorkflowMarketplaceInstall,
    WorkflowMarketplacePackageStatus,
)
# Monitoring models
from .monitoring import MonitoringMetric, MonitoringServiceStatus, MonitoringAlert  # noqa: F401
# Zohal service models
from .zohal import ZohalService, ZohalServiceLog  # noqa: F401
# Warranty models
from .warranty import (  # noqa: F401
    WarrantySetting,
    WarrantyCode,
    WarrantyActivation,
    WarrantyTracking,
    WarrantyTrackingLink,
)
# Project models
from .project import Project  # noqa: F401
from .task_management import (  # noqa: F401
    ProjectMember,
    TaskStatus,
    Task,
    TaskAssignee,
    TaskLabel,
    TaskLabelLink,
    TaskSavedView,
    TaskProjectTemplate,
    TaskRelation,
    TaskComment,
    TaskAttachment,
    TaskReminder,
    TaskActivity,
    Milestone,
    ProjectCycle,
    ProjectCycleTask,
    TaskTimeEntry,
    TaskEntityLink,
)
# Bale messenger linking
from .bale import BaleLinkToken  # noqa: F401
from .messenger_operator_session import MessengerOperatorSession  # noqa: F401
from .business_ftp_backup_setting import BusinessFtpBackupSetting  # noqa: F401
from .sepidar_live_import import SepidarImportSetting, SepidarImportRow, SepidarImportRun, SepidarNativeMap  # noqa: F401
from .business_crm_settings import BusinessCrmSettings  # noqa: F401
# CRM
from .crm import (  # noqa: F401
    CrmProcessDefinition,
    CrmProcessStage,
    Lead,
    Deal,
    CrmActivity,
    CrmChangeHistory,
    CrmNoteType,
    CrmNote,
    CrmNoteAclUser,
    CrmNoteComment,
    CrmNoteAuditEvent,
    CrmCloseReason,
    CrmDealLine,
    CrmTag,
    CrmLeadTagLink,
    CrmDealTagLink,
    CrmCustomFieldDefinition,
    CrmSequence,
    CrmSequenceStep,
    CrmSequenceEnrollment,
    CrmReminderDedup,
    CrmPersonStats,
    CrmOrganization,
    CrmOrganizationContact,
    CrmQuota,
    CrmManagerLink,
    CrmLeadQueue,
    CrmLeadQueueMember,
    CrmRecordAcl,
)
from .customer_club import (  # noqa: F401
	CustomerClubSettings,
	CustomerClubBalance,
	CustomerClubLedger,
	CustomerClubInvoiceSnapshot,
	CustomerClubTier,
	CustomerClubRfmSnapshot,
	CustomerClubPointLot,
	CustomerClubReward,
	CustomerClubVoucher,
	CustomerClubCampaign,
	CustomerClubCampaignMember,
	CustomerClubMember,
	CustomerClubSurveyResponse,
)
from .distribution import (  # noqa: F401
	DistributionBusinessSettings,
	DistributionTerritory,
	DistributionRoute,
	DistributionRouteStop,
	DistributionRouteAssignment,
	DistributionFieldVisit,
	DistributionReturnRequest,
	DistributionVan,
	DistributionOfflineSyncBatch,
	DistributionSalesTarget,
	DistributionDailySettlement,
	DistributionVisitHeartbeat,
	DistributionUserLiveLocation,
	DistributionVisitOrder,
	DistributionTradePromotion,
	DistributionDeliveryTrip,
	DistributionDeliveryStop,
	DistributionLoadPlan,
	DistributionCommissionRule,
	DistributionCommissionRun,
	DistributionShelfAudit,
	DistributionCustomerAsset,
	DistributionAssortment,
	DistributionCustomerProfile,
	DistributionVanLot,
	DistributionVanLotApproval,
	DistributionVanLotRemediation,
	DistributionUserPreference,
	DistributionDailyPlanLock,
)
from .digipay import DigipaySettings, DigipayPurchase, DigipaySettlement  # noqa: F401
from .oa_enterprise import (  # noqa: F401
	OaBranch,
	OaLetterCommercialLink,
	OaLetterExchange,
	OaQualifiedSignRequest,
	OaRetentionPolicy,
	OaSignatureProvider,
)
from .oa_mcp_confirmation import OaMcpConfirmation  # noqa: F401
from .oa_document import (  # noqa: F401
	OaDocument,
	OaDocumentVersion,
	OaOcrJob,
	OaExtractionSuggestion,
)
from .oa_process import (  # noqa: F401
	OaProcessDefinition,
	OaProcessVersion,
	OaProcessInstance,
	OaProcessToken,
	OaProcessTask,
)
from .office_automation import (  # noqa: F401
	OaSettings,
	OaOrgUnit,
	OaPosition,
	OaPositionHolder,
	OaDelegation,
	OaLetterFormat,
	OaLetterTemplate,
	OaLetter,
	OaLetterNumberCounter,
	OaReferral,
	OaParaph,
	OaLetterAttachment,
	OaLetterLink,
	OaAuditLog,
)
from .telephony import (  # noqa: F401
	TelephonySettings,
	TelephonyPbxConnection,
	TelephonyExtension,
	TelephonyUserExtension,
	TelephonyTeamSupervisor,
	TelephonyAuditLog,
	TelephonySoftphoneSession,
	TelephonyQueue,
	TelephonyCall,
	TelephonyCallEvent,
	TelephonyCommand,
	TelephonyNumberAlias,
	TelephonyEventDeadLetter,
	TelephonyMetricCounter,
)
from .advanced_plugins import (  # noqa: F401
	AdvancedPluginSetting,
	AdvancedPluginRecord,
	AdvancedPluginAudit,
	AdvancedPluginPostingConfig,
	AdvancedPluginPosting,
)
from .procurement import (  # noqa: F401
	ProcApproval,
	ProcBudget,
	ProcBudgetMovement,
	ProcCommitment,
	ProcContract,
	ProcContractLine,
	ProcCostCenter,
	ProcDelegation,
	ProcGuarantee,
	ProcInvoiceLink,
	ProcMatchLine,
	ProcOrder,
	ProcOrderLine,
	ProcPortalInvoice,
	ProcPrepayment,
	ProcReceipt,
	ProcReceiptLine,
	ProcReorderSuggestion,
	ProcRequisition,
	ProcRequisitionLine,
	ProcScore,
	ProcSettings,
	ProcShareLink,
	ProcSourcingBid,
	ProcSourcingBidLine,
	ProcSourcingEvent,
	ProcSourcingInvite,
	ProcSourcingLine,
	ProcSupplierDocument,
	ProcSupplierProfile,
)

# Register notification tables in the canonical metadata used by Alembic.
from .notification import (  # noqa: F401
    NotificationOutbox,
    NotificationDeliveryAttempt,
)
from .business_notification import (  # noqa: F401
    NotificationEventType,
    BusinessNotificationTemplate,
    NotificationModerationQueue,
    NotificationSendLog,
    NotificationDailyStat,
)
from .notification_config import (  # noqa: F401
    NotificationTemplate,
    UserNotificationSetting,
    UserInappAlertPreference,
)

# Register announcement models before worker and router imports.
from .announcement import Announcement, UserAnnouncement  # noqa: F401
