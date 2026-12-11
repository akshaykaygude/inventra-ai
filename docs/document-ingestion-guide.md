# Document ingestion

Uploads accept bounded binary bodies with a filename query parameter. Supported formats are PDF, DOCX, TXT, Markdown and CSV. PDF uses PyMuPDF with real page numbers. DOCX uses heading and paragraph order and represents tables row by row. CSV rows retain named columns. Markdown headings supply section context. Text formats require UTF-8. Scanned PDFs with insufficient extractable content report OCR required.

The parser rejects unsafe filenames, malformed signatures, ZIP entry limits, high compression ratios, macro and embedded-object components, excessive text and page counts. Raw uploads are transient. Chunks are published transactionally under server-assigned UUIDs with source and version provenance. Use the CLI for larger approved batches.
