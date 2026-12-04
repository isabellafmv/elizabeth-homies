> **Source:** [`00_README.pdf`](../00_README.pdf) · 2 page(s)
>
> Auto-converted from the PDF by `scripts/pdf_to_markdown.py` for easier reading and search.
> `<!-- page N -->` markers give the original page for citations. Figures and colour coding
> are not carried over. **If anything here disagrees with the PDF, the PDF wins.**

<!-- page 1 -->

# **GSK Data Pack – README**

**Case:** The Trusted Vaccine Navigator · GSK × START Hack League Zurich 2026 (4–6 December 2026)

Read this first. It explains what is in the data pack, how the files fit together, and the rules to keep in mind.

## **1. Context in three sentences**

From 1 January 2027, qualified pharmacists in Switzerland can give the vaccinations listed in Art. 12a KLV to people aged 16 and over at the cost of basic health insurance (OKP), without a medical order. Some cases still need a medical order, and each canton decides which vaccines its pharmacies may give. Your assistant has to help a pharmacy team find out, quickly and correctly, what a person needs, what the pharmacy may do in that canton, and when to refer to a doctor.

### **The 8 vaccines your solution must cover**

- Influenza

- COVID-19

- Tick-borne encephalitis (FSME / TBE)

- Herpes zoster (shingles)

- Diphtheria, tetanus, pertussis booster (± polio)

- Pneumococcal

- Meningococcal

- RSV

Other vaccines (MMR, hepatitis, HPV, travel vaccines…) appear in the booklets and are a bonus, not a requirement.

## **2. What is in the pack**

|**Folder / file**|**Content**|
|---|---|
|00_README|This document.|
|01_Official_documents/|Source documents (PDF): Swiss vaccination plan 2026, KLV Art. 12a<br>reference document valid from 01.01.2027, BAG commentary on the KLV<br>changes, pharmaSuisse overview of vaccines allowed in pharmacies per<br>canton (11.11.2026), BAG bulletin on RSV (2026).|
|02_Cantonal_table.xlsx|The 8 vaccines × 26 cantons: may a pharmacy give it, minimum age,<br>conditions and a source for every row.|
|03_Vaccination_booklets/|Photos of 5 fictional vaccination booklets (B1–B5) for Part B.|
|04_Sources_metadata.xlsx|One row per file and link: title, publisher, date, what it is used for, original<br>URL.|

## **3. How to use the files**

### **Official documents (01)**

These are the reference. The vaccination plan says who should get which vaccine; the KLV reference document says what basic insurance pays; the cantons say what a pharmacy may do. If anything in this pack, in a model's answer or in your own logic disagrees with them, the official document wins. File names and original URLs are listed in 04_Sources_metadata.xlsx.

### **Cantonal table (02_Cantonal_table.xlsx)**

- **Overview** : one line per canton, Y = allowed in pharmacies, N = not in the cantonal list, F = follow-up doses only.

<!-- page 2 -->

- **Rules** : the detail behind each cell (minimum age, conditions, source, link).

- **National_2027** : the federal rules from 01.01.2027, including the cases where a medical order is needed for OKP coverage.

- Freeze date: 2 December 2026. Where the cantonal text and pharmaSuisse differ, the cantonal text was used.

### **Vaccination booklets (03)**

- Each booklet is a set of photos of double pages (file name = booklet, patient, pages), e.g. B1_Meier_p3-4.jpg.

- Patients come from different cantons (ZH, NE, BE, VS, VD); two booklets are filled in French.

- Use 5 December 2026 as "today" when you work out what is due.

- Like real booklets, they are handwritten by different doctors and pharmacists, use brand names, and are not always complete or easy to read. Reading them correctly is part of the challenge.

- If an entry cannot be read with certainty, your assistant should say so rather than guess.

## **4. Rules**

- **Fictional data only.** All persons, practices, pharmacies and lot numbers in the booklets are invented. Do not upload real personal or health data to any tool.

- **No medical advice.** Your prototype supports the pharmacy team; the final decision stays with the pharmacist or doctor.

- **Cite your sources.** When your assistant gives a recommendation, it should be able to point to the official document behind it.

- **Keep the pack internal.** The files are for the hackathon only; do not share them outside your team.

## **5. Questions**

Ask the GSK mentors or the START team at the venue.
