"""Curated term lists for entity types the BioBERT checkpoints do not cover.

The default BioBERT NER checkpoints (BC5CDR / NCBI-disease / BC4CHEMD) recognise DISEASE and
CHEMICAL (drug) mentions only. Symptoms, procedures, tests, body parts and dosages are found
with these lists and regular expressions, and are always labelled extraction_method="lexicon"
or "regex". The disease/medication lists are used only when NLP_MODE=lexicon (offline dev/tests).
Extend these lists, or fine-tune BioBERT on a dataset with those labels, for wider coverage.
"""

SYMPTOMS = [
    "chest pain", "shortness of breath", "breathlessness", "dyspnoea", "dyspnea", "fever",
    "cough", "headache", "dizziness", "nausea", "vomiting", "fatigue", "palpitations",
    "abdominal pain", "back pain", "joint pain", "swelling", "edema", "oedema", "weight loss",
    "weight gain", "polyuria", "polydipsia", "blurred vision", "syncope", "diarrhoea",
    "diarrhea", "constipation", "sweating", "chills", "rash", "itching", "sore throat",
    "loss of appetite", "numbness", "tingling", "wheezing", "insomnia", "anxiety",
]

PROCEDURES = [
    "coronary angiography", "angiography", "angioplasty", "percutaneous coronary intervention",
    "pci", "coronary artery bypass grafting", "cabg", "stent placement", "stenting",
    "appendectomy", "appendicectomy", "cholecystectomy", "laparoscopic cholecystectomy",
    "hernia repair", "endoscopy", "colonoscopy", "bronchoscopy", "biopsy", "cataract surgery",
    "knee replacement", "hip replacement", "dialysis", "hemodialysis", "haemodialysis",
    "catheterization", "catheterisation", "intubation", "caesarean section", "c-section",
    "tonsillectomy", "thyroidectomy", "mastectomy", "hysterectomy", "fracture fixation",
    "physiotherapy", "suturing", "debridement", "laparotomy", "arthroscopy", "surgery",
]

TESTS = [
    "hba1c", "glycated haemoglobin", "glycated hemoglobin", "fasting blood sugar", "fbs",
    "postprandial blood sugar", "ppbs", "random blood sugar", "rbs", "blood glucose",
    "complete blood count", "cbc", "haemoglobin", "hemoglobin", "lipid profile",
    "ldl cholesterol", "ldl", "hdl", "triglycerides", "total cholesterol", "serum creatinine",
    "creatinine", "egfr", "blood urea", "urea", "liver function test", "lft",
    "kidney function test", "kft", "renal function test", "thyroid function test", "tsh",
    "troponin", "troponin i", "troponin t", "ecg", "electrocardiogram", "echocardiogram",
    "echocardiography", "2d echo", "chest x-ray", "x-ray", "ct scan", "mri", "ultrasound",
    "urine routine", "urinalysis", "esr", "crp", "c-reactive protein", "vitamin d",
    "vitamin b12", "serum sodium", "serum potassium", "platelet count", "inr",
    "blood culture", "stress test", "treadmill test", "spirometry",
]

BODY_PARTS = [
    "heart", "chest", "lung", "lungs", "kidney", "kidneys", "liver", "abdomen", "head",
    "brain", "knee", "hip", "spine", "throat", "eye", "eyes", "skin", "stomach",
    "colon", "thyroid", "pancreas", "gallbladder", "appendix", "artery", "arteries",
    "left anterior descending artery", "lad", "right coronary artery", "rca", "coronary artery",
    "left ventricle", "foot", "feet", "hand", "arm", "leg", "legs", "shoulder", "neck",
]

# --- Used only in NLP_MODE=lexicon -----------------------------------------------------
DISEASES = [
    "type 2 diabetes mellitus", "type 2 diabetes", "type 1 diabetes", "diabetes mellitus",
    "diabetes", "hypertension", "essential hypertension", "coronary artery disease",
    "myocardial infarction", "acute myocardial infarction", "nstemi", "stemi", "angina",
    "unstable angina", "heart failure", "atrial fibrillation", "asthma", "copd",
    "chronic obstructive pulmonary disease", "pneumonia", "tuberculosis", "hypothyroidism",
    "hyperthyroidism", "dyslipidemia", "dyslipidaemia", "hyperlipidemia", "obesity",
    "chronic kidney disease", "anemia", "anaemia", "stroke", "osteoarthritis",
    "rheumatoid arthritis", "migraine", "gastritis", "appendicitis", "cholelithiasis",
    "dengue", "malaria", "typhoid", "urinary tract infection", "major depressive disorder", "sepsis",
    "fracture", "covid-19", "influenza", "cancer", "carcinoma",
]

MEDICATIONS = [
    "metformin", "glimepiride", "gliclazide", "sitagliptin", "insulin", "insulin glargine",
    "amlodipine", "telmisartan", "losartan", "ramipril", "enalapril", "metoprolol",
    "bisoprolol", "atenolol", "atorvastatin", "rosuvastatin", "simvastatin", "aspirin",
    "clopidogrel", "ticagrelor", "heparin", "enoxaparin", "warfarin", "apixaban",
    "furosemide", "spironolactone", "hydrochlorothiazide", "nitroglycerin",
    "isosorbide mononitrate", "pantoprazole", "omeprazole", "ranitidine", "paracetamol",
    "acetaminophen", "ibuprofen", "diclofenac", "amoxicillin", "azithromycin",
    "ceftriaxone", "ciprofloxacin", "doxycycline", "levothyroxine", "salbutamol",
    "budesonide", "prednisolone", "ondansetron", "cetirizine", "vitamin d3",
]
