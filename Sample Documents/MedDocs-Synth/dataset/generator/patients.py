"""Synthetic patients and clinically coherent encounters.

Every patient is tied to one real, openly licensed chest X-ray (ieee8023/covid-chestxray-dataset),
and the patient's age, sex, diagnosis, labs, notes and bills are generated to agree with that image's label.
All people, facilities, identifiers and providers are fictional.
"""
import json, random, datetime as dt
from faker import Faker

SEED = 20261109
fake = Faker("en_US")
Faker.seed(SEED)
R = random.Random(SEED)

# ---------------------------------------------------------------- fictional organisations
FACILITIES = [
    dict(id="F1", name="Riverbend Regional Medical Center", short="RIVERBEND RMC", addr="2200 Harbor View Blvd", city="Lakeport, MA 01944",
         phone="(978) 555-0142", fax="(978) 555-0199", npi="1336125784", tin="04-3318821", color=(0.07, 0.29, 0.52), mrn_prefix="RB", banner_every_page=True),
    dict(id="F2", name="St. Aurelia Community Hospital", short="ST. AURELIA", addr="415 Chapel Street", city="Norwell Falls, MA 02061",
         phone="(781) 555-0118", fax="(781) 555-0170", npi="1922087451", tin="04-2290175", color=(0.45, 0.10, 0.18), mrn_prefix="SA", banner_every_page=False),
    dict(id="F3", name="Pinecrest University Hospital", short="PINECREST UH", addr="1 University Medical Plaza", city="Ashby Hills, MA 01431",
         phone="(617) 555-0133", fax="(617) 555-0188", npi="1467509212", tin="04-1187720", color=(0.05, 0.40, 0.30), mrn_prefix="PU", banner_every_page=True),
]
LABS = [
    dict(id="L1", name="Meridian Clinical Laboratories", addr="88 Commerce Park Dr, Suite 300", city="Danbury Mills, MA 01720",
         phone="(800) 555-0164", clia="22D2045871", director="Helen R. Okafor, MD, PhD", color=(0.12, 0.36, 0.62)),
    dict(id="L2", name="NorthStar Diagnostic Services", addr="740 Industrial Way", city="Wexford, MA 01801",
         phone="(888) 555-0127", clia="22D1983346", director="Paul Whitcombe, MD", color=(0.55, 0.30, 0.05)),
]
PAYERS = [
    dict(name="Bluewater Health Plan", addr="PO Box 47210", city="Hartwell, MA 02109", payer_id="BWH01", plan_type="Group Health Plan"),
    dict(name="Medicare Part B (Synthetic MAC)", addr="PO Box 9000", city="Hingham, MA 02043", payer_id="MCR14", plan_type="Medicare"),
    dict(name="Commonwealth Care Alliance (Synthetic)", addr="PO Box 3317", city="Boston, MA 02114", payer_id="CCA77", plan_type="Medicaid"),
    dict(name="Liberty Mutual Health (Synthetic)", addr="PO Box 6620", city="Dover, NH 03820", payer_id="LMH22", plan_type="Group Health Plan"),
]


def luhn_npi(base9: str) -> str:
    """Return a 10-digit NPI with a valid check digit (prefix 80840 per the NPI spec)."""
    digits = [int(c) for c in "80840" + base9]
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return base9 + str((10 - total % 10) % 10)


def provider(specialty):
    first, last = fake.first_name(), fake.last_name()
    return dict(name=f"{first} {last}", first=first, last=last, credential="MD" if R.random() < .85 else "DO",
                specialty=specialty, npi=luhn_npi(str(R.randint(100000000, 199999999))))


RADIOLOGISTS = [provider("Diagnostic Radiology") for _ in range(4)]
HOSPITALISTS = [provider("Internal Medicine") for _ in range(6)]
PULM = [provider("Pulmonary Disease") for _ in range(2)]
ID_DOCS = [provider("Infectious Disease") for _ in range(2)]

# ---------------------------------------------------------------- reference ranges
# test: (unit, low, high, LOINC, panel)
REF = {
    "WBC": ("x10^3/uL", 4.0, 11.0, "6690-2", "CBC"), "RBC": ("x10^6/uL", 4.2, 5.9, "789-8", "CBC"),
    "Hemoglobin": ("g/dL", 12.0, 17.5, "718-7", "CBC"), "Hematocrit": ("%", 36.0, 52.0, "4544-3", "CBC"),
    "Platelets": ("x10^3/uL", 150, 400, "777-3", "CBC"), "Neutrophils %": ("%", 40.0, 75.0, "770-8", "CBC"),
    "Lymphocytes %": ("%", 20.0, 45.0, "736-9", "CBC"), "Lymphocytes, Absolute": ("x10^3/uL", 1.0, 4.8, "731-0", "CBC"),
    "Sodium": ("mmol/L", 136, 145, "2951-2", "CMP"), "Potassium": ("mmol/L", 3.5, 5.1, "2823-3", "CMP"),
    "Chloride": ("mmol/L", 98, 107, "2075-0", "CMP"), "CO2": ("mmol/L", 22, 29, "2028-9", "CMP"),
    "BUN": ("mg/dL", 7, 20, "3094-0", "CMP"), "Creatinine": ("mg/dL", 0.6, 1.3, "2160-0", "CMP"),
    "Glucose": ("mg/dL", 70, 99, "2345-7", "CMP"), "Calcium": ("mg/dL", 8.5, 10.2, "17861-6", "CMP"),
    "AST": ("U/L", 10, 40, "1920-8", "CMP"), "ALT": ("U/L", 7, 56, "1742-6", "CMP"),
    "Albumin": ("g/dL", 3.5, 5.0, "1751-7", "CMP"),
    "CRP": ("mg/L", 0.0, 10.0, "1988-5", "INFL"), "Procalcitonin": ("ng/mL", 0.0, 0.5, "33959-8", "INFL"),
    "ESR": ("mm/hr", 0, 20, "4537-7", "INFL"), "D-Dimer": ("ug/mL FEU", 0.0, 0.5, "48065-7", "INFL"),
    "Ferritin": ("ng/mL", 24, 336, "2276-4", "INFL"), "LDH": ("U/L", 140, 280, "2532-0", "INFL"),
    "Troponin I, hs": ("ng/L", 0, 34, "89579-7", "CARD"), "BNP": ("pg/mL", 0, 100, "30934-4", "CARD"),
    "HbA1c": ("%", 4.0, 5.6, "4548-4", "DM"), "CD4 Count": ("cells/uL", 500, 1500, "24467-3", "ID"),
    "Lactate": ("mmol/L", 0.5, 2.2, "2524-7", "INFL"),
}

# ---------------------------------------------------------------- clinical scenarios keyed by X-ray label
SCENARIOS = {
    "bacterial_pneumonia": dict(
        label="Pneumonia/Bacterial", setting="inpatient", los=(3, 6), consult=None,
        primary=("J18.9", "Pneumonia, unspecified organism"),
        secondary=[("J96.01", "Acute respiratory failure with hypoxia"), ("E86.0", "Dehydration")],
        chief="Fever, productive cough and shortness of breath",
        hpi="{age}-year-old {sex_word} presenting with {days} days of fever to {tmax} F, cough productive of rusty sputum, pleuritic {side} chest pain and progressive dyspnea. Reports chills and decreased oral intake. Denies hemoptysis. No recent travel or sick contacts.",
        negatives=["Denies hemoptysis.", "No leg swelling or calf pain.", "No pleural effusion identified on imaging.", "Denies recent hospitalization or antibiotic use."],
        exam="Ill-appearing, mildly tachypneic. Bronchial breath sounds and coarse crackles over the {side} lower lung field with dullness to percussion. No wheezes. Heart regular, no murmur. No peripheral edema.",
        cxr_find="Focal airspace consolidation in the {side} lower lobe with air bronchograms. No pleural effusion. No pneumothorax. Cardiomediastinal silhouette within normal limits.",
        cxr_imp="{Side} lower lobe consolidation compatible with lobar pneumonia in the appropriate clinical setting. Recommend follow-up radiograph in 6-8 weeks to document resolution.",
        labs=dict(WBC=(14.5, 21.0), **{"Neutrophils %": (80, 91), "CRP": (90, 240), "Procalcitonin": (1.2, 6.5), "Lactate": (1.4, 2.9), "BUN": (18, 32)}),
        meds_inpt=["Ceftriaxone 1 g IV every 24 hours", "Azithromycin 500 mg IV every 24 hours", "Acetaminophen 650 mg PO every 6 hours PRN fever", "Enoxaparin 40 mg subcut daily (VTE prophylaxis)"],
        meds_dc=[("Amoxicillin-clavulanate", "875-125 mg", "PO", "twice daily", "5 days"), ("Azithromycin", "250 mg", "PO", "once daily", "2 days"), ("Acetaminophen", "500 mg", "PO", "every 6 hours as needed", "PRN")],
        procedures=[("71046", "Radiologic exam chest 2 views"), ("87040", "Blood culture, bacterial"), ("87070", "Sputum culture")],
        course="Admitted to the medical floor on {o2} L nasal cannula. Blood cultures x2 and sputum culture obtained before antibiotics; started on ceftriaxone and azithromycin. {culture} Fever curve broke on hospital day 2 and oxygen was weaned to room air by day {wean}. Tolerating diet. Transitioned to oral antibiotics to complete a 7-day course.",
        culture_opts=["Sputum culture grew Streptococcus pneumoniae, pan-sensitive.", "Blood cultures remained negative at 48 hours.", "Urine pneumococcal antigen was positive."],
    ),
    "covid": dict(
        label="Pneumonia/Viral/COVID-19", setting="inpatient", los=(4, 9), consult="ID",
        primary=("U07.1", "COVID-19"),
        secondary=[("J12.82", "Pneumonia due to coronavirus disease 2019"), ("J96.01", "Acute respiratory failure with hypoxia")],
        chief="Fever, dry cough and worsening shortness of breath",
        hpi="{age}-year-old {sex_word} with {days} days of fever, myalgias, dry cough and anosmia, now with dyspnea on minimal exertion. Home pulse oximetry {spo2}%. SARS-CoV-2 PCR positive at urgent care. Denies chest pain. Not vaccinated in the past 12 months.",
        negatives=["Denies chest pain.", "No hemoptysis.", "No lobar consolidation.", "Negative for influenza A/B by PCR."],
        exam="Tachypneic with conversational dyspnea. Diffuse fine bibasilar crackles. No accessory muscle use at rest. Heart regular. No edema. No rash.",
        cxr_find="Bilateral patchy peripheral and basilar-predominant airspace opacities. No large pleural effusion. No pneumothorax. Heart size normal.",
        cxr_imp="Bilateral peripheral opacities, a pattern commonly reported with COVID-19 pneumonia; correlate with RT-PCR.",
        labs=dict(WBC=(4.2, 9.8), **{"Lymphocytes %": (6, 15), "Lymphocytes, Absolute": (0.4, 0.9), "CRP": (60, 180), "D-Dimer": (0.9, 3.8), "Ferritin": (620, 2100), "LDH": (310, 520)}),
        meds_inpt=["Dexamethasone 6 mg IV daily", "Remdesivir 200 mg IV day 1 then 100 mg IV daily", "Enoxaparin 40 mg subcut daily", "Acetaminophen 650 mg PO every 6 hours PRN"],
        meds_dc=[("Dexamethasone", "6 mg", "PO", "once daily", "to complete 10 days"), ("Acetaminophen", "500 mg", "PO", "every 6 hours as needed", "PRN"), ("Benzonatate", "100 mg", "PO", "three times daily as needed", "7 days")],
        procedures=[("71045", "Radiologic exam chest single view"), ("87635", "SARS-CoV-2 amplified probe"), ("94760", "Pulse oximetry")],
        course="Admitted on {o2} L nasal cannula. Started on dexamethasone and a 5-day course of remdesivir with prophylactic anticoagulation. Infectious Disease was consulted. Inflammatory markers peaked on day 3 and trended down. Weaned to room air on day {wean} with ambulatory saturation above 92%.",
        culture_opts=[""],
    ),
    "tb": dict(
        label="Tuberculosis", setting="inpatient", los=(5, 10), consult="ID",
        primary=("A15.0", "Tuberculosis of lung"),
        secondary=[("R63.4", "Abnormal weight loss"), ("R04.2", "Hemoptysis")],
        chief="Chronic cough, night sweats and weight loss",
        hpi="{age}-year-old {sex_word} with {weeks} weeks of productive cough, drenching night sweats, intermittent low-grade fevers and an unintentional {wt} lb weight loss. Two episodes of blood-streaked sputum. Emigrated {years} years ago; household contact with treated TB in the past. HIV screening negative.",
        negatives=["No known HIV infection; 4th-generation HIV Ag/Ab nonreactive.", "No pleural effusion.", "Denies chest pain."],
        exam="Thin, chronically ill-appearing. Coarse rhonchi over the {side} upper lung field. No clubbing. No lymphadenopathy appreciated.",
        cxr_find="Patchy consolidation and nodular opacities in the {side} upper lobe with a suspected cavitary lucency. No pleural effusion. No pneumothorax.",
        cxr_imp="{Side} upper lobe nodular consolidation with possible cavitation, highly suspicious for reactivation pulmonary tuberculosis. Airborne isolation recommended.",
        labs=dict(WBC=(8.0, 12.5), ESR=(55, 98), CRP=(25, 70), Albumin=(2.6, 3.3), Hemoglobin=(9.8, 11.6)),
        meds_inpt=["Isoniazid 300 mg PO daily", "Rifampin 600 mg PO daily", "Pyrazinamide 1500 mg PO daily", "Ethambutol 1200 mg PO daily", "Pyridoxine 25 mg PO daily"],
        meds_dc=[("Isoniazid", "300 mg", "PO", "once daily", "per TB clinic"), ("Rifampin", "600 mg", "PO", "once daily", "per TB clinic"), ("Pyrazinamide", "1500 mg", "PO", "once daily", "8 weeks"), ("Ethambutol", "1200 mg", "PO", "once daily", "8 weeks"), ("Pyridoxine", "25 mg", "PO", "once daily", "with isoniazid")],
        procedures=[("71046", "Radiologic exam chest 2 views"), ("87116", "Culture, mycobacteria"), ("87206", "Smear, fluorescent and acid fast stain")],
        course="Placed in airborne isolation. Three induced sputum samples: AFB smear positive (2+) on samples 1 and 3; Mycobacterium tuberculosis complex NAAT positive, rifampin resistance not detected. Started on RIPE therapy, tolerated well without transaminitis. Case reported to the local health department. Discharged on day {los} to directly observed therapy.",
        culture_opts=[""],
    ),
    "pcp": dict(
        label="Pneumonia/Fungal/Pneumocystis", setting="inpatient", los=(6, 12), consult="ID",
        primary=("B59", "Pneumocystosis"),
        secondary=[("B20", "Human immunodeficiency virus [HIV] disease"), ("J96.01", "Acute respiratory failure with hypoxia")],
        chief="Progressive dyspnea and dry cough",
        hpi="{age}-year-old {sex_word} with HIV, not on antiretroviral therapy for over a year, presenting with {weeks} weeks of progressive exertional dyspnea, nonproductive cough and low-grade fevers. Desaturates to {spo2}% with ambulation.",
        negatives=["No pleural effusion.", "No focal consolidation.", "Denies hemoptysis."],
        exam="Tachypneic. Oral thrush present. Lungs with scattered fine crackles bilaterally. No focal consolidation.",
        cxr_find="Bilateral symmetric perihilar ground-glass and reticular interstitial opacities. No focal consolidation. No pleural effusion. No pneumothorax.",
        cxr_imp="Bilateral perihilar interstitial opacities; in an immunocompromised host, Pneumocystis pneumonia is a leading consideration.",
        labs={"LDH": (420, 780), "CD4 Count": (18, 140), "WBC": (3.1, 6.4), "Lymphocytes, Absolute": (0.3, 0.8), "Albumin": (2.7, 3.4)},
        meds_inpt=["Trimethoprim-sulfamethoxazole 15 mg/kg/day IV divided every 8 hours", "Prednisone 40 mg PO twice daily (taper)", "Fluconazole 200 mg PO daily"],
        meds_dc=[("Trimethoprim-sulfamethoxazole DS", "2 tablets", "PO", "three times daily", "to complete 21 days"), ("Prednisone", "20 mg", "PO", "once daily", "taper per schedule"), ("Bictegravir/emtricitabine/tenofovir AF", "1 tablet", "PO", "once daily", "ongoing")],
        procedures=[("71046", "Radiologic exam chest 2 views"), ("31624", "Bronchoscopy with bronchoalveolar lavage"), ("87281", "Pneumocystis carinii antigen detection")],
        course="Admitted with room-air PaO2 below 70 mmHg; started on high-dose TMP-SMX with adjunctive corticosteroids. Bronchoscopy with BAL was positive for Pneumocystis jirovecii by DFA. Oxygen requirement improved by day {wean}. ART initiated on day 10 after ID consultation.",
        culture_opts=[""],
    ),
    "no_finding": dict(
        label="No Finding", setting="observation", los=(1, 2), consult=None,
        primary=("R07.9", "Chest pain, unspecified"),
        secondary=[("I10", "Essential (primary) hypertension"), ("E11.9", "Type 2 diabetes mellitus without complications")],
        chief="Chest discomfort",
        hpi="{age}-year-old {sex_word} with hypertension and type 2 diabetes presenting with {hours} hours of intermittent substernal pressure at rest, non-radiating, without diaphoresis. Pain resolved before arrival. Denies fever, cough or dyspnea.",
        negatives=["Denies fever or cough.", "No pneumonia; lungs clear on imaging.", "Serial troponins negative, myocardial infarction ruled out.", "No ST-segment changes on ECG."],
        exam="Comfortable, in no distress. Lungs clear to auscultation bilaterally. Heart regular rate and rhythm, no murmur. Chest wall non-tender. No edema.",
        cxr_find="The lungs are clear. No focal consolidation, pleural effusion or pneumothorax. Cardiomediastinal silhouette is within normal limits. Osseous structures are intact.",
        cxr_imp="No acute cardiopulmonary abnormality.",
        labs={"Troponin I, hs": (2, 12), "BNP": (20, 80), "HbA1c": (7.1, 9.4), "Glucose": (130, 210), "WBC": (5.5, 9.0)},
        meds_inpt=["Aspirin 324 mg PO once", "Metformin held", "Lisinopril 20 mg PO daily", "Insulin lispro sliding scale"],
        meds_dc=[("Aspirin", "81 mg", "PO", "once daily", "ongoing"), ("Metformin", "1000 mg", "PO", "twice daily", "ongoing"), ("Lisinopril", "20 mg", "PO", "once daily", "ongoing"), ("Atorvastatin", "40 mg", "PO", "nightly", "ongoing")],
        procedures=[("71046", "Radiologic exam chest 2 views"), ("93005", "Electrocardiogram, tracing"), ("84484", "Troponin, quantitative")],
        course="Placed in observation for chest pain evaluation. ECG showed normal sinus rhythm without ischemic changes. High-sensitivity troponin negative at 0 and 3 hours. Chest radiograph without acute findings. Stress echocardiogram without inducible ischemia. HbA1c elevated; diabetes regimen reviewed and outpatient follow-up arranged.",
        culture_opts=[""],
    ),
}


def scenario_for(label: str) -> str:
    if label.startswith("Pneumonia/Bacterial"): return "bacterial_pneumonia"
    if label.startswith("Pneumonia/Viral/COVID"): return "covid"
    if label.startswith("Tuberculosis"): return "tb"
    if label.startswith("Pneumonia/Fungal"): return "pcp"
    return "no_finding"


def mk_value(test, lo, hi):
    unit, rlo, rhi, *_ = REF[test]
    v = R.uniform(lo, hi)
    return round(v, 1) if (rhi - rlo) < 50 else round(v)


def normal_value(test):
    unit, lo, hi, *_ = REF[test]
    span = hi - lo
    v = R.uniform(lo + .15 * span, hi - .15 * span)
    return round(v, 1) if span < 50 else round(v)


def flag(test, v):
    _, lo, hi, *_ = REF[test]
    if v < lo: return "L"
    if v > hi: return "H"
    return ""


def build_patients(xray_meta):
    patients = []
    ref_date = dt.date(2026, 10, 15)
    for i, x in enumerate(xray_meta):
        sc_key = scenario_for(x["finding"])
        sc = SCENARIOS[sc_key]
        sex = x.get("sex") if x.get("sex") in ("M", "F") else R.choice("MF")
        age = x.get("age") or R.randint(38, 78)
        age = max(22, min(int(age), 88))
        first = fake.first_name_male() if sex == "M" else fake.first_name_female()
        last = fake.last_name()
        middle = fake.first_name_male()[0] if sex == "M" else fake.first_name_female()[0]
        admit = ref_date - dt.timedelta(days=R.randint(10, 160))
        dob = dt.date(admit.year - age, R.randint(1, 12), R.randint(1, 28))
        if (admit.month, admit.day) < (dob.month, dob.day):
            dob = dob.replace(year=dob.year - 1)
        los = R.randint(*sc["los"])
        fac = FACILITIES[i % 3]
        lab = LABS[i % 2]
        payer = PAYERS[1] if age >= 65 else R.choice([PAYERS[0], PAYERS[2], PAYERS[3]])
        pid = f"P{i+1:03d}"
        side = R.choice(["right", "left"])
        p = dict(
            patient_id=pid, first=first, middle=middle, last=last, sex=sex, dob=dob.isoformat(), age=age,
            addr=fake.street_address(), city=fake.city(), state="MA", zip=fake.zipcode_in_state("MA"), phone=fake.numerify("(###) 555-0###"),
            ssn_last4=fake.numerify("####"),
            mrn={f["id"]: f"{f['mrn_prefix']}{R.randint(1000000, 9999999)}" for f in FACILITIES},
            lab_patient_id=f"{lab['id']}-{R.randint(100000, 999999)}",
            member_id=f"{payer['payer_id'][:3]}{R.randint(100000000, 999999999)}", group_no=f"GRP{R.randint(10000, 99999)}",
            payer=payer, facility=fac, lab=lab,
            scenario=sc_key, xray=x, side=side,
            admit_date=admit.isoformat(), discharge_date=(admit + dt.timedelta(days=los)).isoformat(), los=los,
            attending=R.choice(PULM if sc_key in ("tb", "pcp") and R.random() < .5 else HOSPITALISTS),
            radiologist=R.choice(RADIOLOGISTS),
            consultant=R.choice(ID_DOCS) if sc["consult"] == "ID" else None,
            account_no=f"{R.randint(10000000, 99999999)}", encounter_id=f"E{R.randint(100000, 999999)}",
        )
        # labs: admission panel values, scenario-driven abnormals + normals for the rest of the panel
        base_tests = ["WBC", "Hemoglobin", "Hematocrit", "Platelets", "Neutrophils %", "Lymphocytes %", "Sodium", "Potassium", "Chloride", "CO2", "BUN", "Creatinine", "Glucose", "Calcium", "AST", "ALT", "Albumin"]
        vals = {t: normal_value(t) for t in base_tests}
        for t, (lo, hi) in sc["labs"].items():
            vals[t] = mk_value(t, lo, hi)
        p["labs_admit"] = vals
        # serial values for trend charts (key abnormal marker over hospital days)
        trend_test = {"bacterial_pneumonia": "WBC", "covid": "CRP", "tb": "ESR", "pcp": "LDH", "no_finding": "HbA1c"}[sc_key]
        start = vals[trend_test]
        if sc_key == "no_finding":
            pts = [round(start - R.uniform(0.8, 1.8) + j * R.uniform(0.2, .5), 1) for j in range(3)] + [start]
            dates = [(admit - dt.timedelta(days=90 * (3 - j))).isoformat() for j in range(4)]
        else:
            n = min(los, 6)
            _, lo, hi, *_ = REF[trend_test]
            pts = []
            for j in range(n):
                frac = j / max(n - 1, 1)
                peak = 1.15 if (sc_key == "covid" and j == 2) else 1
                pts.append(round((start * (1 - .6 * frac) + hi * .5 * frac) * peak, 1))
            dates = [(admit + dt.timedelta(days=j)).isoformat() for j in range(n)]
        p["trend"] = dict(test=trend_test, dates=dates, values=pts)
        # vitals per hospital day (for flowsheet chart)
        vit = []
        for j in range(max(los, 2)):
            sick = max(0, 1 - j / max(los - 1, 1)) if sc_key != "no_finding" else 0
            vit.append(dict(day=(admit + dt.timedelta(days=j)).isoformat(),
                            temp_f=round(98.4 + sick * R.uniform(1.6, 3.4), 1), hr=int(76 + sick * R.uniform(18, 34) + R.uniform(-4, 4)),
                            rr=int(15 + sick * R.uniform(5, 10)), sbp=int(R.uniform(112, 142)), dbp=int(R.uniform(68, 88)),
                            spo2=int(min(99, 96 - sick * R.uniform(4, 9) + R.uniform(0, 2))), o2_lpm=round(sick * R.choice([2, 3, 4, 6]))))
        p["vitals"] = vit
        p["o2_admit"] = vit[0]["o2_lpm"]
        p["culture"] = R.choice(sc["culture_opts"])
        p["wean_day"] = max(2, los - R.randint(1, 2))
        patients.append(p)

    # deliberate linking trap: P024 shares first+last name with P007 but has a different DOB, address and MRNs
    if len(patients) >= 24:
        a, b = patients[6], patients[23]
        if a["sex"] == b["sex"]:
            b["first"], b["last"] = a["first"], a["last"]
            b["name_collision_with"] = a["patient_id"]
        else:
            b["last"] = a["last"]
            b["name_collision_with"] = a["patient_id"] + " (same surname)"
    return patients


if __name__ == "__main__":
    meta = json.load(open("/home/claude/medsynth/xray_src/xray_sources.json"))
    ps = build_patients(meta)
    print(len(ps), [(p["patient_id"], p["scenario"], p["age"], p["sex"]) for p in ps[:5]])
