/* Small SVG charts: no chart library needed for two shapes. */

export function Bars({ data, target }: { data: { label: string; value: number }[]; target: number }) {
  const width = 720;
  const height = 220;
  const max = Math.max(target * 1.25, ...data.map((d) => d.value), 1);
  const step = width / data.length;
  const y = (value: number) => height - (value / max) * height;
  const every = data.length > 10 ? 5 : 1;
  return (
    <svg className="chart" viewBox={`0 0 ${width} ${height + 24}`} role="img" aria-label="Calories per day">
      {data.map((d, i) => (
        <g key={d.label + i}>
          <rect
            className={d.value > target ? "bar bar--over" : "bar"}
            x={i * step + step * 0.18}
            y={y(d.value)}
            width={step * 0.64}
            height={height - y(d.value)}
            rx={3}
          >
            <title>{`${d.label}: ${d.value} kcal`}</title>
          </rect>
          {(data.length - 1 - i) % every === 0 ? (
            <text className="chart__label" x={i * step + step / 2} y={height + 17} textAnchor="middle">
              {d.label}
            </text>
          ) : null}
        </g>
      ))}
      <line className="chart__target" x1={0} x2={width} y1={y(target)} y2={y(target)} />
      <text className="chart__label" x={width} y={y(target) - 6} textAnchor="end">
        daily norm {target}
      </text>
    </svg>
  );
}

export function Line({ data, unit }: { data: { label: string; value: number }[]; unit: string }) {
  if (data.length < 2) return <p className="muted">Log at least two entries to see the trend.</p>;
  const width = 720;
  const height = 180;
  const values = data.map((d) => d.value);
  const min = Math.min(...values) - 0.5;
  const max = Math.max(...values) + 0.5;
  const x = (i: number) => 8 + (i / (data.length - 1)) * (width - 16);
  const y = (value: number) => height - ((value - min) / (max - min)) * height;
  return (
    <svg className="chart" viewBox={`0 0 ${width} ${height + 24}`} role="img" aria-label="Weight over time">
      <polyline className="chart__line" points={data.map((d, i) => `${x(i)},${y(d.value)}`).join(" ")} />
      {data.map((d, i) => (
        <circle className="chart__dot" key={d.label + i} cx={x(i)} cy={y(d.value)} r={3}>
          <title>{`${d.label}: ${d.value} ${unit}`}</title>
        </circle>
      ))}
      <text className="chart__label" x={0} y={height + 17}>{data[0].label}</text>
      <text className="chart__label" x={width} y={height + 17} textAnchor="end">
        {data[data.length - 1].label}
      </text>
    </svg>
  );
}
