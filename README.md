# WhatsApp Message Notification Router

An AI-powered WhatsApp message router for multimodal incoming messages.

For each message, it predicts:

- 🔔 `action`: `notify` (interrupt now), `digest` (show later), or `mute` (suppress)
- 🏷️ `message_type`: the category of the message

---

## 🚀 What This System Does

The pipeline combines contextual understanding, multimodal extraction, and decision reasoning.

### 🔄 End-to-End Flow

1. **Context and ingestion**
   - Loads incoming messages and resolves relationships into one context frame.
   - Includes sender profile, group muting state, business relationship status, and prior history.

2. **Multimodal extraction**
   - 🖼️ Images: analyzed locally with RapidOCR-ONNX.
   - 🎙️ Voice notes: transcribed locally with Faster-Whisper ASR.

3. **Analyst pipeline**
   - 🧠 Content Analyst: classifies content category and extracts entities.
   - 🛡️ Trust Analyst: checks spam/scam indicators, domain consistency, and sender reliability.
   - ❤️ User Preference Analyst: scores likely user interest from historical engagement.

4. **Evidence retrieval**
   - Retrieves and ranks historical messages using recency and engagement signals (opens, replies, dismissals).

5. **Decision reasoning**
   - Aggregates urgency, trust, risk, cost, and relevance signals.
   - Uses live Gemini models when `GEMINI_API_KEY` is available.
   - Uses a heuristic rules fallback when no key is present.
   - Applies a strict safety override: scam or spam routes to `mute`.

6. **Calibration**
   - Standardizes final confidence using schema validation and contradiction checks.

7. **Complete output behavior**
   - Writes 100% of prediction rows to `dataset/output.csv`.
   - Verifies row counts match inputs.
   - Writes warning logs to `outputs/logs/evaluation_audit.json`.

8. **Caching**
   - Uses a SQLite dual-tier cache:
   - Tier-1: full-prediction replay
   - Tier-2: OCR, Whisper, and LLM component results
   - Uses WAL mode for thread-safe concurrent execution.

---

## 🧭 Repository Structure

```text
.
├── code/
│   └── main.py                     # Entrypoint wrapper that configures runtime paths and forwards CLI calls.
├── src/
│   ├── main.py                     # Core runner orchestrating pipeline ingestion, batch execution, and reports.
│   ├── config.py                   # Parser for configurations (parses JSON-compatible YAML configs).
│   ├── analysts/                   # Specific signal evaluation agents (Content, Trust, User Preference).
│   ├── cache/                      # Caching logic (Tier-1 prediction replay and SQLite Tier-2 component cache).
│   ├── context/                    # Builders aggregating relational data into contextual frames.
│   ├── evaluation/                 # Gate validation, contradiction checks, and offline stats evaluation.
│   ├── ingestion/                  # Loaders parsing CSV files and joining context tables.
│   ├── llm/                        # Gemini Client interface and purpose-based ModelRouter.
│   ├── media/                      # Local ONNX RapidOCR and Whisper audio transcription services.
│   ├── orchestrator/               # Execution manager orchestrating flow through analysts and reasoners.
│   ├── output/                     # Output formatter writing serialized predictions directly to output.csv.
│   ├── reasoning/                  # Signal aggregators, DecisionReasoner, and ConfidenceEngine.
│   ├── retrieval/                  # Recency-weighted and engagement-ranked historical evidence retriever.
│   └── state/                      # Standard schemas for context and data state representations.
├── configs/                        # System configurations (model routing mapping and parameters).
├── prompts/                        # Versioned agent prompts (Content, Trust, Reasoner, and Repair).
├── dataset/                        # Input datasets, media folders, and predictions CSV output.
├── outputs/                        # Logs, evaluation reports, and confidence metrics reports.
└── tests/                          # 26 unit tests verifying all media, cache, context, and reasoning layers.
```

---

## ⚙️ Prerequisites And Setup

### ✅ Requirements

- Python 3.10+
- Internet connection only if you run live Gemini API routing
- Rules fallback works fully offline

### 🧪 Setup

1. **Create and activate a virtual environment**

```bash
# Windows (PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
```

2. **Install dependencies**

```bash
pip install -r requirements.txt
```

3. **Configure API key (optional)**

- Copy `.env.example` to `.env`, or place your key directly in `.env.example`:

```text
GEMINI_API_KEY=your_actual_api_key_here
```

- Key lookup order is: `os.environ`, then `.env`, then `.env.example`.

---

## 🏃 Run And Evaluate

### ▶️ Run prediction pipeline

Processes `dataset/messages.csv` and writes predictions to `dataset/output.csv`:

```bash
python code/main.py --run
```

Generated outputs:

- `dataset/output.csv` (predictions template fully written)
- `outputs/logs/cache_metrics.json` (cache hits/misses audit)
- `outputs/evals/confidence_report.json` (confidence distribution stats)
- `outputs/logs/evaluation_audit.json` (validation warning logs)

### 📊 Run offline evaluation

Evaluates routing predictions against 30 ground-truth examples in `dataset/sample_messages.csv`:

```bash
python code/main.py --eval
```

Generated output:

- `outputs/evals/sample_eval.json` (joint accuracy, recall, exact match)

### 🧰 Run unit tests

Runs all 26 verification tests:

```bash
python -m unittest discover -s tests -v
```

---

## ⚖️ Design Tradeoffs And Known Limitations

1. **Local media processing**
   - First-time local OCR and Whisper runs are CPU intensive.
   - Mitigation: permanent Tier-2 SQLite caching.

2. **Concurrency constraints**
   - SQLite uses `check_same_thread=False` and WAL mode.
   - This supports thread-safe concurrent reads/writes from a ThreadPoolExecutor with 3 worker threads.

3. **Runtime model mapping**
   - Standard config targets `gemini-2.5-flash-lite` for classification.
   - If that model is restricted on new API accounts, ModelRouter maps it to `gemini-3.1-flash-lite` at runtime.

4. **Lossless evaluation gate**
   - Predictions with validation warnings are still written to `output.csv`.
   - Warnings are logged in `outputs/logs/evaluation_audit.json` for manual review.
