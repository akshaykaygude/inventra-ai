import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { row, rows, scalar } from "../lib/api";
import { Empty } from "./ui";

const palette = ["#4168ec", "#6657bf", "#258d77", "#a75c21", "#b64e69"];
export function PublishedChart({ value }: { value: unknown }) {
  const traces = rows(row(value).data);
  if (!traces.length) return <Empty title="No chart data" />;
  return (
    <div className="published-charts">
      {traces.slice(0, 8).map((trace, index) => {
        const keys = Array.isArray(trace.labels)
          ? trace.labels
          : Array.isArray(trace.x)
            ? trace.x
            : [];
        const values = Array.isArray(trace.values)
          ? trace.values
          : Array.isArray(trace.y)
            ? trace.y
            : [];
        const points = keys
          .slice(0, 300)
          .flatMap((key, i) =>
            typeof values[i] === "number" && Number.isFinite(values[i])
              ? [{ label: scalar(key), value: values[i] }]
              : [],
          );
        if (!points.length) return null;
        const type = scalar(trace.type);
        return (
          <section className="published-trace" key={index}>
            <h3>{trace.name ? scalar(trace.name) : "Published series"}</h3>
            <div className="chart">
              <ResponsiveContainer width="100%" height="100%">
                {type === "pie" ? (
                  <PieChart>
                    <Pie
                      data={points}
                      dataKey="value"
                      nameKey="label"
                      innerRadius={48}
                      outerRadius={81}
                    >
                      {points.map((point, i) => (
                        <Cell
                          key={point.label}
                          fill={palette[i % palette.length]}
                        />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                ) : type === "bar" ? (
                  <BarChart data={points}>
                    <CartesianGrid vertical={false} stroke="var(--border)" />
                    <XAxis dataKey="label" minTickGap={20} />
                    <YAxis />
                    <Tooltip />
                    <Bar
                      dataKey="value"
                      fill={palette[index % palette.length]}
                      radius={[4, 4, 0, 0]}
                    />
                  </BarChart>
                ) : (
                  <LineChart data={points}>
                    <CartesianGrid vertical={false} stroke="var(--border)" />
                    <XAxis dataKey="label" minTickGap={20} />
                    <YAxis />
                    <Tooltip />
                    <Line
                      dataKey="value"
                      stroke={palette[index % palette.length]}
                      strokeWidth={2}
                      dot={false}
                    />
                  </LineChart>
                )}
              </ResponsiveContainer>
            </div>
            <details>
              <summary>View series data</summary>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Label</th>
                      <th>Value</th>
                    </tr>
                  </thead>
                  <tbody>
                    {points.map((point, i) => (
                      <tr key={i}>
                        <td>{point.label}</td>
                        <td>{point.value}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          </section>
        );
      })}
    </div>
  );
}
