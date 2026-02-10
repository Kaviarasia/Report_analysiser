import os
import shutil
import requests
from collections import defaultdict
from datetime import datetime, timedelta
from typing import List
from openai import OpenAI, RateLimitError
from services.vector_service import store_to_vector, query_vector

from fastapi import (
    FastAPI,
    File,
    UploadFile,
    Request,
    Form,
    Body,
    Depends,
    HTTPException,
    status,
)
from fastapi.responses import JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from dotenv import load_dotenv

from services.ocr_service import (
    ocr_from_file,
    ocr_from_bytes,
    extract_patient_info,
    extract_cbc,
    summary_text,
    clean_summary_for_audio,
    text_to_speech_bytes,
    NORMAL_RANGES,
    answer_question,
    extract_doctors,
)
from services.summarizer_service import generate_summary

from langchain_text_splitters import CharacterTextSplitter
from langchain_community.document_loaders import TextLoader
from langchain_community.vectorstores import FAISS
from langchain_community.embeddings import OpenAIEmbeddings
from langchain_openai import ChatOpenAI



from auth import (
    Token,
    User,
    create_access_token,
    get_current_user,
    register_user,
    validate_user,
    update_last_login,
    ACCESS_TOKEN_EXPIRE_MINUTES,
)


# ---------- ENVIRONMENT ----------
load_dotenv()
app = FastAPI(title="Medical Report Processor")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- CONSTANTS ----------
MEDICAL_TIPS = {
    "hemoglobin": "Maintain iron-rich diet and check for anemia causes.",
    "wbc": "Low WBC may indicate weak immunity; consult a doctor if persistent.",
    "mchc": "High MCHC could indicate spherocytosis; follow up with physician.",
    "neutrophils": "High neutrophils may indicate infection or inflammation.",
    "lymphocytes": "Low or high levels may indicate viral or bacterial infection.",
    "platelets": "Abnormal platelets count may affect clotting; consult doctor.",
}
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CHAT_HISTORY = defaultdict(list)
DB_PATH = os.path.join(BASE_DIR, "vector_store")
OPENAI_KEY = os.getenv("OPENAI_API_KEY", "")


# ⭐ OpenAI client for general fallback
openai_client = OpenAI(api_key=OPENAI_KEY)


# ---------- RAG FUNCTIONS ----------
def store_to_vector(file_path: str):
    """Append document(s) to existing FAISS index or create new one."""
    try:
        if not OPENAI_KEY:
            print("Cannot index: OPENAI_API_KEY is missing")
            return False

        loader = TextLoader(file_path, encoding="utf-8")
        documents = loader.load()
        splitter = CharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
        docs = splitter.split_documents(documents)
        embeddings = OpenAIEmbeddings(openai_api_key=OPENAI_KEY)

        os.makedirs(DB_PATH, exist_ok=True)
        index_file = os.path.join(DB_PATH, "index.faiss")

        if os.path.exists(index_file):
            print("🔄 Loading existing FAISS index and adding new docs...")
            vectorstore = FAISS.load_local(
                DB_PATH, embeddings, allow_dangerous_deserialization=True
            )
            vectorstore.add_documents(docs)
        else:
            print(" Creating new FAISS index...")
            vectorstore = FAISS.from_documents(docs, embeddings)

        vectorstore.save_local(DB_PATH)
        print(f"Indexed {os.path.basename(file_path)} to RAG")
        return True
    except Exception as e:
        print(f" RAG indexing failed: {e}")
        return False

def query_vector(query: str, mode: str = "default"):
    """Query FAISS RAG store with OpenAI LLM"""
    try:
        if not OPENAI_KEY:
            print("❌ OPENAI_API_KEY missing")
            return None

        index_file = os.path.join(DB_PATH, "index.faiss")
        if not os.path.exists(index_file):
            print("❌ No RAG index found")
            return None

        embeddings = OpenAIEmbeddings(openai_api_key=OPENAI_KEY)
        vectorstore = FAISS.load_local(
            DB_PATH, embeddings, allow_dangerous_deserialization=True
        )
        retriever = vectorstore.as_retriever(search_kwargs={"k": 4})

        docs = retriever.get_relevant_documents(query)
        context = "\n\n".join(d.page_content for d in docs)

        if not context.strip():
            return None

        prefix = ""
        mode_l = mode.lower()
        if mode_l.startswith("deep"):
            prefix = "Give a detailed medical explanation with reasoning. "
        elif mode_l.startswith("study"):
            prefix = "Explain in simple educational language. "

        llm = ChatOpenAI(
            openai_api_key=OPENAI_KEY,
            model="gpt-4o-mini",
            temperature=0.3,
        )

        prompt = f"""
You are a medical knowledge assistant.

Context from medical documents:
{context}

Question: {query}

{prefix}
Answer safely. Add: "This is for educational purposes, not a diagnosis."
"""

        resp = llm.invoke(prompt)
        return resp.content.strip()

    except Exception as e:
        print(f"❌ RAG query failed: {e}")
        return None


# ---------- HELPERS ----------
async def general_medical_llm(question: str) -> str:
    prompt = (
        "You are a medical information assistant. "
        "Provide general educational information only, not diagnosis. "
        "Use simple language in 4–6 sentences.\n\n"
        f"Question: {question}\nAnswer:"
    )
    try:
        resp = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=300,
        )
        return resp.choices[0].message.content.strip()  
    except RateLimitError:
        return (
            "General medical information cannot be retrieved right now because "
            "the AI service quota has been exceeded. Please consult your doctor."
        )


def translate_text(text, target_lang):
    api_key = os.getenv("GOOGLE_TRANSLATE_API_KEY")
    if not api_key or not target_lang or target_lang in ["en", "english"]:
        return text
    url = "https://translation.googleapis.com/language/translate/v2"
    payload = {"q": text, "target": target_lang, "key": api_key}
    try:
        resp = requests.post(url, data=payload)
        resp.raise_for_status()
        return resp.json()["data"]["translations"][0]["translatedText"]
    except Exception:
        return text


def build_final_summary(extracted_text: str, patient: dict, lang: str):
    """Shared summary builder for single / multi upload."""
    cbc_values = extract_cbc(extracted_text)
    summary_text_val = generate_summary(extracted_text)
    interp = summary_text(cbc_values)
    tips = generate_medical_tips(cbc_values)

    doctors_all = extract_doctors(extracted_text)
    if doctors_all:
        patient["doctor"] = doctors_all[0]["name"]

    final_summary = (
        f"Patient Name: {patient.get('patient_name')}\n"
        f"Age: {patient.get('age')} | Gender: {patient.get('gender')}\n"
        f"Doctor: {patient.get('doctor')}\n\n"
        f"{summary_text_val}\n\n"
        f"Interpretation:\n{interp}\n\n"
        f"Medical Tips:\n{tips}"
    )

    summary_translated = translate_text(final_summary, lang)
    return summary_translated, doctors_all


# ---------- GENERAL LLM FALLBACK ----------
async def general_medical_llm(question: str) -> str:
    prompt = (
        "You are a medical information assistant. "
        "Give a short, general explanation (not patient-specific), "
        "in simple language, 4–6 sentences.\n\n"
        f"Question: {question}\n"
        "Answer:"
    )
    try:
        resp = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=300,
        )
        return resp.choices[0].message.content.strip()
    except RateLimitError:
        return (
            "General medical information cannot be retrieved right now because "
            "the AI service quota has been exceeded. Please consult your doctor."
        )
    except Exception:
        return (
            "General medical information is temporarily unavailable due to a "
            "technical issue. Please consult your doctor."
        )


async def general_llm_fallback(q: str) -> str:
    text = await general_medical_llm(q)
    return (
        "**General medical explanation (not specific to your report):**\n"
        f"{text}"
    )
# ---------- TOKEN (LOGIN) ----------
@app.post("/token", response_model=Token)
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    username = form_data.username
    password = form_data.password

    print(f"🔍 Login attempt: {username}")

    if not validate_user(username, password):
        if register_user(username, password):
            print(f" Auto-registered new user: {username}")
        else:
            print(f" Invalid credentials for: {username}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect username or password",
            )

    update_last_login(username)

    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": username}, expires_delta=access_token_expires
    )

    print(f" {username} logged in successfully")
    return {"access_token": access_token, "token_type": "bearer"}


# ---------- ASK-UPLOAD (multipart, optional) ----------
@app.post("/ask-upload/")
async def ask_upload(
    file: UploadFile = File(None),
    audio: UploadFile = File(None),
    question: str = Form(""),
    lang: str = Form("en"),
):
    extracted_text = ""
    summary_translated = ""
    answer = ""
    audio_file_path = ""
    audio_response_url = ""
    patient_info = None

    if file:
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

        patient_info = extract_patient_info(extracted_text)

        summary_translated, doctors_all = build_final_summary(
            extracted_text, patient_info, lang
        )

        audio_text = clean_summary_for_audio(summary_translated, patient_info)
        audio_buf = text_to_speech_bytes(audio_text)

        audio_file_path = os.path.join(upload_dir, f"{file.filename}_summary.wav")
        with open(audio_file_path, "wb") as f:
            f.write(audio_buf.read())

        audio_response_url = f"/download_audio/{os.path.basename(audio_file_path)}"

        temp_text_file = os.path.join(upload_dir, f"{file.filename}.txt")
        with open(temp_text_file, "w", encoding="utf-8") as f:
            f.write(extracted_text)
        store_to_vector(temp_text_file)
        os.remove(temp_text_file)
    else:
        summary_translated = ""

    context = extracted_text or ""
    if question:
    answer_plain = await smart_medical_llm(question, extracted_text)
    answer = translate_text(answer_plain, lang)
    else:
    answer = ""


        no_answer_keywords = [
            "couldn't find",
            "not in the report",
            "no information",
            "not mentioned",
            "not found",
            "no relevant",
        ]
        if any(keyword in answer_plain.lower() for keyword in no_answer_keywords):
            rag_answer = query_vector(question)
            if rag_answer:
                answer_plain = (
                    f"**From medical knowledge:**\n{rag_answer}\n\n"
                    f"*(No specific info found in your report)*"
                )

        answer = translate_text(answer_plain, lang)
    elif question:
        answer = translate_text("Upload a report to get medical answers.", lang)
    else:
        answer = ""

    return JSONResponse(
        {
            "summary_text": summary_translated,
            "answer": answer,
            "audio_file": audio_response_url,
        }
    )


# ---------- MAIN UPLOAD (Auto-index RAG) ----------
@app.post("/upload-multi/")
async def upload_multiple_reports(
    files: List[UploadFile] = File(...),
    lang: str = Form("en"),
):
    upload_dir = "uploads"
    os.makedirs(upload_dir, exist_ok=True)

    results = []

    for file in files:
        file_path = os.path.join(upload_dir, file.filename)

        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        try:
            extracted_text = ocr_from_file(file_path)
        except Exception:
            await file.seek(0)
            extracted_text = ocr_from_bytes(await file.read(), file.filename)

        patient = extract_patient_info(extracted_text)

        summary_translated, doctors_all = build_final_summary(
            extracted_text, patient, lang
        )

        audio_text = clean_summary_for_audio(summary_translated, patient)
        audio_buf = text_to_speech_bytes(audio_text)

        audio_file_path = os.path.join(upload_dir, f"{file.filename}_summary.wav")
        with open(audio_file_path, "wb") as f_out:
            f_out.write(audio_buf.read())

        temp_text_file = os.path.join(upload_dir, f"{file.filename}.txt")
        with open(temp_text_file, "w", encoding="utf-8") as f_txt:
            f_txt.write(extracted_text)
        store_to_vector(temp_text_file)
        os.remove(temp_text_file)

        results.append(
            {
                "filename": file.filename,
                "summary_text": summary_translated,
                "audio_file": f"/download_audio/{os.path.basename(audio_file_path)}",
                "extracted_text": extracted_text[:10000],
                "doctors": doctors_all,
            }
        )

    return JSONResponse({"results": results})


# ---------- ASK WITH HISTORY (AUTH PROTECTED) ----------
@app.post("/ask/", dependencies=[Depends(get_current_user)])
async def ask_only(
    payload: dict = Body(...),
    user: User = Depends(get_current_user),
):
    question = payload.get("question", "")
    report_text = payload.get("report_text", "")

    if not question:
        return JSONResponse({"error": "Missing question"}, status_code=400)

    print(f"❓ [{user.username}] {question}")

    answer_plain = await smart_medical_llm(question, report_text)

    CHAT_HISTORY[user.username].append(
        {
            "question": question,
            "answer": answer_plain,
            "ts": datetime.utcnow().isoformat(),
        }
    )

    return JSONResponse({"answer": answer_plain})

# ---------- AUDIO ----------
@app.get("/download_audio/{filename}")
async def download_audio(filename: str):
    file_path = os.path.join("uploads", filename)
    if not os.path.exists(file_path):
        return JSONResponse({"error": "File not found"}, status_code=404)
    return FileResponse(file_path, media_type="audio/wav", filename=filename)


# ---------- ROOT ----------
@app.get("/")
async def root():
    return {"message": "Medical Report Processor API running."}


# ---------- RAG DIRECT ----------
@app.post("/rag-query/")
async def rag_query(request: Request):
    data = await request.json()
    question = data.get("question", "")
    mode = data.get("mode", "default")
    answer = query_vector(question, mode)
    return JSONResponse({"answer": answer})


# ---------- SMART MEDICAL LLM ROUTER ----------
async def smart_medical_llm(question: str, report_text: str | None = None) -> str:
    """
    Decision order:
    1️⃣ Try report-specific answer
    2️⃣ Try RAG medical knowledge
    3️⃣ Fall back to general LLM
    """

    # STEP 1 — If report exists, try extracting answer
    if report_text:
        report_answer = answer_question(report_text, question)

        no_answer_flags = [
            "not found", "not mentioned", "no information",
            "couldn't find", "not in the report"
        ]

        if report_answer and not any(f in report_answer.lower() for f in no_answer_flags):
            return report_answer

    # STEP 2 — Try RAG knowledge base
    rag_answer = query_vector(question)
    if rag_answer:
        return f"**From medical knowledge:**\n{rag_answer}"

    # STEP 3 — General LLM fallback
    return await general_llm_fallback(question)
