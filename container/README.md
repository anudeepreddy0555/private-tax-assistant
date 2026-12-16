# Private Refund offline worker

Start Docker Desktop, then open **Private Refund Offline.command** in the project root. The window heading should say **Private refund · Offline container**. The original launcher still uses the Mac worker.

The Mac window reads the selected document with PDFKit or Vision. Text and positions pass through standard input to a temporary Linux worker. JSON comes back on standard output. Only the local review step mounts the project model directory read-only. That step regenerates the question from form fields and sends it to Qwen inside the same container. No host port is published. CPU inference may take several minutes.

The runtime script sets Docker network mode to none and disables automatic pulling, Docker output logs and writes to the root filesystem. The entrypoint checks active network interfaces before reading input. Docker Desktop manages VM storage and build caches separately. Host applications, Docker Desktop itself, cloud file sync and the clipboard are outside these restrictions.

From the project root, rebuild after Python changes with `bash container/build.sh`. The first build needs internet for the public base images. Test with `bash container/check.sh`. The image tag is `private-refund:offline`. Model weights are excluded from the image. A local copy of qwen3-vl:8b is required under .local-ollama/models for optional review.

## Importing multiple forms

Choose Import documents or Import with OCR and use Command-click or Shift-click to select several files. Use a separate file for each form. Review the tax year manually. Each file has an independent card, including failures. Raw text remains in memory until the card is removed, Clear is clicked, or the window is closed.

Included W-2 cards replace manual totals while selected. Correct the fields on each card before previewing. Possible duplicates start excluded and can be included if the records are distinct. Excluding all W-2 cards restores manual entry. Additional documents only affect the question.

Verify each card, especially when paid and billed amounts differ. Blank fields are omitted. Remove duplicates, including property tax reported on both mortgage and property tax statements. Verify the selected year manually. The question includes all nonblank amounts from the cards. The numerical estimate covers W-2 wages only. Local Qwen receives the reviewed question and suggests follow-up questions.

Run python3 -B container/check_documents.py from the project root to check all five formats in Docker with synthetic examples.

### Brokerage statements

Import a 1099-B or a consolidated 1099 as one file. Check the year and compare each amount with the annual summary from your trading account. Confirm that the proceeds and cost basis cover the same transactions. Reported losses use a minus sign. Do not import both the combined statement and the same data as individual statements. For an unidentified file, choose Read as 1099-B, verify the amounts manually and select Include. The app does not reconcile individual trades or compute capital gains tax. Brokerage fields are for the reviewed question only.
