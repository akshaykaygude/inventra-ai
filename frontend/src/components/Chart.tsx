import {
  Bar,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { row, rows, scalar, type Row } from "../lib/api";
import { Empty } from "./ui";

const palette = ["#4168ec", "#6657bf", "#258d77", "#a75c21", "#b64e69"];
const values = (value: unknown): unknown[] =>
  Array.isArray(value) ? value : [];
const numbers = (value: unknown): number[] =>
  values(value).filter(
    (n): n is number => typeof n === "number" && Number.isFinite(n),
  );

export function histogram(input: number[]) {
  if (!input.length) return [];
  const min = Math.min(...input),
    max = Math.max(...input);
  if (min === max) return [{ label: String(min), value: input.length }];
  const count = Math.min(12, Math.ceil(Math.sqrt(input.length)));
  const width = (max - min) / count;
  const bins = Array.from({ length: count }, (_, i) => ({
    label: (min + i * width).toLocaleString(undefined, {
      maximumFractionDigits: 2,
    }),
    value: 0,
  }));
  for (const n of input)
    bins[Math.min(count - 1, Math.floor((n - min) / width))].value++;
  return bins;
}

function Box({ trace }: { trace: Row }) {
  const sorted = numbers(trace.x).sort((a, b) => a - b);
  if (!sorted.length) return <Empty title="No observations" />;
  const fraction = (q: number) => {
    const index = (sorted.length - 1) * q;
    const lower = Math.floor(index);
    return (
      sorted[lower] +
      (sorted[Math.min(lower + 1, sorted.length - 1)] - sorted[lower]) *
        (index - lower)
    );
  };
  const stats = [
    sorted[0],
    fraction(0.25),
    fraction(0.5),
    fraction(0.75),
    sorted.at(-1)!,
  ];
  const [min, , , , max] = stats;
  const point = (value: number) =>
    27 + (max === min ? 140 : ((value - min) / (max - min)) * 280);
  return (
    <section className="published-trace">
      <svg
        viewBox="0 0 335 64"
        role="img"
        aria-label="Distribution shown by minimum, quartiles, median, and maximum"
        className="boxplot"
      >
        <line
          x1={point(min)}
          x2={point(max)}
          y1={32}
          y2={32}
          stroke="#4264d9"
          strokeWidth={2}
        />
        <rect
          x={point(stats[1])}
          y={17}
          width={Math.max(1, point(stats[3]) - point(stats[1]))}
          height={30}
          fill="#d8e3ff"
          stroke="#4264d9"
        />
        {[min, stats[2], max].map((x, i) => (
          <line
            key={i}
            x1={point(x)}
            x2={point(x)}
            y1={i === 1 ? 17 : 21}
            y2={i === 1 ? 47 : 43}
            stroke="#4264d9"
            strokeWidth={2}
          />
        ))}
      </svg>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              {[
                "Minimum",
                "Lower quartile",
                "Median",
                "Upper quartile",
                "Maximum",
              ].map((name) => (
                <th key={name}>{name}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              {stats.map((n, i) => (
                <td key={i}>
                  {n.toLocaleString(undefined, { maximumFractionDigits: 3 })}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Heatmap({ trace }: { trace: Row }) {
  const labels = values(trace.x),
    vertical = values(trace.y),
    data = values(trace.z);
  const extent = Math.max(1, ...data.flatMap(numbers).map(Math.abs));
  return (
    <div className="table-wrap">
      <table className="heatmap">
        <thead>
          <tr>
            <th scope="col">Series</th>
            {labels.map((label, i) => (
              <th key={i} scope="col">
                {scalar(label)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {vertical.map((name, i) => (
            <tr key={i}>
              <th scope="row">{scalar(name)}</th>
              {labels.map((_, j) => {
                const value = values(data[i])[j];
                const color =
                  typeof value === "number"
                    ? `rgba(${value < 0 ? "213,78,92" : "62,99,211"},${0.12 + 0.24 * Math.min(1, Math.abs(value) / extent)})`
                    : "transparent";
                return (
                  <td key={j} style={{ backgroundColor: color }}>
                    {scalar(value)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function PieView({ trace }: { trace: Row }) {
  const quantities = values(trace.values);
  const points = values(trace.labels).flatMap((label, index) => {
    const value = quantities[index];
    return typeof value === "number" && Number.isFinite(value)
      ? [{ label: scalar(label), value }]
      : [];
  });
  if (!points.length) return <Empty title="No chart data" />;
  return (
    <>
      <div className="chart">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={points}
              dataKey="value"
              nameKey="label"
              innerRadius={45}
              outerRadius={80}
            >
              {points.map((p, i) => (
                <Cell key={p.label} fill={palette[i % palette.length]} />
              ))}
            </Pie>
            <Tooltip />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <details>
        <summary>View series data</summary>
        <SeriesTable
          labels={["Value"]}
          entries={points.map((item) => ({
            label: item.label,
            s0: item.value,
          }))}
        />
      </details>
    </>
  );
}

function SeriesTable({
  labels,
  entries,
}: {
  labels: string[];
  entries: Row[];
}) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">Label</th>
            {labels.map((name, i) => (
              <th key={i} scope="col">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {entries.map((item, i) => (
            <tr key={i}>
              <td>{scalar(item.label)}</td>
              {labels.map((_, j) => (
                <td key={j}>{scalar(item["s" + j])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function PublishedChart({ value }: { value: unknown }) {
  const spec = row(value);
  const traces = rows(spec.data).slice(0, 8);
  const title = row(row(spec.layout).title).text;
  const first = traces[0];
  if (!first) return <Empty title="No chart data" />;
  let chart;
  if (first.type === "heatmap") chart = <Heatmap trace={first} />;
  else if (first.type === "box") chart = <Box trace={first} />;
  else if (first.type === "pie") chart = <PieView trace={first} />;
  else {
    const byLabel = new Map<string, Row>();
    const labels = traces.map((trace, index) =>
      typeof trace.name === "string" ? trace.name : "Series " + (index + 1),
    );
    traces.forEach((trace, index) => {
      const ys = values(trace.y);
      const points =
        trace.type === "histogram"
          ? histogram(numbers(trace.x))
          : values(trace.x)
              .slice(0, 300)
              .flatMap((x, i) =>
                typeof ys[i] === "number"
                  ? [{ label: scalar(x), value: ys[i] }]
                  : [],
              );
      for (const { label, value } of points)
        byLabel.set(label, {
          ...byLabel.get(label),
          label,
          ["s" + index]: value,
        });
    });
    const entries = [...byLabel.values()];
    const secondary = traces.some((trace) => trace.yaxis === "y2");
    const stacked = row(spec.layout).barmode === "stack";
    chart = entries.length ? (
      <>
        <div className="chart">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={entries}>
              <CartesianGrid vertical={false} stroke="var(--border)" />
              <XAxis dataKey="label" minTickGap={20} />
              <YAxis yAxisId="left" />
              {secondary && (
                <YAxis
                  yAxisId="right"
                  orientation="right"
                  tickFormatter={(value: number) =>
                    Math.round(value * 100) + "%"
                  }
                />
              )}
              <Tooltip />
              {traces.map((trace, i) =>
                trace.type === "bar" || trace.type === "histogram" ? (
                  <Bar
                    key={i}
                    name={labels[i]}
                    yAxisId="left"
                    dataKey={"s" + i}
                    stackId={stacked ? "quantity" : undefined}
                    fill={palette[i % palette.length]}
                  />
                ) : (
                  <Line
                    key={i}
                    name={labels[i]}
                    yAxisId={trace.yaxis === "y2" ? "right" : "left"}
                    dataKey={"s" + i}
                    stroke={palette[i % palette.length]}
                    strokeWidth={2}
                    dot={false}
                  />
                ),
              )}
            </ComposedChart>
          </ResponsiveContainer>
        </div>
        <details>
          <summary>View series data</summary>
          <SeriesTable labels={labels} entries={entries} />
        </details>
      </>
    ) : (
      <Empty title="No observations" />
    );
  }
  return (
    <section className="published-charts">
      {title ? <h3>{scalar(title)}</h3> : null}
      {chart}
    </section>
  );
}
