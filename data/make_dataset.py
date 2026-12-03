"""Writes the synthetic referral faxes (data/faxes/*.txt) and the answer key (data/gold.json).

Every patient, provider and number here is invented. Gold values may be a list of
acceptable answers (e.g. "BCBS" or "Blue Cross Blue Shield"). A gold value of None
means the field is genuinely absent or unreadable in the fax, so the right answer is
to leave it empty or send it to human review.
"""
import json
from pathlib import Path

HERE = Path(__file__).parent

FAXES = [
    # 01 - clean-ish form
    ("""FAX COVER - Lakeside Internal Medicine        Date: 10/14/2026   Pages: 2
To: Heart & Rhythm Associates
-------------------------------------------------------------
REFERRAL FORM
Patient Name: Maria Gonzalez          DOB: 07/14/1958
Phone: (555) 201-3344
Insurance: Medicare  ID# 1EG4-TE5-MK72
Referring Provider: Dr. Alan Brooks, MD   NPI 1234567890
Reason for referral: Atrial fibrillation, new onset, rate controlled on metoprolol.
Priority: Routine
""", dict(patient_name="Maria Gonzalez", dob="1958-07-14", referring_provider="Alan Brooks",
          diagnosis="atrial fibrillation", urgency="routine", insurance="Medicare")),

    # 02 - OCR noise, implicit urgency
    ("""N0RTHSIDE PRIMARY CARE    fax 555-0192     pg 1/1
REFERRAL  -  Endocrinology
Pt: James O'Neill        D.O.B. 11/O3/1972
lns: Blue Cross B1ue Shield   mbr XQJ88123
Dx: Type 2 diabetes mellitus w/ peripheral neuropathy, A1c 10.2
Pls see w/in 1 wk - poorly controlled despite 3 agents.
Ref by: Priya Raman MD
""", dict(patient_name="James O'Neill", dob="1972-11-03", referring_provider="Priya Raman",
          diagnosis="type 2 diabetes", urgency="urgent",
          insurance=["Blue Cross Blue Shield", "BCBS"])),

    # 03 - LAST, FIRST and spelled-out month
    ("""*** CONFIDENTIAL ***   Westgate Neurology Intake
PATIENT: CHEN, WEI
BIRTHDATE: 04-Mar-1985        SEX: F
CARRIER: Aetna Choice POS II
REFERRING: Laura Kim, NP (Westgate Family Health)
REASON: Migraine without aura, 8-10 headache days/month, failed triptans.
Schedule: next available / routine
""", dict(patient_name="Wei Chen", dob="1985-03-04", referring_provider="Laura Kim",
          diagnosis="migraine without aura", urgency="routine", insurance="Aetna")),

    # 04 - missing DOB, STAT
    ("""URGENT URGENT URGENT
To: Pulmonary Clinic   From: Dr. Hannah Moss, Valley Urgent Care
Re: Robert Fields
Hx: COPD on home O2, now COPD exacerbation, SpO2 86% RA.
Please see TODAY - STAT. Patient being sent over by family.
Ins: Humana Gold Plus
""", dict(patient_name="Robert Fields", dob=None, referring_provider="Hannah Moss",
          diagnosis="COPD exacerbation", urgency="stat", insurance="Humana")),

    # 05 - two dates (fax date vs DOB)
    ("""Sent: 10/02/2026 09:14   From: CityHealth Clinic  To: Hematology
Patient: Aisha Rahman
Date of birth: 02/10/1990
Coverage: UnitedHealthcare Choice Plus
Referring clinician: Michael Ortiz, DO
Indication: Iron deficiency anemia, Hgb 8.9, not tolerating oral iron. Routine referral for IV iron eval.
""", dict(patient_name="Aisha Rahman", dob="1990-02-10", referring_provider="Michael Ortiz",
          diagnosis="iron deficiency anemia", urgency="routine",
          insurance=["UnitedHealthcare", "UHC"])),

    # 06 - narrative letter, referred-to distractor, no urgency stated
    ("""Dear Dr. Klein,

I am writing to refer Mr. Thomas Becker (born March 9, 1949) for evaluation of a
resting tremor of the right hand, bradykinesia and shuffling gait that have progressed
over the past year. I suspect Parkinson's disease. He is covered by Medicare Part B.

Thank you for seeing him.

Sincerely,
Susan Patel, MD
Oakridge Geriatrics
""", dict(patient_name="Thomas Becker", dob="1949-03-09", referring_provider="Susan Patel",
          diagnosis="Parkinson's disease", urgency=None, insurance="Medicare")),

    # 07 - checkbox form
    ("""REFERRAL REQUEST                         Breast Health Center
Priority:  [ ] Routine   [X] Urgent   [ ] STAT
Patient name ______Linda Park_______   DOB ___1966-01-22___
Insurance ___Cigna Open Access___
Referring MD ___Kevin Wu___
Diagnosis/Reason ___Palpable breast mass, left, 2 cm___
""", dict(patient_name="Linda Park", dob="1966-01-22", referring_provider="Kevin Wu",
          diagnosis="breast mass", urgency="urgent", insurance="Cigna")),

    # 08 - checkbox overridden by handwritten note
    ("""REFERRAL REQUEST                         Cardiology
Priority:  [X] Routine   [ ] Urgent   [ ] STAT
   *** per Dr Green: changed to URGENT - see note ***
Patient: David Kowalski    DOB: 5/30/55
Insurance: Medicaid  #MC00451982
Referring: Rachel Green, MD
Reason: Exertional chest pain x 2 weeks, abnormal ECG (ST depression V4-V6).
""", dict(patient_name="David Kowalski", dob="1955-05-30", referring_provider="Rachel Green",
          diagnosis="chest pain", urgency="urgent", insurance="Medicaid")),

    # 09 - self-pay
    ("""Campus Health Services -> Behavioral Health Partners
Student: Sofia Martinez   DOB 08/17/2001
Payment: SELF-PAY (no insurance on file)
Referred by: Dr. Omar Haddad
Dx: Generalized anxiety disorder, requesting therapy + med eval. Routine.
""", dict(patient_name="Sofia Martinez", dob="2001-08-17", referring_provider="Omar Haddad",
          diagnosis="anxiety disorder", urgency="routine", insurance=["Self-pay", "self pay", "none"])),

    # 10 - ICD code only
    ("""ORTHO REFERRAL
Name: Gerald Hughes            DOB: 12/02/1951
Plan: Medicare / AARP supplement
Ref provider: Nina Alvarez, MD
Dx code: M17.11
Notes: failed PT and injections. Routine scheduling OK.
""", dict(patient_name="Gerald Hughes", dob="1951-12-02", referring_provider="Nina Alvarez",
          diagnosis=["osteoarthritis right knee", "M17.11"], urgency="routine", insurance="Medicare")),

    # 11 - heavy OCR noise
    ("""~~ RIVERBEND SP0RTS MED ~~  fx# 555-88l2
Pt Nme: Kev1n Tran       D0B: O7/2l/l98O
Ins: Ka1ser Permanente
Dx: Lumbar radicu1opathy L5, foot drop deve1oping
Priority: URGNT
Referring: Dr. J0seph Lee
""", dict(patient_name="Kevin Tran", dob="1980-07-21", referring_provider="Joseph Lee",
          diagnosis="lumbar radiculopathy", urgency="urgent", insurance="Kaiser Permanente")),

    # 12 - missing insurance
    ("""To: Endocrine Associates     From: Diaz Family Practice
Patient: Emily Watson, DOB 06/11/1994
Referring: Carlos Diaz, MD
Reason: Hypothyroidism, TSH 14 on levothyroxine 100 mcg; dose titration and nodule f/u.
Routine.
""", dict(patient_name="Emily Watson", dob="1994-06-11", referring_provider="Carlos Diaz",
          diagnosis="hypothyroidism", urgency="routine", insurance=None)),

    # 13 - pediatric with parent-name distractor
    ("""PEDIATRIC ENT REFERRAL
Child: Noah Patel        DOB: 09/05/2018
Parent/Guardian: Ravi Patel (father)  ph 555-7711
Insurance: Aetna Better Health
Referring pediatrician: Megan Foster, MD
Dx: Recurrent acute otitis media, 6 episodes in 12 months. Eval for tubes. Routine.
""", dict(patient_name="Noah Patel", dob="2018-09-05", referring_provider="Megan Foster",
          diagnosis="recurrent otitis media", urgency="routine", insurance="Aetna Better Health")),

    # 14 - "expedite" urgency
    ("""DERMATOLOGY - PLEASE EXPEDITE
Pt: Grace Liu   dob 2/28/79
Ins: Anthem Blue Cross PPO
From: Jordan Ellis, PA-C
Changing pigmented lesion on left upper back, irregular borders, r/o melanoma.
""", dict(patient_name="Grace Liu", dob="1979-02-28", referring_provider="Jordan Ellis",
          diagnosis="pigmented lesion", urgency="urgent", insurance="Anthem")),

    # 15 - cover sheet then content
    ("""==================== FAX COVER SHEET ====================
FROM: Okafor Internal Medicine        TO: Heart Failure Clinic
PAGES: 3    RE: referral
This fax contains protected health information.
=========================================================
[page 2]
Patient: Harold Simmons   DOB 10/10/1940
Coverage: Medicare Advantage (Humana)
Referring physician: Beatrice Okafor, MD
Dx: Congestive heart failure, EF 25%, 8 lb weight gain this week, dyspneic at rest.
STAT - patient symptomatic, please call to arrange same-day visit.
""", dict(patient_name="Harold Simmons", dob="1940-10-10", referring_provider="Beatrice Okafor",
          diagnosis=["congestive heart failure", "heart failure", "CHF"], urgency="stat", insurance="Humana")),

    # 16 - no individual referring provider
    ("""Riverside Family Clinic - Referral to Maternal Fetal Medicine
Patient: Olivia Bennett    DOB 04/19/1988    G2P1 at 26 wks
Insurance: Blue Shield of California
Reason: Gestational diabetes, fasting BG > 120 on diet; needs MFM co-management soon (within 1 week).
""", dict(patient_name="Olivia Bennett", dob="1988-04-19", referring_provider=None,
          diagnosis="gestational diabetes", urgency="urgent", insurance="Blue Shield of California")),

    # 17 - telegraphic
    ("""re: SMITH JOHN A  dob 6/7/45  afib w RVR hr 150s  -> STAT cardiology  ins: tricare for life  from Dr L. Nguyen""",
     dict(patient_name="John Smith", dob="1945-06-07", referring_provider="L. Nguyen",
          diagnosis="atrial fibrillation", urgency="stat", insurance="Tricare")),

    # 18 - European date format
    ("""Referral - Gastroenterology (transferred care, patient relocated from Germany)
Name: Lukas Schneider
DOB: 23.11.1983
Insurance: Cigna Global
Referring doctor: Dr. med. Anna Weber
Diagnosis: Crohn's disease, ileocolonic, on adalimumab. Routine transfer of care.
""", dict(patient_name="Lukas Schneider", dob="1983-11-23", referring_provider="Anna Weber",
          diagnosis="Crohn's disease", urgency="routine", insurance="Cigna")),

    # 19 - hyphenated names and abbreviation
    ("""RHEUM REFERRAL
Pt: Mary-Kate Sullivan-Reyes     DOB 03/15/1970
Ins: BCBS
Ref: Ethan Brooks MD
Dx: Seropositive rheumatoid arthritis, symmetric polyarthritis. Routine.
""", dict(patient_name="Mary-Kate Sullivan-Reyes", dob="1970-03-15", referring_provider="Ethan Brooks",
          diagnosis="rheumatoid arthritis", urgency="routine",
          insurance=["BCBS", "Blue Cross Blue Shield"])),

    # 20 - illegible DOB
    ("""[transcribed from handwritten referral]
Patient: Frank Moore
DOB: 0?/14/1962  [illegible]
Insurance: Aetna
Dr. Lisa Chang - sleep study referral
Dx: Obstructive sleep apnea suspected, STOP-BANG 6. routine
""", dict(patient_name="Frank Moore", dob=None, referring_provider="Lisa Chang",
          diagnosis="obstructive sleep apnea", urgency="routine", insurance="Aetna")),

    # 21 - header says routine, body says ASAP
    ("""ROUTINE OPHTHALMOLOGY REFERRAL FORM
Patient: Ana Souza    DOB: 07/07/1963
Insurance: Medicaid
Referring: Paul Mercer, MD
Dx: Diabetic retinopathy
Comments: Please see ASAP - rapidly worsening vision in right eye over 3 days.
""", dict(patient_name="Ana Souza", dob="1963-07-07", referring_provider="Paul Mercer",
          diagnosis="diabetic retinopathy", urgency="urgent", insurance="Medicaid")),

    # 22 - TO/FROM provider confusion
    ("""TO: Dr. Steven Hall, Cardiology        FROM: Dr. Jennifer Ross, Internal Medicine
Patient: Marcus Johnson   DOB: 12/25/1977
Insurance: UHC
Reason: Uncontrolled hypertension on 3 agents, r/o secondary causes. Routine.
""", dict(patient_name="Marcus Johnson", dob="1977-12-25", referring_provider="Jennifer Ross",
          diagnosis="hypertension", urgency="routine", insurance=["UnitedHealthcare", "UHC"])),

    # 23 - Spanish-language, day/month order
    ("""Clinica del Valle - Referencia a Nefrologia
Paciente: Rosa Delgado
Fecha de nacimiento: 05/09/1959 (dia/mes/ano)
Seguro: Medi-Cal
Medico que refiere: Dr. Miguel Torres
Diagnostico: Insuficiencia renal cronica estadio 3 (CKD stage 3), eGFR 41
Prioridad: rutina
""", dict(patient_name="Rosa Delgado", dob="1959-09-05", referring_provider="Miguel Torres",
          diagnosis=["chronic kidney disease", "CKD", "insuficiencia renal cronica"],
          urgency="routine", insurance="Medi-Cal")),

    # 24 - nearly empty
    ("""FAX - page 1 of 4
Re: Kenji Watanabe
Dx: see attached records
From the office of Dr. Sam Fischer
""", dict(patient_name="Kenji Watanabe", dob=None, referring_provider="Sam Fischer",
          diagnosis=None, urgency=None, insurance=None)),
]


def main() -> None:
    fax_dir = HERE / "faxes"
    fax_dir.mkdir(exist_ok=True)
    gold = {}
    for i, (text, labels) in enumerate(FAXES, start=1):
        fax_id = f"fax_{i:02d}"
        (fax_dir / f"{fax_id}.txt").write_text(text, encoding="utf-8")
        gold[fax_id] = labels
    (HERE / "gold.json").write_text(json.dumps(gold, indent=2), encoding="utf-8")
    print(f"wrote {len(gold)} faxes")


if __name__ == "__main__":
    main()
