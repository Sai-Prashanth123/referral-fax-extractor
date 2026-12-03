"""Held-out faxes (data/heldout/*.txt + data/gold_heldout.json).

Written before any prompt tuning, and never shown to the person or model tuning the prompt.
Same kinds of traps as the tuning set, different patients and wording. Prompt changes are
judged here, so a change that only memorizes the 24 tuning faxes doesn't count as a win.
All people and numbers are invented.
"""
import json
from pathlib import Path

HERE = Path(__file__).parent

FAXES = [
    # h01 - clean
    ("""Brookfield Primary Care - REFERRAL
Patient: Helen Brooks      DOB: 03/02/1957
Insurance: Medicare  MBI 3HW8-QP2-LL91
Referring: Ivan Petrov, MD
Reason: Osteoporosis, T-score -3.1, compression fracture T12. Routine.
""", dict(patient_name="Helen Brooks", dob="1957-03-02", referring_provider="Ivan Petrov",
          diagnosis="osteoporosis", urgency="routine", insurance="Medicare")),

    # h02 - OCR noise
    ("""UR0L0GY REFERRAL   pg l/l
Pt: Car1os Mendez     DOB l0/3l/1969
Ins: Un1tedHealthcare
Dx: Kidney st0nes, recurrent, 7mm L ureteral st0ne
Pls see within l week
Ref: Dr. Amy Sch0ll
""", dict(patient_name="Carlos Mendez", dob="1969-10-31", referring_provider="Amy Scholl",
          diagnosis="kidney stones", urgency="urgent", insurance=["UnitedHealthcare", "UHC"])),

    # h03 - LAST, FIRST
    ("""PULMONARY INTAKE
PATIENT: NGUYEN, THANH       BIRTHDATE: 15-Jan-1992
PAYER: Cigna HMO
REFERRING: Rebecca Long, NP
REASON: Moderate persistent asthma, 2 ED visits this year. Next available.
""", dict(patient_name="Thanh Nguyen", dob="1992-01-15", referring_provider="Rebecca Long",
          diagnosis="asthma", urgency="routine", insurance="Cigna")),

    # h04 - letter, recipient distractor, no urgency
    ("""Dear Dr. Ford,

Please evaluate Ms. Dorothy Evans, born 21 June 1938, who reports progressive central
vision loss in both eyes. Fundus exam shows drusen; I suspect age-related macular
degeneration. She has Medicare with a Humana supplement... correction, Medicare only.

Kind regards,
Victor Shah, MD
""", dict(patient_name="Dorothy Evans", dob="1938-06-21", referring_provider="Victor Shah",
          diagnosis="macular degeneration", urgency=None, insurance="Medicare")),

    # h05 - checkbox STAT, parent distractor
    ("""PEDIATRIC SURGERY REFERRAL
Priority: [ ] Routine  [ ] Urgent  [X] STAT
Patient: Leo Fischer   DOB: 11/08/2015
Parent: Maria Fischer (mother)
Insurance: Medicaid
Referring: Dr. Grace Owens
Dx: RLQ pain, fever, suspected appendicitis
""", dict(patient_name="Leo Fischer", dob="2015-11-08", referring_provider="Grace Owens",
          diagnosis="appendicitis", urgency="stat", insurance="Medicaid")),

    # h06 - sent date next to DOB
    ("""Date sent: 03/04/2026      From: Price Family Medicine
Patient: Raj Malhotra
DOB: 04/03/1975
Insurance: Aetna PPO
Referring clinician: Ellen Price, MD
Reason: Gout, 4 flares this year on allopurinol. Routine rheumatology referral.
""", dict(patient_name="Raj Malhotra", dob="1975-04-03", referring_provider="Ellen Price",
          diagnosis="gout", urgency="routine", insurance="Aetna")),

    # h07 - expedite, regional BCBS
    ("""ORTHO SPORTS - PLEASE EXPEDITE
Pt: Tyler Brooks   dob 8/30/86
Ins: BCBS of Texas
From: Nora Quinn, PA-C
Dx: Complete ACL tear, left knee (MRI confirmed), instability with ADLs.
""", dict(patient_name="Tyler Brooks", dob="1986-08-30", referring_provider="Nora Quinn",
          diagnosis="ACL tear", urgency="urgent", insurance=["BCBS", "Blue Cross Blue Shield"])),

    # h08 - clinic only, no person
    ("""Sunrise Urgent Care -> Pulmonology
Patient: Janet Cole   DOB 12/12/1960
Insurance: Humana
Reason: Multilobar pneumonia, failing outpatient antibiotics, SpO2 89%. STAT.
""", dict(patient_name="Janet Cole", dob="1960-12-12", referring_provider=None,
          diagnosis="pneumonia", urgency="stat", insurance="Humana")),

    # h09 - telegraphic, two-digit year
    ("""re: WILLIAMS, ROBERT  dob 4/5/52  new onset seizure x2  -> neuro URGENT  ins medicare  from Dr K Brennan""",
     dict(patient_name="Robert Williams", dob="1952-04-05", referring_provider="K Brennan",
          diagnosis="seizure", urgency="urgent", insurance="Medicare")),

    # h10 - illegible DOB
    ("""[transcribed from handwritten form]
Patient: Paula Reyes
DOB: 1?/0?/1971 [smudged]
Insurance: Medicaid
Referring: Dr. Simon Clarke
Dx: Chronic hepatitis C, genotype 1a, treatment naive. routine
""", dict(patient_name="Paula Reyes", dob=None, referring_provider="Simon Clarke",
          diagnosis="hepatitis C", urgency="routine", insurance="Medicaid")),

    # h11 - routine header upgraded in a note
    ("""ROUTINE PULMONARY REFERRAL
Patient: George Adams   DOB: 09/09/1949
Insurance: Medicare
Referring: Hana Sato, MD
Dx: Suspected pulmonary embolism - pleuritic pain, HR 118, D-dimer elevated
** Upgraded to STAT by on-call physician 14:20 **
""", dict(patient_name="George Adams", dob="1949-09-09", referring_provider="Hana Sato",
          diagnosis="pulmonary embolism", urgency="stat", insurance="Medicare")),

    # h12 - Spanish, day/month order
    ("""Centro de Salud Las Palmas - Referencia a Cardiologia
Paciente: Luis Herrera
Fecha de nacimiento: 11/03/1980 (dd/mm/aaaa)
Seguro: Medi-Cal
Medica que refiere: Dra. Carmen Ruiz
Diagnostico: Hipertension arterial resistente
Prioridad: rutina
""", dict(patient_name="Luis Herrera", dob="1980-03-11", referring_provider="Carmen Ruiz",
          diagnosis=["hypertension", "hipertension"], urgency="routine", insurance="Medi-Cal")),
]


def main() -> None:
    out = HERE / "heldout"
    out.mkdir(exist_ok=True)
    gold = {}
    for i, (text, labels) in enumerate(FAXES, start=1):
        fid = f"heldout_{i:02d}"
        (out / f"{fid}.txt").write_text(text, encoding="utf-8")
        gold[fid] = labels
    (HERE / "gold_heldout.json").write_text(json.dumps(gold, indent=2), encoding="utf-8")
    print(f"wrote {len(gold)} held-out faxes")


if __name__ == "__main__":
    main()
