import { useQuery } from "@tanstack/react-query";
import {
  flexRender,
  getCoreRowModel,
  useReactTable,
  type ColumnDef,
} from "@tanstack/react-table";
import { ArrowDownToLine, ChevronLeft, ChevronRight, Plus } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useWorkspace } from "../app/session";
import { PublishedChart } from "../components/Chart";
import { OperationForm, type Action } from "../components/OperationForm";
import {
  Badge,
  Button,
  Empty,
  Loading,
  Modal,
  PageTitle,
  Problem,
} from "../components/ui";
import { api, download, row, rows, scalar, type Row } from "../lib/api";
import {
  detailPattern,
  expand,
  getOperation,
  label,
  namedFields,
  paramsFor,
} from "../lib/contracts";
import { sections, type Resource } from "./resourceCatalog";

const additional = [
  ["Stock transactions", "/inventory/transactions"],
  ["Reorder policies", "/inventory/reorder-policies"],
  ["Expiry review", "/expiry"],
  ["Goods receipts", "/goods-receipts"],
  ["Sales dispatches", "/sales-dispatches"],
];
export default function Resources() {
  const location = useLocation();
  const key = location.pathname.replace(/^\/|\/$/g, "");
  const section = sections[key];
  if (!section)
    return (
      <>
        <PageTitle
          title="Page not found"
          description="The requested workspace page could not be found."
        />
        <Link className="button secondary" to="/dashboard">
          Back to dashboard
        </Link>
      </>
    );
  return <SectionView key={key} name={key} section={section} />;
}

function SectionView({
  name,
  section,
}: {
  name: string;
  section: (typeof sections)[string];
}) {
  const [tab, setTab] = useState(0);
  const { source } = useWorkspace();
  return (
    <>
      <PageTitle title={section.title} description={section.description} />
      {(name === "inventory" ||
        name === "purchase-orders" ||
        name === "sales-orders" ||
        name === "batches") && (
        <div className="quick-links">
          {additional
            .filter(([, url]) => url !== "/" + name)
            .map(([text, url]) => (
              <Link className="button secondary" to={url} key={url}>
                {text}
              </Link>
            ))}
        </div>
      )}
      {section.tabs.length > 1 && (
        <nav className="tabs" aria-label={section.title + " views"}>
          {section.tabs.map((item, i) => (
            <Button
              className={i === tab ? "current" : ""}
              kind="quiet"
              key={item.endpoint}
              onClick={() => setTab(i)}
              aria-pressed={i === tab}
            >
              {label(item.label)}
            </Button>
          ))}
        </nav>
      )}
      <ResourceView
        key={source + ":" + section.tabs[tab].endpoint}
        item={section.tabs[tab]}
      />
    </>
  );
}

function ResourceView({
  item,
  inherited = {},
  embedded = false,
}: {
  item: Resource;
  inherited?: Record<string, string>;
  embedded?: boolean;
}) {
  const { source } = useWorkspace();
  const endpoint = item.endpoint;
  const get = getOperation(endpoint);
  const post = getOperation(endpoint, "post");
  const sourceScoped = [...(get?.query ?? []), ...(post?.fields ?? [])].some(
    (field) => ["source", "source_type"].includes(field.name),
  );
  const operationalOnly =
    !sourceScoped &&
    /^(\/products|\/categories|\/warehouses|\/storage-|\/suppliers|\/supplier-|\/batches|\/expiry|\/inventory|\/stock-|\/reorder|\/purchase-orders|\/sales-orders|\/customers|\/goods-receipts|\/sales-dispatches|\/reports\/)/.test(
      endpoint,
    );
  const excluded = operationalOnly && source === "synthetic";
  const [values, setValues] = useState<Record<string, string>>(inherited);
  const [submitted, setSubmitted] = useState<Record<string, string>>(inherited);
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Row>();
  const [detailTab, setDetailTab] = useState("");
  const [result, setResult] = useState<unknown>();
  const [action, setAction] = useState<Action>();
  const [error, setError] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  const path = expand(endpoint, submitted);
  const exportEndpoint = endpoint.endsWith("/export");
  const params = paramsFor(get, source, submitted, page);
  const missing =
    get?.query.some((f) => f.required && !(f.name in params)) ?? false;
  const query = useQuery({
    queryKey: ["resource", endpoint, path, params, source],
    enabled: Boolean(path && get && !exportEndpoint && !missing && !excluded),
    queryFn: async ({ signal }) =>
      (await api.get(path!, { params, signal })).data as unknown,
  });
  const detail = detailPattern(endpoint);
  const detailKey = detail ? namedFields(detail).at(-1) : undefined;
  const recordId =
    selected && detailKey
      ? String(selected.id ?? selected.identifier ?? "")
      : undefined;
  const recordValues =
    detailKey && recordId ? { ...submitted, [detailKey]: recordId } : submitted;
  const detailPath =
    detail && recordId ? expand(detail, recordValues) : undefined;
  const detailQuery = useQuery({
    queryKey: ["detail", detailPath, source],
    enabled: Boolean(detailPath && detail && getOperation(detail)) && !excluded,
    queryFn: async ({ signal }) =>
      (
        await api.get(detailPath!, {
          params: paramsFor(getOperation(detail!), source, {}, 1),
          signal,
        })
      ).data as unknown,
  });
  const record = { ...selected, ...row(detailQuery.data) };
  const envelope = row(query.data);
  const payload = envelope.data ?? query.data;
  const listed = Array.isArray(payload)
    ? rows(payload)
    : rows(row(payload).items);
  const info = row(envelope.freshness);
  const filters = (get?.query ?? []).filter(
    (f) =>
      ![
        "source",
        "source_type",
        "page",
        "page_size",
        "limit",
        "offset",
        "sort_by",
        "sort_order",
        "format",
        "format_name",
      ].includes(f.name),
  );
  const named = namedFields(endpoint).filter((key) => !inherited[key]);
  const pages = Number(row(payload).total_pages ?? envelope.total_pages ?? 0);
  const pageable = get?.query.some(
    (f) => f.name === "page" || f.name === "offset",
  );
  if (excluded)
    return (
      <section className="card">
        <Empty
          title="Operational records only"
          detail="Select the operational source to open this view."
        />
      </section>
    );

  function open(
    pattern: string,
    url: string,
    method: string,
    title: string,
    initial?: Row,
  ) {
    setResult(undefined);
    setAction({
      pattern,
      path: url,
      method,
      title,
      initial,
      onResult: setResult,
    });
  }
  async function saveExport(url: string, format: string) {
    setError(undefined);
    setBusy(true);
    try {
      await download(
        url,
        { ...params, [exportEndpoint ? "format" : "format_name"]: format },
        "inventra-report." + format,
      );
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }
  function actionFor(name: string, pattern: string, url: string, initial: Row) {
    const direct = ["patch", "put", "delete"].includes(name);
    const operation = direct ? pattern : pattern + "/" + name;
    const address = direct ? url : url + "/" + name;
    const method = direct ? name : "post";
    if (getOperation(operation, method))
      return (
        <Button
          key={name}
          onClick={() => open(operation, address, method, label(name), initial)}
        >
          {label(name)}
        </Button>
      );
    return null;
  }
  const primaryTitle = get
    ? "Create record"
    : endpoint.includes("/predict")
      ? "Run prediction"
      : endpoint.includes("/search")
        ? "Search"
        : endpoint.includes("allocation-preview")
          ? "Preview allocation"
          : endpoint.includes("assistant")
            ? "Ask assistant"
            : "Submit request";
  const relatedPattern = detailTab && detail ? detail + "/" + detailTab : "";
  const actionInputs = Object.entries(record).filter(
    ([key]) => !["request_payload", "fingerprint"].includes(key),
  );
  return (
    <section className={embedded ? "embedded" : "card resource"}>
      <div className="panel-header">
        <div>
          <h2>{label(item.label)}</h2>
          {info.status !== undefined && (
            <p>
              Publication freshness <Badge value={info.status} />
            </p>
          )}
        </div>
        {path && post && get && (
          <Button
            kind="primary"
            onClick={() => open(endpoint, path, "post", primaryTitle)}
          >
            <Plus size={16} /> {primaryTitle}
          </Button>
        )}
      </div>
      {(named.length > 0 || filters.length > 0) && (
        <form
          className="filters"
          onSubmit={(e) => {
            e.preventDefault();
            setSubmitted(values);
            setPage(1);
            setSelected(undefined);
            setResult(undefined);
          }}
        >
          {named.map((name) => {
            const choices = (get ?? post)?.path.find(
              (field) => field.name === name,
            )?.values;
            const change = (value: string) =>
              setValues({ ...values, [name]: value });
            return (
              <label key={name}>
                {label(name)}
                {choices ? (
                  <select
                    required
                    value={values[name] ?? ""}
                    onChange={(e) => change(e.target.value)}
                  >
                    <option value="">Select?</option>
                    {choices.map((value) => (
                      <option key={value}>{value}</option>
                    ))}
                  </select>
                ) : (
                  <input
                    required
                    value={values[name] ?? ""}
                    onChange={(e) => change(e.target.value)}
                  />
                )}
              </label>
            );
          })}
          {filters.map((f) => (
            <label key={f.name}>
              {label(f.name)}
              {f.values ? (
                <select
                  required={f.required}
                  value={values[f.name] ?? ""}
                  onChange={(e) =>
                    setValues({ ...values, [f.name]: e.target.value })
                  }
                >
                  <option value="">Selectâ€¦</option>
                  {f.values.map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              ) : (
                <input
                  type={f.kind === "date" ? "date" : "text"}
                  value={values[f.name] ?? ""}
                  required={f.required}
                  onChange={(e) =>
                    setValues({ ...values, [f.name]: e.target.value })
                  }
                />
              )}
            </label>
          ))}
          <Button type="submit">
            {named.length ? "Open view" : "Apply filters"}
          </Button>
        </form>
      )}
      {exportEndpoint && path ? (
        <div className="resource-actions">
          {["csv", "xlsx"].map((format) => (
            <Button
              key={format}
              disabled={busy}
              onClick={() => void saveExport(path, format)}
            >
              <ArrowDownToLine size={16} /> {format.toUpperCase()}
            </Button>
          ))}
        </div>
      ) : !path || missing ? (
        <Empty
          title="Select the required inputs"
          detail="Complete the fields above to load this view."
        />
      ) : !get && post ? (
        <div className="inline-form">
          <OperationForm
            key={path}
            action={{
              pattern: endpoint,
              path,
              method: "post",
              title: primaryTitle,
              onResult: setResult,
            }}
          />
        </div>
      ) : query.isPending ? (
        <Loading />
      ) : query.isError ? (
        <Problem error={query.error} retry={() => void query.refetch()} />
      ) : Array.isArray(payload) || Array.isArray(row(payload).items) ? (
        listed.length ? (
          endpoint === "/automation/workflows" ? (
            <div className="workflow-grid">
              {listed.map((record) => (
                <button
                  type="button"
                  className="card workflow-card"
                  key={String(record.identifier)}
                  onClick={() => setSelected(record)}
                >
                  <span>{scalar(record.identifier)}</span>
                  <strong>{scalar(record.name)}</strong>
                  <small>
                    {scalar(record.schedule)} ? {scalar(record.timezone)}
                  </small>
                  <Badge value={record.enabled ? "Enabled" : "Inactive"} />
                </button>
              ))}
            </div>
          ) : (
            <DataTable
              items={listed}
              columns={item.columns}
              select={setSelected}
            />
          )
        ) : (
          <Empty />
        )
      ) : row(payload).figure ? (
        <>
          <PublishedChart value={row(payload).figure} />
          <details className="chart-data">
            <summary>All published chart data</summary>
            <RecordView value={row(payload).figure} />
          </details>
        </>
      ) : (
        <RecordView value={payload} />
      )}
      {path && get && item.actions && (
        <div className="resource-actions">
          {item.actions.map((name) =>
            actionFor(name, endpoint, path, envelope),
          )}
        </div>
      )}
      {pageable && !query.isPending && !query.isError && (
        <div className="pagination">
          <span>
            Page {page}
            {pages > 0 ? " of " + pages : ""}
          </span>
          <Button
            aria-label="Previous page"
            disabled={page === 1}
            onClick={() => setPage(page - 1)}
          >
            <ChevronLeft size={17} />
          </Button>
          <Button
            aria-label="Next page"
            disabled={pages > 0 ? page >= pages : listed.length < 25}
            onClick={() => setPage(page + 1)}
          >
            <ChevronRight size={17} />
          </Button>
        </div>
      )}
      {Boolean(error) && <Problem error={error} />}
      {result !== undefined && !action && (
        <div className="resource-result">
          <h3>Result</h3>
          <RecordView value={result} />
        </div>
      )}
      {selected && !action && (
        <Modal
          title={String(
            record.name ??
              record.order_number ??
              record.identifier ??
              item.label,
          )}
          description="Inspect the record and supported actions."
          close={() => {
            setSelected(undefined);
            setDetailTab("");
          }}
        >
          {detailQuery.isFetching ? (
            <Loading />
          ) : detailQuery.isError ? (
            <Problem error={detailQuery.error} />
          ) : (
            <RecordView value={Object.fromEntries(actionInputs)} />
          )}
          <div className="resource-actions">
            {detailPath &&
              detail &&
              item.actions?.map((name) =>
                actionFor(name, detail, detailPath, record),
              )}
            {endpoint === "/automation/reports" &&
              recordId &&
              ["json", "csv", "xlsx"].map((format) => (
                <Button
                  disabled={busy}
                  key={format}
                  onClick={() =>
                    void saveExport(
                      "/automation/reports/" +
                        encodeURIComponent(recordId) +
                        "/download",
                      format,
                    )
                  }
                >
                  <ArrowDownToLine size={16} />
                  {format.toUpperCase()}
                </Button>
              ))}
            {detail &&
              item.related
                ?.filter(
                  (s) =>
                    getOperation(detail + "/" + s) ||
                    getOperation(detail + "/" + s, "post"),
                )
                .map((s) => (
                  <Button key={s} onClick={() => setDetailTab(s)}>
                    {label(s)}
                  </Button>
                ))}
          </div>
          {detailTab === "items" &&
            detail &&
            detailPath &&
            rows(record.items).length > 0 && (
              <div className="resource-actions">
                {rows(record.items).map((line) => {
                  const id = String(line.id ?? "");
                  const pattern = detail + "/items/{item_id}";
                  return id && getOperation(pattern, "patch") ? (
                    <div key={id} className="item-actions">
                      <span>{scalar(line.product_id)}</span>
                      <Button
                        onClick={() =>
                          open(
                            pattern,
                            detailPath + "/items/" + encodeURIComponent(id),
                            "patch",
                            "Edit item",
                            line,
                          )
                        }
                      >
                        Edit item
                      </Button>
                      <Button
                        onClick={() =>
                          open(
                            pattern,
                            detailPath + "/items/" + encodeURIComponent(id),
                            "delete",
                            "Remove item",
                          )
                        }
                      >
                        Remove item
                      </Button>
                    </div>
                  ) : null;
                })}
              </div>
            )}
          {relatedPattern && (
            <ResourceView
              key={relatedPattern}
              embedded
              item={{ label: detailTab, endpoint: relatedPattern }}
              inherited={recordValues}
            />
          )}
          {Boolean(error) && <Problem error={error} />}
        </Modal>
      )}
      {action && (
        <Modal
          title={action.title}
          description={
            "Source: " + source + ". Review the details before submitting."
          }
          close={() => setAction(undefined)}
        >
          <OperationForm
            key={action.path + action.method}
            action={action}
            close={() => setAction(undefined)}
          />
          {result !== undefined && <RecordView value={result} />}
        </Modal>
      )}
    </section>
  );
}

function DataTable({
  items,
  columns,
  select,
}: {
  items: Row[];
  columns?: string[];
  select: (row: Row) => void;
}) {
  const definitions = useMemo<ColumnDef<Row>[]>(
    () => [
      ...(
        columns?.filter((key) => items.some((item) => key in item)) ??
        Object.keys(items[0] ?? {})
          .filter((key) => typeof items[0]?.[key] !== "object")
          .slice(0, 7)
      ).map((key) => ({
        id: key,
        accessorFn: (item: Row) => item[key],
        header: label(key),
        cell: ({ getValue }: { getValue: () => unknown }) =>
          [
            "status",
            "lifecycle_status",
            "expiry_status",
            "severity",
            "is_active",
          ].includes(key) ? (
            <Badge value={getValue()} />
          ) : (
            scalar(getValue())
          ),
      })),
      {
        id: "action",
        header: "Details",
        cell: ({ row }) => (
          <Button kind="quiet" onClick={() => select(row.original)}>
            Open
          </Button>
        ),
      },
    ],
    [columns, items, select],
  );
  const table = useReactTable({
    data: items,
    columns: definitions,
    getCoreRowModel: getCoreRowModel(),
  });
  return (
    <div className="table-wrap">
      <table>
        <thead>
          {table.getHeaderGroups().map((group) => (
            <tr key={group.id}>
              {group.headers.map((h) => (
                <th scope="col" key={h.id}>
                  {flexRender(h.column.columnDef.header, h.getContext())}
                </th>
              ))}
            </tr>
          ))}
        </thead>
        <tbody>
          {table.getRowModel().rows.map((r) => (
            <tr key={r.id}>
              {r.getVisibleCells().map((cell) => (
                <td key={cell.id}>
                  {flexRender(cell.column.columnDef.cell, cell.getContext())}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function RecordView({ value, depth = 0 }: { value: unknown; depth?: number }) {
  if (value == null) return <Empty />;
  if (typeof value !== "object")
    return <p className="record-text">{scalar(value)}</p>;
  if (depth >= 3)
    return <pre className="record-json">{JSON.stringify(value, null, 2)}</pre>;
  if (Array.isArray(value))
    return value.length ? (
      <div className="details-list">
        {value.slice(0, 100).map((sub, i) => (
          <RecordView key={i} value={sub} depth={depth + 1} />
        ))}
      </div>
    ) : (
      <Empty />
    );
  const entries = Object.entries(row(value));
  return entries.length ? (
    <dl className="record">
      {entries.map(([key, field]) => (
        <div key={key}>
          <dt>{label(key)}</dt>
          <dd>
            {field && typeof field === "object" ? (
              <RecordView value={field} depth={depth + 1} />
            ) : (
              scalar(field)
            )}
          </dd>
        </div>
      ))}
    </dl>
  ) : (
    <Empty />
  );
}
