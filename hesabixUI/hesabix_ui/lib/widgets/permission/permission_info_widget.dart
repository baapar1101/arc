import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import '../../core/auth_store.dart';
import 'package:hesabix_ui/theme/semantic_color_resolver.dart';

/// ویجت برای نمایش اطلاعات دسترسی‌های کاربر
class PermissionInfoWidget extends StatelessWidget {
  final String section;
  final bool showActions;
  final AuthStore authStore;

  const PermissionInfoWidget({
    super.key,
    required this.section,
    required this.authStore,
    this.showActions = true,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colorScheme = theme.colorScheme;

    if (authStore.currentBusiness == null) {
      return const SizedBox.shrink();
    }

    final availableActions = authStore.getAvailableActions(section);
    final isOwner = authStore.currentBusiness!.isOwner;

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: colorScheme.surfaceContainerLowest,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(
          color: colorScheme.outline.withValues(alpha: 0.2),
          width: 1,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // عنوان بخش
          Row(
            children: [
              Icon(
                _getSectionIcon(section),
                size: 20,
                color: colorScheme.primary,
              ),
              SizedBox(width: 8),
              Text(
                _getSectionTitle(section),
                style: theme.textTheme.titleMedium?.copyWith(
                  fontWeight: FontWeight.w600,
                  color: colorScheme.onSurface,
                ),
              ),
              const Spacer(),
              if (isOwner)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                  decoration: BoxDecoration(
                    color: SemanticColorResolver.warning(context).withValues(alpha: 0.1),
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(
                      color: SemanticColorResolver.warning(context).withValues(alpha: 0.3),
                      width: 1,
                    ),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(
                        Icons.star,
                        size: 12,
                        color: SemanticColorResolver.warning(context),
                      ),
                      SizedBox(width: 4),
                      Text(
                        appL10n().owner,
                        style: TextStyle(
                          color: SemanticColorResolver.warning(context),
                          fontSize: 11,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ),
                ),
            ],
          ),
          
          const SizedBox(height: 12),
          
          // نمایش دسترسی‌ها
          if (showActions) ...[
            Text(
              appL10n().permInfoAvailablePermissions,
              style: theme.textTheme.bodySmall?.copyWith(
                color: colorScheme.onSurfaceVariant,
                fontWeight: FontWeight.w500,
              ),
            ),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 4,
              children: availableActions.map((action) {
                return Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                  decoration: BoxDecoration(
                    color: colorScheme.primaryContainer,
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: Text(
                    _getActionTitle(action),
                    style: TextStyle(
                      color: colorScheme.onPrimaryContainer,
                      fontSize: 11,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                );
              }).toList(),
            ),
          ],
        ],
      ),
    );
  }

  IconData _getSectionIcon(String section) {
    switch (section) {
      case 'people':
        return Icons.people;
      case 'products':
        return Icons.inventory;
      case 'price_lists':
        return Icons.list_alt;
      case 'categories':
        return Icons.category;
      case 'product_attributes':
        return Icons.tune;
      case 'bank_accounts':
        return Icons.account_balance_wallet;
      case 'cash':
        return Icons.money;
      case 'petty_cash':
        return Icons.money;
      case 'wallet':
        return Icons.wallet;
      case 'checks':
        return Icons.receipt_long;
      case 'transfers':
        return Icons.swap_horiz;
      case 'invoices':
        return Icons.receipt;
      case 'expenses_income':
        return Icons.account_balance_wallet;
      case 'accounting_documents':
        return Icons.description;
      case 'chart_of_accounts':
        return Icons.table_chart;
      case 'opening_balance':
        return Icons.play_arrow;
      case 'reports':
        return Icons.assessment;
      case 'warehouses':
        return Icons.warehouse;
      case 'warehouse_transfers':
        return Icons.local_shipping;
      case 'goods_expense_income':
        return Icons.inventory_2_outlined;
      case 'storage':
        return Icons.storage;
      case 'settings':
        return Icons.settings;
      case 'marketplace':
        return Icons.store;
      default:
        return Icons.lock;
    }
  }

  String _getSectionTitle(String section) {
    switch (section) {
      case 'people':
        return appL10n().people;
      case 'products':
        return appL10n().taxDataQualityProductsHeader;
      case 'price_lists':
        return appL10n().priceLists;
      case 'categories':
        return appL10n().categories;
      case 'product_attributes':
        return appL10n().permInfoProductAttributes;
      case 'bank_accounts':
        return appL10n().bankAccounts;
      case 'cash':
        return appL10n().cashBox;
      case 'petty_cash':
        return appL10n().pettyCash;
      case 'wallet':
        return appL10n().wallet;
      case 'checks':
        return appL10n().reportsChecksTitle;
      case 'transfers':
        return appL10n().permInfoTransfers;
      case 'invoices':
        return appL10n().invoices;
      case 'expenses_income':
        return appL10n().expenseAndIncome;
      case 'accounting_documents':
        return appL10n().accountingDocuments;
      case 'chart_of_accounts':
        return appL10n().chartOfAccounts;
      case 'opening_balance':
        return appL10n().openingBalance;
      case 'reports':
        return appL10n().reports;
      case 'warehouses':
        return appL10n().permInfoWarehouses;
      case 'warehouse_transfers':
        return appL10n().permInfoDeliveryNotes;
      case 'goods_expense_income':
        return appL10n().goodsExpenseIncomeMenu;
      case 'storage':
        return appL10n().storageSpace;
      case 'settings':
        return appL10n().settings;
      case 'marketplace':
        return appL10n().pluginMarketplace;
      default:
        return appL10n().taxVatUnknown;
    }
  }

  String _getActionTitle(String action) {
    switch (action) {
      case 'add':
        return appL10n().add;
      case 'view':
        return appL10n().view;
      case 'edit':
        return appL10n().reportTemplateEdit;
      case 'delete':
        return appL10n().reportTemplateDelete;
      case 'draft':
        return appL10n().reportTemplateStatusDraft;
      case 'collect':
        return appL10n().collect;
      case 'transfer':
        return appL10n().transfers;
      case 'return':
        return appL10n().procReturn;
      case 'charge':
        return appL10n().charge;
      case 'submit':
        return appL10n().geiFmSendToAccounting;
      case 'allocate':
        return appL10n().geiFmAssignAccount;
      case 'post':
        return appL10n().payrollFinalizeRun;
      case 'cancel':
        return appL10n().procRevoke;
      case 'change_unit_cost':
        return appL10n().permInfoUnitCostChange;
      default:
        return action;
    }
  }
}
