"""
NyayaCore – Investigation Packet Bundler (.ZIP of 3 Court-Ready .DOCX Files)
=============================================================================
Generates a .zip archive in data/exports/ containing:
  1. 01_Sec35_3_BNSS_Appearance_Notice.docx
  2. 02_Sec94_BNSS_Production_Summons.docx
  3. 03_Sec105_BNSS_Search_Seizure_Checklist.docx
Strictly agency-neutral: reads agency_name & unit_code from case_context/profile.
"""
from __future__ import annotations

import io
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from docx import Document  # type: ignore

from app.config import EXPORTS_DIR, get_agency_profile


def _add_official_header(doc: Document, doc_heading: str, ctx: dict) -> None:
    """Populate a uniform, agency-neutral official header block."""
    doc.add_heading(f"{ctx['agency_name']} — {ctx['unit_code']}", level=1)
    doc.add_heading(doc_heading, level=2)
    doc.add_paragraph(
        f"Date: {ctx['date_str']}  |  FIR / Case Ref: {ctx['fir_ref']}  |  "
        f"Sections: {ctx['offense_sections']}"
    )
    doc.add_paragraph(
        f"Issuing Officer: {ctx['service_id']}  |  Thread ID: {ctx['thread_id']}"
    )
    doc.add_paragraph("─" * 64)


def _save_docx_bytes(doc: Document) -> bytes:
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _build_sec35_notice(ctx: dict) -> bytes:
    doc = Document()
    _add_official_header(
        doc,
        "NOTICE OF APPEARANCE BEFORE POLICE OFFICER [Section 35(3) BNSS 2023]",
        ctx,
    )
    doc.add_paragraph(f"To: {ctx['suspect_name']}")
    doc.add_paragraph(
        f"Subject: Notice under Section 35(3) of the Bharatiya Nagarik Suraksha Sanhita, "
        f"2023 (BNSS) in connection with {ctx['fir_ref']} ({ctx['offense_sections']})."
    )

    if ctx["draft_body"]:
        doc.add_heading("Case Particulars & Statutory Grounds", level=3)
        for para in ctx["draft_body"].split("\n\n"):
            p = para.strip()
            if p:
                doc.add_paragraph(p)

    doc.add_heading("Mandatory Statutory Conditions (Sections 35(4)–35(6) BNSS 2023)", level=3)
    doc.add_paragraph(
        "1. Section 35(4) BNSS: It shall be your duty to comply with the terms of this notice "
        "and appear before the undersigned Investigating Officer at [DATE/TIME] at [PLACE]."
    )
    doc.add_paragraph(
        "2. Section 35(5) BNSS: Where you comply and continue to comply with this notice, you "
        "shall not be arrested in respect of the offence referred to herein unless, for reasons "
        "to be recorded in writing, the Investigating Officer is of the opinion that arrest is required."
    )
    doc.add_paragraph(
        "3. Section 35(6) BNSS: Failure to comply with this notice or unwillingness to identify "
        "yourself may result in arrest, subject to orders passed by a competent Court."
    )

    doc.add_paragraph("─" * 64)
    doc.add_paragraph(f"Signature of Investigating Officer: ______________________ ({ctx['service_id']})")
    doc.add_heading("Service Acknowledgment Receipt", level=3)
    doc.add_paragraph(
        f"Received copy of Notice under Section 35(3) BNSS on Date: __________ Time: __________\n"
        f"Recipient Name: {ctx['suspect_name']}   Signature / Thumb Impression: ______________________"
    )
    return _save_docx_bytes(doc)


def _build_sec94_summons(ctx: dict) -> bytes:
    doc = Document()
    _add_official_header(
        doc,
        "WRITTEN ORDER TO PRODUCE DOCUMENTS / ELECTRONIC RECORDS [Section 94 BNSS 2023]",
        ctx,
    )
    doc.add_paragraph(
        "To: The Nodal Officer / Branch Manager / Telecom Custodian / Record Keeper\n"
        "Subject: Requisition under Section 94 BNSS 2023 (formerly Section 91 CrPC) & "
        "Section 63 BSA 2023."
    )
    doc.add_paragraph(
        f"Whereas production of the following documents, electronic communications, bank "
        f"records, Call Detail Records (CDR), or CCTV footage is necessary for the "
        f"investigation of {ctx['fir_ref']} ({ctx['offense_sections']}) involving "
        f"{ctx['suspect_name']}:"
    )
    doc.add_paragraph(
        "  • Account opening KYC, beneficiary ledger, UTR/transaction trail, and IP logs.\n"
        "  • Call Detail Records (CDR), CAF, and Tower Dump logs for the relevant period.\n"
        "  • Unedited original CCTV footage in optical/digital media for the incident window."
    )
    doc.add_heading("Section 63 BSA 2023 Electronic Evidence Compliance", level=3)
    doc.add_paragraph(
        "All electronic/digital records produced pursuant to this order MUST be accompanied by "
        "a duly signed Certificate under Section 63(4) of the Bharatiya Sakshya Adhiniyam, 2023 "
        "(Part A by custodian/operator and Part B by expert) specifying device particulars and "
        "the cryptographic hash value (SHA-256 / MD5)."
    )
    doc.add_paragraph("Compliance Deadline: [DATE/TIME]")
    doc.add_paragraph("─" * 64)
    doc.add_paragraph(f"Officer-in-Charge / Investigating Officer: {ctx['service_id']} ({ctx['unit_code']})")
    return _save_docx_bytes(doc)


def _build_sec105_checklist(ctx: dict) -> bytes:
    doc = Document()
    _add_official_header(
        doc,
        "FIELD SEARCH, SEIZURE & PANCHNAMA COMPLIANCE CHECKLIST [Section 105 & 176(3) BNSS]",
        ctx,
    )
    doc.add_paragraph(f"Related Suspect / Premise: {ctx['suspect_name']}")

    doc.add_heading("1. Mandatory Procedural Compliance", level=3)
    items = [
        "[ ] Crime scene cordoned and entry/exit routes secured prior to search.",
        "[ ] Section 105 BNSS: Continuous audio-video recording started before search & seizure "
        "(including preparation of seizure list and witness signatures).",
        "[ ] Section 176(3) BNSS: Forensic expert summoned to crime scene if offence carries "
        "punishment of 7 years imprisonment or more.",
        "[ ] Section 63(4) BSA: Cryptographic hash (SHA-256/MD5) recorded for seized digital devices/CCTV.",
        "[ ] Audio-video recording forwarded without delay to the jurisdictional Magistrate.",
    ]
    for item in items:
        doc.add_paragraph(item)

    doc.add_heading("2. Independent Witness (Panch) Particulars", level=3)
    doc.add_paragraph(
        "Witness 1 Name: ______________________  Contact: ____________  Signature: ____________\n"
        "Witness 2 Name: ______________________  Contact: ____________  Signature: ____________"
    )

    doc.add_heading("3. Exhibit Seal Memo", level=3)
    doc.add_paragraph(
        "Exhibit No. / Description: ___________________________________________________________\n"
        "Specimen Seal Impression: [          ]   Sealed By: "
        f"{ctx['service_id']}   Date/Time: __________"
    )
    return _save_docx_bytes(doc)


def build_investigation_packet(case_context: dict) -> Path:
    """
    Build a .zip archive containing 3 pre-filled court-ready .docx templates
    and save it in data/exports/. Returns the Path to the created .zip file.
    """
    profile = get_agency_profile()
    now_utc = datetime.now(timezone.utc)

    ctx = {
        "agency_name": case_context.get("agency_name") or profile.get("agency_name", "Law Enforcement Agency"),
        "unit_code": case_context.get("unit_code") or profile.get("unit_code", "UNIT-01"),
        "service_id": case_context.get("service_id") or "IO-OFFICER",
        "thread_id": case_context.get("thread_id") or "unknown",
        "fir_ref": case_context.get("fir_ref") or "[FIR Reference To Be Assigned]",
        "suspect_name": case_context.get("suspect_name") or "[Suspect / Recipient Name]",
        "offense_sections": case_context.get("offense_sections") or "Applicable BNS / BNSS / BSA Sections",
        "draft_body": (case_context.get("draft_body") or "").strip(),
        "date_str": case_context.get("date_str") or now_utc.strftime("%d %B %Y"),
    }

    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = now_utc.strftime("%Y%m%d_%H%M%S")
    zip_name = f"Investigation_Packet_{ctx['thread_id']}_{ctx['service_id']}_{ts}.zip"
    zip_path = EXPORTS_DIR / zip_name

    files = {
        "01_Sec35_3_BNSS_Appearance_Notice.docx": _build_sec35_notice(ctx),
        "02_Sec94_BNSS_Production_Summons.docx": _build_sec94_summons(ctx),
        "03_Sec105_BNSS_Search_Seizure_Checklist.docx": _build_sec105_checklist(ctx),
    }

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fname, content in files.items():
            zf.writestr(fname, content)

    return zip_path
