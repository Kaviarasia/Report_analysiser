import os
import re
import shutil
import tempfile
from io import BytesIO

from fastapi import FastAPI, File, UploadFile, Request
from fastapi.responses import JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware

from PIL import Image
import pytesseract
import pyttsx3

from pdf2image import convert_from_path, convert_from_bytes
try:
    from docx import Document
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False

# ---------- TESSERACT CONFIG ----------
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

# Optional: Poppler path for Windows (set this if pdf2image cannot find poppler)
POPPLER_PATH = r"C:\Users\User\Downloads\Release-24.02.0-0\poppler-24.02.0\Library\bin"  

# ---------- CBC NORMAL RANGES ----------
NORMAL_RANGES = {
    "hemoglobin": (13.0, 17.0, "g/dL"),
    "rbc": (4.5, 5.5, "million/cumm"),
    "wbc": (4000, 11000, "/cumm"),
    "pcv": (40, 50, "%"),
    "mcv": (83, 101, "fL"),
    "mch": (27, 32, "pg"),
    "mchc": (32.5, 34.5, "g/dL"),
    "rdw": (11.6, 14.0, "%"),
    "neutrophils": (50, 62, "%"),
    "lymphocytes": (20, 40, "%"),
    "eosinophils": (0, 6, "%"),
    "monocytes": (0, 10, "%"),
    "basophils": (0, 2, "%"),
    "platelets": (150000, 410000, "/cumm"),
}

# ---------- FASTAPI APP ----------
app = FastAPI(title="Medical Report Processor")

origins = ["http://localhost:3000", "http://127.0.0.1:3000"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- OCR HELPERS ----------

def _image_to_text(img: Image.Image) -> str:
    try:
        img = img.convert("L")
    except Exception:
        pass
    return pytesseract.image_to_string(img)

def extract_text_from_pdf(file_path: str) -> str:
    """Convert each PDF page to image and OCR with Tesseract."""
    try:
        pages = convert_from_path(
            file_path,
            dpi=300,
            poppler_path=POPPLER_PATH if POPPLER_PATH else None,
        )
    except Exception:
        return ""
    texts = [_image_to_text(page) for page in pages]
    return "\n".join(texts)

def ocr_from_file(file_path: str) -> str:
    ext = os.path.splitext(file_path)[1].lower()
    try:
        if ext == ".pdf":
            return extract_text_from_pdf(file_path)
        elif ext in [".jpg", ".jpeg", ".png"]:
            return _image_to_text(Image.open(file_path))
        elif ext == ".docx" and DOCX_AVAILABLE:
            doc = Document(file_path)
            paras = "\n".join(p.text for p in doc.paragraphs)
            tables = []
            for table in doc.tables:
                for row in table.rows:
                    tables.append("\t".join(cell.text for cell in row.cells))
            return paras + "\n" + "\n".join(tables)
        else:
            return "Unsupported file format."
    except Exception as e:
        return f"OCR error: {str(e)}"

def ocr_from_bytes(file_bytes: bytes, filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    try:
        if ext == ".pdf":
            pages = convert_from_bytes(
                file_bytes,
                dpi=300,
                poppler_path=POPPLER_PATH if POPPLER_PATH else None,
            )
            texts = [_image_to_text(page) for page in pages]
            return "\n".join(texts)
        else:
            img = Image.open(BytesIO(file_bytes))
            return _image_to_text(img)
    except Exception as e:
        return f"OCR error: {str(e)}"

# ---------- HEADER / HOSPITAL INFO ----------

HOSPITAL_RE = re.compile(
    r"(?:hospital|clinic|centre|center|laboratory|lab name|client name)\s*[:\-]?\s*(?P<hosp>.+)",
    re.IGNORECASE,
)

def extract_header_info(text: str) -> dict:
    lines = text.splitlines()
    hospital = None

    for line in lines[:20]:
        m = HOSPITAL_RE.search(line)
        if m:
            hospital = m.group("hosp").strip()
            break

    if not hospital:
        for line in lines[:10]:
            clean = line.strip()
            if len(clean) > 5 and clean.isupper():
                hospital = clean
                break

    return {"hospital": hospital or "Not Found"}

# ---------- PATIENT + DOCTOR INFO ----------

# Patient line: stop name before Age / | / Gender if OCR is noisy
PATIENT_LINE_RE = re.compile(
    r"patient\s*name[:\-]?\s*(?P<name>.+?)\s+age[:\-]?\s*(?P<age>\d{1,3})"
    r".{0,20}?(?:sex|gender)[:\-]?\s*(?P<gender>[A-Za-z]+)",
    re.IGNORECASE | re.DOTALL,
)

def extract_patient_info(text: str) -> dict:
    m = PATIENT_LINE_RE.search(text)
    if m:
        raw_name = m.group("name").strip()
        # extra safety: cut at common separators / keywords
        for stop in [" age:", " age ", " gender", " sex", "|"]:
            idx = raw_name.lower().find(stop)
            if idx != -1:
                raw_name = raw_name[:idx].strip()
        name = raw_name
        age = m.group("age").strip()
        gender_raw = m.group("gender").strip().lower()
        gender = (
            "Male"
            if gender_raw.startswith("m")
            else "Female"
            if gender_raw.startswith("f")
            else gender_raw.title()
        )
    else:
        name_m = re.search(
            r"(?:patient name|name|patient)[:\-]?\s*([A-Za-z .'-]{2,50})",
            text,
            re.IGNORECASE,
        )
        age_m = re.search(r"age[:\-]?\s*([0-9]{1,3})", text, re.IGNORECASE)
        gender_m = re.search(r"(male|female|\bm\b|\bf\b)", text, re.IGNORECASE)
        name = name_m.group(1).strip() if name_m else "Not Found"
        age = age_m.group(1) if age_m else "Not Found"
        gender = (
            "Male"
            if gender_m and gender_m.group(1).lower().startswith("m")
            else "Female"
            if gender_m and gender_m.group(1).lower().startswith("f")
            else "Not Found"
        )

    # primary doctor will be chosen from extract_doctors; keep placeholder here
    primary_doctor = "Not Found"

    return {
        "patient_name": name,
        "age": age,
        "gender": gender,
        "doctor": primary_doctor,
    }

DOCTOR_RE = re.compile(
    r"(Dr\.?\s*[A-Z][A-Za-z .'-]+?)\s{2,}([A-Za-z. ]*?(?:Pathology|Path|MD|M\.D\.|DM|D\.M\.))",
    re.IGNORECASE,
)

def extract_doctors(text: str):
    matches = DOCTOR_RE.findall(text)
    return [
        {"name": name.strip(), "designation": qual.strip()}
        for name, qual in matches
    ]


# ---------- CBC + SUMMARY / TIPS ----------

def extract_cbc(text: str) -> dict:
    t = text.lower()
    results = {}
    keywords = {
        "hemoglobin": ["hemoglobin", "hb"],
        "rbc": ["rbc"],
        "wbc": ["wbc"],
        "pcv": ["pcv", "hct"],
        "mcv": ["mcv"],
        "mch": ["mch"],
        "mchc": ["mchc"],
        "rdw": ["rdw"],
        "neutrophils": ["neutrophils"],
        "lymphocytes": ["lymphocytes"],
        "eosinophils": ["eosinophils"],
        "monocytes": ["monocytes"],
        "basophils": ["basophils"],
        "platelets": ["platelets", "plt"],
    }
    for key, words in keywords.items():
        regex = rf"(?:{'|'.join(words)})\D*([0-9]+(?:\.[0-9]+)?)"
        m = re.search(regex, t)
        if m:
            results[key] = float(m.group(1))
    return results

def generate_cbc_table(cbc_values: dict) -> str:
    header = "| Parameter   | Value    | Reference Range        | Status  |"
    separator = "|-------------|----------|------------------------|---------|"
    lines = [header, separator]
    for param, val in cbc_values.items():
        if param not in NORMAL_RANGES:
            range_str = "-"
            status = "Detected"
            unit = ""
        else:
            low, high, unit = NORMAL_RANGES[param]
            x = val
            if param == "platelets" and x < 1000:
                x = x * 100000
            status = "Normal"
            if x < low:
                status = "Low"
            elif x > high:
                status = "High"
            range_str = f"{low} - {high} {unit}"
        param_str = param.title().ljust(11)
        val_str = str(val).ljust(8)
        range_str = range_str.ljust(22)
        status_str = status.ljust(7)
        lines.append(f"| {param_str} | {val_str} | {range_str} | {status_str} |")
    return "\n".join(lines)

def summary_text(values: dict) -> str:
    issues = []
    for param, val in values.items():
        if param not in NORMAL_RANGES:
            continue
        low, high, unit = NORMAL_RANGES[param]
        x = val
        if param == "platelets" and x < 1000:
            x = x * 100000
        if x < low:
            issues.append(f"{param} low ({val})")
        if x > high:
            issues.append(f"{param} high ({val})")
    return " | ".join(issues) if issues else "All values normal"

def generate_personalized_tips(
    patient_info: dict, cbc_values: dict, report_text: str
) -> str:
    name = patient_info.get("patient_name", "").strip()
    if not name or "xxx" in name.lower():
        name_mention = "The patient"
    else:
        name_mention = name

    all_normal = True
    tips = []
    for param, val in cbc_values.items():
        if param in NORMAL_RANGES:
            low, high, unit = NORMAL_RANGES[param]
            x = val
            if param == "platelets" and x < 1000:
                x = x * 100000
            if x < low:
                all_normal = False
                tips.append(
                    f"{param.title()} is low ({val} {unit}). "
                    "Please consult your doctor for evaluation and consider a diet rich in iron and vitamins."
                )
            elif x > high:
                all_normal = False
                tips.append(
                    f"{param.title()} is high ({val} {unit}). "
                    "Follow up with your healthcare provider."
                )
    if all_normal:
        tips.append(
            f"{name_mention}, your report values are within normal ranges.\n"
            "Maintain good health by following these tips:\n"
            "- Balanced, nutritious diet with plenty of fruits and vegetables.\n"
            "- Regular exercise and adequate hydration.\n"
            "- Adequate sleep and stress management.\n"
            "- Avoid smoking and excessive alcohol.\n"
            "- Regular health checkups.\n"
            "Follow your doctor's advice for continued well-being."
        )
    elif not tips:
        tips.append(
            f"{name_mention}, please consult your healthcare provider regarding your report."
        )
    return "\n".join(tips)

def clean_summary_for_audio(text: str, patient: dict) -> str:
    return f"{patient.get('patient_name', 'Patient')}'s report: {text}"

def text_to_speech_bytes(text: str):
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        path = tmp.name
    engine = pyttsx3.init()
    engine.setProperty("rate", 165)
    engine.save_to_file(text, path)
    engine.runAndWait()
    engine.stop()
    buf = BytesIO()
    with open(path, "rb") as f:
        buf.write(f.read())
    buf.seek(0)
    try:
        os.remove(path)
    except Exception:
        pass
    return buf

# ---------- API ENDPOINTS ----------

@app.post("/upload/")
async def upload_report(file: UploadFile = File(...)):
    try:
        upload_dir = "uploads"
        os.makedirs(upload_dir, exist_ok=True)
        file_path = os.path.join(upload_dir, file.filename)
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        try:
            extracted_text = ocr_from_file(file_path)
        except Exception:
            await file.seek(0)
            extracted_text = ocr_from_bytes(await file.read(), file.filename)

        header = extract_header_info(extracted_text)
        patient = extract_patient_info(extracted_text)
        values = extract_cbc(extracted_text)
        doctors_all = extract_doctors(extracted_text)

        summary_text_val = generate_cbc_table(values)
        interp = summary_text(values)
        tips = generate_personalized_tips(patient, values, extracted_text)

        final_summary = (
            f"Hospital / Lab: {header.get('hospital')}\n"
            f"Patient Name: {patient.get('patient_name')}\n"
            f"Age: {patient.get('age')} | Gender: {patient.get('gender')}\n"
            f"Doctor: {patient.get('doctor')}\n\n"
            f"{summary_text_val}\n\n"
            f"Interpretation Analysis:\n{interp}\n\n"
            f"Medical Tips:\n{tips}"
        )

        audio_text = clean_summary_for_audio(final_summary, patient)
        audio_buf = text_to_speech_bytes(audio_text)
        audio_file_path = os.path.join(upload_dir, f"{file.filename}_summary.wav")
        with open(audio_file_path, "wb") as f:
            f.write(audio_buf.read())

        return JSONResponse(
            {
                "summary_text": final_summary,
                "audio_file": f"/download_audio/{os.path.basename(audio_file_path)}",
                "extracted_text": extracted_text[:10000],
                "doctors": doctors_all,
                "hospital": header.get("hospital"),
            }
        )

    except Exception as e:
        import traceback
        traceback.print_exc()
        return JSONResponse({"error": str(e)}, status_code=500)


@app.get("/download_audio/{filename}")
async def download_audio(filename: str):
    file_path = os.path.join("uploads", filename)
    if not os.path.exists(file_path):
        return JSONResponse({"error": "File not found"}, status_code=404)
    return FileResponse(file_path, media_type="audio/wav", filename=filename)

def answer_question(context: str, question: str) -> str:
    question = question.lower()
    values = extract_cbc(context)

    statuses = {}
    suggestions = {
        "hemoglobin": "Maintain iron-rich diet and check for anemia causes.",
        "rbc": "Ensure proper hydration and consult your doctor if abnormal.",
        "wbc": "Low WBC may indicate weak immunity; consult a doctor if persistent.",
        "pcv": "Abnormal PCV may affect oxygen delivery; follow up is recommended.",
        "mcv": "Abnormal MCV can signal anemia types; see your physician for advice.",
        "mch": "Consult your doctor for abnormal MCH values.",
        "mchc": "High MCHC could indicate spherocytosis; follow up with physician.",
        "rdw": "High RDW may indicate nutrient deficiency or anemia.",
        "neutrophils": "High neutrophils may indicate infection or inflammation.",
        "lymphocytes": "Abnormal lymphocyte levels may indicate infection.",
        "eosinophils": "High eosinophils may correspond to allergy or infection.",
        "monocytes": "Abnormal monocyte levels may reflect immune response.",
        "basophils": "See your doctor for any changes in basophils count.",
        "platelets": "Abnormal platelet counts affect clotting; consult doctor.",
    }

    for param, val in values.items():
        if param not in NORMAL_RANGES:
            statuses[param] = ("Detected", "Consult your doctor.")
            continue
        low, high, unit = NORMAL_RANGES[param]
        x = val
        if param == "platelets" and x < 1000:
            x = x * 100000
        if x < low:
            statuses[param] = ("Low", suggestions.get(param, "Consult your doctor."))
        elif x > high:
            statuses[param] = ("High", suggestions.get(param, "Consult your doctor."))
        else:
            statuses[param] = ("Normal", "No specific advice needed.")

    param_keywords = {
        "hemoglobin": ["hemoglobin", "hb"],
        "rbc": ["rbc", "red blood"],
        "wbc": ["wbc", "white blood"],
        "pcv": ["pcv", "packed cell volume", "hct"],
        "mcv": ["mcv"],
        "mch": ["mch"],
        "mchc": ["mchc"],
        "rdw": ["rdw"],
        "neutrophils": ["neutrophils"],
        "lymphocytes": ["lymphocytes"],
        "eosinophils": ["eosinophils"],
        "monocytes": ["monocytes"],
        "basophils": ["basophils"],
        "platelets": ["platelets", "plt"],
    }

    asked_param = None
    for param, keys in param_keywords.items():
        if any(k in question for k in keys):
            asked_param = param
            break

    if asked_param and asked_param in values:
        val = values[asked_param]
        status, advice = statuses.get(asked_param, ("Unknown", "Consult your doctor."))
        low, high, unit = NORMAL_RANGES.get(asked_param, ("-", "-", ""))
        return (
            f"{asked_param.title()} level is {val} {unit}, which is considered {status}. "
            f"(Reference range: {low}-{high} {unit}). Suggestion: {advice}"
        )
    elif any(k in question for keys in param_keywords.values() for k in keys):
        return "The requested parameter is not detected in your report."
    elif "patient" in question or "name" in question:
        patient = extract_patient_info(context)
        return (
            f"Patient Name: {patient.get('patient_name', 'Not Found')}, "
            f"Age: {patient.get('age', 'Not Found')}, "
            f"Gender: {patient.get('gender', 'Not Found')}, "
            f"Doctor: {patient.get('doctor', 'Not Found')}"
        )
    else:
        return "Sorry, I couldn’t find the answer to your question in the report."

@app.post("/ask/")
async def ask(request: Request):
    data = await request.json()
    question = data.get("question", "")
    context = data.get("report_text", "")
    if not context:
        return JSONResponse({"answer": "No report uploaded yet."})
    if not question:
        return JSONResponse({"answer": "Please ask a question."})
    answer = answer_question(context, question)
    return JSONResponse({"answer": answer})

@app.get("/")
async def root():
    return {"message": "Medical Report Processor API running."}
