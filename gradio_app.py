"""Gradio web app for RAG PDF Chatbot (LangChain + Gemini + Chroma).

ZeroGPU-compatible for Hugging Face Spaces (lazy-loads embeddings inside @spaces.GPU).
"""

import os

import gradio as gr

try:
    import spaces
except ImportError:
    class _SpacesFallback:
        @staticmethod
        def GPU(fn=None, **_kwargs):
            if fn is None:
                return lambda f: f
            return fn
    spaces = _SpacesFallback()

state = {"chain": None}


@spaces.GPU(duration=60)
def build_chain(pdf_file, api_key: str):
    key = (api_key or "").strip() or os.getenv("GOOGLE_API_KEY", "").strip()
    if not key:
        return "Please provide a Google Gemini API key (or set GOOGLE_API_KEY)."
    if pdf_file is None:
        return "Please upload a PDF document first."

    from langchain.chains import ConversationalRetrievalChain
    from langchain_community.document_loaders import PyPDFLoader
    from langchain_community.vectorstores import Chroma
    from langchain_google_genai import ChatGoogleGenerativeAI
    from langchain_huggingface import HuggingFaceEmbeddings
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    os.environ["GOOGLE_API_KEY"] = key
    file_path = pdf_file if isinstance(pdf_file, str) else pdf_file.name

    docs = PyPDFLoader(file_path).load()
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
    chunks = splitter.split_documents(docs)
    embeddings = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")
    db = Chroma.from_documents(chunks, embeddings)
    llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", temperature=0.1)

    state["chain"] = ConversationalRetrievalChain.from_llm(
        llm=llm,
        retriever=db.as_retriever(search_kwargs={"k": 4}),
        return_source_documents=True,
    )
    return f"Indexed {len(docs)} pages ({len(chunks)} chunks). Ready for questions!"


def respond(message: str, history: list):
    if not message.strip():
        return "", history
    if state["chain"] is None:
        history = history + [(message, "Please upload and index a PDF file first.")]
        return "", history

    result = state["chain"].invoke({"question": message, "chat_history": history})
    history = history + [(message, result["answer"])]
    return "", history


with gr.Blocks(title="RAG PDF Chatbot") as app:
    gr.Markdown(
        """
        # 📚 RAG PDF Chatbot (LangChain + Gemini + Chroma)
        Upload any study material or PDF document to ask grounded, context-aware questions.
        """
    )

    with gr.Row():
        api_key_in = gr.Textbox(
            label="Google Gemini API Key (optional if GOOGLE_API_KEY env var is set)",
            type="password",
            placeholder="AIza...",
        )
        pdf_in = gr.File(label="Upload PDF", file_types=[".pdf"])

    index_btn = gr.Button("Index PDF", variant="primary")
    status_box = gr.Textbox(label="Status", value="Waiting for PDF upload...", interactive=False)

    chatbot = gr.Chatbot(height=440)
    with gr.Row():
        msg = gr.Textbox(placeholder="Ask a question about your PDF...", scale=4, show_label=False)
        send_btn = gr.Button("Send", variant="primary", scale=1)
        clear_btn = gr.Button("Clear", scale=1)

    index_btn.click(fn=build_chain, inputs=[pdf_in, api_key_in], outputs=[status_box])
    send_btn.click(fn=respond, inputs=[msg, chatbot], outputs=[msg, chatbot])
    msg.submit(fn=respond, inputs=[msg, chatbot], outputs=[msg, chatbot])
    clear_btn.click(fn=lambda: ([], ""), outputs=[chatbot, msg])

if __name__ == "__main__":
    app.launch(theme=gr.themes.Soft(primary_hue="cyan", neutral_hue="slate"))
