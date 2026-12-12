# Frontend architecture

The React application uses Vite with strict TypeScript. A protected route shell
loads the dashboard and resource views on demand. The resource catalog selects
backend operations and an OpenAPI metadata generator supplies form and filter
fields. TanStack Query owns remote state. Form state stays in React Hook Form.

```mermaid
flowchart LR
    Browser[Admin browser] --> Router[Protected React routes]
    Router --> Query[TanStack Query]
    Router --> Forms[Validated forms]
    Query --> Client[Same-origin Axios client]
    Forms --> Client
    Client --> API[FastAPI]
    API --> DB[(PostgreSQL with pgvector)]
```

Inventory calculations, source permissions and business transitions remain
authoritative on the backend. Chart values and data freshness come from published
reports. A workbench view can display recorded structures even when a specialized
visualization is unavailable.
