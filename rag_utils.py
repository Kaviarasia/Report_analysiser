# rag_utils.py
import os
from langchain_text_splitters import CharacterTextSplitter
from langchain_community.document_loaders import TextLoader
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_community.vectorstores import FAISS
from langchain.chains.retrieval_qa.base import RetrievalQA

DB_PATH = "vector_store"
OPENAI_KEY = os.getenv("OPENAI_KEY", "")

def store_to_vector(file_path: str):
    loader = TextLoader(file_path)
    documents = loader.load()
    splitter = CharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
    docs = splitter.split_documents(documents)
    embeddings = OpenAIEmbeddings(openai_api_key=OPENAI_KEY)
    vectorstore = FAISS.from_documents(docs, embeddings)
    vectorstore.save_local(DB_PATH)
    return "Stored successfully!"

def query_vector(query: str, mode: str = "default"):
    embeddings = OpenAIEmbeddings(openai_api_key=OPENAI_KEY)
    vectorstore = FAISS.load_local(
        DB_PATH, embeddings, allow_dangerous_deserialization=True
    )
    retriever = vectorstore.as_retriever()
    llm = ChatOpenAI(openai_api_key=OPENAI_KEY, model="gpt-3.5-turbo")

    prefix = ""
    if mode.lower().startswith("deep search"):
        prefix = "Return detailed references and explanation. "
    elif mode.lower().startswith("study"):
        prefix = "Explain all findings in simple terms for learning. "
    elif mode.lower().startswith("thinking"):
        prefix = "Describe nuanced insights and your reasoning. "

    qa_chain = RetrievalQA.from_chain_type(
        llm=llm, chain_type="stuff", retriever=retriever
    )
    return qa_chain.run(f"{prefix}{query}")
