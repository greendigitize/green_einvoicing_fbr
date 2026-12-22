<h1 align="center">Green E-Invoicing FBR</h1>

<p align="center"><b>FBR / PRAL Digital Invoicing for ERPNext v15 and v16</b> — minimal, native, ready to go.</p>

<p align="center">
  <a href="license.txt"><img src="https://img.shields.io/badge/License-MIT-green.svg" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/ERPNext-v15%20%7C%20v16-0089FF.svg" alt="ERPNext v15 | v16">
  <img src="https://img.shields.io/badge/Frappe-Framework-0A0A0A.svg" alt="Frappe Framework">
  <img src="https://img.shields.io/badge/FBR-Digital%20Invoicing%20(PRAL)-01411C.svg" alt="FBR Digital Invoicing">
  <img src="https://img.shields.io/badge/Made%20for-Pakistan-01411C.svg" alt="Made for Pakistan">
  <img src="https://img.shields.io/badge/Price-Free%20Forever-brightgreen.svg" alt="Free Forever">
  <img src="https://img.shields.io/badge/PRs-welcome-orange.svg" alt="PRs welcome">
</p>

<p align="center">
  <a href="https://raw.githubusercontent.com/greendigitize/green_einvoicing_fbr/main/assets/01-company.png"><img src="assets/01-company.png" alt="Company > Green FBR Compliance" width="100%"></a>
</p>
<p align="center">
  <a href="https://raw.githubusercontent.com/greendigitize/green_einvoicing_fbr/main/assets/02-invoice-list.png"><img src="assets/02-invoice-list.png" width="125" alt="Invoice list"></a>
  <a href="https://raw.githubusercontent.com/greendigitize/green_einvoicing_fbr/main/assets/03-invoice.png"><img src="assets/03-invoice.png" width="125" alt="Invoice FBR tab"></a>
  <a href="https://raw.githubusercontent.com/greendigitize/green_einvoicing_fbr/main/assets/04-report.png"><img src="assets/04-report.png" width="125" alt="Green FBR Masters"></a>
  <a href="https://raw.githubusercontent.com/greendigitize/green_einvoicing_fbr/main/assets/05-fbr-status.png"><img src="assets/05-fbr-status.png" width="125" alt="FBR Status"></a>
  <a href="https://raw.githubusercontent.com/greendigitize/green_einvoicing_fbr/main/assets/06-tax-summary.png"><img src="assets/06-tax-summary.png" width="125" alt="FBR Tax Summary"></a>
</p>

---

## Why Green E-Invoicing FBR
- **Free forever and open source (MIT)** — no subscription, no per-invoice fee
- **Native ERPNext first** — uses ERPNext's own fields, reports and flow; tabs are added at the end, nothing native is moved or hidden
- **Ready in minutes** — tax accounts, tax templates, print formats and workspace links are created on install
- **Test without IRIS** — the built-in *Offline Test* mode checks every invoice against the DI rules before you have a token
- **Works where you sell** — Sales Invoice, POS Invoice (multi-terminal malls) and returns, automatic or manual

## Features
- **Digital Invoicing (DI API v1.12)** for **Sales Invoice** and **POS Invoice**: Valid / Invalid / Failed status, FBR invoice number, QR code
- **Three environments:** Sandbox, Production, and **Offline Test** (simulator inside the app — test everything without an IRIS account)
- **Automatic** (send on submit) or **Manual** (button on the form, bulk *Actions > Send to FBR* in the list, *Send Pending* in the report)
- **Auto-retry** every 10 minutes for Failed / Pending invoices (internet down at the till); the form refreshes itself when the status changes
- **Returns** go to FBR as *Debit Note* with the original FBR invoice number; a Valid invoice is never sent twice
- **Native first:** Tax ID = NTN/CNIC, Customs Tariff Number = HS Code, Address State = Province, ERPNext UOM mapped to FBR UOM automatically
- **Live data from FBR:** provinces, UOM, sale types and all HS codes are fetched automatically when a Sandbox / Production token is saved and refreshed weekly; buyer registration check (cached 24 h); UOM allowed for each HS code
- **Pakistan tax structure** created automatically for every Pakistan company:
  - *FBR Sales Tax*: Output 18%, Output 17% (old rate), Further Tax 4%, Extra Tax 3%, FED, ST Withheld, Input 18% / 17%, ST Withholding Payable
  - *Provincial Sales Tax on Services*: PRA 16%, SRB 15%, KPRA 15%, BRA 15%, ICT 15%
  - *Advance Income Tax 236G/236H*
  - Sales, purchase and item tax templates (reduced 5% / 10%, zero-rated, exempt)
- **Tabs (added at the end, native layout untouched):** Company > *Green FBR Compliance* (Pakistan companies only), Item > *Green FBR Item*, Customer > *Green FBR Customer*, Supplier > *Green FBR Supplier*
- **Accounting > Green FBR Masters** (native workspace card, v15 and v16, plus the v16 *Green FBR* sidebar):
  FBR Status, FBR Sales Register, FBR Purchase Register, FBR Tax Summary (Monthly / Quarterly / Half-Yearly / Yearly, any From–To range, straight from the General Ledger), FBR HS Code (PCT), FBR Sale Type, FBR UOM and **Green Journal Voucher**
- **Green Journal Voucher:** search, view, print, PDF and Excel of any voucher (Journal Entry, Sales / Purchase Invoice, Payment Entry and more) in a simple *Account | Description | Debit | Credit* layout with your Letter Head and an *Issued by / Checked by / Approved by* signature row
- **Print formats (set as default):** Green FBR Invoice (A4), Green FBR Purchase Invoice (A4), Green FBR POS Receipt (80 mm thermal)
- **Clean forms:** UOM column always visible in Sales / POS / Purchase Invoice items; compact status banners
- Reports refresh every time they are opened, so new invoices show at once

## Installation
```bash
cd ~/frappe-bench
bench get-app https://github.com/greendigitize/green_einvoicing_fbr.git
bench --site <your-site> install-app green_einvoicing_fbr
bench --site <your-site> migrate
bench --site <your-site> enable-scheduler
bench restart
```
Works with HRMS and other apps installed before or after it.

## Set up (5 minutes)
1. **Company** (country *Pakistan*) > tab **Green FBR Compliance**
   - Environment: start with **Offline Test** or **Sandbox**
   - Seller Details: NTN/CNIC, STRN; Seller Address: address, city, province
2. **Item** > tab **Green FBR Item**: HS Code (PCT) in format `0000.0000` and, if not standard rate, FBR Sale Type (+ SRO for reduced / exempt)
3. **Customer** > tab **Green FBR Customer**: for registered buyers NTN/CNIC, STRN, address and province are required
4. Use template **Sales Tax 18%** (registered buyer) or **Sales Tax 18% + Further Tax 4% (Unregistered)**
5. Submit the invoice — the FBR tab shows status, FBR invoice number, QR and the JSON sent / received

> In **Offline Test** the HS code list is empty until you add codes yourself (Accounting > Green FBR Masters > FBR HS Code (PCT)); with a Sandbox / Production token the full FBR list is fetched for you.

## Sandbox and Production (IRIS)
1. IRIS > **Digital Invoicing** > Integration Mode **API Integration** > choose **PRAL** (free)
2. Fill technical details (ERP: ERPNext, On Premises) and **whitelist your server's public IPv4**
   (`curl -4 -s ifconfig.me`)
3. Sandbox Environment > copy the **token** > paste in Company > Green FBR Compliance > *Sandbox Token* and **Save** — reference data and HS codes are fetched in the background
4. Company > **Green FBR Compliance** menu > **FBR Test Connection** (and **FBR Sync Reference Data** whenever you want a manual refresh)
5. Pass the sandbox scenarios shown in IRIS (Sandbox Scenario is filled automatically from the item's sale type)
6. IRIS gives the **Production token** > paste it, set Environment = **Production**

> **Offline Test** never reports to FBR. The status strip at the top of the Green FBR Compliance tab shows the current stage (Offline Test, token missing, connection checked, Production active). When you switch to Sandbox / Production, TEST invoices can be re-sent from the list (*Actions > Send to FBR*). If Sandbox / Production is chosen without a token, the strip turns orange and invoices stay *Pending*.

## PDF and Multi-Site Note
PDFs are made by `wkhtmltopdf` on the server, which opens the site by its **site name**. If the site name does not resolve on the server (a made-up name such as `erp.local`, or several sites on one bench), PDF download can fail with *HostNotFoundError*. The app already embeds letter-head images inside the Green Journal Voucher PDF, but for every print format add each site name to the server's hosts file once:
```bash
echo "127.0.0.1 <your-site>" | sudo tee -a /etc/hosts
```
Repeat for every site on a multi-site (multi-tenant) bench. On the Windows PC that opens the site by name, point the name to the server IP in `C:\Windows\System32\drivers\etc\hosts`, e.g. `192.168.1.50 <your-site>`. The app never edits `/etc/hosts` itself.

Each site keeps its own settings, tokens and companies, so one bench can serve several Pakistan businesses.

## Common FBR errors
| Code | Meaning | Fix |
|---|---|---|
| 401 | Unauthorized | Wrong token, or server IP not whitelisted in IRIS |
| 0044 | HS Code empty | Item > Green FBR Item > HS Code (PCT) |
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

## Contributing
This is a community app. Freelancers, fresh developers and ERPNext partners are welcome to test it, open issues and send pull requests — it is a real project to sharpen your skills on, and every fix helps Pakistani businesses. Sandbox testers are especially welcome.

## Disclaimer
Tax rates are defaults (Dec 2026). Check current rates and your scenarios with FBR / your tax advisor. This app is not affiliated with FBR or PRAL.

---

**Contact:** greendigitize@gmail.com — by **Hafiz Saqib** (Green Digitize) · MIT License

<p align="center">Made with 💝 from Pakistan</p>
