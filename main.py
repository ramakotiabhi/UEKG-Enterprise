from fastapi import FastAPI, UploadFile
import fitz
from google.cloud import storage, firestore
from vertexai.language_models import TextEmbeddingModel
from vertexai.preview.generative_models import GenerativeModel
import uuid

app = FastAPI()

db = firestore.Client()
storage_client = storage.Client()
BUCKET = "uekg-doc-bucket"

embed_model = TextEmbeddingModel.from_pretrained("text-embedding-004")
gemini = GenerativeModel("gemini-1.5-pro")

@app.post("/upload")
async def upload_document(file: UploadFile):
    file_id = str(uuid.uuid4())
    bucket = storage_client.bucket(BUCKET)

    blob = bucket.blob(file.filename)
    blob.upload_from_file(file.file)

    # Read PDF and extract text
    pdf_bytes = blob.download_as_bytes()
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    content = ""

    for page in doc:
        content += page.get_text()

    # Generate embedding
    embedding = embed_model.get_embeddings([content])[0].values

    # Store in Firestore
    db.collection("documents").document(file_id).set({
        "filename": file.filename,
        "content": content,
        "embedding": embedding
    })

    return {"message": "Document uploaded", "id": file_id}


@app.post("/ask")
async def ask_ai(question: str):
    docs = db.collection("documents").stream()
    doc = list(docs)[0].to_dict()

    rag_prompt = f"""
    You are an enterprise knowledge assistant.
    Question: {question}

    Relevant Document Contents:
    {doc['content']}

    Provide a detailed answer with citations.
    """

    result = gemini.generate_content(rag_prompt).text

    return {"answer": result}


@app.post("/scan")
async def compliance_scan(file: UploadFile):
    text = file.file.read().decode("utf-8")

    scan_prompt = f"""
    You are a compliance auditor.
    Analyze the following document:

    {text}

    Return:
    - risk score (0-100)
    - violations
    - recommendations
    """

    result = gemini.generate_content(scan_prompt).text

    return {"scan_report": result}

