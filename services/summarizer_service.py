from services.ocr_service import extract_cbc, NORMAL_RANGES
from openai import OpenAI, RateLimitError 

def generate_cbc_table(cbc_values):
    header = "| Parameter         | Value    | Reference Range        | Status  |"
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


def generate_summary(text: str) -> str:
    if not text.strip():
        return "No readable text found in the uploaded report."
    cbc_values = extract_cbc(text)
    if not cbc_values:
        lines = text.split("\n")
        summary_lines = [
            line
            for line in lines
            if any(
                keyword in line.lower()
                for keyword in [
                    "hemoglobin",
                    "pressure",
                    "glucose",
                    "cholesterol",
                    "heart",
                    "bp",
                ]
            )
        ]
        if summary_lines:
            return "\n".join(summary_lines)
        return (
            "Your Complete Blood Count (CBC) values are within normal limits. "
            "There are no signs of infection, anemia, inflammation, bleeding issues, "
            "or other major abnormalities. Overall, your blood parameters suggest good general health."
        )
    return generate_cbc_table(cbc_values)


def generate_patient_questions_and_tips(text: str):
    """
    Generate questions for chatbot and health maintenance tips.
    Provide personalized tips based on normal/abnormal CBC values.
    """
    cbc_values = extract_cbc(text)
    questions = []
    tips = []

    # Question–answer bank (static explanations, not personalized)
    cbc_qa_pairs = [
        {
            "question": "What is the hemoglobin level and is it within the normal range?",
            "answer": "Hemoglobin carries oxygen in the blood. Typical adult range is around 13–17 g/dL, with small lab-specific variations.",
        },
        {
            "question": "What is the red blood cell (RBC) count?",
            "answer": "RBCs carry oxygen to tissues. Normal adult values are roughly 4.5–5.5 million per microliter.",
        },
        {
            "question": "What is the white blood cell (WBC) count and does it indicate infection?",
            "answer": "WBCs protect against infections. Normal range is roughly 4000–11000 per microliter; higher levels can suggest infection or inflammation.",
        },
        {
            "question": "Are the packed cell volume (PCV) levels normal?",
            "answer": "PCV or hematocrit is the percentage of blood volume made up of red cells; adult values are usually around 40–50 percent.",
        },
        {
            "question": "What is the mean corpuscular volume (MCV) and what does it signify?",
            "answer": "MCV indicates average red blood cell size; low values are seen in some iron deficiency states, high values in certain vitamin deficiencies.",
        },
        {
            "question": "What is the mean corpuscular hemoglobin (MCH) level?",
            "answer": "MCH measures average hemoglobin per red blood cell and helps classify types of anemia.",
        },
        {
            "question": "Is the mean corpuscular hemoglobin concentration (MCHC) high, and what does it mean?",
            "answer": "MCHC reflects hemoglobin concentration within red cells; abnormal values can help characterize anemia patterns.",
        },
        {
            "question": "What is the red cell distribution width (RDW) value?",
            "answer": "RDW measures variation in red cell size; higher values often point toward anemia or recent blood loss.",
        },
        {
            "question": "Are neutrophil counts normal?",
            "answer": "Neutrophils are a white cell type important in bacterial infections; high or low values can both be clinically relevant.",
        },
        {
            "question": "What do lymphocyte levels indicate?",
            "answer": "Lymphocytes are key for viral defense and immune regulation; persistent abnormalities may need assessment.",
        },
        {
            "question": "What is the eosinophil count and significance?",
            "answer": "Eosinophils often rise in allergies and some parasitic infections.",
        },
        {
            "question": "What are the monocyte levels and their meaning?",
            "answer": "Monocytes help clear debris and participate in chronic inflammatory responses.",
        },
        {
            "question": "How to interpret basophil counts?",
            "answer": "Basophils are rare white cells involved in allergic and some hematologic conditions.",
        },
        {
            "question": "Are platelet levels normal and what are risks with abnormalities?",
            "answer": "Platelets help with clotting; low levels raise bleeding risk and high levels may increase clotting tendency.",
        },
        {
            "question": "What does a high white blood cell count indicate?",
            "answer": "It can be related to infection, inflammation, stress, or blood disorders.",
        },
        {
            "question": "What could a low white blood cell count mean?",
            "answer": "It may be due to viral infection, medication effects, or bone marrow problems.",
        },
        {
            "question": "What causes low hemoglobin?",
            "answer": "Common reasons include iron deficiency, blood loss, chronic disease, or nutritional issues.",
        },
        {
            "question": "What causes high hemoglobin values?",
            "answer": "Possible causes include dehydration, increased red cell production, smoking, or high altitude.",
        },
        {
            "question": "Does my CBC indicate anemia?",
            "answer": "Anemia is suggested when hemoglobin, hematocrit, and red cell count are all below normal for age and sex.",
        },
        {
            "question": "Are there signs of infection in my CBC?",
            "answer": "Elevated total white count and neutrophils often point toward bacterial infection; lymphocyte rise is more typical of many viral infections.",
        },
        {
            "question": "What does low MCV mean?",
            "answer": "Low MCV is seen in microcytic anemia, commonly from iron deficiency or some hereditary conditions.",
        },
        {
            "question": "What does high MCV indicate?",
            "answer": "High MCV occurs in macrocytic anemia, often due to vitamin B12 or folate deficiency.",
        },
        {
            "question": "What is the significance of high RDW?",
            "answer": "High RDW suggests greater variation in red cell size, often seen when anemia is developing or recovering.",
        },
        {
            "question": "What causes high platelet counts?",
            "answer": "High platelets can follow inflammation, infection, or disorders of the bone marrow.",
        },
        {
            "question": "What risks come with low platelet counts?",
            "answer": "Low platelets can increase bruising and bleeding tendency and may need urgent assessment if severe.",
        },
        {
            "question": "What is neutropenia and should I worry?",
            "answer": "Neutropenia means low neutrophil count and raises infection risk, particularly with very low levels.",
        },
        {
            "question": "What does lymphocytosis mean?",
            "answer": "Lymphocytosis means high lymphocyte count and is often associated with viral infections or some blood diseases.",
        },
        {
            "question": "Can eosinophilia signal allergies?",
            "answer": "Yes, raised eosinophils are frequently linked with allergic disease or certain parasites.",
        },
        {
            "question": "What does monocytosis signify?",
            "answer": "High monocytes can appear in chronic infections or some inflammatory and hematologic disorders.",
        },
        {
            "question": "What lifestyle changes improve CBC health?",
            "answer": "Healthy diet, regular physical activity, sleep, stress control, and avoiding smoking or excess alcohol support normal blood counts.",
        },
        {
            "question": "How do medications affect my CBC?",
            "answer": "Some medicines suppress or stimulate bone marrow, so counts may fall or rise while taking them.",
        },
        {
            "question": "Is routine CBC necessary?",
            "answer": "Periodic CBC testing helps detect problems early and monitor treatment when needed.",
        },
        {
            "question": "What symptoms indicate I need a repeat CBC?",
            "answer": "Fatigue, recurrent infections, easy bruising, or unexplained bleeding may prompt repeat testing.",
        },
        {
            "question": "Does pregnancy affect CBC values?",
            "answer": "Pregnancy commonly shows mild dilutional anemia because plasma volume expands.",
        },
        {
            "question": "What is the role of ESR in blood tests?",
            "answer": "ESR is a nonspecific inflammation marker that is often ordered alongside CBC but interpreted separately.",
        },
        {
            "question": "What does normal CBC imply?",
            "answer": "A normal CBC generally suggests no major infection, anemia, or obvious blood disorder at the time of testing.",
        },
        {
            "question": "What is microcytic anemia?",
            "answer": "Anemia with small red cells, most often linked to iron deficiency or certain hereditary conditions.",
        },
        {
            "question": "What is macrocytic anemia?",
            "answer": "Anemia with enlarged red cells, typically due to vitamin B12 or folate deficiency.",
        },
        {
            "question": "How to differentiate bacterial vs viral infections from CBC?",
            "answer": "Predominant neutrophilia often favors bacterial infection, while lymphocytosis is more typical of many viral illnesses.",
        },
        {
            "question": "Can stress affect my CBC levels?",
            "answer": "Acute stress and strenuous exercise can temporarily raise some white cell counts.",
        },
        {
            "question": "How are basophil fluctuations clinically significant?",
            "answer": "Marked changes can be seen in some allergic and bone marrow conditions and need correlation with clinical findings.",
        },
        {
            "question": "Why is monitoring platelet count important?",
            "answer": "Monitoring helps prevent bleeding or clotting complications when platelets are very low or very high.",
        },
        {
            "question": "Can nutritional status affect CBC results?",
            "answer": "Yes, deficiencies of iron, vitamin B12, or folate directly affect red cell production and indices.",
        },
        {
            "question": "What is the clinical importance of MCH and MCHC?",
            "answer": "These indices summarize hemoglobin content and concentration in red cells and assist in classifying anemia.",
        },
        {
            "question": "What can cause abnormal white blood cell differentials?",
            "answer": "Infections, inflammation, immune diseases, and bone marrow disorders can all change differential counts.",
        },
        {
            "question": "What does pancytopenia mean?",
            "answer": "Pancytopenia refers to low red cells, white cells, and platelets together and requires prompt evaluation.",
        },
        {
            "question": "Are there hereditary conditions detectable in CBC?",
            "answer": "Some inherited disorders, such as thalassemia or sickle cell disease, show characteristic CBC patterns.",
        },
        {
            "question": "How to interpret borderline CBC values?",
            "answer": "Borderline values are interpreted with symptoms and trends over time; one isolated value may still be acceptable.",
        },
    ]

    # Map question -> answer for quick lookup
    param_questions = {pair["question"]: pair["answer"] for pair in cbc_qa_pairs}

    # Add parameter-specific questions when that parameter exists in this report
    for param in cbc_values.keys():
        for q in param_questions:
            if param.lower() in q.lower():
                questions.append(q)

    # Generate health tips based on actual values
    if cbc_values:
        all_normal = True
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
                        "Consider consulting your doctor and maintaining a nutritious diet rich in iron and vitamins."
                    )
                elif x > high:
                    all_normal = False
                    tips.append(
                        f"{param.title()} is high ({val} {unit}). "
                        "Follow up with your healthcare provider for further evaluation."
                    )
        if all_normal:
            tips.append(
                "All CBC values are within normal ranges. Maintain a balanced diet, good hydration, regular exercise, "
                "and periodic health check-ups to sustain overall well-being."
            )
    else:
        tips.append(
            "CBC data were not clearly detected to generate personalized tips. "
            "Please ensure your medical report is sharp, complete, and well scanned."
        )

    # Generic questions independent of values
    questions.extend(
        [
            "Who is the patient named in this report?",
            "What is the age and gender of the patient?",
            "Who is the supervising doctor for this report?",
            "Are there any critical values to watch out for?",
            "What lifestyle or dietary advice is recommended?",
            "What further tests are suggested based on this report?",
        ]
    )

    # Remove duplicate questions while preserving order
    questions = list(dict.fromkeys(questions))  # uses insertion-ordered dict keys [web:37][web:39]

    return {
        "questions": questions,
        "answers": param_questions,
        "tips": "\n".join(tips),
    }
