# Private Refund

Double-click Private Refund.command in the parent folder. Requires Python 3.9+ and the bundled native macOS window. Use annual totals for W-2 boxes 1 and 2. Review imported amounts against the original. Import replaces both fields. Scanned forms may require manual entry.

The Python app uses no network client or saved history. It is not OS-sandboxed. Choose local files outside synced storage. The system clipboard can sync or retain copied questions. Clear resets fields only.

- app.py launches RefundWindow and processes requests over local pipes. Window.swift contains the interface and review step. Rebuild with bash build.sh from this folder.
- privacy.py extracts candidate wages. FileReader.swift and Window.swift use Apple PDFKit and Vision for optional import.
- refund.py uses progressive brackets and standard deductions. It formats public text from validated fields only. Amounts are rounded by default. Never enter identifiers in amount fields.
- For future offline model support, use the rounded public question as model input. Keep the model separate from the calculator and document reader. Require review of generated text before copying.

Run python3 -B -m unittest in this folder. The optional python3 -B check_ui.py test requires a desktop session.

IRS sources
- https://www.irs.gov/filing/federal-income-tax-rates-and-brackets
- https://www.irs.gov/irb/2025-45_IRB
- https://www.irs.gov/newsroom/working-families-tax-cuts-individuals-and-workers

## Optional Qwen review

Calculate, verify the question, check the review box and select **Ask Qwen locally**. The Python worker regenerates the question using only the four form fields and rounding preference. Qwen proposes follow-up questions. Its answer is excluded from copying. Qwen does not extract W-2 values or calculate taxes.

The project launcher ../ollama-local.sh sets HOME, OLLAMA_MODELS, OLLAMA_HOST and OLLAMA_NO_CLOUD for its child processes only. The model is under ../.local-ollama/models. Inference uses ../offline.sb to restrict outbound connections and a short-lived loopback server on 127.0.0.1 port 11439. The app has no cloud fallback. The separate download mode needs internet. No global Ollama settings are changed.

Keep this project out of synced folders for local-only storage. OS backups, clipboard utilities and other local processes are outside this configuration.
