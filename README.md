### Sales Incentives

**Version 1.1**

Extends ERPNext sales commissions with customer-type rates, auto-assignment on Sales Order / Sales Invoice, and a formal **Sales Incentive Payout** workflow with accounting.

### Features

- **Commission by Customer Type** on Sales Person (options stay in sync with Customer Type)
- **Auto-assign** the logged-in sales person at 100% when Sales Team is empty
- **Sales Incentive Payout** — pay accrued Sales Invoice incentives, lock Sales Team rows, post a Journal Entry
- Optional **Payment Entry** when Source Account is Employee Payable
- Reports: Outstanding Sales Commission, Sales Person Commission (with payout status), Payout Report
- Workspace chart: Commission Accrued vs Paid (returns net into accrued)

### POSNext compatibility

This app works with or without **POSNext** (`pos_next`).

- If POSNext is installed, Sales Invoice keeps POSNext customizations and still applies Commission by Customer Type after POS contribution is calculated.
- If POSNext is not installed, Sales Invoice uses the standard ERPNext class. The rest of this app is unchanged.

POSNext is optional. The site and this app do not require it.

### Accounting setup

On **Company → Sales Incentive Defaults**:

| Field | Root type | Role |
|-------|-----------|------|
| Source Account | Asset | Credited on payout (cash/bank, or Employee Payable) |
| Target Account | Expense | Debited on payout (incentive expense) |

Typical flows:

1. **Expense + Asset (cash/bank)** — Journal Entry is the settlement.
2. **Expense + Payable (Employee)** — Journal Entry accrues liability; use **Create Payment Entry** on the payout to clear it via bank/cash.

### Operational workflow

1. Configure Sales Person rates and Company accounts.
2. Create / submit Sales Invoices with Sales Team incentives.
3. Open **Sales Incentive Payout**, pick invoices (**Get Sales Invoices** only lists unpaid rows with incentives &gt; 0).
4. Draft payouts do **not** reserve invoices; claim happens on submit.
5. Submit creates Journal Entry and locks Sales Team contribution fields.
6. Credit notes against paid invoices are blocked until the payout is cancelled.

### Installation

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app $URL_OF_THIS_REPO --branch main
bench install-app erpnext_sales_incentives
```

### Contributing

This app uses `pre-commit` for code formatting and linting:

```bash
cd apps/erpnext_sales_incentives
pre-commit install
```

Tools: ruff, eslint, prettier, pyupgrade.

### License

mit
