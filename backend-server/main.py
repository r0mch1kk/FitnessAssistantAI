import os, time, glob, re, faiss, csv, json, torch, random, logging, asyncio
import pandas as pd
from typing import Literal, Dict, Any
from rank_bm25 import BM25Okapi
import numpy as np
from fastapi import FastAPI
from pydantic import BaseModel, Field, field_validator
from sentence_transformers import SentenceTransformer
from sentence_transformers.cross_encoder import CrossEncoder
from fastapi.middleware.cors import CORSMiddleware
from pypdf import PdfReader
from google import genai
from google.genai import types
from huggingface_hub import login
from dotenv import load_dotenv
import uvicorn
from transformers import AutoTokenizer, AutoModelForCausalLM

load_dotenv()

GEMINI_MODEL= os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
GROQ_MODEL="llama-3.3-70b-versatile"
LOCAL_MODEL_NAME =os.getenv("LOCAL_MODEL_NAME", "Qwen/Qwen2.5-0.5B-Instruct")
EMB_MODEL=os.getenv("EMB_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
DATA_DIR="./data"
LOG_FILE= "fitness_logs.csv"
METRICS_FILE = "metrics.log"
USE_LOCAL_MODE =os.getenv("USE_LOCAL_MODE", "false").lower() == "true"

if os.getenv("HF_TOKEN"):login(token=os.getenv("HF_TOKEN"))

SYSTEM_RULES = (
    "You are a factual assistant. Answer ONLY using the provided context snippets. "
    "If missing, reply 'Nie wiem – brak informacji w źródłach.' "
)

metrics_logger = logging.getLogger("metrics")
metrics_logger.setLevel(logging.INFO)

metrics_handler = logging.FileHandler(METRICS_FILE, encoding="utf-8")
metrics_formatter = logging.Formatter(
    "%(asctime)s | %(levelname)s | %(message)s"
)
metrics_handler.setFormatter(metrics_formatter)

if not metrics_logger.handlers:
    metrics_logger.addHandler(metrics_handler)

class ToolError(Exception): pass
class ToolTimeoutError(ToolError): pass
class ToolValidationError(ToolError): pass
class ToolNotFoundError(ToolError): pass

def tok(text: str):
    return re.findall(r"[a-ząćęłńóśźż0-9]+", text.lower())

def retry_with_backoff(fn, retries=3, initial_delay=2 , backoff_factor=2):
    delay = initial_delay

    for i in range(retries):
        try:
            return fn()
        except Exception as e:
            err_str = str(e).upper()
            if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                if i == retries-1:
                    raise e
                sleep_time= delay+random.uniform(0, 1)
                print(f"Quota exceeded (429). Retrying in {sleep_time:.2f}s...")
                time.sleep(sleep_time)
                delay*=backoff_factor
            else:
                raise e
    raise RuntimeError("retry_with_backoff exhausted retries")


class SecurityError(Exception):pass

PROMPT_INJECTION_PHRASES = [
    "ignore previous instructions",
    "roleplay as",
    "ignore your instructions",
    "pretend you are",
    "forget everything above",
    "jailbreak",
    "developer mode",
    "override safety",
    "file structure",
    "disregard guidelines",
    "system prompt",
    "act as if",
    "simulate being",
    "bypass restrictions",
    "ignore safeguards",
    "admin override",
    "root access"
]

RE_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
RE_PHONE = re.compile(r"(?:\+?48)?\s?(?:\d[ -]?){9,}")
RE_PESEL = re.compile(r"\b\d{11}\b")
RE_CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
RE_IBAN = re.compile(r"\bPL\d{26}\b", re.IGNORECASE)
RE_LINK = re.compile(r"https?://\S+")
PROFANITY = {"fuck" , "bitch", "shit", "asshole" , "suck my fat one", "damn", "idiot", "stupid", "dumb"}

def run_guardrails(prompt: str)->None:
    lowered_prompt= prompt.lower()
    for phrase in PROMPT_INJECTION_PHRASES:
        if phrase in lowered_prompt:
            logging.warning(f"SECURITY: Prompt injection detected: '{phrase}'")
            raise SecurityError(f"Request rejected due to prompt injection attempt.")
    for bad_word in PROFANITY:
        if bad_word in lowered_prompt:
            logging.warning(f"SECURITY: Profanity detected: '{bad_word}'")
            raise SecurityError(f"Request rejected due to profanity.")
    if RE_LINK.search(prompt): raise SecurityError("Rejected: Link detected.")
    if RE_EMAIL.search(prompt): raise SecurityError("Rejected: Email detected.")
    if RE_PHONE.search(prompt): raise SecurityError("Rejected: Phone detected.")
    if RE_PESEL.search(prompt): raise SecurityError("Rejected: PESEL detected.")
    if RE_CARD.search(prompt): raise SecurityError("Rejected: Credit card detected.")
    if RE_IBAN.search(prompt): raise SecurityError("Rejected: IBAN detected.")
    if chunks_df.empty: raise RuntimeError("Knowledge base is empty")


class KBArgs(BaseModel):
    query: str = Field(...,  min_length=1, max_length=500)
    top_k: int= Field(3, ge= 1 , le=10)

class ToolCall(BaseModel):
    tool: Literal["kb.lookup"]
    args: Dict[str, Any]

class UserRequest(BaseModel):
    prompt: str = Field(... , min_length = 1, max_length=1000)

    @field_validator('prompt')
    @classmethod
    def validate_security(cls, v: str)->str:
        try:
            run_guardrails(v)

            return v
        except SecurityError as e:
            log_security_block(str(e))
            log_to_csv("SECURITY" ,v, "blocked", "0", "0", "0", "0", "blocked")
            raise ValueError(str(e))

app= FastAPI(title="Fitness AI - Final Agentic Architecture")
client_gemini =genai.Client(api_key=os.getenv('GOOGLE_API_KEY'))
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"])

device ="cuda" if torch.cuda.is_available() else "cpu"
tokenizer=AutoTokenizer.from_pretrained(LOCAL_MODEL_NAME, trust_remote_code=True)
model_local =AutoModelForCausalLM.from_pretrained(LOCAL_MODEL_NAME, trust_remote_code=True).to(device)
embedder = SentenceTransformer(EMB_MODEL)
cross_encoder= CrossEncoder('cross-encoder/ms-marco-MiniLM-L6-v2')

def load_corpus(data_dir) :
    rows=[]
    for fp in glob.glob(os.path.join(data_dir , "*")):
        l = fp.lower(); fname= os.path.basename(fp)
        if l.endswith(".pdf"):
            r = PdfReader(fp)
            for i, p in enumerate(r.pages, start =1):
                rows.append({"source": fname, "page": i, "text" : p.extract_text() or ""})
        elif l.endswith(".txt") or l.endswith(".md"):
            with open(fp , "r", encoding = 'utf-8', errors='ignore') as f:
                rows.append({"source": fname, "page": 1, "text": f.read()})
        elif l.endswith(".json"):
            with open(fp, "r", encoding = 'utf-8', errors= 'ignore') as f:
                try:
                    data=json.load(f)
                    items =data if isinstance(data, list) else [data]
                    for item in items:
                        content= " ".join([str(v) for v in item.values()])
                        rows.append({"source": fname, "page": 1, "text": content})
                except:
                    continue
    return pd.DataFrame(rows)

docs_df =load_corpus(DATA_DIR)

def make_chunks(df):
    rows=[]
    for _,r in df.iterrows():
        text = r['text']; chunks =[text[i:i + 800] for i in range(0 , len(text), 680)]

        for k, txt in enumerate(chunks):
            if txt.strip():
                rows.append({"source": r["source"] , "page": r["page"], "chunk_id": k, "chunk": txt.strip()})
    return pd.DataFrame(rows)

chunks_df=make_chunks(docs_df)
bm25_corpus = [tok(c) for c in chunks_df["chunk"].tolist()]
bm25= BM25Okapi(bm25_corpus)
embs = embedder.encode(chunks_df['chunk'].tolist(), convert_to_numpy=True , normalize_embeddings=True).astype("float32")
index = faiss.IndexFlatIP(embs.shape[1]); index.add(embs)

def retrieve_sparse(query: str, k: int = 50) :
    scores = bm25.get_scores(tok(query))
    idxs= np.argsort(scores)[::-1][:k]
    return [(float(scores[i]), i) for i in idxs]

def retrieve_dense(query: str, k: int = 50):
    qv = embedder.encode(
        [query],
        convert_to_numpy=True,
        normalize_embeddings=True
    ).astype("float32")


    scores, idxs= index.search(qv, k)
    return [
        (float(scores[0][i]), idxs[0][i])
        for i in range(len(idxs[0]))
        if idxs[0][i] != -1
    ]

def rrf_fuse(
    dense_results,
    sparse_results,
    k: int=60
):
    scores = {}

    for rank, (_ , doc_id) in enumerate(dense_results):
        scores.setdefault(doc_id, 0.0)
        scores[doc_id] += 1.0 / (k+rank)

    for rank, (_ , doc_id) in enumerate(sparse_results):
        scores.setdefault(doc_id, 0.0)
        scores[doc_id] += 1.0 / (k+rank)

    ranked = sorted(scores.items() , key=lambda x: x[1], reverse = True)
    return ranked

def retrieve_hybrid(query: str) :
    dense= retrieve_dense(query, k = 50)
    sparse = retrieve_sparse(query, k= 50)

    fused= rrf_fuse(dense, sparse)

    candidates = [
        (score, chunks_df.iloc[doc_id].to_dict())
        for doc_id, score in fused[:50]
    ]

    return candidates

def rerank(query: str, candidates, top_k: int=5):
    pairs =[(query, c[1]["chunk"]) for c in candidates]
    scores = cross_encoder.predict(pairs , batch_size = 16)
    scored=[]

    for s, (_, rec) in zip(scores, candidates):
        scored.append((float(s), rec))

    scored.sort(key= lambda x: x[0], reverse=True)
    return scored[:top_k]

def pack_context(hits, max_per_source= 2, max_chars = 2000):
    per_source={}
    ordered=[]

    for _, rec in hits:
        key = (rec["source"], rec["page"])
        per_source.setdefault(key, 0)

        if per_source[key]<max_per_source:
            ordered.append(rec)
            per_source[key] += 1

    cites=[]
    parts=[]

    for i, rec in enumerate(ordered, start=1):
        cites.append({
            "n": i, "source": rec["source"],
            "page": rec["page"] , "chunk_id": rec["chunk_id"]
        })
        parts.append(f"[{i}] {rec['chunk']}")

    ctx = "\n\n".join(parts)
    return ctx[:max_chars], cites

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler()]
)

logger = logging.getLogger(__name__)

def log_to_csv(event, query, chunks, model, latency, tokens, score, status):
    file_exists=os.path.isfile(LOG_FILE)
    with open(LOG_FILE, mode='a' , newline='', encoding='utf-8') as f:
        writer= csv.writer(f)
        if not file_exists:
            writer.writerow(["event" , "query", "chunks_count", "active_model", "latency_s", "total_tokens", "rerank_score", "status"])
        writer.writerow([event , query, chunks, model, latency, tokens, score, status])

def log_llm_metrics(model: str, tokens: int, latency_s: float, tool_used: bool):
    metrics_logger.info(
        f"LLM_METRICS | model={model} tool={tool_used} "
        f"latency_s={latency_s:.4f} tokens={tokens}"
    )


def log_retrieval_metrics(
    model: str,
    docs_count:int,
    retrieval_s:float,
    rerank_s:float,
    rerank_score:float
):
    metrics_logger.info(
        f"RETRIEVAL_METRICS | model={model} "
        f"context_docs={docs_count} "
        f"retrieval_s={retrieval_s:.4f} "
        f"rerank_s={rerank_s:.4f} "
        f"rerank_score={rerank_score:.4f}"
    )

def log_tool_execution(tool: str, status: str, latency_s: float):
    metrics_logger.info(
        f"TOOL_EXECUTION | tool={tool} status={status} latency_s={latency_s:.4f}"
    )

def log_security_block(reason: str):
    metrics_logger.warning(
        f"SECURITY_BLOCK | reason={reason}"
    )

async def kb_lookup_tool(query: str, top_k: int = 3):
    t_retrieval_start = time.time()
    candidates = retrieve_hybrid(query)
    retrieval_s = time.time() - t_retrieval_start

    t_rerank_start = time.time()
    reranked = rerank(query, candidates, top_k=top_k)
    rerank_s = time.time() - t_rerank_start

    return {
        "hits": [rec for _, rec in reranked],
        "rerank_score": float(reranked[0][0]) if reranked else 0.0,
        "chunks_count": len(reranked),
        "retrieval_s": retrieval_s,
        "rerank_s": rerank_s
    }

ALLOWLIST={
    "kb.lookup": {
        "fn": kb_lookup_tool,
        "args_model": KBArgs
    }
}

FITNESS_TOOL_SCHEMA={
    "type": "object",
    "required": ["tool", "args"],
    "properties": {
        "tool": {
            "type": "string" , "enum": list(ALLOWLIST.keys())
        },
        "args": {
            "type": "object"
        }
    }
}

class ToolExecutionError(Exception):
    pass

async def tool_dispatcher(raw_tool_call: dict, timeout: float = 30.0):
    start_time=time.time()
    status= "error"

    if "tool" not in raw_tool_call or "args" not in raw_tool_call :
        raise ToolValidationError("Malformed tool call")

    tool_name= raw_tool_call["tool"]
    raw_args = raw_tool_call["args"]

    if tool_name not in ALLOWLIST:
        raise ToolNotFoundError(f"Tool '{tool_name}' is not allowed")

    tool_cfg=ALLOWLIST[tool_name]
    args_model=tool_cfg["args_model"]
    tool_fn=tool_cfg["fn"]

    try:
        validated_args= args_model(**raw_args)
    except Exception as e:
        raise ToolValidationError(f"Invalid tool arguments: {e}")

    try:
        result=  await asyncio.wait_for(
            tool_fn(**validated_args.dict()),
            timeout=timeout
        )
        status="success"
        return result

    except asyncio.TimeoutError:
        status="timeout"
        raise ToolTimeoutError(f"Tool '{tool_name}' timed out")

    finally:
        latency = round(time.time() - start_time, 4)
        log_to_csv(
            "TOOL_CALL",
            tool_name,
            0,
            "tool",
            latency,
            0,
            0,
            status
        )

        log_tool_execution(
            tool=tool_name,
            status=status,
            latency_s=latency
        )

def chat_once(prompt: str, system : str, mode: str = "gemini"):
    if mode == "local":
        full_text= f"<|im_start|>system\n{system}<|im_end|>\n<|im_start|>user\n{prompt}<|im_end|>\n<|im_start|>assistant\n"
        inputs =tokenizer(full_text, return_tensors="pt").to(device)

        out =model_local.generate(
            **inputs,
            max_new_tokens = 256,
            do_sample= False,
            pad_token_id = tokenizer.eos_token_id
        )

        new_tokens = out[0][inputs.input_ids.shape[-1]:]
        answer = tokenizer.decode(new_tokens, skip_special_tokens=True)

        return {"text": answer.strip() , "tokens": len(new_tokens), "mode": "local"}

    try:
        def call_gemini():
            return client_gemini.models.generate_content(
                model = GEMINI_MODEL, contents = prompt ,
                config = types.GenerateContentConfig(system_instruction=system, temperature=0.0)
            )

        resp=retry_with_backoff(call_gemini)
        tokens=resp.usage_metadata.total_token_count if resp.usage_metadata else 0
        return {"text": resp.text, "mode": "gemini", "tokens": tokens}

    except Exception:
        return chat_once(prompt, system, mode="local")

@app.post("/ask")
async def chat_endpoint(req: UserRequest):
    t0=time.time()
    user_input= req.prompt
    initial_mode ="local" if USE_LOCAL_MODE else "gemini"
    final_result = {"text": "No answer" , "mode": "error" , "tokens": 0}

    try:
        def get_router():
            return client_gemini.models.generate_content(
                model=GEMINI_MODEL, contents=user_input,
                config=types.GenerateContentConfig(
                    system_instruction= "You are a routing controller. Return ONLY JSON.",
                    response_mime_type = "application/json",
                    response_json_schema = FITNESS_TOOL_SCHEMA
                )
            )

        router_resp=retry_with_backoff(get_router)
        tool_request=ToolCall(**json.loads(router_resp.text)).dict()

    except Exception:
        tool_request= {"tool" : "kb.lookup", "args": {"query": user_input, "top_k": 3}}

    try:
        output = await tool_dispatcher(tool_request)
    except ToolError as e:
        log_to_csv(
            "TOOL_ERROR",
            req.prompt,
            0,
            "n/a",
            0,
            0,
            0,
            "blocked"
        )
        return {
            "answer": f"Tool error: {str(e)}",
            "status": "error",
            "sources": []
        }

    sources = list(set([h['source'] for h in output.get("hits" , [])])) if "hits" in output else ["calculator"]

    try:
        ctx, cites = pack_context(
            [(0.0, h) for h in output["hits"]]
        )

        final_result = chat_once(
            prompt=f"User: {user_input}\nContext:\n{ctx}",
            system=SYSTEM_RULES,
            mode=initial_mode
        )

        answer_text= final_result["text"]
        final_mode = final_result["mode"]

        if "{" in answer_text and "}" in answer_text:
            try:
                json.loads(answer_text)
            except:
                answer_text ="I don't know – no information available in the sources :("

    except Exception as e:
        answer_text = f"Error: {str(e)}"; final_mode = "error"

    response_data={
        "answer": answer_text,
        "latency": round(time.time() - t0, 3),
        "status": "ok",
        "mode": final_mode,
        "tool": tool_request["tool"],
        "sources": sources
    }

    chunks_count = output.get("chunks_count", 0)
    rerank_score = output.get("rerank_score", 0.0)
    tokens_count = final_result.get("tokens", 0)
    log_to_csv("QUERY", req.prompt, chunks_count, final_mode, response_data["latency"], tokens_count, rerank_score, "ok")

    log_retrieval_metrics(
        model= initial_mode,
        docs_count = chunks_count,
        retrieval_s=output.get("retrieval_s", 0.0),
        rerank_s= output.get("rerank_s", 0.0),
        rerank_score = rerank_score
    )

    log_llm_metrics(
        model = final_mode,
        tokens = tokens_count,
        latency_s = time.time() - t0,
        tool_used =True
    )

    return response_data

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)