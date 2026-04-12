from fastapi import FastAPI, UploadFile, File, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
import pypdf
import io
import json
import re
import os
from typing import List, Optional

# pdfminer for fallback extraction
from pdfminer.high_level import extract_text as pdfminer_extract_text
import fitz  # PyMuPDF for extracting images from PDF
from PIL import Image
import pytesseract

# Configure Tesseract path dynamically
tesseract_path_windows = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
if os.name == 'nt' and os.path.exists(tesseract_path_windows):
    pytesseract.pytesseract.tesseract_cmd = tesseract_path_windows
# On Linux (Render), pytesseract should find it automatically if it's in the PATH
# which is handled by our Dockerfile install.

app = FastAPI(title="JobMatch AI", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://ai-job-recommodation-backend-ow1v.onrender.com",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
async def root():
    return {"status": "online", "message": "JobMatch AI API is running"}

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(BASE_DIR, "data", "jobs.json"), "r") as f:
    jobs_data = json.load(f)


def extract_text_from_file(file_bytes, filename):
    """Extract text using multiple strategies including OCR."""
    text = ""
    is_pdf = filename.lower().endswith(".pdf")
    is_image = filename.lower().endswith((".png", ".jpg", ".jpeg"))

    # OCR direct images
    if is_image:
        try:
            image = Image.open(io.BytesIO(file_bytes))
            text = pytesseract.image_to_string(image)
            print(f"[DEBUG] OCR extracted {len(text)} chars from image")
            return re.sub(r'\s+', ' ', text).strip()
        except Exception as e:
            print(f"[WARN] OCR failed on image: {e}")
            if "tesseract is not installed" in str(e).lower() or "tesseract is not in your path" in str(e).lower():
                raise Exception("Tesseract OCR is not installed. Please install Tesseract to read image resumes.")
            return ""

    if not is_pdf:
        return ""

    # Strategy 1: pypdf (fast, works for most standard PDFs)
    try:
        pdf_reader = pypdf.PdfReader(io.BytesIO(file_bytes))
        for page in pdf_reader.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
        text = re.sub(r'\s+', ' ', text).strip()
        print(f"[DEBUG] pypdf extracted {len(text)} chars")
    except Exception as e:
        print(f"[WARN] pypdf failed: {e}")

    # Strategy 2: If pypdf got nothing useful, try pdfminer (better layout handling)
    if len(text) < 20:
        try:
            print("[INFO] Falling back to pdfminer...")
            text = pdfminer_extract_text(io.BytesIO(file_bytes))
            text = re.sub(r'\s+', ' ', text).strip()
            print(f"[DEBUG] pdfminer extracted {len(text)} chars")
        except Exception as e:
            print(f"[WARN] pdfminer also failed: {e}")

    # Strategy 3: OCR fallback for Scanned PDFs
    if len(text) < 20:
        try:
            print("[INFO] Falling back to OCR (PyMuPDF + Tesseract)...")
            doc = fitz.open(stream=file_bytes, filetype="pdf")
            for page in doc:
                # Increase DPI to 300 for better OCR results
                pix = page.get_pixmap(dpi=300)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                text += pytesseract.image_to_string(img) + "\n"
            text = re.sub(r'\s+', ' ', text).strip()
            print(f"[DEBUG] OCR extracted {len(text)} chars from scanned PDF")
        except Exception as e:
            print(f"[WARN] OCR fallback failed: {e}")
            if "tesseract is not installed" in str(e).lower() or "tesseract is not in your path" in str(e).lower():
                raise Exception("Tesseract OCR is not installed. Required for scanned PDFs.")

    # Clean common PDF artifacts
    # Remove icon font characters (common in modern resumes)
    text = re.sub(r'[\uf000-\uf8ff]', ' ', text)  # Private Use Area chars
    text = re.sub(r'[^\x00-\x7F\u00C0-\u024F\u0900-\u097F]+', ' ', text)  # Keep ASCII, Latin extended, Devanagari
    text = re.sub(r'\s+', ' ', text).strip()

    print(f"[DEBUG] Final text length: {len(text)}")
    if len(text) > 0:
        print(f"[DEBUG] First 500 chars: {text[:500]}")

    return text


def get_keywords(text):
    all_keywords = [
        # Programming & Tech
        "python", "javascript", "java", "c++", "c#", "ruby", "go", "golang",
        "rust", "typescript", "swift", "kotlin", "php", "perl", "scala",
        "matlab", "lua", "dart", "elixir", "haskell", "shell", "bash", "vba",
        "react", "reactjs", "react.js", "angular", "vue", "vuejs",
        "nextjs", "next.js", "svelte", "jquery", "bootstrap",
        "tailwind", "html", "html5", "css", "css3", "sass",
        "webpack", "vite", "redux", "graphql",
        "node.js", "nodejs", "express", "fastapi", "flask", "django",
        "spring", "spring boot", "laravel", "rails", "asp.net", ".net", "nestjs",
        "sql", "mysql", "postgresql", "postgres", "mongodb", "redis", "sqlite",
        "oracle", "cassandra", "dynamodb", "firebase", "nosql", "neo4j", "elasticsearch",
        "aws", "amazon web services", "azure", "gcp", "google cloud", "docker",
        "kubernetes", "terraform", "ansible", "jenkins", "ci/cd",
        "github actions", "gitlab", "linux", "heroku", "vercel",
        "machine learning", "deep learning", "artificial intelligence",
        "data science", "data analysis", "data analytics", "data engineering",
        "nlp", "natural language processing", "computer vision",
        "tensorflow", "pytorch", "keras", "scikit-learn", "pandas",
        "numpy", "matplotlib", "opencv", "spacy", "transformers",
        "android", "ios", "flutter", "react native", "xamarin",
        "git", "github", "jira", "figma", "postman",
        "rest api", "restful", "api", "microservices", "agile", "scrum",

        # Law & Company Secretary
        "company secretary", "company law", "corporate law", "companies act",
        "corporate governance", "corporate compliance", "compliance",
        "secretarial audit", "secretarial standards", "board meeting",
        "annual general meeting", "agm", "extraordinary general meeting",
        "roc filing", "roc compliance", "mca", "ministry of corporate affairs",
        "icsi", "cs professional", "cs executive", "cs foundation",
        "articleship", "legal drafting", "legal research", "legal compliance",
        "contract law", "contract drafting", "intellectual property",
        "trademark", "patent", "copyright", "arbitration", "litigation",
        "due diligence", "mergers and acquisitions", "fema",
        "insolvency", "ibc", "nclt", "nclat", "sebi",
        "securities law", "listing regulations", "corporate restructuring",
        "share transfer", "annual return",
        "statutory compliance", "regulatory compliance", "governance",
        "law", "legal", "advocate", "lawyer",
        "criminal law", "civil law", "constitutional law",
        "cyber law", "labour law", "labor law", "tax law",

        # Finance & Accounting
        "accounting", "accounts", "bookkeeping", "tally", "tally erp",
        "tally prime", "gst", "goods and services tax", "income tax",
        "tax planning", "tax filing", "tds", "tax deducted at source",
        "financial analysis", "financial modeling", "financial reporting",
        "financial statements", "balance sheet", "profit and loss",
        "cash flow", "budgeting", "forecasting", "audit", "auditing",
        "internal audit", "external audit", "statutory audit",
        "chartered accountant", "cost accountant", "icai", "icmai",
        "accounts payable", "accounts receivable", "reconciliation",
        "bank reconciliation", "general ledger", "journal entries",
        "erp", "sap", "quickbooks", "zoho books",
        "ifrs", "ind as", "gaap", "cost accounting",
        "management accounting", "treasury", "investment banking",
        "mutual funds", "stock market", "equity research",
        "portfolio management", "wealth management", "financial planning",
        "credit analysis", "risk management", "insurance",
        "banking", "nbfc", "rbi", "finance",

        # HR
        "human resources", "recruitment", "talent acquisition",
        "onboarding", "offboarding", "employee engagement",
        "performance management", "payroll", "compensation",
        "training and development", "learning and development",
        "organizational development", "change management",
        "employee relations", "hr analytics",

        # Marketing & Sales
        "marketing", "digital marketing", "social media marketing",
        "content marketing", "email marketing", "seo",
        "search engine optimization", "sem", "google ads", "facebook ads",
        "instagram marketing", "influencer marketing",
        "brand management", "branding", "market research",
        "product marketing", "growth hacking",
        "crm", "salesforce", "hubspot",
        "lead generation", "sales", "business development",
        "account management", "negotiation",
        "copywriting", "content writing", "blogging",
        "google analytics", "public relations",

        # Healthcare
        "healthcare", "medical", "nursing", "pharmacy", "pharmacology",
        "clinical research", "clinical trials", "patient care",
        "public health", "epidemiology",

        # Education
        "teaching", "education", "curriculum development",
        "e-learning", "instructional design", "mentoring",

        # Engineering
        "mechanical engineering", "civil engineering", "electrical engineering",
        "electronics", "chemical engineering", "structural engineering",
        "autocad", "solidworks", "catia", "ansys", "revit",
        "project planning", "site management", "quality control",
        "quality assurance", "six sigma", "lean manufacturing",
        "supply chain", "logistics", "procurement", "inventory management",
        "manufacturing", "production", "maintenance",

        # Design
        "graphic design", "ui design", "ux design", "ui/ux",
        "adobe photoshop", "photoshop", "illustrator", "adobe illustrator",
        "adobe xd", "sketch", "canva", "indesign",
        "video editing", "motion graphics", "after effects",
        "premiere pro", "animation", "3d modeling", "blender",

        # General & Soft Skills
        "leadership", "communication", "problem solving", "teamwork",
        "project management", "analytical", "critical thinking",
        "time management", "negotiation",
        "presentation", "public speaking", "decision making",
        "strategic planning", "conflict resolution",
        "microsoft office", "ms office", "excel", "word", "powerpoint",
        "microsoft excel", "microsoft word", "microsoft powerpoint",
        "research", "documentation", "report writing",
        "data entry", "typing", "filing",
    ]

    found_keywords = set()
    text_lower = text.lower()

    for kw in all_keywords:
        if len(kw) <= 2:
            patterns = [
                r'(?:^|[,;|\s])' + re.escape(kw) + r'(?:[,;|\s]|$)',
                r'\b' + re.escape(kw) + r'\b',
            ]
            for pattern in patterns:
                if re.search(pattern, text_lower):
                    found_keywords.add(kw)
                    break
        else:
            if re.search(r'(?:^|[\s,;|(/])' + re.escape(kw) + r'(?:[\s,;|)/.]|$)', text_lower):
                found_keywords.add(kw)

    multi_word_terms = [kw for kw in all_keywords if ' ' in kw or '.' in kw]
    for term in multi_word_terms:
        if term in text_lower:
            found_keywords.add(term)

    result = list(found_keywords)
    print(f"[DEBUG] Found {len(result)} keywords: {result}")
    return result


def match_jobs(resume_keywords):
    recommendations = []
    resume_kw_set = set(k.lower() for k in resume_keywords)

    for job in jobs_data:
        job_skills = [s.lower() for s in job["skills"]]
        matching_skills = list(resume_kw_set & set(job_skills))
        score = len(matching_skills) / len(job_skills) if job_skills else 0

        if score > 0:
            recommendations.append({
                **job,
                "match_score": round(score * 100, 2),
                "matched_skills": matching_skills
            })

    recommendations.sort(key=lambda x: x["match_score"], reverse=True)
    return recommendations


# ---- API ENDPOINTS ----

@app.post("/upload")
async def upload_resume(file: UploadFile = File(...)):
    if not file.filename.lower().endswith((".pdf", ".png", ".jpg", ".jpeg")):
        raise HTTPException(status_code=400, detail="Only PDF and Image files (.png, .jpg) are supported.")
    try:
        content = await file.read()
        print(f"\n{'='*60}")
        print(f"[INFO] Received file: {file.filename} ({len(content)} bytes)")
        text = extract_text_from_file(content, file.filename)

        if not text or len(text.strip()) < 10:
            return {
                "filename": file.filename, "extracted_text": text,
                "keywords": [], "recommendations": [],
                "warning": "Could not extract text. The PDF may be a scanned image."
            }

        keywords = get_keywords(text)
        recommended_jobs = match_jobs(keywords)
        print(f"[INFO] Keywords: {len(keywords)}, Recommendations: {len(recommended_jobs)}")
        return {
            "filename": file.filename,
            "extracted_text": text[:300],
            "keywords": keywords,
            "recommendations": recommended_jobs
        }
    except Exception as e:
        print(f"[ERROR] Upload failed: {e}")
        import traceback; traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/jobs")
async def get_all_jobs(
    search: Optional[str] = Query(None, description="Search by title, company, or skills"),
    category: Optional[str] = Query(None, description="Filter by category"),
    type: Optional[str] = Query(None, description="Filter by job type"),
    location: Optional[str] = Query(None, description="Filter by location"),
):
    results = jobs_data

    if search:
        q = search.lower()
        results = [j for j in results if (
            q in j["title"].lower() or
            q in j["company"].lower() or
            q in j["description"].lower() or
            any(q in s.lower() for s in j["skills"])
        )]

    if category:
        results = [j for j in results if j.get("category", "").lower() == category.lower()]

    if type:
        results = [j for j in results if j.get("type", "").lower() == type.lower()]

    if location:
        q = location.lower()
        results = [j for j in results if q in j.get("location", "").lower()]

    return results


@app.get("/jobs/{job_id}")
async def get_job(job_id: int):
    for job in jobs_data:
        if job["id"] == job_id:
            return job
    raise HTTPException(status_code=404, detail="Job not found")


@app.get("/categories")
async def get_categories():
    cats = list(set(j.get("category", "Other") for j in jobs_data))
    return sorted(cats)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
