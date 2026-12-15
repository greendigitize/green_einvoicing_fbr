# Changelog

## v2.0.0 - first public release (Dec 2026)
- FBR / PRAL Digital Invoicing (DI API v1.12) for Sales Invoice and POS Invoice, ERPNext v15 and v16
- Environments: Sandbox, Production and Offline Test (built-in simulator, numbers start with TEST)
- Automatic send on submit or Manual (form button, list bulk action, report "Send Pending"); auto-retry every 10 min
- Returns / debit notes sent as "Debit Note" with the original FBR invoice number
- Pakistan tax structure: FBR Sales Tax, Provincial Sales Tax on Services, Advance Income Tax; sales, purchase and item tax templates
- Green Compliance tab on Company, Green FBR Item / Customer / Supplier tabs, all synced with native fields (Tax ID, Customs Tariff Number, Address)
- Reports under Accounting > Green FBR Masters: FBR Status, Sales Register, Purchase Register, Tax Summary (Monthly / Quarterly / Half-Yearly / Yearly)
- Print formats: Green FBR Invoice (A4), Green FBR Purchase Invoice (A4), Green FBR POS Receipt (80 mm) - set as defaults
- Spec alignment: province names as FBR API (e.g. PUNJAB), salesTaxWithheldAtSource 0 or equal to sales tax, NTN 7/9/13 digits, extraTax empty when zero, scenarioId only in Sandbox
