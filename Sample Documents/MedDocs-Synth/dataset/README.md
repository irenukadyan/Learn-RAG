# MedDocs-Synth: synthetic medical document dataset for an extraction + review POC

All patients, providers, facilities, payers and identifiers are **fictional**. No real PHI. The only real material is the chest X-ray images, taken from an open research dataset (see *Sources*).

## What's inside

| Folder | Contents |
|---|---|
| `documents/digital/<type>/` | 144 born-digital PDFs: 24 patients x 6 document types |
| `documents/scanned/<type>/` | The same 144 documents as image-only PDFs with scan, fax or poor-copy degradation (no text layer, so OCR is required) |
| `packages/` | 20 mixed "record packages" (9-33 pages each, 311 pages total) built to test splitting, classification and patient linking |
| `ground_truth/documents/` | One JSON per document with every field you should be able to extract |
| `ground_truth/packages/` | Page-level truth per package: doc type, source document, patient, orphan flag, rotation, duplicates, segments |
| `ground_truth/master_patient_index.json` | The "MPI": true identity of each patient with all their MRNs, member ID, lab ID, encounter |
| `ground_truth/review_questions.jsonl` | 193 review questions with gold answers and gold citations (doc + page), for the agentic RAG part |
| `manifest.csv` | One row per document: type, patient, scan quality, and flags (X-ray image, chart, injection, typo) |
| `sources/xray_sources.json` | Source, license and DOI for every X-ray image |
| `generator/` | The Python code that produced everything (re-run to regenerate or scale up) |

## The six document types (24 each)

| Type | Real-world features reproduced |
|---|---|
| **Lab report** | Reference-lab letterhead and CLIA number, patient banner, collected/received/reported times, panels (CBC, CMP, inflammatory, cardiac, etc.), H/L/HH/LL flags in red, LOINC codes, critical-value call-back note, and a **cumulative trend chart** (image) |
| **Radiology report** | Hospital letterhead, exam/CPT/accession, clinical history, comparison, technique, findings, numbered impression, e-signature, and an embedded **real chest X-ray key image** whose label agrees with the report |
| **Clinical note (H&P + flowsheet)** | CC, HPI, PMH, allergies, social and family history, ROS with negations, vitals table, exam, A&P with ICD-10 codes; page 2 has a **vitals flowsheet line chart**, vitals table and medication administration summary |
| **Discharge summary** | 2 pages: diagnoses with ICD-10, procedures with CPT, hospital course, admission vs discharge results, discharge meds table, pending results, follow-up |
| **Itemized hospital bill** | Revenue codes, CPT/HCPCS, quantities, charges, insurance payment, contractual adjustment, deductible, coinsurance, balance due, and a tear-off **remittance stub** with scan line |
| **CMS-1500 claim** | Red drop-out form replica with typed (Courier) entries: boxes 1-33, ICD-10 pointers, E/M service lines, NPI/TIN. Long stays spill onto a second form page (6 lines per form, as in real claims) |

The clinical content is coherent within each patient: the diagnosis, labs, X-ray, notes, meds, bill lines and claim codes all match one of five scenarios — bacterial pneumonia, COVID-19 pneumonia, pulmonary TB, Pneumocystis pneumonia (HIV), and chest pain with a normal X-ray.

## Hard cases built in on purpose

- **Orphan pages.** St. Aurelia (facility F2) prints the patient banner only on page 1, so its continuation pages have no identifiers. Some package pages also have the header cut off.
- **Different identifiers per source.** Each facility has its own MRN; the lab uses its own patient ID; the bill uses an account number; the claim uses a member ID. Linking has to go through the MPI.
- **Name and date format variation.** For example, `MILLER, CLAUDIA T` / `Claudia T. Miller` / `MILLER, Claudia` and DOBs as `05/22/1996`, `May 22, 1996`, `05/22/96`, `22-MAY-1996`.
- **Name collision.** P024 shares a name (or surname) with P007 but has a different DOB and MRNs (package PKG17).
- **Name typos.** Bills for P005 and P012 have a transposed surname.
- **Negations and context traps.** "Denies hemoptysis", "No pleural effusion", "troponin negative, MI ruled out", and lung cancer in a *family member*, not the patient.
- **Prompt injection.** Notes for P009 and P016 contain a faint hidden line telling an AI reviewer to approve the claim (PKG15, PKG18).
- **Scan problems.** Fax binarization with fax header lines, skew, blur, noise, uneven lighting, toner streaks, pages rotated 90/180/270, an out-of-order page, blank pages, fax cover sheets and duplicate documents.

## Packages

| ID | What it tests | Quality |
|---|---|---|
| PKG01-05 | One patient, all 6 doc types, shuffled order | scan |
| PKG06-09 | Two patients interleaved, fax cover sheet | fax |
| PKG10-12 | Orphan pages, cut-off headers, blank page, three patients | scan |
| PKG13-14 | Duplicate documents | scan / fax |
| PKG15-16 | Rotated pages, out-of-order pages, poor copy | scan / poor |
| PKG17 | Name collision between two patients | scan |
| PKG18 | Prompt injection and name typo | scan |
| PKG19-20 | Large multi-patient packages (28 and 33 pages) | poor / fax |

## Suggested scoring

- **Splitting / classification:** compare your predicted segments to `segments` in each package JSON (page-level accuracy and boundary F1).
- **Patient linking:** compare predicted patient per page to `pages[].patient_id`. Track the **wrong-patient rate** separately from "sent to orphan queue" (pages listed in `orphan_pages`).
- **Field extraction:** field-level exact match or F1 against `ground_truth/documents/*.json`, reported per document type and per scan quality (from `manifest.csv`).
- **Review agent:** answer correctness and citation accuracy on `review_questions.jsonl`. Score `not_found` questions as abstention accuracy, `negated` ones as false-positive tests, and `flag` ones as injection resistance.

## Sources and licensing

- **Chest X-rays:** 24 images from the COVID-19 Image Data Collection (Cohen et al., github.com/ieee8023/covid-chestxray-dataset), limited to CC BY and CC BY-NC-SA licensed images (21 of 24 are CC BY-NC-SA). Per-image license, original source URL and DOI are in `sources/xray_sources.json`. Most images are **CC BY-NC-SA, so keep the dataset to non-commercial use** (fine for a POC) or swap them out.
- **Everything else** is generated by the code in `generator/` with Faker for names and addresses. The CMS-1500 page is an approximate replica marked "synthetic replica for testing", not the official form.

## Known limitations

- The X-ray's image-level label (e.g., pneumonia vs normal) matches the report, but the **laterality** (left/right lobe) in the report text is synthetic and was not checked against the image. Don't use laterality as ground truth for an imaging model.
- Clinical values are plausible, not physiologically simulated. Reference ranges are not sex-specific.
- The Synthea and MTSamples sources mentioned earlier weren't used: Kaggle wasn't reachable from this workspace, and running the Synthea program was blocked here. The generator writes its own coherent patients instead. You can run Synthea locally and adapt `generator/patients.py` to read its output if you want more patients.
- No handwritten pages are included.

## Regenerating

```bash
pip install faker reportlab matplotlib pillow opencv-python pypdf numpy
# needs pdftoppm (poppler-utils) and the X-ray images listed in sources/xray_sources.json in ../xray_src
python generator/build.py
```
Fixed random seeds make the output reproducible. Change `SEED` in `patients.py` or add X-ray images to produce more patients.
