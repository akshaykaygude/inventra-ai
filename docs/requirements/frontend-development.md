# Frontend development requirements

Inventra AI is a single-Admin portfolio application for inventory, warehousing,
procurement and sales. Provide responsive navigation and source-scoped analytics,
data engineering, model, AI, approval and automation workspaces. The backend
OpenAPI schema is authoritative.

| Route family | API capability |
| --- | --- |
| Dashboard, analytics and reports | Read source-specific publications, freshness, and exports |
| Catalog, facilities, suppliers and customers | CRUD and supported lifecycle operations |
| Batches and inventory | Register batches, review eligibility, preview allocation and post explicit transactions |
| Purchase and sales | Manage drafts and post receipts and dispatches |
| Models, data engineering and RAG | Inspect registered artifacts, run authorized inference and use scoped retrieval |
| Agents, approvals and automation | Run supported workflows and record explicit advisory decisions |
| Inbox and settings | Admin-scoped state and read-only system health |

Use in-memory authentication, explicit source selection, bounded queries,
accessible form controls, safe errors and confirmed consequential actions.
Use fictional isolated data for tests. Account registration, password reset,
capacity, tax, payment, PDF and n8n activation controls lack backend support.
The n8n runtime stays unverified under issue #37.
