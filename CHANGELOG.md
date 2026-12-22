# Changelog

## v2.2.2 (Dec 2026)
- Status strip moved inside the "FBR Digital Invoicing (PRAL)" section, above its heading (no separate section)

## v2.2.1 (Dec 2026)
- Status strip at the top of Company > Green FBR Compliance: off / seller details missing / Offline Test / token missing / connection checked or failed / Production active (replaces the banners above the form)

## v2.2.0 (Dec 2026)
- Company tab renamed to **Green FBR Compliance** (Pakistan companies only); report links moved out of the Company menu
- Accounting > **Green FBR Masters** card (v15 and v16): FBR Status, Sales Register, Purchase Register, Tax Summary, FBR HS Code (PCT), FBR Sale Type, FBR UOM, Green Journal Voucher
- v16 module sidebar (/desk/green-fbr) shipped by the app with the same links
- New **Green Journal Voucher**: search / view / print / PDF / Excel of any voucher
- HS codes, UOM and sale types fetched automatically when a Sandbox / Production token is saved, refreshed weekly
- FBR Tax Summary: From Date / To Date filters; all reports refresh each time they are opened
- Clear message when Automatic mode has no token; invoice form reloads itself after automatic sending
- UOM column always shown in Sales / POS / Purchase Invoice items
- Compact form banners (less height, smaller text)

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
