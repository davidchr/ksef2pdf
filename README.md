# KSeF PDF Generator

Tool for converting Polish KSeF (Krajowy System e-Faktur) XML documents into professionally formatted PDF files.
---

## Python CLI tool (`ksef_pdf.py`)

Converts a KSeF XML file (invoice or UPO confirmation) to a PDF from the command line. Supports **Polish** and **English** output.

### Requirements

- Python 3.9+
- [uv](https://github.com/astral-sh/uv) (recommended) or pip

### Setup

Using `uv`:

```bash
# Create a virtual environment and install the only dependency
uv venv
source .venv/bin/activate
uv pip install reportlab
```

Using python venv:

```bash
python -m venv .venv
source .venv/bin/activate
pip install reportlab
```

### Usage

```
python ksef_pdf.py [input] [--lang {pl,en}] [-o OUTPUT] [--type {invoice,upo}]
```

| Argument | Description |
|----------|-------------|
| `input` | Path to KSeF XML file. Reads from **stdin** if omitted. |
| `--lang` | Output language: `pl` (Polish, **default**) or `en` (English). |
| `-o / --output` | Output PDF path. Defaults to `<input>.pdf` or `output.pdf` for stdin. |
| `--type` | Force document type: `invoice` or `upo`. Auto-detected from the XML root element if omitted. |

### Examples

```bash
# Invoice — Polish labels
python ksef_pdf.py assets/invoice.xml --lang pl -o invoice_pl.pdf

# Invoice — English labels
python ksef_pdf.py assets/invoice.xml --lang en -o invoice_en.pdf

# UPO confirmation — Polish
python ksef_pdf.py assets/upo.xml --lang pl -o upo_pl.pdf

# UPO confirmation — English
python ksef_pdf.py assets/upo.xml --lang en -o upo_en.pdf

# Read from stdin
cat invoice.xml | python ksef_pdf.py --lang en -o output.pdf
```

### Supported document types

Both are auto-detected from the XML root element:

- **`Faktura`** — KSeF invoices (FA v1, v2, v3). Supports all invoice types:
  - `VAT` — Standard VAT invoice
  - `ZAL` — Advance invoice
  - `ROZ` — Settlement invoice
  - `KOR` — Corrective invoice
  - `KOR_ZAL` / `KOR_ROZ` — Corrections to advance/settlement invoices
  - `UPR` — Simplified invoice
- **`Potwierdzenie`** — UPO official receipt confirmations (v4.2 and v4.3)

### PDF contents

**Invoice PDF:**
- Document title (translated invoice type) and invoice number
- Issue date, place of issue, delivery/service date, currency
- Seller and buyer details (name, NIP, address, contact)
- Line items table — description, unit, quantity, unit price, net value, VAT rate, VAT amount, gross value
- VAT summary by rate with totals
- Amount due (highlighted)
- Payment details — method, due date, paid status, bank account

**UPO PDF:**
- Document title and form code
- Receiving entity and session reference number
- Authentication context and hash
- Confirmed documents grid — seller NIP, KSeF document number, invoice number, dates, hash, transmission mode

### Number formatting

Numbers always use Polish formatting (`27 292,28 PLN`) regardless of the selected language, since the source data is Polish. Labels and column headers switch language.

---

## Example files

| File | Description |
|------|-------------|
| `assets/invoice.xml` | FA (3) invoice with 13 line items, VAT at 23%, total 33 569,50 PLN |
| `assets/upo.xml` | UPO v4.3 confirmation from the Ministry of Finance |