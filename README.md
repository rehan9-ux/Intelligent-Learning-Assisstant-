# Intelligent Learning Assistant (ILA) 🎓
### An Offline, Privacy-Preserving Adaptive AI Study Assistant

**Team Members:**  
- Krish Shandilya 
- Rehan Khan 

---

## 📌 Overview

**ILA** is a completely self-contained, offline AI tutoring system designed to run on consumer hardware with zero cloud dependencies, zero API costs, and 100% data privacy.

The system unifies three core computer science paradigms:
1. **Retrieval-Augmented Generation (RAG):** Local vector embeddings with ChromaDB to ground answers directly in uploaded PDFs, lecture notes, and textbooks with exact page citations.
2. **Offline Generative AI:** High-precision open-weights LLM (`qwen3:8b`) served locally via Ollama with zero latency to external cloud servers.
3. **Cognitive Machine Learning:** Mathematical modeling of student learning using **Bayesian Knowledge Tracing (BKT)** and **SM-2 Spaced Repetition** to deliver adaptive quizzes and personalize explanation depths.

---

## 🏗️ Architecture & Project Structure

```text
MINI PROJECT/
│
├── core/                                    # AI, Ingestion, Cognitive ML & RAG Logic
│   ├── config.py                            # Central configurations (paths, models, thresholds)
│   ├── prompts.py                           # System prompts & dynamic adaptive templates
│   ├── ingest.py                            # PDF parsing (PyMuPDF), chunking & vector embedding
│   ├── rag.py                               # Vector search, context formatting & response streaming
│   ├── router.py                            # Task interpretation & instant heuristic regex classifier
│   ├── executor.py                          # Multi-path tool execution router (Dual-RAG, Calculator)
│   ├── calculator.py                        # Safe Python AST expression evaluator (< 1ms math)
│   ├── context.py                           # 800-token smart context budget & follow-up query expander
│   ├── bkt.py                               # Bayesian Knowledge Tracing (HMM) mastery engine
│   ├── adaptive.py                          # Profile aggregator, confusion detector & SM-2 scheduler
│   └── quiz.py                              # Grounded MCQ quiz generator from course notes
│
├── ila_ui/                                  # Modular Streamlit User Interface
│   ├── adapter.py                           # Clean architectural boundary between UI and core AI
│   ├── styles.py                            # Custom CSS theme & visual styling
│   └── views/                               # Independent UI View Modules
│       ├── dashboard.py                     # Study analytics, learning streaks & recommendations
│       ├── chat.py                          # Streaming Q&A, PDF target filter, rename & delete
│       ├── notes.py                         # PDF upload, SHA-256 deduplication & chunk tracking
│       ├── quizzes.py                       # Interactive MCQs with live Bayesian mastery tracing
│       ├── revision.py                      # Spaced repetition, Anki flashcard deck & SM-2 ratings
│       └── settings.py                      # Local health diagnostics, model status & profile reset
│
├── db/                                      # Relational Database Persistence Layer
│   └── database.py                          # Unified SQLite schema (conversations, messages, quizzes)
│
├── tests/                                   # Automated Verification & Quality Gate Suites
│   ├── test_smoke.py                        # Offline runtime & Ollama connectivity verification
│   ├── test_ingest.py                       # Document extraction & SHA-256 deduplication test
│   ├── test_rag.py                          # Vector similarity & grounded retrieval verification
│   ├── test_router.py                       # 9-category task classification & heuristic test
│   ├── test_phase4_quizzes.py               # BKT mathematics & adaptive question allocation test
│   ├── test_phase5_adaptive.py               # Adaptive profile, confusion detection & SM-2 test
│   ├── test_gate_a.py                       # Quality Gate A: 10/10 automated requirement tests
│   └── test_gate_b.py                       # Quality Gate B: 6/6 automated hardening & offline tests
│
├── data/                                    # Local Storage (.gitignore'd)
│   ├── ila_app.db                           # Unified SQLite database (single ACID file)
│   └── ila_db/                              # ChromaDB persistent vector database (HNSW index)
│
├── app.py                                   # Streamlit Multi-View Web Application
├── ask.py                                   # Interactive Terminal CLI for PDF Q&A
└── requirements.txt                         # Pinned Python package dependencies
```

---

## 🚀 Getting Started (For Team Members)

### 1. Prerequisites
- **Python 3.10+** (tested on 3.11/3.14)
- **Ollama**: [Download Ollama for Windows](https://ollama.com/download)

Pull the required offline models:
```bash
ollama pull nomic-embed-text
ollama pull qwen3:8b
```

### 2. Setup Virtual Environment
Clone the repository and create your local virtual environment:
```bash
# Clone the repository
git clone <YOUR_GITHUB_REPO_URL>
cd "MINI PROJECT"

# Create virtual environment
python -m venv ila_env

# Activate virtual environment
# Windows PowerShell:
.\ila_env\Scripts\Activate.ps1
# Windows Command Prompt:
.\ila_env\Scripts\activate.bat
# Linux/macOS:
source ila_env/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Verify Setup
Run the smoke and RAG tests to verify everything is working locally:
```bash
python tests/test_smoke.py
python tests/test_rag.py
```

### 4. Interactive CLI Q&A
Index any PDF document and ask questions from it directly:
```bash
python ask.py
# Or supply a PDF path directly:
python ask.py "sample.pdf"
```

---

## 🛡️ License & Academic Integrity
Developed as part of the B.Tech Computer Science & Engineering curriculum.
All rights reserved © 2026 Krish Shandilya & Rehan Khan.
