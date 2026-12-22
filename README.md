# Green E-Invoicing FBR

**FBR / PRAL Digital Invoicing for ERPNext v15 and v16** — minimal, native, ready to go.
Free and open source (MIT) by **Green Digitize**.

---

## Features
- **Digital Invoicing (DI API v1.12)** for **Sales Invoice** and **POS Invoice**: Valid / Invalid / Failed status, FBR invoice number, QR code
- **Three environments:** Sandbox, Production, and **Offline Test** (simulator inside the app — test everything without an IRIS account)
- **Automatic** (send on submit) or **Manual** (button on the form, bulk *Actions > Send to FBR* in the list, *Send Pending* in the report)
- **Auto-retry** every 10 minutes for Failed / Pending invoices (internet down at the till)
- **Returns** go to FBR as *Debit Note* with the original FBR invoice number; a Valid invoice is never sent twice
- **Native first:** Tax ID = NTN/CNIC, Customs Tariff Number = HS Code, Address State = Province, ERPNext UOM mapped to FBR UOM automatically
- **Live data from FBR:** buyer registration (cached 24 h), UOM allowed for each HS code, sync of provinces / UOM / sale types / HS codes
- **Pakistan tax structure** created automatically for every Pakistan company:
  - *FBR Sales Tax*: Output 18%, Output 17% (old rate), Further Tax 4%, Extra Tax 3%, FED, ST Withheld, Input 18% / 17%, ST Withholding Payable
  - *Provincial Sales Tax on Services*: PRA 16%, SRB 15%, KPRA 15%, BRA 15%, ICT 15%
  - *Advance Income Tax 236G/236H*
  - Sales, purchase and item tax templates (reduced 5% / 10%, zero-rated, exempt)
- **Tabs (added at the end, native layout untouched):** Company > *Green FBR Compliance*, Item > *Green FBR Item*, Customer > *Green FBR Customer*, Supplier > *Green FBR Supplier*
- **Accounting > Green FBR Masters** (native workspace card, v15 and v16): FBR Status, FBR Sales Register, FBR Purchase Register, FBR Tax Summary (Monthly / Quarterly / Half-Yearly / Yearly, from the General Ledger), FBR HS Code (PCT), FBR Sale Type, FBR UOM and **Green Journal Voucher**
- **Green Journal Voucher:** search, view, print, PDF and Excel of any voucher (Journal Entry, Sales / Purchase Invoice, Payment Entry and more) in a simple *Account | Description | Debit | Credit* layout with your Letter Head and an *Issued by / Checked by / Approved by* signature row
- **Print formats (set as default):** Green FBR Invoice (A4), Green FBR Purchase Invoice (A4), Green FBR POS Receipt (80 mm thermal)

## Install
```bash
cd ~/frappe-bench
bench get-app https://github.com/greendigitize/green_einvoicing_fbr.git
bench --site <your-site> install-app green_einvoicing_fbr
bench --site <your-site> migrate
bench --site <your-site> enable-scheduler
bench restart
```

## Set up (5 minutes)
1. **Company** (country *Pakistan*) > tab **Green FBR Compliance**
   - Environment: start with **Offline Test** or **Sandbox**
   - Seller Details: NTN/CNIC, STRN; Seller Address: address, city, province
2. **Item** > tab **Green FBR Item**: HS Code (PCT) and, if not standard rate, FBR Sale Type (+ SRO for reduced / exempt)
3. **Customer** > tab **Green FBR Customer**: for registered buyers NTN/CNIC, STRN, address and province are required
4. Use template **Sales Tax 18%** (registered buyer) or **Sales Tax 18% + Further Tax 4% (Unregistered)**
5. Submit the invoice — the FBR tab shows status, FBR invoice number, QR and the JSON sent / received

## Sandbox and Production (IRIS)
1. IRIS > **Digital Invoicing** > Integration Mode **API Integration** > choose **PRAL** (free)
2. Fill technical details (ERP: ERPNext, On Premises) and **whitelist your server's public IPv4**
   (`curl -4 -s ifconfig.me`)
3. Sandbox Environment > copy the **token** > paste in Company > Green FBR Compliance > *Sandbox Token*
4. Company > **Green FBR Compliance** menu > **FBR Test Connection**, then **FBR Sync Reference Data**
5. Pass the sandbox scenarios shown in IRIS (Sandbox Scenario is filled automatically from the item's sale type)
6. IRIS gives the **Production token** > paste it, set Environment = **Production**

> **Offline Test** never reports to FBR. A red banner on the Company form reminds you. When you switch to Sandbox / Production, TEST invoices can be re-sent from the list (*Actions > Send to FBR*).

## Common FBR errors
| Code | Meaning | Fix |
|---|---|---|
| 401 | Unauthorized | Wrong token, or server IP not whitelisted in IRIS |
| 0044 | HS Code empty | Item > Green FBR Item > HS Code |
| 0046 | Rate missing / wrong | Use the right tax template (18% for standard rate goods) |
| 0052 | HS Code does not match sale type | Choose the FBR Sale Type that matches the HS Code |
| 0099 | UoM not allowed for HS Code | Run *FBR Sync Reference Data*; the app fetches the allowed UoM per HS code |
| 0008 | Withheld tax mismatch | Withheld must be 0 or equal to sales tax |
| 0077 / 0078 | SRO missing | Item > SRO / Schedule No and SRO Item Serial No |

## Check without IRIS
```bash
bench --site <your-site> execute green_einvoicing_fbr.fbr.offline.self_test
```
Builds the FBR JSON of recent invoices and checks it against the DI rules (nothing is sent or saved).

## Uninstall
```bash
bench --site <your-site> uninstall-app green_einvoicing_fbr
```
Custom fields, workspace links and default print settings are removed. Accounts and tax templates are kept (they may have ledger entries).

## Disclaimer
Tax rates are defaults (Dec 2026). Check current rates and your scenarios with FBR / your tax advisor. This app is not affiliated with FBR or PRAL.

---

**Contact:** greendigitize@gmail.com — by **Hafiz Saqib** (Green Digitize) · MIT License

<p align="center">Made with 💝 from Pakistan</p>
