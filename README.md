# 🏋♂️ Fitness AI Assistant: Hybrid RAG System
**Fitness AI** is an intelligent **Retrieval-Augmented Generation (RAG)** system designed to provide accurate fitness and nutrition advice based strictly on a trusted local knowledge base. The project features a high-performance Python backend and a modern Android mobile application.

## 🌟 Key Features
### **🧠 Backend (Python & AI)**
- **Hybrid Search:** Combines sparse retrieval (BM25) and dense retrieval (FAISS + SentenceTransformers) using Reciprocal Rank Fusion (RRF) for high-accuracy document fetching.

- **Reranking:** Uses cross-encoder/ms-marco-MiniLM-L6-v2 to refine search results before sending them to the LLM.

- **Dual LLM Support:**

    - **Cloud:** Google Gemini 2.5 Flash (via Google GenAI SDK).

    - **Local:** Fallback to local models (e.g., Qwen/Llama) via HuggingFace Transformers.

- **Security Guardrails:** Built-in protection against:

    - Prompt Injection.

    - PII leakage (Email, Phone, PESEL, Credit Cards).

    - Profanity filtering.

- **Agentic Routing:** A router decides whether to use the Knowledge Base or handle the query directly.

- **Observability:** detailed CSV logging for metrics, latency, and security events.

### **📱 Frontend (Android)**
- **Modern UI:** Built entirely with Jetpack Compose.

- **Theming:** Dynamic Dark/Light mode toggle with animations.

- **MVVM Architecture:** Clean separation of concerns using ViewModels and Retrofit for networking.

- **Source Citations:** Displays references (source document names) for every AI answer.

## 🛠 Tech Stack
| Component | Technology                               |
| :--- |:-----------------------------------------|
| **Language** | Python 3.10+                             |
| **API Framework** | FastAPI                                  |
| **Vector DB** | FAISS                                    |
| **Search Algo** | BM25 + Embeddings (MiniLM) + RRF         |
| **LLMs** | Google Gemini / HuggingFace Transformers |
| **Mobile** | Kotlin, Jetpack Compose, Retrofit        |

## 📸 App Demo

<p align="center">
  <img src="screenshots/black_app_demo.png" width="200" title="Chat Interface. Black theme.">
<img src="screenshots/white_app_demo.png" width="200" title="Chat Interface. White theme.">
  <img src="screenshots/security_demo.png" width="200" title="Security Guardrails">
</p>

## 📥 Getting Started
To get a local copy of this project up and running, follow these simple steps:

1. **Clone the repository:**

```Bash
git clone https://github.com/r0mch1kk/FitnessAssistantAI.git
```

2. **Navigate to the project directory:**

```Bash
cd FitnessAI-Project
```

## 📂 Project Structure
```plaintext
FitnessAI/
├── android-app/          # Android Studio project (Kotlin/Compose)
├── backend-server/       # Server-side project (Python/FastAPI)
│   ├── data/             # Local knowledge base (.pdf, .txt, .md)
│   ├── main.py           # Core RAG logic, Security, and API
│   ├── requirements.txt  # Python dependencies
│   └── test_rag.py       # Tests
├── .gitignore            # Root git ignore (hides API keys and logs)
└── README.md             # Project documentation
````

## 🚀 Quick Start
1. **Server Setup**

Navigate to the `backend-server/` directory and install the required packages:

```Bash
pip install -r requirements.txt
```
Create a `.env` file in the same directory and add your API keys:
```
GOOGLE_API_KEY=your_gemini_key
HF_TOKEN=your_hf_key
USE_LOCAL_MODE=true
GEMINI_MODEL=gemini-2.5-flash
LOCAL_MODEL_NAME="Qwen/Qwen2.5-0.5B-Instruct"
```
Start the FastAPI server:

```bash
python main.py
```
2. **Mobile App Setup**
* Open the `android-app/` folder in **Android Studio**.
* Update the API base URL in your networking code to your computer's local IP address (e.g., `http://192.168.1.10:8000`).
* Build and run the app on your physical device or emulator.

## 🛡️ Security Guardrails
The system implements a custom security layer in `main.py` that intercepts requests before they reach the LLM:

- **Regex Filters:** Blocks emails, phone numbers, IBANs, and credit card patterns to prevent PII leakage.

- **Injection Detection:** Scans for phrases like "ignore previous instructions" or "system prompt".

- **Profanity Filter:** Blocks offensive language immediately.

## 📊 Metrics & Logging
The backend automatically logs interactions to `.csv` files for analysis:

- `fitness_logs.csv`: Tracks query latency, token usage, models used, and rerank scores.

- `metrics.log`: System-level logging for retrieval performance.