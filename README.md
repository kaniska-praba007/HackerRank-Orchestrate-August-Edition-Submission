# WhatsApp Message Notification Router

An AI-powered system designed to run as a message notification router for WhatsApp. For every multimodal incoming message, it decides the most appropriate action (`notify` to interrupt the user now, `digest` to show later, or `mute` to suppress) and categorizes its `message_type`.

---

## 1. Project Overview & Approach

The router utilizes a layered analysis architecture to evaluate incoming messages using contextual metadata, historical engagement, and multimodal media.

### Core Logic Flow:
1. **Context & Ingestion**: Reads incoming messages and resolves their relationships (sender profile, group muting state, business relationship status, and previous message history) into a unified context frame.
2. **Multimodal Extraction**: 
   * **Images** are analyzed locally using a RapidOCR-ONNX text extractor.
   * **Voice Notes** are transcribed locally using a Faster-Whisper ASR model.
3. **Analyst Pipeline**: Feeds data to three specialized analysis layers:
   * *Content Analyst*: Classifies content category and extracts key entities.
   * *Trust Analyst*: Evaluates spam/scam indicators, domain match consistency, and sender reliability.
   * *User Preference Analyst*: Scores interest and engagement probabilities based on historical interaction logs.
4. **Evidence Retrieval**: Retrieves and ranks prior historical messages based on recency and engagement signals (opens, replies, dismissals) to serve as supporting evidence.
5. **Decision Reasoning**: 
   * Aggregates all signal scores (urgency, trust, risk, cost, relevance).
   * Executes decision reasoning (using live Gemini models if `GEMINI_API_KEY` is provided, or a heuristic rule-based fallback if no key is present).
   * Enforces global safety overrides (scam or spam classifications are strictly mapped to the `mute` action, overriding any conflicting notifications).
6. **Calibration**: Standardizes final prediction confidence levels based on schema validation and contradiction checks.
7. **Complete Output**: Writes 100% of prediction rows directly to `dataset/output.csv`, asserting row counts match inputs, and writing warning logs separately to `outputs/logs/evaluation_audit.json`.
8. **Caching**: Utilizes a SQLite-backed dual-tier cache (Tier-1 full-prediction replay and Tier-2 component caching for OCR/Whisper/LLM results) configured with WAL-mode for thread-safe concurrent execution.

---

## 2. Repository Structure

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

## 3. Prerequisites & Setup

### Environment Requirements
* **Python**: 3.10 or higher
* **Active Internet Connection**: Required only when running the live Gemini API pipeline (rule-based fallback runs fully offline).

### Setup Instructions
1. **Create and Activate a Virtual Environment**:
   ```bash
   # Windows (PowerShell)
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1

   # macOS / Linux
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure API Key (Optional)**:
   * Copy `.env.example` to `.env` or write your key directly in `.env.example`:
     ```text
     GEMINI_API_KEY=your_actual_api_key_here
     ```
   * *Note: The system automatically searches for your key in `os.environ`, `.env`, and `.env.example` in that order.*

---

## 4. Execution & Evaluation Steps

### Run the Prediction Pipeline
To process the messages in `dataset/messages.csv` and write predictions directly to `dataset/output.csv`:
```bash
python code/main.py --run
```
*Outputs generated:*
* `dataset/output.csv` (predictions template fully written)
* `outputs/logs/cache_metrics.json` (caching hits & misses audit)
* `outputs/evals/confidence_report.json` (confidence distribution statistics)
* `outputs/logs/evaluation_audit.json` (validation gate warning logs)

### Run the Offline Evaluation
To evaluate routing predictions against the 30 ground-truth examples in `dataset/sample_messages.csv`:
```bash
python code/main.py --eval
```
*Outputs generated:*
* `outputs/evals/sample_eval.json` (joint accuracy, recall, and exact match reports)

### Run Unit Tests
To run all 26 verification tests:
```bash
python -m unittest discover -s tests -v
```

---

## 5. Design Tradeoffs & Known Limitations

1. **Local Media Processing**: Running local OCR and Whisper transcription is CPU-intensive on the first execution. To mitigate latency, results are cached permanently in the SQLite Tier-2 database.
2. **Concurrency Constraints**: SQLite database access uses `check_same_thread=False` and WAL (Write-Ahead Logging) to allow thread-safe concurrent reads/writes from the orchestrator's ThreadPoolExecutor (configured with 3 worker threads).
3. **Model Selection Runtime Mapping**: The standard models config specifies `gemini-2.5-flash-lite` for classification. To prevent failures on new API accounts where `2.5-flash-lite` is restricted, `ModelRouter` automatically and transparently maps those requests to `gemini-3.1-flash-lite` at runtime.
4. **Lossless Evaluation Gate**: In accordance with completeness rules, any predictions flagged by validation warnings are written to `output.csv` normally instead of skipped, with warnings logged separately in `outputs/logs/evaluation_audit.json` for manual analysis.
