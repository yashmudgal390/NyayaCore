"""
NyayaCore – Demo Data Seeder
==============================
Run this script once to:
  1. Initialize all SQLite tables (users, document_chunks, FTS5, audit_logs)
  2. Create 3 demo officer accounts across the 3 RBAC tiers
  3. Generate and index 6 structured, agency-neutral legal reference PDFs:
       • BNS_2023_PROPERTY_OFFENSES.pdf             (tier_1_beat)
       • BNS_2023_PERSON_AND_PUBLIC_ORDER.pdf       (tier_1_beat)
       • BNSS_2023_INVESTIGATION_AND_NOTICES.pdf    (tier_1_beat)
       • BSA_2023_DIGITAL_EVIDENCE.pdf              (tier_2_io)
       • SOP_01_FIELD_SEIZURE_AND_MISSING_PERSON.pdf (tier_1_beat)
       • SOP_02_CYBER_FINANCIAL_FRAUD_FREEZE.pdf    (tier_3_command)

Usage:
  python scripts/seed_demo_data.py
"""
from __future__ import annotations

import sys
import textwrap
from pathlib import Path

# ---------------------------------------------------------------------------
# Ensure backend/app is importable
# ---------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings, RAW_PDFS_DIR
from app.auth.models import init_auth_db
from app.auth.security import hash_password
from app.ingestion.indexer import HybridIndexer, init_db


# ---------------------------------------------------------------------------
# 1. BNS 2023 – Property Offenses (tier_1_beat)
# ---------------------------------------------------------------------------
BNS_PROPERTY_CONTENT = textwrap.dedent("""\
    BHARATIYA NYAYA SANHITA, 2023 (BNS)
    Chapter XVII – Of Offences Against Property

    Section 303(2) BNS – Theft (IPC 378 & 379 Crosswalk)
    Definition: Whoever, intending to take dishonestly any movable property out of the
    possession of any person without that person's consent, moves that property in
    order to such taking, is said to commit theft.
    Punishment: For a first offence, rigorous or simple imprisonment up to 3 years,
    or with fine, or with both. In cases of a second or subsequent conviction under
    Section 303(2) BNS, rigorous imprisonment for a term not less than 1 year which
    may extend to 7 years, and with fine.
    IPC Crosswalk: Section 303 BNS replaces Section 378 IPC (definition of theft)
    and Section 379 IPC (punishment for theft).

    Section 304 BNS – Snatching (IPC 356 & 379 Crosswalk)
    Definition: Theft constitutes "snatching" if, in order to commit theft, the
    offender suddenly or quickly or forcibly seizes or secures or grabs or takes
    away from any person or from his possession any movable property (such as mobile
    phone snatching or chain snatching).
    Punishment: Imprisonment of either description for a term which may extend to
    3 years, and shall also be liable to fine.
    IPC Crosswalk: Snatching was not a separate offence under IPC and was previously
    charged under IPC 356 (assault/criminal force in attempt to commit theft) or
    IPC 379 (theft). Now cite Section 304 BNS 2023.

    Section 305 BNS – Theft in a Dwelling House, Transportation, or Place of Worship
    (IPC 380 Crosswalk)
    Definition: Whoever commits theft in any building, tent or vessel used as a human
    dwelling or for custody of property, or of any means of transport, or in any
    place of worship, commits an aggravated offence under Section 305 BNS.
    Punishment: Imprisonment of either description for a term which may extend to
    7 years, and shall also be liable to fine.
    IPC Crosswalk: Replaces Section 380 IPC.

    Section 309 BNS – Robbery (IPC 390 & 392 Crosswalk)
    Definition: Theft is "robbery" if, in order to commit theft or in carrying away
    property obtained by theft, the offender voluntarily causes or attempts to cause
    to any person death or hurt or wrongful restraint, or fear of instant death,
    instant hurt, or instant wrongful restraint. Extortion is also robbery when the
    offender is in the presence of the victim and puts the victim in fear of instant
    death, hurt, or restraint.
    Punishment: Rigorous imprisonment for a term which may extend to 10 years, and
    shall also be liable to fine. If the robbery is committed on a highway between
    sunset and sunrise, imprisonment may extend to 14 years.
    IPC Crosswalk: Replaces Sections 390 and 392 IPC.

    Section 310 BNS – Dacoity (IPC 391 & 395 Crosswalk)
    Definition: When 5 or more persons conjointly commit or attempt to commit a
    robbery, or where the whole number of persons conjointly committing or attempting
    to commit a robbery and persons present and aiding such commission or attempt
    amount to 5 or more, every person so committing, attempting or aiding is said to
    commit dacoity.
    Punishment: Imprisonment for life, or rigorous imprisonment for a term which may
    extend to 10 years, and shall also be liable to fine.
    IPC Crosswalk: Replaces Sections 391 and 395 IPC.

    Section 316(2) BNS – Criminal Breach of Trust (IPC 405 & 406 Crosswalk)
    Definition: Whoever, being in any manner entrusted with property or with any
    dominion over property, dishonestly misappropriates or converts to his own use
    that property, or dishonestly uses or disposes of that property in violation of
    any direction of law or legal contract, commits criminal breach of trust.
    Punishment: Imprisonment of either description for a term which may extend to
    5 years, or with fine, or with both.
    IPC Crosswalk: Replaces Sections 405 and 406 IPC.

    Section 318(4) BNS – Cheating & Dishonestly Inducing Delivery of Property
    (IPC 420 Crosswalk)
    Definition: Whoever cheats and thereby dishonestly induces the person deceived
    to deliver any property to any person, or to make, alter or destroy the whole
    or any part of a valuable security, commits aggravated cheating under Section
    318(4) BNS.
    Punishment: Imprisonment of either description for a term which may extend to
    7 years, and shall also be liable to fine.
    IPC Crosswalk: Replaces Section 420 IPC (Section 318 BNS replaces 415–417 IPC).

    Section 336(2) & 336(3) BNS – Forgery & Forgery for Purpose of Cheating
    (IPC 463, 465 & 468 Crosswalk)
    Section 336(2) BNS (General Forgery): Making any false document or false
    electronic record with intent to cause damage or injury is punishable with
    imprisonment up to 2 years, or with fine, or with both (replaces IPC 463 & 465).
    Section 336(3) BNS (Forgery for Purpose of Cheating): Committing forgery
    intending that the document or electronic record forged shall be used for the
    purpose of cheating is punishable with imprisonment up to 7 years, and shall
    also be liable to fine (replaces IPC 468).
""")


# ---------------------------------------------------------------------------
# 2. BNS 2023 – Offenses Against Person & Public Order (tier_1_beat)
# ---------------------------------------------------------------------------
BNS_PERSON_ORDER_CONTENT = textwrap.dedent("""\
    BHARATIYA NYAYA SANHITA, 2023 (BNS)
    Offences Affecting the Human Body, Public Safety & Public Tranquillity

    Section 103(1) BNS – Murder (IPC 300 & 302 Crosswalk)
    Definition: Whoever commits murder (culpable homicide with intention to cause
    death or bodily injury sufficient in the ordinary course of nature to cause
    death) shall be punished under Section 103(1) BNS.
    Punishment: Death, or imprisonment for life, and shall also be liable to fine.
    IPC Crosswalk: Replaces Sections 300 and 302 IPC.

    Section 106(1) & 106(2) BNS – Causing Death by Negligence & Hit-and-Run
    (IPC 304A Crosswalk)
    Section 106(1) BNS: Whoever causes death of any person by doing any rash or
    negligent act not amounting to culpable homicide shall be punished with
    imprisonment of either description for a term which may extend to 5 years, and
    shall also be liable to fine.
    Section 106(2) BNS (Hit-and-Run): Whoever causes death of any person by rash
    and negligent driving of vehicle not amounting to culpable homicide, and escapes
    without reporting it to a police officer or a Magistrate soon after the incident,
    shall be punished with imprisonment of either description of a term which may
    extend to 10 years, and shall also be liable to fine.
    IPC Crosswalk: Replaces and enhances Section 304A IPC.

    Section 115(2) BNS – Voluntarily Causing Hurt (IPC 321 & 323 Crosswalk)
    Definition: Whoever voluntarily causes bodily pain, disease or infirmity to any
    person commits simple hurt.
    Punishment: Imprisonment of either description for a term which may extend to
    1 year, or with fine which may extend to Rs. 10,000, or with both.
    IPC Crosswalk: Replaces Sections 321 and 323 IPC.

    Section 117(2) BNS – Voluntarily Causing Grievous Hurt (IPC 320 & 325 Crosswalk)
    Definition: Voluntarily causing hurt designated as grievous (emasculation,
    permanent privation of sight/hearing/member/joint, fracture/dislocation of bone
    or tooth, or any hurt endangering life or causing severe bodily pain for 15 days).
    Punishment: Imprisonment of either description for a term which may extend to
    7 years, and shall also be liable to fine.
    IPC Crosswalk: Replaces Sections 320 and 325 IPC.

    Section 126(2) & 127(2) BNS – Wrongful Restraint & Wrongful Confinement
    (IPC 341 & 342 Crosswalk)
    Section 126(2) BNS (Wrongful Restraint): Voluntarily obstructing any person so as
    to prevent that person from proceeding in any direction in which that person has
    a right to proceed is punishable with simple imprisonment up to 1 month, or with
    fine up to Rs. 5,000, or with both (replaces IPC 341).
    Section 127(2) BNS (Wrongful Confinement): Wrongfully restraining any person in
    such a manner as to prevent that person from proceedings beyond certain
    circumscribing limits is punishable with imprisonment up to 1 year, or with fine
    up to Rs. 5,000, or with both (replaces IPC 342).

    Section 137(2) BNS – Kidnapping (IPC 359 & 363 Crosswalk)
    Definition: Kidnapping from India or from lawful guardianship (taking or enticing
    any child or person of unsound mind out of the keeping of the lawful guardian
    without consent).
    Punishment: Imprisonment of either description for a term which may extend to
    7 years, and shall also be liable to fine.
    IPC Crosswalk: Replaces Sections 359 and 363 IPC.

    Section 189 & 191(2) BNS – Unlawful Assembly & Rioting
    (IPC 141, 146 & 147 Crosswalk)
    Section 189 BNS (Unlawful Assembly): An assembly of 5 or more persons with a
    common unlawful object (such as overawing public servants, resisting law, or
    committing mischief/criminal trespass). Replaces IPC 141.
    Section 191(2) BNS (Rioting): Whenever force or violence is used by an unlawful
    assembly or by any member thereof in prosecution of the common object, every
    member is guilty of rioting, punishable with imprisonment up to 2 years, or with
    fine, or with both. Replaces IPC 146 and 147.

    Section 281 BNS – Rash Driving or Riding on a Public Way (IPC 279 Crosswalk)
    Definition: Whoever drives any vehicle or rides on any public way in a manner so
    rash or negligent as to endanger human life, or to be likely to cause hurt or
    injury to any other person.
    Punishment: Imprisonment of either description for a term which may extend to
    6 months, or with fine which may extend to Rs. 1,000, or with both.
    IPC Crosswalk: Replaces Section 279 IPC.

    Section 351(2) & 351(3) BNS – Criminal Intimidation (IPC 503 & 506 Crosswalk)
    Section 351(2) BNS: Threatening another with injury to person, reputation or
    property with intent to cause alarm is punishable with imprisonment up to
    2 years, or with fine, or with both.
    Section 351(3) BNS: If the threat is to cause death or grievous hurt, or to
    cause destruction of any property by fire, imprisonment may extend to 7 years,
    or with fine, or with both.
    IPC Crosswalk: Replaces Sections 503 and 506 IPC.
""")


# ---------------------------------------------------------------------------
# 3. BNSS 2023 – Investigation, Arrest & Notices (tier_1_beat)
# ---------------------------------------------------------------------------
BNSS_INVESTIGATION_CONTENT = textwrap.dedent("""\
    BHARATIYA NAGARIK SURAKSHA SANHITA, 2023 (BNSS)
    Investigation Procedures, Arrest Safeguards, Notices & Statutory Timelines

    Section 35(1) & 35(3)-(6) BNSS – Arrest Without Warrant & Notice of Appearance
    (CrPC 41 & 41A Crosswalk)
    Section 35(1) BNSS: A police officer may arrest without warrant for a cognizable
    offence punishable with imprisonment up to 7 years only if satisfied that arrest
    is necessary to prevent further offences, ensure proper investigation, prevent
    tampering with evidence, prevent inducement/threat to witnesses, or ensure
    appearance before Court, and must record reasons in writing.
    Section 35(3) BNSS (Notice of Appearance): In all cases where arrest is not
    required under Section 35(1), the police officer SHALL issue a written notice
    directing the person against whom a reasonable complaint, credible information,
    or reasonable suspicion exists to appear before the officer at a specified place
    and time.
    Section 35(4) BNSS: It is the duty of such person to comply with the notice.
    Section 35(5) BNSS: Where such person complies and continues to comply with the
    notice, he SHALL NOT be arrested in respect of the offence referred to in the
    notice unless, for reasons to be recorded, the police officer is of the opinion
    that he ought to be arrested.
    Section 35(6) BNSS: Where such person fails to comply with the notice or is
    unwilling to identify himself, the police officer may, subject to orders passed
    by a competent Court, arrest him for the offence mentioned in the notice.
    CrPC Crosswalk: Replaces Sections 41 and 41A CrPC.

    Section 36 & 47 BNSS – Arrest Procedure, Arrest Memo & Grounds of Arrest
    (CrPC 41B & 50 Crosswalk)
    Section 36 BNSS: Every police officer making an arrest shall bear an accurate,
    visible and clear identification of his name, and prepare a memorandum of arrest
    attested by at least one witness (member of the family of the arrested person or
    respectable member of the locality) and countersigned by the person arrested.
    Section 47 BNSS: Every police officer arresting any person without warrant shall
    forthwith communicate to him full particulars of the offence for which he is
    arrested or other grounds for such arrest, and inform him of his right to bail
    in bailable offences.
    CrPC Crosswalk: Replaces Sections 41B and 50 CrPC.

    Section 94 BNSS – Summons to Produce Document, Bank Records, CDR, or Electronic
    Communication (CrPC 91 Crosswalk)
    Whenever any Court or any Officer-in-Charge of a police station considers that the
    production of any document, electronic communication (including communication
    devices likely to contain digital evidence), bank statements, or Call Detail
    Records (CDR) is necessary or desirable for investigation, inquiry, or trial,
    such officer may issue a written or electronic order requiring the custodian,
    bank nodal officer, or telecom provider to produce the record or device at the
    stated time and place.
    CrPC Crosswalk: Replaces and expands Section 91 CrPC to digital records.

    Section 105 BNSS – Mandatory Audio-Video Recording of Search and Seizure
    (New BNSS Mandate)
    The process of conducting search of a place or taking possession of any property,
    article or thing under this Chapter, including preparation of the list of all
    things seized in the course of such search and seizure and signing of such list
    by witnesses, SHALL be recorded through any audio-video electronic means
    preferably mobile phone, and the police officer shall without delay forward such
    recording to the District Magistrate, Sub-divisional Magistrate or Judicial
    Magistrate of the first class.

    Section 173(1) & 173(3) BNSS – Cognizable FIR, Zero FIR & Preliminary Enquiry
    (CrPC 154 Crosswalk)
    Section 173(1) BNSS (Mandatory Zero FIR): Every information relating to the
    commission of a cognizable offence, irrespective of the area where the offence is
    committed, may be given orally or by electronic communication to an officer in
    charge of a police station, and SHALL be reduced to writing and entered in the
    book (Zero FIR registered immediately and transferred to the jurisdictional
    police station).
    Section 173(3) BNSS (Preliminary Enquiry): Without prejudice to Section 173(1),
    on receipt of information relating to a cognizable offence punishable with
    3 years or more but less than 7 years, the officer in charge may, with prior
    permission from an officer not below the rank of Deputy Superintendent of
    Police (DSP), conduct a preliminary enquiry to ascertain whether there exists a
    prima facie case within a period of 14 days.
    CrPC Crosswalk: Replaces Section 154 CrPC and codifies Zero FIR & PE.

    Section 176(3) BNSS – Mandatory Forensic Team Visit (New BNSS Mandate)
    On receipt of information relating to the commission of an offence made
    punishable for 7 years or more, the officer in charge of a police station SHALL
    cause the forensic expert to visit the crime scene to collect forensic evidence
    in the offence and also cause videography of the process on mobile phone or any
    other electronic device.

    Section 179 & 180 BNSS – Witness Attendance Notice & Witness Examination
    (CrPC 160 & 161 Crosswalk)
    Section 179 BNSS: A police officer may by order in writing require attendance of
    witnesses within the limits of his own or adjoining station. EXEMPTION: No male
    person under the age of 15 years or above the age of 60 years, or a woman, or
    a mentally or physically disabled person, or a person with acute illness shall
    be required to attend at any place other than the place in which such person
    resides. (Replaces CrPC 160).
    Section 180 BNSS: The investigating police officer may examine orally any person
    supposed to be acquainted with the facts and circumstances of the case and reduce
    the statement into writing; such statement may also be recorded by audio-video
    electronic means. (Replaces CrPC 161).

    Section 187 & 193 BNSS – Custody Remand & Chargesheet Filing Timelines
    (CrPC 167 & 173 Crosswalk)
    Section 187 BNSS (Remand & Default Bail): Investigation must be completed within
    prescribed custody limits. Default bail applies if the police report is not
    filed within 90 days where the investigation relates to an offence punishable
    with death, imprisonment for life, or imprisonment for a term of 10 years or
    more; or within 60 days where the investigation relates to any other offence.
    Replaces CrPC 167.
    Section 193 BNSS (Police Report / Chargesheet): Every investigation shall be
    completed without unnecessary delay, and on completion the officer in charge
    shall forward the police report (chargesheet) to the Magistrate, including by
    electronic communication, and inform the victim/informant of investigation
    progress within 90 days. Replaces CrPC 173.
""")


# ---------------------------------------------------------------------------
# 4. BSA 2023 – Digital & Electronic Evidence (tier_2_io)
# ---------------------------------------------------------------------------
BSA_DIGITAL_EVIDENCE_CONTENT = textwrap.dedent("""\
    BHARATIYA SAKSHYA ADHINIYAM, 2023 (BSA)
    Documentary & Electronic Evidence Standards for Investigating Officers

    Section 57 & 58 BSA – Primary and Secondary Evidence (IEA 62 & 63 Crosswalk)
    Section 57 BSA (Primary Evidence): Includes an electronic or digital record
    created or stored simultaneously or sequentially in multiple files, where each
    such file is primary evidence; and video recordings simultaneously stored in
    electronic form and transmitted or broadcast. Replaces Section 62 IEA.
    Section 58 BSA (Secondary Evidence): Includes certified copies, copies made by
    mechanical/electronic processes ensuring accuracy, and oral/written admissions.
    Replaces Section 63 IEA.

    Section 61 BSA – Admissibility of Electronic or Digital Records
    Nothing in this Adhiniyam shall apply to deny the admissibility of an electronic
    or digital record in the evidence on the ground that it is an electronic or
    digital record and such record shall, subject to Section 63 BSA, have the same
    legal effect, validity and enforceability as other document.

    Section 63(1)-(4) BSA – Certificate for Electronic Records (CCTV, CDR, Mobile
    Extraction) (IEA 65B Crosswalk)
    Section 63(1) BSA: Any information contained in an electronic record which is
    printed on paper, stored, recorded or copied in optical or magnetic media or
    semiconductor memory produced by a computer or communication device is deemed a
    document and is admissible without production of the original if conditions of
    Section 63(2) are satisfied.
    Section 63(4) BSA (Mandatory Two-Part Certificate): In any proceeding where an
    electronic record (such as CCTV footage, Call Detail Records / CDR, mobile phone
    forensic extraction, or bank logs) is sought to be tendered in evidence, a
    certificate in the Schedule Form MUST accompany it:
      • Part A: Signed by the person in charge of the computer or communication
        device / custodian or operator, identifying the electronic record, manner
        of production, and device particulars.
      • Part B: Signed by an expert, verifying the integrity of the electronic
        record and recording its cryptographic hash value (SHA-256 or MD5) at the
        time of seizure/extraction.
    IEA Crosswalk: Section 63 BSA 2023 replaces Section 65B of the Indian Evidence
    Act, 1872 (IEA 65B).
""")


# ---------------------------------------------------------------------------
# 5. SOP 01 – Field Seizure & Missing Person Protocol (tier_1_beat)
# ---------------------------------------------------------------------------
SOP_FIELD_SEIZURE_MISSING_CONTENT = textwrap.dedent("""\
    STANDARD OPERATING PROCEDURE (SOP-01)
    CRIME SCENE SEIZURE & MISSING PERSON IMMEDIATE PROTOCOL
    Classification: field_checklist (Tier-1 Beat & Above)

    PART A: CRIME SCENE & SEIZURE CHECKLIST
    1. Cordon & Secure: Immediately cordon off the crime scene to prevent
       contamination of physical or biological evidence and preserve entry/exit
       routes.
    2. Mandatory Forensic Visit (Sec 176(3) BNSS): For every cognizable offence
       punishable with 7 years imprisonment or more, immediately request the
       forensic unit to visit the scene, collect forensic exhibits, and conduct
       videography.
    3. Mandatory Audio-Video Recording of Search & Seizure (Sec 105 BNSS): Record
       continuous, unedited audio-video footage (via official device/mobile phone)
       of the entire search and seizure process, including sealing of exhibits and
       preparation of the seizure memo. Forward the recording without delay to the
       Magistrate.
    4. Sealing & Independent Witnesses: Seal all seized articles with a specimen
       seal, record unique mark/serial numbers, and obtain signatures of at least
       two independent witnesses on the seizure list.

    PART B: MISSING PERSON & JUVENILE IMMEDIATE PROTOCOL
    1. Immediate Registration Without Jurisdictional Delay: Upon receipt of a
       missing person report, register a DD entry / FIR immediately without
       delaying on grounds of territorial jurisdiction (apply Zero FIR principles
       under Section 173(1) BNSS where cognizable offence is suspected).
    2. Suspected Kidnapping of Minors: Treat every report of a missing minor/child
       as suspected kidnapping or trafficking and register an FIR under Section
       137 BNS 2023 immediately.
    3. Portal Upload & Flash Alert: Upload full descriptive particulars, recent
       photograph, and last-seen location onto the national missing-person
       portal and circulate an immediate wireless and electronic flash message to
       all neighbouring stations, railway/bus transit posts, and hospitals.
    4. CCTV & CDR Preservation: Immediately preserve nearby CCTV footage and
       submit a Section 94 BNSS requisition for CDR/tower dump and Section 63 BSA
       hash-verified certification.
""")


# ---------------------------------------------------------------------------
# 6. SOP 02 – Cyber Financial Fraud Freeze Procedure (tier_3_command)
# ---------------------------------------------------------------------------
SOP_CYBER_FREEZE_CONTENT = textwrap.dedent("""\
    RESTRICTED – TIER 3 COMMAND USE ONLY
    STANDARD OPERATING PROCEDURE (SOP-02): CYBER FINANCIAL FRAUD FREEZE
    Classification: restricted_command_sop

    1. PURPOSE & LEGAL AUTHORITY
    This Standing Order prescribes the restricted Command/Cyber Unit procedure for
    Golden Hour immediate debit-freeze and lien marking of bank accounts, UPI
    handles, and payment wallets receiving proceeds of cyber financial fraud.
    Legal Authority: Section 94 BNSS 2023 (Order to Produce Bank/Electronic
    Records), Section 106 BNSS 2023 (Power to Seize Property Suspected Stolen),
    Section 63 BSA 2023 (Electronic Evidence Certification), RBI Circular
    DPSS.CO.PD No.1810/02.14.006/2022-23, and Section 66C/66D IT Act 2000.

    2. GOLDEN HOUR IMMEDIATE RESPONSE (WITHIN 60 MINUTES)
    Step 1: Obtain victim complaint with UTR/transaction reference, exact amount,
            timestamp, and suspected UPI/account details.
    Step 2: Log the incident immediately on the national financial fraud
            reporting portal (cybercrime.gov.in / 1930 helpline) to generate an
            acknowledgement number.
    Step 3: Issue an urgent written/electronic debit-freeze and lien notice under
            Section 94 & Section 106 BNSS 2023 to the concerned Bank Nodal
            Officer, countersigned by a Tier-3 Command Officer.

    3. MULTI-HOP TRACING & EVIDENCE PRESERVATION
    Step 4: Trace multi-hop beneficiary layer accounts (Layer 1, Layer 2, Layer 3)
            and issue parallel freeze/lien notices to downstream banks/wallets.
    Step 5: Preserve IP logs, device fingerprints, KYC records, and bank trails
            with a mandatory Section 63(4) BSA certificate (with SHA-256/MD5
            hash) for evidentiary admissibility.

    4. COURT ORDER & VICTIM REFUND VERIFICATION
    Step 6: Report seizure/freeze to the jurisdictional Magistrate without delay
            under Section 106 BNSS. Execute court-ordered victim refund
            verification by matching frozen lien balances against verified UTR
            trails before releasing funds via bank nodal channel.
""")


# ---------------------------------------------------------------------------
# Generate synthetic PDFs using PyMuPDF
# ---------------------------------------------------------------------------
def create_synthetic_pdf(content: str, output_path: Path, title: str) -> None:
    """Create a clean text PDF from content string using PyMuPDF."""
    try:
        import fitz
    except ImportError:
        print("PyMuPDF not installed. Run: pip install PyMuPDF")
        sys.exit(1)

    doc = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4

    page.insert_text(
        (50, 50),
        title,
        fontsize=13,
        fontname="helv",
        color=(0, 0, 0),
    )

    lines = []
    for paragraph in content.split("\n"):
        wrapped = textwrap.wrap(paragraph, width=85) if paragraph.strip() else [""]
        lines.extend(wrapped)

    y = 80
    line_height = 13
    page_num = 0

    for line in lines:
        if y > 800:
            page = doc.new_page(width=595, height=842)
            page_num += 1
            y = 50
        page.insert_text(
            (50, y),
            line,
            fontsize=9,
            fontname="cour",
            color=(0, 0, 0),
        )
        y += line_height

    doc.save(str(output_path))
    doc.close()
    print(f"  → PDF saved: {output_path} ({page_num + 1} pages)")


# ---------------------------------------------------------------------------
# Main seed function
# ---------------------------------------------------------------------------
def seed() -> None:
    settings = get_settings()
    print("\n╔══════════════════════════════════════════════════╗")
    print("║          NyayaCore – Demo Data Seeder            ║")
    print("╚══════════════════════════════════════════════════╝\n")

    # 1. Initialize DB
    print("► Step 1: Initializing database schema…")
    conn = init_db(settings.db_path)
    init_auth_db(conn)
    print(f"  → Database: {settings.db_path}")

    # 2. Create demo users
    print("\n► Step 2: Creating demo officer accounts…")
    demo_users = [
        {
            "service_id": "HC-1042",
            "full_name": "Head Constable Demo (Tier-1)",
            "unit_id": "PATROL-01",
            "clearance_tier": "tier_1_beat",
            "password": "Pass@1234",
        },
        {
            "service_id": "SI-2089",
            "full_name": "Sub-Inspector Demo (Tier-2)",
            "unit_id": "INV-UNIT-04",
            "clearance_tier": "tier_2_io",
            "password": "Pass@1234",
        },
        {
            "service_id": "ACP-3001",
            "full_name": "ACP Demo (Tier-3 Command)",
            "unit_id": "HQ-LEGAL",
            "clearance_tier": "tier_3_command",
            "password": "Pass@1234",
        },
    ]

    for u in demo_users:
        existing = conn.execute(
            "SELECT id FROM users WHERE service_id = ?", (u["service_id"],)
        ).fetchone()
        if existing:
            print(f"  → {u['service_id']} already exists, skipping.")
            continue
        pw_hash = hash_password(u["password"])
        conn.execute(
            """INSERT INTO users (service_id, full_name, unit_id, clearance_tier, password_hash)
               VALUES (?, ?, ?, ?, ?)""",
            (u["service_id"], u["full_name"], u["unit_id"], u["clearance_tier"], pw_hash),
        )
        conn.commit()
        print(
            f"  → Created: {u['service_id']} | {u['clearance_tier']} | Unit: {u['unit_id']}"
        )

    # 3. Clean legacy seeded documents & generate 6 new PDFs
    print("\n► Step 3: Cleaning legacy docs & generating 6 structured legal PDFs…")
    RAW_PDFS_DIR.mkdir(parents=True, exist_ok=True)
    indexer = HybridIndexer(conn)

    legacy_docs = [
        ("BNS_2023_THEFT", "BNS_2023_THEFT.pdf"),
        ("BNSS_2023_ARREST", "BNSS_2023_ARREST.pdf"),
        ("BNSS_2023_PROCEDURES", "BNSS_2023_PROCEDURES.pdf"),
        ("SOP_CYBER_FREEZE", "SOP_CYBER_FREEZE.pdf"),
        ("BSA_2023_EVIDENCE", "BSA_2023_EVIDENCE.pdf"),
    ]
    for old_id, old_file in legacy_docs:
        if indexer.document_exists(old_id):
            indexer.delete_document(old_id)
            print(f"  → Removed legacy index: {old_id}")
        old_path = RAW_PDFS_DIR / old_file
        if old_path.exists():
            old_path.unlink()

    documents = [
        {
            "doc_id": "BNS_2023_PROPERTY_OFFENSES",
            "doc_title": "BNS 2023 – Property Offenses (Sections 303, 304, 305, 309, 310, 316, 318, 336)",
            "clearance_tier": "tier_1_beat",
            "content": BNS_PROPERTY_CONTENT,
            "filename": "BNS_2023_PROPERTY_OFFENSES.pdf",
        },
        {
            "doc_id": "BNS_2023_PERSON_AND_PUBLIC_ORDER",
            "doc_title": "BNS 2023 – Offenses Against Person & Public Order (103, 106, 115, 117, 126, 137, 189, 281, 351)",
            "clearance_tier": "tier_1_beat",
            "content": BNS_PERSON_ORDER_CONTENT,
            "filename": "BNS_2023_PERSON_AND_PUBLIC_ORDER.pdf",
        },
        {
            "doc_id": "BNSS_2023_INVESTIGATION_AND_NOTICES",
            "doc_title": "BNSS 2023 – Investigation, Arrest, Notices & Timelines (35, 36, 47, 94, 105, 173, 176, 179, 187, 193)",
            "clearance_tier": "tier_1_beat",
            "content": BNSS_INVESTIGATION_CONTENT,
            "filename": "BNSS_2023_INVESTIGATION_AND_NOTICES.pdf",
        },
        {
            "doc_id": "BSA_2023_DIGITAL_EVIDENCE",
            "doc_title": "BSA 2023 – Primary, Secondary & Electronic Evidence (Sections 57, 58, 61, 63)",
            "clearance_tier": "tier_2_io",
            "content": BSA_DIGITAL_EVIDENCE_CONTENT,
            "filename": "BSA_2023_DIGITAL_EVIDENCE.pdf",
        },
        {
            "doc_id": "SOP_01_FIELD_SEIZURE_AND_MISSING_PERSON",
            "doc_title": "SOP-01 – Crime Scene Seizure & Missing Person Immediate Protocol",
            "clearance_tier": "tier_1_beat",
            "content": SOP_FIELD_SEIZURE_MISSING_CONTENT,
            "filename": "SOP_01_FIELD_SEIZURE_AND_MISSING_PERSON.pdf",
        },
        {
            "doc_id": "SOP_02_CYBER_FINANCIAL_FRAUD_FREEZE",
            "doc_title": "SOP-02 – Cyber Financial Fraud Freeze & Multi-Hop Tracing (Restricted)",
            "clearance_tier": "tier_3_command",
            "content": SOP_CYBER_FREEZE_CONTENT,
            "filename": "SOP_02_CYBER_FINANCIAL_FRAUD_FREEZE.pdf",
        },
    ]

    for d in documents:
        pdf_path = RAW_PDFS_DIR / d["filename"]
        create_synthetic_pdf(d["content"], pdf_path, d["doc_title"])

    # 4. Index documents
    print("\n► Step 4: Indexing 6 documents into dual hybrid index…")
    for d in documents:
        pdf_path = RAW_PDFS_DIR / d["filename"]
        if indexer.document_exists(d["doc_id"]):
            indexer.delete_document(d["doc_id"])
        try:
            count = indexer.index_pdf(
                pdf_path=pdf_path,
                doc_id=d["doc_id"],
                doc_title=d["doc_title"],
                clearance_tier=d["clearance_tier"],
            )
            print(f"  → Indexed {count} chunks: {d['doc_id']} [{d['clearance_tier']}]")
        except Exception as exc:
            print(f"  ✗ Failed to index {d['doc_id']}: {exc}")

    chunk_count = conn.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0]
    fts_count = conn.execute("SELECT COUNT(*) FROM document_chunks_fts").fetchone()[0]
    conn.close()

    print(f"\n  → Verified DB totals: document_chunks={chunk_count}, document_chunks_fts={fts_count}")
    print("\n╔══════════════════════════════════════════════════╗")
    print("║              Seeding Complete!                   ║")
    print("╠══════════════════════════════════════════════════╣")
    print("║  Demo credentials (all passwords: Pass@1234):    ║")
    print("║  HC-1042  → Tier-1 Beat (read statutes)          ║")
    print("║  SI-2089  → Tier-2 IO  (+ BSA, HITL drafting)    ║")
    print("║  ACP-3001 → Tier-3 CMD (+ restricted SOPs, audit)║")
    print("╚══════════════════════════════════════════════════╝\n")


if __name__ == "__main__":
    seed()
