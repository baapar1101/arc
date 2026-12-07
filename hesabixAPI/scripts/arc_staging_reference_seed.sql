-- Synthetic global reference data only; never restore business-specific data.
BEGIN;
-- The historical marketplace seed requires a currency. Insert before the
-- decimal-places migration, which sets IRR precision to zero itself.
INSERT INTO currencies (name, title, symbol, code, created_at, updated_at)
SELECT 'CI Iranian rial', 'Iranian rial', 'IRR', 'IRR', NOW(), NOW()
WHERE NOT EXISTS (SELECT 1 FROM currencies WHERE code = 'IRR');
INSERT INTO accounts (name, business_id, account_type, code, parent_id, created_at, updated_at)
SELECT seed.name, NULL, '0', seed.code, NULL, NOW(), NOW()
FROM (VALUES
  ('CI current assets', '101'),
  ('CI receivables', '104'),
  ('CI fixed assets', '107'),
  ('CI accumulated depreciation', '108'),
  ('CI payables', '202'),
  ('CI non-current liabilities', '205'),
  ('CI non-operating income', '602'),
  ('CI depreciation expenses', '704'),
  ('CI non-operating expenses', '708')
) AS seed(name, code)
WHERE NOT EXISTS (
  SELECT 1 FROM accounts WHERE business_id IS NULL AND code = seed.code
);
INSERT INTO accounts (name, business_id, account_type, code, parent_id, created_at, updated_at)
SELECT 'CI loans payable', NULL, '0', '20501', id, NOW(), NOW()
FROM accounts
WHERE business_id IS NULL AND code = '205'
  AND NOT EXISTS (SELECT 1 FROM accounts WHERE business_id IS NULL AND code = '20501');
COMMIT;
