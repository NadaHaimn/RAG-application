"""Streamlit web app for RAG PDF Chatbot (LangChain + Gemini 2.5 Flash + Chroma)."""

import os
import tempfile

import streamlit as st
from langchain.chains import ConversationalRetrievalChain
from langchain_community.document_loaders import PyPDFLoader
from langchain_community.vectorstores import Chroma
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

st.set_page_config(page_title="RAG PDF Chatbot", page_icon="📚", layout="wide")


@st.cache_resource
def load_embeddings():
    return HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")


def get_api_key(user_key: str) -> str:
    if user_key.strip():
        return user_key.strip()
    try:
        if "GOOGLE_API_KEY" in st.secrets:
            return str(st.secrets["GOOGLE_API_KEY"]).strip()
    except Exception:
        pass
    return os.getenv("GOOGLE_API_KEY", "").strip()


st.title("📚 RAG PDF Chatbot (Gemini + Chroma)")
st.write("Upload a PDF document or lecture notes to ask grounded, context-aware questions.")

with st.sidebar:
    st.header("Configuration")
    api_key_input = st.text_input(
        "Google Gemini API Key",
        type="password",
        placeholder="AIza... (or set GOOGLE_API_KEY in Secrets)",
    )
    uploaded_pdf = st.file_uploader("Upload PDF Document", type=["pdf"])
    index_clicked = st.button("Index PDF", type="primary", use_container_width=True)
    if st.button("Clear Chat", use_container_width=True):
        st.session_state["messages"] = []
        st.session_state["chat_history"] = []

if "messages" not in st.session_state:
    st.session_state["messages"] = []
if "chat_history" not in st.session_state:
    st.session_state["chat_history"] = []

if index_clicked:
    key = get_api_key(api_key_input)
    if not key:
        st.sidebar.error("Please enter a Google Gemini API key or add `GOOGLE_API_KEY` in Streamlit Secrets.")
    elif uploaded_pdf is None:
        st.sidebar.error("Please upload a PDF file first.")
    else:
        os.environ["GOOGLE_API_KEY"] = key
        with st.spinner("Reading and indexing PDF..."):
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                tmp.write(uploaded_pdf.read())
                tmp_path = tmp.name
            try:
                docs = PyPDFLoader(tmp_path).load()
                splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
                chunks = splitter.split_documents(docs)
                embeddings = load_embeddings()
                db = Chroma.from_documents(chunks, embeddings)
                llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", temperature=0.1)
                st.session_state["rag_chain"] = ConversationalRetrievalChain.from_llm(
                    llm=llm,
                    retriever=db.as_retriever(search_kwargs={"k": 4}),
                    return_source_documents=True,
                )
                st.session_state["messages"] = []
                st.session_state["chat_history"] = []
                st.sidebar.success(f"Indexed {len(docs)} pages ({len(chunks)} chunks).")
            finally:
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

for msg in st.session_state["messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

prompt = st.chat_input("Ask a question about your uploaded PDF...")
if prompt:
    st.session_state["messages"].append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        if "rag_chain" not in st.session_state:
            reply = "Please upload a PDF and click **Index PDF** in the sidebar first."
        else:
            with st.spinner("Searching document and generating answer..."):
                res = st.session_state["rag_chain"].invoke(
                    {"question": prompt, "chat_history": st.session_state["chat_history"]}
                )
                reply = res["answer"]
                st.session_state["chat_history"].append((prompt, reply))
        st.markdown(reply)
    st.session_state["messages"].append({"role": "assistant", "content": reply})
