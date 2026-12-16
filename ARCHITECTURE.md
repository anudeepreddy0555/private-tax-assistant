# Private Tax Assistant architecture

Private Tax Assistant runs on one Mac. The SwiftUI window owns the review session. Python turns document text into editable financial fields and generates summaries. An optional local model proposes follow-up questions. The user decides what to copy and where to share it.

## System overview

The offline launcher starts a fresh Docker container for each worker request. The diagram shows the three request types together. They run at different times.

```mermaid
flowchart TB
    subgraph Host["macOS"]
        File["User-selected PDF, image or text"]
        Reader["PDFKit and Apple Vision"]
        UI["SwiftUI review session"]
        Clipboard["Mac clipboard"]
        Weights["Local Qwen model files"]
        File --> Reader
        Reader -->|"Text and word positions"| UI
        UI -->|"User reviews and copies"| Clipboard
    end

    subgraph Worker["Temporary Docker worker · external networking disabled"]
        Guard["Check interfaces and Ollama settings"]
        Router["Python request handler"]
        Extract["Detect form, fields, year and state"]
        Summary["Validate amounts and build summary"]
        Estimate["W-2 federal estimate"]
        Model["Ollama and Qwen3-VL 8B"]
        Guard --> Router
        Router -->|"Import"| Extract
        Router -->|"Preview or local review"| Summary
        Summary -->|"Eligible W-2 inputs"| Estimate
        Summary -->|"Reviewed question only"| Model
    end

    UI -->|"JSON via stdin"| Guard
    Extract -->|"Editable values via stdout"| UI
    Summary -->|"Private and shareable text via stdout"| UI
    Estimate -->|"Estimate via stdout"| UI
    Weights -.->|"Read-only mount during review"| Model
    Model -->|"Follow-up questions via stdout"| UI
```

The app has no automatic posting step. Pasting the clipboard into an external service is a separate user action.

## What crosses the container boundary?

| Request | Data sent from the Mac | Result returned to the window |
| --- | --- | --- |
| Import | Extracted text, potentially including identifiers, and word coordinates | Form type, tax year, state rows, recognized amounts and conflicts |
| Preview | Selected year, filing status, W-2 totals, included supplemental fields, state rows and sharing preferences | Exact private totals, shareable summary, suggested question and any available wage-based estimate |
| Ask Qwen locally | The same structured preview inputs with a review flag | Follow-up questions generated from the shareable prompt |

The file reader opens the original on macOS. The container receives the extracted content over a pipe. The model receives only the prompt that Python regenerates from the reviewed fields. Form recognition, field mapping and arithmetic run without the model.

## How a batch becomes a summary

1. **Read each file.** PDFKit extracts selectable text. Vision handles images, PDF pages without text and explicit OCR retries. The app preserves word positions for tables.
2. **Identify fields.** Python uses headings, box numbers and layout rules. It returns selected financial fields. Ambiguous amounts can require correction.
3. **Review by year.** SwiftUI groups cards by tax year, flags likely duplicates and lets the user edit or exclude individual records. Unassigned years stay out of the selected totals.
4. **Aggregate once.** SwiftUI combines W-2 wages and withholding. Python groups supplemental amounts by form and field. The income view counts ordinary dividends once and uses reported trading gains or losses rather than gross proceeds.
5. **Separate private and shared output.** Exact figures remain available for local review. Rounding and optional state disclosure control the shared text. Changes to inputs reset approval. Missing W-2 totals can produce a partial summary without a refund estimate.

For example, a batch with two W-2s and a consolidated brokerage statement produces one wage total for the selected year. Brokerage income appears in the summary. The federal estimate still covers only W-2 wages and withholding.

## Runtime and privacy boundaries

| Component | Offline launcher | Native launcher |
| --- | --- | --- |
| Window and file reading | macOS | macOS |
| Python worker | Temporary Linux container | Local Python process |
| Optional inference | Ollama inside the container | Local Ollama under the [macOS sandbox profile](offline.sb) |
| Network controls | Docker network set to none, plus a worker startup check | The sandbox profile applies only to the model server |

The [container launcher](container/run.sh) disables image pulls, drops Linux capabilities, disables Docker output logging and uses a read-only root filesystem with temporary writable space. Model weights are mounted read-only for review. Ollama listens on loopback. The app has no cloud inference fallback.

Initial image and model downloads need internet access. Docker manages images and caches outside the repository. The container restrictions do not cover the host UI, file synchronization, backups or clipboard utilities. Raw text can be revealed in the window. Removing a card or clearing the session does not guarantee secure memory erasure.

## Code map

| Responsibility | Entry points |
| --- | --- |
| Window, batch state and worker transport | [Window.swift](python_app/Window.swift) |
| PDF, image and text ingestion | [FileReader.swift](python_app/FileReader.swift) |
| Container startup and request dispatch | [worker.py](container/worker.py), [app.py](python_app/app.py) |
| Classification, brokerage parsing and summaries | [documents.py](python_app/documents.py) |
| W-2 field extraction and jurisdiction detection | [privacy.py](python_app/privacy.py), [jurisdictions.py](python_app/jurisdictions.py) |
| Federal wage estimate | [refund.py](python_app/refund.py) |
| Optional local model lifecycle | [local_model.py](python_app/local_model.py) |

See the [README](README.md) for installation, supported forms, limitations and test commands.
