# Private Tax Assistant

A macOS app that turns US tax documents into a financial summary you can review before sharing. Import several forms, check the extracted amounts by tax year, and copy a summary or a question for a tax discussion. The app never posts to ChatGPT automatically.

**Start with synthetic documents.** The app selects financial fields for a new summary. It does not redact your original PDF. Exact amounts, filing status and location can still identify you.

## Quick start on macOS

Use macOS 14 or later, a Swift toolchain with the macOS SDK, Python 3.9 or later, and Docker Desktop with the `desktop-linux` context. Start Docker Desktop first. The initial build downloads public base images. The basic workflow works without model weights.

```bash
git clone https://github.com/anudeepreddy0555/private-tax-assistant.git
cd private-tax-assistant
bash python_app/build.sh
bash container/build.sh
bash "Private Refund Offline.command"
```

Look for **Private refund · Offline container** in the window. On subsequent runs, double-click **Private Refund Offline.command**. The separate **Private Refund.command** launcher runs the Python worker directly on the Mac without Docker isolation.

To try the app without a document, select 2025 and Single, enter 82000 for annual wages and 9000 for federal withholding, then select **Generate summary**.

## Review a batch

1. Choose **Import documents**. Use Command-click or Shift-click to select files. The reader accepts PDF, UTF-8 TXT, PNG, JPEG and HEIC. Try **Import with OCR** for a scanned or incomplete PDF.
2. Check the year and filing status. Assign a year to forms under **Needs review**. Only included forms in the selected year contribute to the summary.
3. Verify each amount against the original. Possible duplicates start excluded. Check property tax reported on both a mortgage statement and a tax bill.
4. Choose **Income and withholding only** for a shorter summary. Turn it off to include supplemental amounts. State details are private by default. Changing these settings clears the previous preview.
5. Generate the summary, review it, then choose **Copy totals only** or **Copy with question**. A partial summary marks missing W-2 amounts as unavailable. Correct them before relying on an estimate.

## Document coverage

| Document | Selected fields |
| --- | --- |
| W-2 | Wages, federal withholding, state and state withholding |
| 1099-INT and 1099-DIV | Interest, ordinary and qualified dividends, capital gain distributions, withholding |
| 1099-B and consolidated brokerage statements | Proceeds, basis, wash-sale adjustments, reported gains or losses by holding period |
| 1099-NEC, MISC, R, G and K | Selected compensation, income, distribution, payment and withholding fields |
| Mortgage Form 1098 | Interest, outstanding principal, points, mortgage insurance premiums and labeled property tax payments |
| Property tax statements and donation receipts | Billed and paid amounts, balances, assessments and contributions |

Use one form per file, except for consolidated brokerage statements. The reader limits each file to under 25 MB, 12 PDF pages and 100,000 extracted characters. Brokerage layouts and OCR quality vary. If a broker statement is unrecognized, try **Read as 1099-B**, confirm its year, verify the annual figures and select **Include**. Avoid counting both a consolidated statement and its individual sections.

**Estimate limits.** The federal refund estimate uses W-2 wages, federal withholding and the regular standard deduction for 2025 or 2026. Other forms contribute to the summary. The app does not reconcile trades, calculate capital gains or state tax liability, or prepare a complete tax return. Withholding is a payment toward tax, and the final liability can differ.

## Architecture and privacy

See the [high-level architecture](ARCHITECTURE.md) for the system diagram, data flow, privacy boundaries and source code map.

```text
Mac: SwiftUI → PDFKit / Vision → extracted text and word positions
                                     ↓ JSON via standard input
Docker: temporary Python worker → field extraction → year and state totals
                                     ↓ JSON via standard output
Mac: editable review → optional local Qwen review or manual copy
```

- [Window.swift](python_app/Window.swift) manages imports and review. [FileReader.swift](python_app/FileReader.swift) reads documents on the Mac. Unmasked text is available in memory through **Reveal original**.
- [documents.py](python_app/documents.py), [privacy.py](python_app/privacy.py) and [jurisdictions.py](python_app/jurisdictions.py) interpret labels and coordinates. [refund.py](python_app/refund.py) handles the wage-based calculation.
- [The container launcher](container/run.sh) uses a temporary container with external networking disabled, a read-only root filesystem and Docker output logging disabled. [The worker](container/worker.py) checks active interfaces before reading input.
- The Mac application, Docker Desktop, backups, cloud file sync and clipboard managers sit outside the container boundary. Choose locally stored files. Never include real tax forms, screenshots, keys or model weights in commits or bug reports.

## Optional local AI

**Ask Qwen locally** suggests follow-up questions from the reviewed financial prompt. Document extraction uses Python rules and Apple frameworks. The model does not receive the original file.

For the offline launcher, the image includes Ollama. To download the model once, run the following from the project root with internet access. This setup step uses a separate container with networking enabled and mounts only the model directory.

```bash
mkdir -p .local-ollama/models
docker --context desktop-linux run --rm --user "$(id -u):$(id -g)" \
  -e HOME=/tmp -e OLLAMA_MODELS=/models -e OLLAMA_NO_CLOUD=1 \
  -e OLLAMA_HOST=127.0.0.1:11439 \
  --mount "type=bind,src=$PWD/.local-ollama/models,dst=/models" \
  --entrypoint /bin/sh private-refund:offline \
  -c 'ollama serve & sleep 3; ollama pull qwen3-vl:8b'
```

Skip the download if the project already contains the model. During review, the offline launcher mounts the weights read-only and runs inference on loopback inside the network-disabled container. CPU inference can take several minutes.

## Development and tests

Run from the repository root. The following checks use synthetic fixtures.

```bash
(cd python_app && python3 -B -m unittest)
bash python_app/tests/check_pdf.sh
bash container/check.sh
python3 -B container/check_documents.py
```

Rebuild with `bash python_app/build.sh` after changing Swift and `bash container/build.sh` after changing Python worker code. The root-level `Draft.swift` and `build.sh` belong to the earlier prototype.
