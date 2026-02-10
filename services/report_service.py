from services.ocr_service import extract_text_from_file, extract_patient_info, extract_cbc, NORMAL_RANGES, summary_text, clean_summary_for_audio
from services.summarizer_service import generate_summary
from services.audio_service import text_to_audio

# Optional medical tips for abnormal parameters
MEDICAL_TIPS = {
    "hemoglobin": "Maintain iron-rich diet and check for anemia causes.",
    "wbc": "Low WBC may indicate weak immunity; consult a doctor if persistent.",
    "mchc": "High MCHC could indicate spherocytosis; follow up with physician.",
    "neutrophils": "High neutrophils may indicate infection or inflammation.",
    "lymphocytes": "Low or high levels may indicate viral or bacterial infection.",
    "platelets": "Abnormal platelets count may affect clotting; consult doctor."
}

def generate_medical_tips(cbc_values):
    tips = []
    for param, val in cbc_values.items():
        if param in NORMAL_RANGES:
            low, high, unit = NORMAL_RANGES[param]
            x = val
            if param == "platelets" and x < 1000: x = x * 100000
            if x < low or x > high:
                tips.append(f"{param.title()}: {MEDICAL_TIPS.get(param,'Consult your doctor.')}")
    return "\n".join(tips) if tips else "All values are within normal ranges."

def process_report(file_path: str):
    """
    Process a medical report:
    1. OCR text extraction
    2. Patient info extraction
    3. CBC extraction
    4. Generate summary
    5. Generate audio
    6. Generate medical tips
    """
    # 1 Extract text
    text = extract_text_from_file(file_path)

    # 2 Extract patient details
    patient_info = extract_patient_info(text)

    # 3 Extract CBC parameters
    cbc_values = extract_cbc(text)

    # 4 Generate summary
    summary_lines = generate_summary(cbc_values)
    summary_status = summary_text(cbc_values)

    # 5 Generate medical tips
    tips = generate_medical_tips(cbc_values)

    # 6 Combine full report
    full_report_text = f"""
Patient Name: {patient_info['patient_name']}
Age: {patient_info['age']}
Gender: {patient_info['gender']}
Doctor: {patient_info['doctor']}

--- CBC Report ---
{summary_lines}

Overall Status: {summary_status}

--- Medical Tips ---
{tips}
    """.strip()

    # 7 Convert to audio
    audio_file = text_to_audio(full_report_text)

    return {
        "patient_info": patient_info,
        "cbc_values": cbc_values,
        "summary": summary_lines,
        "status": summary_status,
        "medical_tips": tips,
        "full_report_text": full_report_text,
        "audio_file": audio_file
    }
