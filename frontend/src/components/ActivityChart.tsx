import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

interface ActivityChartProps {
  data: Array<{
    time: string;
    requests: number;
  }>;
  loading?: boolean;
  error?: string | null;
}

export default function ActivityChart({
  data,
  loading = false,
  error = null,
}: ActivityChartProps) {
  return (
    <section className="dashboard-panel activity-panel">
      <div className="section-heading">
        <div>
          <h3 className="panel-heading">RECORDED INFERENCE ACTIVITY</h3>
          <p className="panel-subtitle">
            Latest 20 loaded records in chronological order, from a maximum of 100.
          </p>
        </div>
        <span className="simulation-label" style={{ borderColor: 'rgba(49,216,242,.2)', color: '#65dcec' }}>
          API DATA
        </span>
      </div>

      {loading ? (
        <div className="table-empty">Loading recorded inference activity...</div>
      ) : error ? (
        <div className="table-empty">Recorded inference activity could not be loaded.</div>
      ) : data.length === 0 ? (
        <div className="table-empty">No inference activity is available yet.</div>
      ) : (
        <div className="activity-chart">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data} margin={{ top: 8, right: 12, left: -18, bottom: 3 }}>
              <defs>
                <linearGradient id="activityGradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#24c7ed" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#24c7ed" stopOpacity={0.01} />
                </linearGradient>
              </defs>

              <CartesianGrid
                stroke="rgba(116,160,188,.13)"
                strokeDasharray="3 5"
                vertical={false}
              />

              <XAxis
                dataKey="time"
                tick={{ fill: '#718da3', fontSize: 9 }}
                tickLine={false}
                axisLine={false}
                minTickGap={22}
              />

              <YAxis
                allowDecimals={false}
                tick={{ fill: '#718da3', fontSize: 9 }}
                tickLine={false}
                axisLine={false}
              />

              <Tooltip
                contentStyle={{
                  background: '#0b1c2c',
                  border: '1px solid rgba(49,216,242,.25)',
                  borderRadius: 8,
                  color: '#e3f6ff',
                  fontSize: 11,
                }}
                labelStyle={{ color: '#87a9bf' }}
              />

              <Area
                type="monotone"
                dataKey="requests"
                name="Recorded requests"
                stroke="#31d8f2"
                strokeWidth={2}
                fill="url(#activityGradient)"
                activeDot={{ r: 4, fill: '#8af1ff', stroke: '#0b1c2c' }}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}