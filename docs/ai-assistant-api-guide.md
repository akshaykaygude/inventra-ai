# GenAI API

All routes under `/api/v1/genai` require an active Admin bearer token and an explicit source, in the query string or typed body. Knowledge base, document, conversation, and monitoring routes use bounded pagination. For upload, POST the file bytes to `/knowledge-bases/{id}/documents?source_type=SYNTHETIC&filename=example.md`.

POST `/search/semantic`, `/search/keyword` or `/search/hybrid` with source, knowledge base ID and query. POST `/assistant/chat` with an explicit source and question, an optional knowledge base or conversation ID, and typed report, entity, date and prediction subject fields. Business summaries require an explicit report. Live operational evidence and published synthetic reports remain scoped separately. The assistant can ask for an exact identifier where resolution is ambiguous.
