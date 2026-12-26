import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { History } from './api'
import { Table } from './ui'

type Row = History['buckets'][number] & { from: number; to: number; middle: number }

const checks = ({ up, down }: Row) => `${up} of ${up + down} succeeded`

function period({ from, to }: Row) {
  const time = (value: number) => new Date(value).toLocaleTimeString([], { timeStyle: 'short' })
  return `${new Date(from).toLocaleDateString()}, ${time(from)} – ${time(to)}`
}

function Details({ active, payload }: { active?: boolean; payload?: readonly { payload?: Row }[] }) {
  const row = payload?.[0]?.payload
  if (!active || !row) return null
  return (
    <div className="rounded border border-slate-400 bg-white p-2 text-sm shadow">
      <strong>{row.median_ms?.toLocaleString()} ms</strong>
      <div>{checks(row)}</div>
      <div className="text-slate-600">{period(row)}</div>
    </div>
  )
}

/** One tick per day. Evenly spaced ticks would show some dates twice. */
function midnights(start: number, end: number) {
  const ticks = []
  const day = new Date(start)
  for (day.setHours(24, 0, 0, 0); day.getTime() < end; day.setDate(day.getDate() + 1)) {
    ticks.push(day.getTime())
  }
  return ticks
}

/** A point with no neighbors would be invisible, because a line needs two. */
const isolatedDot = (rows: Row[]) =>
  function IsolatedDot({ cx, cy, index = 0 }: { cx?: number; cy?: number; index?: number }) {
    const alone = rows[index - 1]?.median_ms == null && rows[index + 1]?.median_ms == null
    if (rows[index]?.median_ms == null || !alone) return <g key={index} />
    return <circle key={index} cx={cx} cy={cy} r={4} fill="#1d4ed8" />
  }

export function HistoryChart({ history }: { history: History }) {
  const size = history.bucket_seconds * 1000
  const rows = history.buckets.map((bucket): Row => {
    const from = Date.parse(bucket.start)
    return { ...bucket, from, to: from + size, middle: from + size / 2 }
  })
  const start = Date.parse(history.start)
  const end = Date.parse(history.end)
  const byDay = end - start > 1.5 * 86_400_000
  const tick = (value: number) =>
    byDay
      ? new Date(value).toLocaleDateString([], { month: 'short', day: 'numeric' })
      : new Date(value).toLocaleTimeString([], { timeStyle: 'short' })
  const checked = rows.filter((row) => row.up + row.down > 0)

  return (
    <>
      <figure className="mt-4">
        <figcaption className="text-sm text-slate-700">
          Median response time in milliseconds.{' '}
          <span className="bg-red-200 px-1">Shaded</span> periods had failed checks. Gaps had no
          measured response.
        </figcaption>
        <div className="mt-3">
          <ResponsiveContainer width="100%" height={260}>
            <LineChart data={rows} margin={{ top: 8, right: 28, bottom: 0, left: 0 }}>
              <CartesianGrid vertical={false} stroke="#e2e8f0" />
              {rows
                .filter((row) => row.down > 0)
                .map((row) => (
                  <ReferenceArea
                    key={row.from}
                    x1={row.from}
                    x2={row.to}
                    fill="#fecaca"
                    fillOpacity={1}
                  />
                ))}
              <XAxis
                dataKey="middle"
                type="number"
                scale="time"
                domain={[start, end]}
                ticks={byDay ? midnights(start, end) : undefined}
                tickFormatter={tick}
                minTickGap={48}
                stroke="#475569"
                fontSize={12}
              />
              <YAxis
                domain={[0, 'auto']}
                allowDecimals={false}
                width={56}
                stroke="#475569"
                fontSize={12}
              />
              <Tooltip content={Details} isAnimationActive={false} />
              <Line
                dataKey="median_ms"
                stroke="#1d4ed8"
                strokeWidth={2}
                dot={isolatedDot(rows)}
                activeDot={{ r: 4 }}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </figure>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer font-medium">Show as table</summary>
        <Table label="Response times" headings={['Period', 'Median response', 'Checks']}>
          {checked.reverse().map((row) => (
            <tr key={row.from} className="border-b border-slate-200">
              <th scope="row" className="p-2 font-normal whitespace-nowrap">
                {period(row)}
              </th>
              <td className="p-2 tabular-nums">
                {row.median_ms === null ? 'No response' : `${row.median_ms.toLocaleString()} ms`}
              </td>
              <td className="p-2">{checks(row)}</td>
            </tr>
          ))}
        </Table>
      </details>
    </>
  )
}
