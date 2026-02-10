# vector.py
import os
from typing import Optional

from dotenv import load_dotenv
from langchain_text_splitters import CharacterTextSplitter
from langchain_community.document_loaders import TextLoader
from langchain_community.vectorstores import FAISS
from langchain_community.embeddings import OpenAIEmbeddings
from langchain_openai import ChatOpenAI
from langchain_classic.chains import RetrievalQA


# ---------- ENV + PATHS ----------
load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "vector_store")
OPENAI_KEY = os.getenv("OPENAI_API_KEY")

print(f"[vector.py] OPENAI_KEY loaded: {bool(OPENAI_KEY)}")
print(f"[vector.py] DB_PATH: {DB_PATH}")


# ---------- RAG: INDEXING ----------
def store_to_vector(file_path: str) -> bool:
    """
    Append document(s) to existing FAISS index or create new one.
    file_path: path to a UTF-8 text file whose contents should be indexed.
    """
    try:
        if not OPENAI_KEY:
            print("[vector.py] Cannot index: OPENAI_API_KEY is missing")
            return False

        if not os.path.exists(file_path):
            print(f"[vector.py]  File not found: {file_path}")
            return False

        # Load document
        loader = TextLoader(file_path, encoding="utf-8")
        documents = loader.load()
        if not documents:
            print(f"[vector.py]  No documents loaded from {file_path}")
            return False

        # Split into chunks
        splitter = CharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
        docs = splitter.split_documents(documents)
        if not docs:
            print(f"[vector.py]  No chunks created from {file_path}")
            return False

        # Embeddings
        embeddings = OpenAIEmbeddings(openai_api_key=OPENAI_KEY)

        # Ensure DB dir
        os.makedirs(DB_PATH, exist_ok=True)
        index_file = os.path.join(DB_PATH, "index.faiss")

        # Create or update FAISS index
        if os.path.exists(index_file):
            print("[vector.py]  Loading existing FAISS index and adding new docs...")
            vectorstore = FAISS.load_local(
                DB_PATH, embeddings, allow_dangerous_deserialization=True
            )
            vectorstore.add_documents(docs)
        else:
            print("[vector.py]  Creating new FAISS index...")
            vectorstore = FAISS.from_documents(docs, embeddings)

        vectorstore.save_local(DB_PATH)
        print(f"[vector.py] Indexed {os.path.basename(file_path)} to RAG")
        return True

    except Exception as e:
        print(f"[vector.py] RAG indexing failed: {e}")
        return False


# ---------- RAG: QUERY ----------
def query_vector(query: str, mode: str = "default") -> Optional[str]:
    """
    Query the FAISS vector store.
    Returns answer string or None if RAG is unavailable.
    """
    try:
        if not OPENAI_KEY:
            print("[vector.py] RAG query: OPENAI_API_KEY is missing")
            return None

        index_file = os.path.join(DB_PATH, "index.faiss")
        if not os.path.exists(index_file):
            print(f"[vector.py] RAG query: index.faiss not found at {index_file}")
            return None

        # Embeddings + FAISS
        embeddings = OpenAIEmbeddings(openai_api_key=OPENAI_KEY)
        vectorstore = FAISS.load_local(
            DB_PATH, embeddings, allow_dangerous_deserialization=True
        )
        retriever = vectorstore.as_retriever()

        # LLM
        llm = ChatOpenAI(openai_api_key=OPENAI_KEY, model="gpt-4o-mini")

        # Mode prefix
        prefix = ""
        mode_l = mode.lower()
        if mode_l.startswith("deep search"):
            prefix = "Return detailed references and explanation. "
        elif mode_l.startswith("study"):
            prefix = "Explain all findings in simple terms for learning. "
        elif mode_l.startswith("thinking"):
            prefix = "Describe nuanced insights and your reasoning. "

        # RetrievalQA chain (classic RAG)
        qa_chain = RetrievalQA.from_chain_type(
            llm=llm,
            chain_type="stuff",
            retriever=retriever,
        )

        full_query = f"{prefix}{query}"
        answer = qa_chain.run(full_query)
        print("[vector.py] RAG answer snippet:", str(answer)[:120])
        return answer

    except Exception as e:
        print(f"[vector.py]  RAG query failed: {e}")
        return None
