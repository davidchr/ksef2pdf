#!/usr/bin/env python3
"""
KSeF PDF Generator — KSeF-style layout
Converts KSeF XML invoice (Faktura) and UPO confirmation (Potwierdzenie)
files to PDFs matching the official Krajowy System e-Faktur viewer format.

Usage:
    python ksef_pdf.py invoice.xml --lang pl -o invoice.pdf
    python ksef_pdf.py invoice.xml --lang pl --ksef-ref Wersja_robocza_... -o invoice.pdf
    cat invoice.xml | python ksef_pdf.py --lang pl -o output.pdf

Requirements:
    pip install reportlab
"""

import argparse
import re
import sys
from dataclasses import dataclass, field
from io import BytesIO
from typing import List
import xml.etree.ElementTree as ET

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Table, TableStyle,
        Spacer, HRFlowable, KeepTogether, Indenter,
    )
    from reportlab.lib.enums import TA_LEFT, TA_RIGHT
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
except ImportError:
    print("Error: reportlab is required.\n  pip install reportlab", file=sys.stderr)
    sys.exit(1)

_FONT_REGULAR = "Helvetica"
_FONT_BOLD = "Helvetica-Bold"

_DEJAVU_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
]
_DEJAVU_BOLD_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
]


def _find_file(paths):
    import os
    for p in paths:
        if os.path.isfile(p):
            return p
    return None


_reg = _find_file(_DEJAVU_PATHS)
_reg_bold = _find_file(_DEJAVU_BOLD_PATHS)
if _reg and _reg_bold:
    pdfmetrics.registerFont(TTFont("DejaVuSans", _reg))
    pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", _reg_bold))
    _FONT_REGULAR = "DejaVuSans"
    _FONT_BOLD = "DejaVuSans-Bold"


# ── Colours ───────────────────────────────────────────────────────────────────

C_DARK = colors.HexColor("#343A40")
C_GRAY = colors.HexColor("#6C757D")
C_LIGHT = colors.HexColor("#F6F7FA")
C_LINE = colors.HexColor("#DEE2E6")
C_ACCENT = colors.HexColor("#CC0000")
C_WHITE = colors.white


# ── Translations ──────────────────────────────────────────────────────────────

LABELS = {
    "pl": {
        # Header
        "ksef_title_html": 'Krajowy System <font color="#CC0000">e</font>-Faktur',
        "invoice_number_label": "Numer faktury",
        "ksef_number_label": "Numer KSeF",
        "invoice_type_labels": {
            "VAT": "Faktura podstawowa",
            "ZAL": "Faktura zaliczkowa",
            "ROZ": "Faktura rozliczeniowa",
            "KOR": "Faktura korygująca",
            "KOR_ZAL": "Korekta faktury zaliczkowej",
            "KOR_ROZ": "Korekta faktury rozliczeniowej",
            "UPR": "Faktura uproszczona",
        },
        # Parties
        "seller": "Sprzedawca",
        "buyer": "Nabywca",
        "vat_prefix": "Prefiks VAT",
        "nip": "NIP",
        "name_label": "Nazwa",
        "address_label": "Adres",
        "email": "E-mail",
        "phone": "Telefon",
        "tax_id_other": "Identyfikator podatkowy inny",
        "buyer_system_id": "Identyfikator nabywcy",
        "jst": "Faktura dotyczy jednostki podrzędnej JST",
        "gv": "Faktura dotyczy członka grupy GV",
        "yes": "Tak",
        "no": "Nie",
        # Szczegóły
        "section_details": "Szczegóły",
        "issue_date_full": "Data wystawienia, z zastrzeżeniem art. 106na ust. 1 ustawy",
        "currency_label": "Kod waluty",
        "exchange_rate": "Kurs waluty",
        "exchange_rate_common": "Kurs waluty wspólny dla wszystkich wierszy faktury",
        "delivery_date_period": "Data dokonania lub zakończenia dostawy towarów lub wykonania usługi",
        "period_from": "od",
        "period_to": "do",
        "issue_place": "Miejsce wystawienia",
        # Pozycje
        "section_positions": "Pozycje",
        "invoice_currency_note_pln": "Faktura wystawiona w cenach netto w walucie PLN",
        "invoice_currency_note_foreign": "Faktura wystawiona w walucie",
        "col_lp": "Lp.",
        "col_name": "Nazwa towaru lub usługi",
        "col_unit_price_net": "Cena jedn. netto",
        "col_qty": "Ilość",
        "col_unit": "Jedn.",
        "col_vat_rate_item": "Stawka podatku",
        "col_net_value": "Wartość sprzedaży netto",
        # Amount due
        "amount_due_total": "Kwota należności ogółem",
        # Tax summary
        "section_tax_summary": "Podsumowanie stawek podatku",
        "col_rate_tax": "Stawka podatku",
        "col_net_tax": "Kwota netto",
        "col_vat_tax": "Kwota podatku",
        "col_gross_tax": "Kwota brutto",
        # Annotations
        "annotations_title": "Adnotacje",
        "ann_outside_pl": "Dostawa/usługa poza terytorium RP",
        "ann_self_billed": "Samofakturowanie",
        "ann_reverse_charge": "Odwrotne obciążenie",
        "ann_cash_method": "Metoda kasowa",
        "ann_split_payment": "Mechanizm podzielonej płatności",
        "ann_new_transport": "Nowe środki transportu",
        "ann_vat_exempt": "Zwolnienie z VAT",
        "ann_margin_tourist": "Procedura marży – usługi turystyki",
        "ann_margin_used": "Procedura marży – towary używane",
        "ann_margin_art": "Procedura marży – dzieła sztuki",
        "ann_margin_collect": "Procedura marży – przedmioty kolekcjonerskie i antyki",
        # Payment
        "section_payment": "Płatność",
        "payment_method_text": "Forma płatności",
        "payment_info": "Informacja o płatności",
        "no_payment": "Brak zapłaty",
        "payment_due_col": "Termin płatności",
        "payment_desc_col": "Opis płatności",
        "payment_methods": {
            "1": "gotówka",
            "2": "karta płatnicza",
            "3": "bon",
            "4": "czek",
            "5": "akredytywa",
            "6": "przelew bankowy",
            "7": "płatność mobilna",
        },
        # Bank account
        "section_bank": "Numer rachunku bankowego",
        "bank_account_full": "Pełny numer rachunku",
        "bank_swift": "Kod SWIFT",
        "bank_own": "Rachunek własny banku",
        "bank_name_label": "Nazwa banku",
        "bank_desc": "Opis rachunku",
        # WZ / Registries
        "section_wz": "Numery dokumentów magazynowych WZ",
        "wz_number_col": "Numer WZ",
        "section_registries": "Rejestry",
        "registry_name_col": "Pełna nazwa",
        # VAT rate display labels
        "vat_rate_labels": {
            "23": "23%", "22": "22%", "8": "8%", "7": "7%",
            "5": "5%", "4": "4%", "3": "3%", "0": "0%",
            "zw": "zw.", "oo": "oo", "np": "np.",
        },
        # Footer / UPO (kept for UPO rendering)
        "page": "Strona",
        "of_pages": "z",
        "generated": "Wygenerowano z KSeF",
        "upo_title": "URZĘDOWE POTWIERDZENIE ODBIORU (UPO)",
        "upo_recipient": "Podmiot przyjmujący",
        "upo_session": "Numer referencyjny sesji",
        "upo_form_code": "Kod formularza",
        "upo_auth_id": "Identyfikator kontekstu",
        "upo_auth_hash": "Skrót dokumentu uwierzytelniającego",
        "upo_docs_title": "POTWIERDZONE DOKUMENTY",
        "upo_seller_nip": "NIP sprzedawcy",
        "upo_ksef_number": "Numer KSeF dokumentu",
        "upo_invoice_number": "Numer faktury",
        "upo_issue_date": "Data wystawienia faktury",
        "upo_send_date": "Data przesłania dokumentu",
        "upo_ksef_date": "Data nadania numeru KSeF",
        "upo_hash": "Skrót dokumentu",
        "upo_send_mode": "Tryb wysyłki",
    },
    "en": {
        # Header
        "ksef_title_html": 'National <font color="#CC0000">e</font>-Invoice System',
        "invoice_number_label": "Invoice number",
        "ksef_number_label": "KSeF number",
        "invoice_type_labels": {
            "VAT": "Basic invoice",
            "ZAL": "Advance invoice",
            "ROZ": "Settlement invoice",
            "KOR": "Corrective invoice",
            "KOR_ZAL": "Advance invoice correction",
            "KOR_ROZ": "Settlement invoice correction",
            "UPR": "Simplified invoice",
        },
        # Parties
        "seller": "Seller",
        "buyer": "Buyer",
        "vat_prefix": "VAT prefix",
        "nip": "Tax ID (NIP)",
        "name_label": "Name",
        "address_label": "Address",
        "email": "E-mail",
        "phone": "Phone",
        "tax_id_other": "Foreign tax ID",
        "buyer_system_id": "Buyer identifier",
        "jst": "Invoice concerns JST subsidiary",
        "gv": "Invoice concerns GV group member",
        "yes": "Yes",
        "no": "No",
        # Szczegóły
        "section_details": "Details",
        "issue_date_full": "Issue date (pursuant to Art. 106na(1) of the VAT Act)",
        "currency_label": "Currency code",
        "exchange_rate": "Exchange rate",
        "exchange_rate_common": "Common exchange rate for all line items",
        "delivery_date_period": "Date of supply / service completion",
        "period_from": "from",
        "period_to": "to",
        "issue_place": "Place of issue",
        # Pozycje
        "section_positions": "Line items",
        "invoice_currency_note_pln": "Invoice issued at net prices in PLN",
        "invoice_currency_note_foreign": "Invoice issued in currency",
        "col_lp": "No.",
        "col_name": "Description",
        "col_unit_price_net": "Unit price (net)",
        "col_qty": "Qty",
        "col_unit": "Unit",
        "col_vat_rate_item": "VAT rate",
        "col_net_value": "Net value",
        # Amount due
        "amount_due_total": "Total amount due",
        # Tax summary
        "section_tax_summary": "VAT summary",
        "col_rate_tax": "VAT rate",
        "col_net_tax": "Net amount",
        "col_vat_tax": "VAT amount",
        "col_gross_tax": "Gross amount",
        # Annotations
        "annotations_title": "Annotations",
        "ann_outside_pl": "Supply / service outside Poland",
        "ann_self_billed": "Self-billing",
        "ann_reverse_charge": "Reverse charge",
        "ann_cash_method": "Cash accounting method",
        "ann_split_payment": "Split payment mechanism",
        "ann_new_transport": "New means of transport",
        "ann_vat_exempt": "VAT exemption",
        "ann_margin_tourist": "Margin procedure – tourism services",
        "ann_margin_used": "Margin procedure – used goods",
        "ann_margin_art": "Margin procedure – works of art",
        "ann_margin_collect": "Margin procedure – collector items and antiques",
        # Payment
        "section_payment": "Payment",
        "payment_method_text": "Payment method",
        "payment_info": "Payment information",
        "no_payment": "No payment",
        "payment_due_col": "Payment due date",
        "payment_desc_col": "Payment description",
        "payment_methods": {
            "1": "cash",
            "2": "payment card",
            "3": "voucher",
            "4": "cheque",
            "5": "letter of credit",
            "6": "bank transfer",
            "7": "mobile payment",
        },
        # Bank account
        "section_bank": "Bank account",
        "bank_account_full": "Full account number",
        "bank_swift": "SWIFT code",
        "bank_own": "Bank's own account",
        "bank_name_label": "Bank name",
        "bank_desc": "Account description",
        # WZ / Registries
        "section_wz": "WZ warehouse document numbers",
        "wz_number_col": "WZ number",
        "section_registries": "Registries",
        "registry_name_col": "Full name",
        # VAT rate labels
        "vat_rate_labels": {
            "23": "23%", "22": "22%", "8": "8%", "7": "7%",
            "5": "5%", "4": "4%", "3": "3%", "0": "0%",
            "zw": "exempt", "oo": "reverse charge", "np": "N/A",
        },
        # Footer / UPO
        "page": "Page",
        "of_pages": "of",
        "generated": "Generated from KSeF",
        "upo_title": "OFFICIAL RECEIPT CONFIRMATION (UPO)",
        "upo_recipient": "Receiving entity",
        "upo_session": "Session reference number",
        "upo_form_code": "Form code",
        "upo_auth_id": "Context identifier",
        "upo_auth_hash": "Authentication document hash",
        "upo_docs_title": "CONFIRMED DOCUMENTS",
        "upo_seller_nip": "Seller Tax ID (NIP)",
        "upo_ksef_number": "KSeF document number",
        "upo_invoice_number": "Invoice number",
        "upo_issue_date": "Invoice issue date",
        "upo_send_date": "Transmission date",
        "upo_ksef_date": "KSeF number assignment date",
        "upo_hash": "Document hash",
        "upo_send_mode": "Transmission mode",
    },
}


# ── Data classes ──────────────────────────────────────────────────────────────

@dataclass
class Address:
    country: str = ""
    line1: str = ""
    line2: str = ""

    def formatted_lines(self) -> List[str]:
        parts = []
        if self.line1:
            parts.append(self.line1)
        if self.line2:
            parts.append(self.line2)
        if self.country:
            parts.append(self.country)
        return parts


@dataclass
class Party:
    nip: str = ""
    nip_prefix: str = ""
    name: str = ""
    address: Address = field(default_factory=Address)
    email: str = ""
    phone: str = ""
    jst: str = ""
    gv: str = ""
    is_foreign: bool = False
    buyer_system_id: str = ""


@dataclass
class InvoiceItem:
    no: str = ""
    description: str = ""
    unit: str = ""
    quantity: str = ""
    unit_price: str = ""
    net_value: str = ""
    vat_rate: str = ""


@dataclass
class TaxLine:
    rate: str = ""
    net: float = 0.0
    vat: float = 0.0
    gross: float = 0.0


@dataclass
class Payment:
    paid: str = ""
    date: str = ""
    method: str = ""
    description: str = ""
    bank_account: str = ""
    swift: str = ""
    bank_name: str = ""
    own_bank_account: str = ""
    account_description: str = ""


@dataclass
class Invoice:
    form_version: str = ""
    invoice_type: str = "VAT"
    number: str = ""
    issue_date: str = ""
    issue_place: str = ""
    period_from: str = ""
    period_to: str = ""
    delivery_date: str = ""
    currency: str = "PLN"
    exchange_rate: str = ""
    exchange_rate_common: bool = False
    created_date: str = ""
    annotations: List[str] = field(default_factory=list)
    seller: Party = field(default_factory=Party)
    buyer: Party = field(default_factory=Party)
    items: List[InvoiceItem] = field(default_factory=list)
    tax_lines: List[TaxLine] = field(default_factory=list)
    net_total: float = 0.0
    vat_total: float = 0.0
    gross_total: float = 0.0
    payment: Payment = field(default_factory=Payment)
    wz_numbers: List[str] = field(default_factory=list)
    seller_registries: List[str] = field(default_factory=list)


@dataclass
class UPODocument:
    seller_nip: str = ""
    ksef_number: str = ""
    invoice_number: str = ""
    issue_date: str = ""
    send_date: str = ""
    ksef_date: str = ""
    hash_value: str = ""
    send_mode: str = ""


@dataclass
class UPO:
    recipient: str = ""
    session_ref: str = ""
    form_code: str = ""
    auth_id: str = ""
    auth_hash: str = ""
    documents: List[UPODocument] = field(default_factory=list)


# ── XML parsing ───────────────────────────────────────────────────────────────

def _strip_namespaces(xml_content: str) -> str:
    content = re.sub(r'\s+xmlns(?::\w+)?="[^"]*"', "", xml_content)
    content = re.sub(r"<(/?)\w+:", r"<\1", content)
    return content


def _txt(elem, path: str, default: str = "") -> str:
    child = elem.find(path)
    if child is not None and child.text:
        return " ".join(child.text.split())
    return default


def _parse_party(elem) -> Party:
    p = Party()
    p.nip_prefix = _txt(elem, "PrefiksPodatnika")
    di = elem.find("DaneIdentyfikacyjne")
    if di is not None:
        p.nip = _txt(di, "NIP")
        if not p.nip:
            country_code = _txt(di, "KodKraju")
            nr_id = _txt(di, "NrID")
            if nr_id:
                p.nip = nr_id
                p.is_foreign = True
                if country_code and not p.nip_prefix:
                    p.nip_prefix = country_code
        p.name = _txt(di, "Nazwa")
    addr = elem.find("Adres")
    if addr is not None:
        p.address = Address(
            country=_txt(addr, "KodKraju"),
            line1=_txt(addr, "AdresL1"),
            line2=_txt(addr, "AdresL2"),
        )
    dk = elem.find("DaneKontaktowe")
    if dk is not None:
        p.email = _txt(dk, "Email")
        p.phone = _txt(dk, "Telefon")
    p.jst = _txt(elem, "JST")
    p.gv = _txt(elem, "GV")
    p.buyer_system_id = _txt(elem, "IdentyfikatorNabywcy")
    return p


def _to_float(s: str) -> float:
    try:
        return float(s.replace(",", ".").replace(" ", ""))
    except (ValueError, AttributeError):
        return 0.0


_RATE_MAP = {
    "1": "23", "2": "22", "3": "8", "4": "7", "5": "5",
    "6": "4", "7": "3", "8": "0", "9": "zw", "10": "oo", "11": "np",
}


def parse_invoice(xml_content: str) -> Invoice:
    root = ET.fromstring(_strip_namespaces(xml_content))
    inv = Invoice()

    nagl = root.find("Naglowek")
    if nagl is not None:
        kf = nagl.find("KodFormularza")
        if kf is not None:
            inv.form_version = kf.get("kodSystemowy", "")
        raw_dt = _txt(nagl, "DataWytworzeniaFa")
        if raw_dt:
            inv.created_date = raw_dt.replace("T", " ").split(".")[0]

    p1 = root.find("Podmiot1")
    if p1 is not None:
        inv.seller = _parse_party(p1)
    p2 = root.find("Podmiot2")
    if p2 is not None:
        inv.buyer = _parse_party(p2)

    fa = root.find("Fa")
    if fa is None:
        return inv

    inv.currency = _txt(fa, "KodWaluty", "PLN")
    inv.issue_date = _txt(fa, "P_1")
    inv.issue_place = _txt(fa, "P_1M")
    inv.number = _txt(fa, "P_2")
    inv.delivery_date = _txt(fa, "P_6")
    okres = fa.find("OkresFa")
    if okres is not None:
        inv.period_from = _txt(okres, "P_6_Od")
        inv.period_to = _txt(okres, "P_6_Do")
    inv.invoice_type = _txt(fa, "RodzajFaktury", "VAT")
    inv.gross_total = _to_float(_txt(fa, "P_15"))

    for idx, rate_label in _RATE_MAP.items():
        net_e = fa.find(f"P_13_{idx}")
        vat_e = fa.find(f"P_14_{idx}")
        if net_e is not None and net_e.text:
            net_val = _to_float(net_e.text)
            vat_val = _to_float(vat_e.text) if vat_e is not None and vat_e.text else 0.0
            inv.tax_lines.append(TaxLine(rate=rate_label, net=net_val, vat=vat_val, gross=net_val + vat_val))
            inv.net_total += net_val
            inv.vat_total += vat_val

    exchange_rates = []
    for w in fa.findall("FaWiersz"):
        inv.items.append(InvoiceItem(
            no=_txt(w, "NrWierszaFa"),
            description=_txt(w, "P_7"),
            unit=_txt(w, "P_8A"),
            quantity=_txt(w, "P_8B"),
            unit_price=_txt(w, "P_9A"),
            net_value=_txt(w, "P_11"),
            vat_rate=_txt(w, "P_12"),
        ))
        kr = _txt(w, "KursWaluty")
        if kr:
            exchange_rates.append(kr)

    if exchange_rates:
        inv.exchange_rate = exchange_rates[0]
        inv.exchange_rate_common = len(set(exchange_rates)) == 1

    adnot = fa.find("Adnotacje")
    if adnot is not None:
        if _txt(adnot, "P_16") == "1":
            inv.annotations.append("ann_outside_pl")
        if _txt(adnot, "P_17") == "1":
            inv.annotations.append("ann_self_billed")
        if _txt(adnot, "P_18") == "1":
            inv.annotations.append("ann_reverse_charge")
        if _txt(adnot, "P_18A") == "1":
            inv.annotations.append("ann_cash_method")
        zwol = adnot.find("Zwolnienie")
        if zwol is not None and _txt(zwol, "P_19") == "1":
            inv.annotations.append("ann_vat_exempt")
        nst = adnot.find("NoweSrodkiTransportu")
        if nst is not None and _txt(nst, "P_22") == "1":
            inv.annotations.append("ann_new_transport")
        pmarzy = adnot.find("PMarzy")
        if pmarzy is not None:
            for key, ann in [
                ("P_PMarzy_1", "ann_margin_tourist"), ("P_PMarzy_2", "ann_margin_used"),
                ("P_PMarzy_3", "ann_margin_art"), ("P_PMarzy_4", "ann_margin_collect"),
            ]:
                if _txt(pmarzy, key) == "1":
                    inv.annotations.append(ann)

    pl = fa.find("Platnosc")
    if pl is not None:
        date = _txt(pl, "DataZaplaty") or _txt(pl, "TerminPlatnosci/Termin")
        description = _txt(pl, "TerminPlatnosci/OpisPlatnosci")
        bank_account = _txt(pl, "NrRachunku") or _txt(pl, "RachunekBankowy/NrRB")
        inv.payment = Payment(
            paid=_txt(pl, "Zaplacono"),
            date=date,
            method=_txt(pl, "FormaPlatnosci"),
            description=description,
            bank_account=bank_account,
            swift=_txt(pl, "RachunekBankowy/SWIFT"),
            bank_name=_txt(pl, "RachunekBankowy/NazwaBanku"),
            own_bank_account=_txt(pl, "RachunekBankowy/RachWlasnyBanku"),
            account_description=_txt(pl, "RachunekBankowy/OpisRachunku"),
        )

    numer_wz = fa.find("NumerWZ")
    if numer_wz is not None:
        for wz in numer_wz.findall("NrWZ"):
            if wz.text:
                inv.wz_numbers.append(wz.text.strip())

    rejestry = root.find("Podmiot1/Rejestry")
    if rejestry is not None:
        for rejestr in rejestry.findall("Rejestr"):
            name = _txt(rejestr, "PelnaNazwa")
            if name:
                inv.seller_registries.append(name)

    return inv


def parse_upo(xml_content: str) -> UPO:
    root = ET.fromstring(_strip_namespaces(xml_content))
    upo = UPO()
    upo.recipient = _txt(root, "NazwaPodmiotuPrzyjmujacego")
    upo.session_ref = _txt(root, "NumerReferencyjnySesji")
    upo.form_code = _txt(root, "KodFormularza")
    uwierz = root.find("Uwierzytelnienie")
    if uwierz is not None:
        id_kont = uwierz.find("IdKontekstu")
        if id_kont is not None:
            for child in id_kont:
                if child.text:
                    upo.auth_id = child.text.strip()
                    break
        h = uwierz.find("SkrotDokumentuUwierzytelniajacego")
        if h is not None and h.text:
            upo.auth_hash = h.text.strip()
    for dok in root.findall("Dokument"):
        upo.documents.append(UPODocument(
            seller_nip=_txt(dok, "NipSprzedawcy"),
            ksef_number=_txt(dok, "NumerKSeFDokumentu"),
            invoice_number=_txt(dok, "NumerFaktury"),
            issue_date=_txt(dok, "DataWystawieniaFaktury"),
            send_date=_txt(dok, "DataPrzeslaniaDokumentu"),
            ksef_date=_txt(dok, "DataNadaniaNumeruKSeF"),
            hash_value=_txt(dok, "SkrotDokumentu"),
            send_mode=_txt(dok, "TrybWysylki"),
        ))
    return upo


def detect_doc_type(xml_content: str) -> str:
    root = ET.fromstring(_strip_namespaces(xml_content))
    tag = root.tag.lower()
    return "upo" if "potwierdzenie" in tag else "invoice"


# ── Number / date formatting ──────────────────────────────────────────────────

def fmt_num(value: float, decimals: int = 2) -> str:
    formatted = f"{value:,.{decimals}f}"
    return formatted.replace(",", " ").replace(".", ",")


def fmt_money(value: float, currency: str = "PLN") -> str:
    return f"{fmt_num(value)} {currency}"


def fmt_date(date_str: str) -> str:
    """Convert YYYY-MM-DD to DD.MM.YYYY; pass through anything else."""
    if not date_str:
        return ""
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", date_str)
    if m:
        return f"{m.group(3)}.{m.group(2)}.{m.group(1)}"
    return date_str


# ── PDF style helpers ─────────────────────────────────────────────────────────

def _s(font=None, size=8, color=C_DARK, bold=False, align=TA_LEFT,
       space_before=0, space_after=0, leading=None, left_indent=0) -> ParagraphStyle:
    if font is None:
        font = _FONT_REGULAR
    return ParagraphStyle(
        "s",
        fontName=_FONT_BOLD if bold else font,
        fontSize=size,
        textColor=color,
        alignment=align,
        spaceBefore=space_before,
        spaceAfter=space_after,
        leading=leading or size * 1.35,
        leftIndent=left_indent,
        wordWrap="LTR",
    )


def _make_styles() -> dict:
    return {
        # ── KSeF invoice styles ──
        "ksef_title": _s(size=14, bold=True, space_after=0, left_indent=4),
        "inv_num_label": _s(size=7.5, color=C_GRAY, align=TA_RIGHT, space_after=1),
        "inv_number": _s(size=14, bold=True, align=TA_RIGHT, leading=22, space_after=2),
        "inv_type": _s(size=8.5, align=TA_RIGHT, space_after=1),
        "inv_ksef_ref": _s(size=7.5, color=C_GRAY, align=TA_RIGHT, space_after=0),
        "party_title": _s(size=9, bold=True, space_before=2, space_after=6),
        "party_line": _s(size=8, space_after=1, leading=11),
        "party_small": _s(size=7.5, space_after=1, leading=10),
        "party_addr_label": _s(size=8, bold=True, space_before=5, space_after=2, leading=11),
        "section_title": _s(size=9, bold=True, space_before=10, space_after=6, left_indent=0),
        "detail_text": _s(size=8, space_after=2, leading=12, left_indent=0),
        "detail_gray": _s(size=7.5, color=C_GRAY, space_after=2, leading=11, left_indent=0),
        "currency_note": _s(size=7.5, color=C_GRAY, space_after=4, left_indent=0),
        "amount_total": _s(size=10, bold=True, align=TA_RIGHT, space_before=5, space_after=5),
        "pay_method_line": _s(size=8, color=C_GRAY, space_after=4, left_indent=0),
        "pay_due_right": _s(size=8.5, bold=False, align=TA_RIGHT, space_before=2, space_after=6),
        "ann_item": _s(size=8, space_after=2, left_indent=0),
        "bank_label": _s(size=7.5, bold=True),
        "bank_value": _s(size=7.5),
        # ── Table cell styles ──
        "th": _s(size=7.5, bold=True),
        "th_r": _s(size=7.5, bold=True, align=TA_RIGHT),
        "td": _s(size=7.5),
        "td_r": _s(size=7.5, align=TA_RIGHT),
        # ── UPO styles (legacy) ──
        "doc_title": _s(size=16, bold=True, space_after=1, leading=20),
        "doc_subtitle": _s(size=9, color=C_GRAY, space_after=6),
        "section": _s(size=7.5, bold=True, space_before=8, space_after=4),
        "label": _s(size=7, color=C_GRAY, space_after=1),
        "value": _s(size=8, bold=True, space_after=4),
        "normal": _s(size=8, space_after=2),
        "small": _s(size=7, color=C_GRAY),
    }


# ── Table style ───────────────────────────────────────────────────────────────

def _ksef_tbl_style(has_header: bool = True) -> TableStyle:
    cmds = [
        ("GRID", (0, 0), (-1, -1), 0.5, C_LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if has_header:
        cmds += [
            ("BACKGROUND", (0, 0), (-1, 0), C_LIGHT),
            ("FONTNAME", (0, 0), (-1, 0), _FONT_BOLD),
        ]
    return TableStyle(cmds)


def _section_header_legacy(text: str, st, width: float = None) -> Table:
    t = Table([[Paragraph(text, st["section"])]], colWidths=[width] if width else ["100%"])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), C_LIGHT),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("BOX", (0, 0), (-1, -1), 0.4, C_LINE),
    ]))
    return t


# ── Invoice PDF ───────────────────────────────────────────────────────────────

def generate_invoice_pdf(inv: Invoice, lang: str, output_path: str, ksef_ref: str = "") -> None:
    L = LABELS[lang]
    st = _make_styles()
    page_w, _ = A4
    margin = 15 * mm
    usable_w = page_w - 2 * margin
    tbl_indent = 2 * mm
    tw = usable_w - tbl_indent

    def _tbl(table):
        return [Indenter(left=tbl_indent), table, Indenter(left=-tbl_indent)]

    def _hr(thickness=0.5, space_before=4, space_after=6):
        return HRFlowable(width="100%", thickness=thickness, color=C_LINE,
                          spaceBefore=space_before, spaceAfter=space_after)

    def _build_story():
        story = []

        # ── Header ───────────────────────────────────────────────────────────
        inv_type_label = L["invoice_type_labels"].get(inv.invoice_type, L["invoice_type_labels"]["VAT"])
        right_lines = [
            Paragraph(L["invoice_number_label"], st["inv_num_label"]),
            Paragraph(inv.number or "—", st["inv_number"]),
            Paragraph(inv_type_label, st["inv_type"]),
        ]
        if ksef_ref:
            right_lines.append(Paragraph(f'{L["ksef_number_label"]}: {ksef_ref}', st["inv_ksef_ref"]))
        elif inv.form_version:
            right_lines.append(Paragraph(f'{L["ksef_number_label"]}: {inv.form_version}', st["inv_ksef_ref"]))

        header_tbl = Table(
            [[Paragraph(L["ksef_title_html"], st["ksef_title"]), right_lines]],
            colWidths=[usable_w * 0.45, usable_w * 0.55],
        )
        header_tbl.setStyle(TableStyle([
            ("VALIGN", (0, 0), (0, 0), "BOTTOM"),
            ("VALIGN", (1, 0), (1, 0), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(header_tbl)
        story.append(_hr(thickness=0.8, space_before=2, space_after=8))

        # ── Parties ───────────────────────────────────────────────────────────
        def _party_block(party: Party, is_buyer: bool = False) -> list:
            lines = []
            if party.buyer_system_id and is_buyer:
                lines.append(Paragraph(
                    f'<b>{L["buyer_system_id"]}:</b> {party.buyer_system_id}',
                    st["party_line"],
                ))
            if party.is_foreign:
                tax_display = f"{party.nip_prefix} {party.nip}".strip() if party.nip_prefix else party.nip
                lines.append(Paragraph(
                    f'<b>{L["tax_id_other"]}:</b> {tax_display}',
                    st["party_line"],
                ))
            else:
                if party.nip_prefix and not is_buyer:
                    lines.append(Paragraph(
                        f'<b>{L["vat_prefix"]}:</b> {party.nip_prefix}',
                        st["party_line"],
                    ))
                if party.nip:
                    lines.append(Paragraph(
                        f'<b>{L["nip"]}:</b> {party.nip}',
                        st["party_line"],
                    ))
            if party.name:
                lines.append(Paragraph(
                    f'<b>{L["name_label"]}:</b> {party.name}',
                    st["party_line"],
                ))
            addr_lines = party.address.formatted_lines()
            if addr_lines:
                lines.append(Spacer(1, 5))
                lines.append(Paragraph(L["address_label"], st["party_addr_label"]))
                for al in addr_lines:
                    lines.append(Paragraph(al, st["party_line"]))
                lines.append(Spacer(1, 5))
            if party.email:
                lines.append(Paragraph(f'<b>{L["email"]}:</b> {party.email}', st["party_line"]))
            if party.phone:
                lines.append(Paragraph(f'<b>{L["phone"]}:</b> {party.phone}', st["party_line"]))
            if is_buyer:
                if party.jst:
                    jst_val = L["yes"] if party.jst == "1" else L["no"]
                    lines.append(Paragraph(f'<b>{L["jst"]}:</b> {jst_val}', st["party_small"]))
                if party.gv:
                    gv_val = L["yes"] if party.gv == "1" else L["no"]
                    lines.append(Paragraph(f'<b>{L["gv"]}:</b> {gv_val}', st["party_small"]))
            return lines

        seller_col = [Paragraph(L["seller"], st["party_title"])] + _party_block(inv.seller, is_buyer=False)
        buyer_col = [Paragraph(L["buyer"], st["party_title"])] + _party_block(inv.buyer, is_buyer=True)

        max_len = max(len(seller_col), len(buyer_col))
        seller_col += [Spacer(1, 1)] * (max_len - len(seller_col))
        buyer_col += [Spacer(1, 1)] * (max_len - len(buyer_col))

        parties_tbl = Table(
            list(zip(seller_col, buyer_col)),
            colWidths=[usable_w / 2, usable_w / 2],
        )
        parties_tbl.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 1),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ("LINEBEFORE", (1, 0), (1, -1), 0.4, C_LINE),
        ]))
        story.append(parties_tbl)
        story.append(_hr(space_before=6, space_after=6))

        # ── Szczegóły ─────────────────────────────────────────────────────────
        story.append(Paragraph(L["section_details"], st["section_title"]))

        left_details = []
        right_details = []

        if inv.issue_date:
            left_details.append(Paragraph(
                f'{L["issue_date_full"]}: <b>{fmt_date(inv.issue_date)}</b>',
                st["detail_text"],
            ))
        if inv.currency and inv.currency != "PLN":
            left_details.append(Paragraph(
                f'{L["currency_label"]}: <b>{inv.currency}</b>',
                st["detail_text"],
            ))
        if inv.exchange_rate:
            try:
                rate_fmt = fmt_num(float(inv.exchange_rate), decimals=6)
            except ValueError:
                rate_fmt = inv.exchange_rate
            left_details.append(Paragraph(
                f'{L["exchange_rate"]}: <b>{rate_fmt}</b>',
                st["detail_text"],
            ))
        if inv.issue_place:
            left_details.append(Paragraph(
                f'{L["issue_place"]}: <b>{inv.issue_place}</b>',
                st["detail_text"],
            ))

        if inv.period_from or inv.period_to:
            if inv.period_from and inv.period_to:
                period_str = (f'{L["period_from"]} {fmt_date(inv.period_from)} '
                              f'{L["period_to"]} {fmt_date(inv.period_to)}')
            else:
                period_str = fmt_date(inv.period_from or inv.period_to)
            right_details.append(Paragraph(
                f'{L["delivery_date_period"]}: <b>{period_str}</b>',
                st["detail_text"],
            ))
        elif inv.delivery_date:
            right_details.append(Paragraph(
                f'{L["delivery_date_period"]}: <b>{fmt_date(inv.delivery_date)}</b>',
                st["detail_text"],
            ))
        if inv.exchange_rate_common:
            right_details.append(Paragraph(L["exchange_rate_common"], st["detail_gray"]))

        if right_details:
            max_d = max(len(left_details), len(right_details))
            left_details += [Spacer(1, 1)] * (max_d - len(left_details))
            right_details += [Spacer(1, 1)] * (max_d - len(right_details))
            det_tbl = Table(
                list(zip(left_details, right_details)),
                colWidths=[tw / 2, tw / 2],
            )
            det_tbl.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 1),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]))
            story.extend(_tbl(det_tbl))
        else:
            for p in left_details:
                story.append(p)

        story.append(_hr(space_before=4, space_after=6))

        # ── Pozycje ───────────────────────────────────────────────────────────
        story.append(Paragraph(L["section_positions"], st["section_title"]))

        if inv.currency and inv.currency != "PLN":
            story.append(Paragraph(
                f'{L["invoice_currency_note_foreign"]} {inv.currency}',
                st["currency_note"],
            ))
        else:
            story.append(Paragraph(L["invoice_currency_note_pln"], st["currency_note"]))

        if inv.items:
            col_widths = [10 * mm, None, 30 * mm, 18 * mm, 15 * mm, 25 * mm, 22 * mm]
            col_widths[1] = tw - sum(w for w in col_widths if w is not None)

            headers = [
                Paragraph(L["col_lp"], st["th"]),
                Paragraph(L["col_name"], st["th"]),
                Paragraph(L["col_unit_price_net"], st["th_r"]),
                Paragraph(L["col_qty"], st["th_r"]),
                Paragraph(L["col_unit"], st["th_r"]),
                Paragraph(L["col_vat_rate_item"], st["th_r"]),
                Paragraph(L["col_net_value"], st["th_r"]),
            ]
            rows = [headers]
            for item in inv.items:
                rate_label = L["vat_rate_labels"].get(item.vat_rate, f"{item.vat_rate}%")
                rows.append([
                    Paragraph(item.no, st["td"]),
                    Paragraph(item.description, st["td"]),
                    Paragraph(fmt_num(_to_float(item.unit_price)), st["td_r"]),
                    Paragraph(item.quantity, st["td_r"]),
                    Paragraph(item.unit, st["td"]),
                    Paragraph(rate_label, st["td_r"]),
                    Paragraph(fmt_num(_to_float(item.net_value)), st["td_r"]),
                ])
            items_tbl = Table(rows, colWidths=col_widths, repeatRows=1)
            items_tbl.setStyle(_ksef_tbl_style())
            story.extend(_tbl(items_tbl))
        else:
            story.append(Paragraph("—", st["td"]))

        story.append(Paragraph(
            f'{L["amount_due_total"]}: <b>{fmt_money(inv.gross_total, inv.currency)}</b>',
            st["amount_total"],
        ))

        # ── Podsumowanie stawek podatku ───────────────────────────────────────
        story.append(Paragraph(L["section_tax_summary"], st["section_title"]))

        if inv.tax_lines:
            tax_col_w = [10 * mm, None, 28 * mm, 30 * mm, 35 * mm]
            tax_col_w[1] = tw - sum(w for w in tax_col_w if w is not None)
            tax_headers = [
                Paragraph(L["col_lp"], st["th"]),
                Paragraph(L["col_rate_tax"], st["th"]),
                Paragraph(L["col_net_tax"], st["th_r"]),
                Paragraph(L["col_vat_tax"], st["th_r"]),
                Paragraph(L["col_gross_tax"], st["th_r"]),
            ]
            tax_rows = [tax_headers]
            for i, tl in enumerate(inv.tax_lines, 1):
                rate_lbl = L["vat_rate_labels"].get(tl.rate, f"{tl.rate}%")
                tax_rows.append([
                    Paragraph(str(i), st["td"]),
                    Paragraph(rate_lbl, st["td"]),
                    Paragraph(fmt_num(tl.net), st["td_r"]),
                    Paragraph(fmt_num(tl.vat), st["td_r"]),
                    Paragraph(fmt_num(tl.gross), st["td_r"]),
                ])
            tax_tbl = Table(tax_rows, colWidths=tax_col_w)
            tax_tbl.setStyle(_ksef_tbl_style())
            story.extend(_tbl(tax_tbl))
        else:
            story.append(Paragraph("—", st["td"]))

        story.append(Spacer(1, 6))

        # ── Adnotacje ─────────────────────────────────────────────────────────
        if inv.annotations:
            story.append(Paragraph(L["annotations_title"], st["section_title"]))
            for ann_key in inv.annotations:
                story.append(Paragraph(L.get(ann_key, ann_key), st["ann_item"]))
            story.append(_hr(space_before=4, space_after=6))

        # ── Płatność ──────────────────────────────────────────────────────────
        pay = inv.payment
        if pay.date or pay.method or pay.bank_account or pay.swift or pay.bank_name:
            story.append(Paragraph(L["section_payment"], st["section_title"]))

            if pay.method:
                method_lbl = L["payment_methods"].get(pay.method, pay.method)
                story.append(Paragraph(
                    f'{L["payment_method_text"]}: {method_lbl}',
                    st["pay_method_line"],
                ))
            elif not pay.paid:
                story.append(Paragraph(
                    f'{L["payment_info"]}: {L["no_payment"]}',
                    st["pay_method_line"],
                ))

            if pay.date:
                if pay.description:
                    pay_col_w = [tw / 2, tw / 2]
                    pay_rows = [
                        [Paragraph(L["payment_due_col"], st["th"]),
                         Paragraph(L["payment_desc_col"], st["th"])],
                        [Paragraph(fmt_date(pay.date), st["td"]),
                         Paragraph(pay.description, st["td"])],
                    ]
                    pay_tbl = Table(pay_rows, colWidths=pay_col_w)
                    pay_tbl.setStyle(_ksef_tbl_style())
                    story.extend(_tbl(pay_tbl))
                else:
                    pay_tbl = Table(
                        [[Paragraph(L["payment_due_col"], st["th"])],
                         [Paragraph(fmt_date(pay.date), st["td"])]],
                        colWidths=[usable_w / 3],
                        hAlign="RIGHT",
                    )
                    pay_tbl.setStyle(_ksef_tbl_style())
                    story.append(pay_tbl)

            story.append(Spacer(1, 6))

        # ── Numer rachunku bankowego ───────────────────────────────────────────
        if pay.bank_account or pay.swift or pay.bank_name:
            story.append(Paragraph(L["section_bank"], st["section_title"]))
            bank_rows = [
                [Paragraph(L["bank_account_full"], st["bank_label"]),
                 Paragraph(pay.bank_account or "", st["bank_value"])],
                [Paragraph(L["bank_swift"], st["bank_label"]),
                 Paragraph(pay.swift or "", st["bank_value"])],
                [Paragraph(L["bank_own"], st["bank_label"]),
                 Paragraph(pay.own_bank_account or "", st["bank_value"])],
                [Paragraph(L["bank_name_label"], st["bank_label"]),
                 Paragraph(pay.bank_name or "", st["bank_value"])],
                [Paragraph(L["bank_desc"], st["bank_label"]),
                 Paragraph(pay.account_description or "", st["bank_value"])],
            ]
            bank_tbl = Table(bank_rows, colWidths=[55 * mm, tw - 55 * mm])
            bank_tbl.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.5, C_LINE),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("BACKGROUND", (0, 0), (0, -1), C_LIGHT),
            ]))
            story.extend(_tbl(bank_tbl))
            story.append(Spacer(1, 6))

        # ── Numery WZ ─────────────────────────────────────────────────────────
        if inv.wz_numbers:
            story.append(Paragraph(L["section_wz"], st["section_title"]))
            wz_rows = [[Paragraph(L["wz_number_col"], st["th"])]]
            for wz in inv.wz_numbers:
                wz_rows.append([Paragraph(wz, st["td"])])
            wz_tbl = Table(wz_rows, colWidths=[80 * mm], hAlign="LEFT")
            wz_tbl.setStyle(_ksef_tbl_style())
            story.extend(_tbl(wz_tbl))
            story.append(Spacer(1, 6))

        # ── Rejestry ──────────────────────────────────────────────────────────
        if inv.seller_registries:
            story.append(Paragraph(L["section_registries"], st["section_title"]))
            reg_rows = [[Paragraph(L["registry_name_col"], st["th"])]]
            for reg in inv.seller_registries:
                reg_rows.append([Paragraph(reg, st["td"])])
            reg_tbl = Table(reg_rows, colWidths=[80 * mm], hAlign="LEFT")
            reg_tbl.setStyle(_ksef_tbl_style())
            story.extend(_tbl(reg_tbl))
            story.append(Spacer(1, 6))

        story.append(Spacer(1, 12))
        return story

    # First pass to count pages
    buf = BytesIO()
    tmp = SimpleDocTemplate(buf, pagesize=A4, leftMargin=margin, rightMargin=margin,
                            topMargin=8 * mm, bottomMargin=20 * mm)
    tmp.build(_build_story())
    total_pages = tmp.page

    def _footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(_FONT_REGULAR, 7)
        canvas.setFillColor(C_GRAY)
        canvas.drawRightString(page_w - margin, 10 * mm,
                               f"{doc.page} {L['of_pages']} {total_pages}")
        canvas.drawString(margin, 10 * mm, L["generated"])
        canvas.restoreState()

    real_doc = SimpleDocTemplate(
        output_path, pagesize=A4, leftMargin=margin, rightMargin=margin,
        topMargin=8 * mm, bottomMargin=20 * mm,
        title=inv.number or "Invoice", author="KSeF PDF Generator",
    )
    real_doc.build(_build_story(), onFirstPage=_footer, onLaterPages=_footer)


# ── UPO PDF ───────────────────────────────────────────────────────────────────

def generate_upo_pdf(upo: UPO, lang: str, output_path: str) -> None:
    L = LABELS[lang]
    st = _make_styles()
    page_w, _ = A4
    margin = 15 * mm
    usable_w = page_w - 2 * margin
    story = []

    story.append(Paragraph(L["upo_title"], st["doc_title"]))
    if upo.form_code:
        story.append(Paragraph(upo.form_code, st["doc_subtitle"]))
    story.append(HRFlowable(width="100%", thickness=1.5, color=C_DARK, spaceAfter=8))

    meta = [(L["upo_recipient"], upo.recipient), (L["upo_session"], upo.session_ref)]
    if upo.auth_id:
        meta.append((L["upo_auth_id"], upo.auth_id))
    for lbl, val in meta:
        if val:
            story.append(Paragraph(lbl, st["label"]))
            story.append(Paragraph(val, st["value"]))
    if upo.auth_hash:
        story.append(Paragraph(L["upo_auth_hash"], st["label"]))
        story.append(Paragraph(upo.auth_hash, _s(size=7, bold=True, space_after=4)))
    story.append(Spacer(1, 8))

    story.append(_section_header_legacy(L["upo_docs_title"], st))
    story.append(Spacer(1, 4))

    for dok in upo.documents:
        fields = [
            (L["upo_seller_nip"], dok.seller_nip),
            (L["upo_invoice_number"], dok.invoice_number),
            (L["upo_ksef_number"], dok.ksef_number),
            (L["upo_issue_date"], dok.issue_date),
            (L["upo_send_date"], dok.send_date),
            (L["upo_ksef_date"], dok.ksef_date),
            (L["upo_send_mode"], dok.send_mode),
        ]
        visible = [(lbl, val) for lbl, val in fields if val]
        if not visible:
            continue
        rows = []
        for j in range(0, len(visible), 2):
            pair = visible[j:j + 2]
            lbl_row = [Paragraph(p[0], st["label"]) for p in pair]
            val_row = [Paragraph(p[1], st["value"]) for p in pair]
            if len(pair) == 1:
                lbl_row.append(Paragraph("", st["label"]))
                val_row.append(Paragraph("", st["value"]))
            rows.append(lbl_row)
            rows.append(val_row)
        if dok.hash_value:
            rows.append([Paragraph(L["upo_hash"], st["label"]), Paragraph("", st["label"])])
            rows.append([Paragraph(dok.hash_value, _s(size=7, bold=True, space_after=2)),
                         Paragraph("", st["label"])])
        doc_tbl = Table(rows, colWidths=[usable_w / 2, usable_w / 2])
        doc_tbl.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 1),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ("BOX", (0, 0), (-1, -1), 0.4, C_LINE),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FAFAFA")),
        ]))
        story.append(doc_tbl)
        story.append(Spacer(1, 4))

    story.append(Spacer(1, 16))

    def _footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(_FONT_REGULAR, 7)
        canvas.setFillColor(C_GRAY)
        canvas.drawRightString(page_w - margin, 10 * mm, f"{L['page']} {doc.page}")
        canvas.drawString(margin, 10 * mm, L["generated"])
        canvas.restoreState()

    pdf_doc = SimpleDocTemplate(
        output_path, pagesize=A4, leftMargin=margin, rightMargin=margin,
        topMargin=8 * mm, bottomMargin=20 * mm, title="UPO", author="KSeF PDF Generator",
    )
    pdf_doc.build(story, onFirstPage=_footer, onLaterPages=_footer)


# ── CLI ───────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert a KSeF XML invoice or UPO to a PDF matching the KSeF viewer format.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python ksef_pdf.py invoice.xml --lang pl -o invoice.pdf
  python ksef_pdf.py invoice.xml --lang pl --ksef-ref Wersja_robocza_20260421 -o invoice.pdf
  cat invoice.xml | python ksef_pdf.py --lang pl -o output.pdf
""",
    )
    parser.add_argument("input", nargs="?",
                        help="Path to KSeF XML file. Reads from stdin if omitted.")
    parser.add_argument("--lang", choices=["pl", "en"], default="pl",
                        help="Output language (default: pl).")
    parser.add_argument("-o", "--output",
                        help="Output PDF path. Defaults to <input>.pdf or output.pdf.")
    parser.add_argument("--type", choices=["invoice", "upo"],
                        help="Force document type (auto-detected if omitted).")
    parser.add_argument("--ksef-ref", default="",
                        help="KSeF reference number shown in the PDF header.")
    args = parser.parse_args()

    if args.input:
        try:
            with open(args.input, encoding="utf-8") as f:
                xml_content = f.read()
        except FileNotFoundError:
            print(f"Error: file not found: {args.input}", file=sys.stderr)
            sys.exit(1)
        default_output = re.sub(r"\.xml$", "", args.input, flags=re.IGNORECASE) + ".pdf"
    else:
        xml_content = sys.stdin.read()
        default_output = "output.pdf"

    output_path = args.output or default_output

    doc_type = args.type
    if not doc_type:
        try:
            doc_type = detect_doc_type(xml_content)
        except ET.ParseError as e:
            print(f"Error: could not parse XML: {e}", file=sys.stderr)
            sys.exit(1)

    try:
        if doc_type == "upo":
            upo = parse_upo(xml_content)
            generate_upo_pdf(upo, args.lang, output_path)
            label = "UPO"
        else:
            inv = parse_invoice(xml_content)
            generate_invoice_pdf(inv, args.lang, output_path, ksef_ref=args.ksef_ref)
            label = inv.number or "invoice"
    except ET.ParseError as e:
        print(f"Error: invalid XML: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error generating PDF: {e}", file=sys.stderr)
        raise

    print(f"PDF generated: {output_path}  ({label}, lang={args.lang})")


if __name__ == "__main__":
    main()
