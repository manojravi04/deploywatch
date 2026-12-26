import type { ComponentProps, ReactNode } from 'react'
import { Link } from 'react-router'

export const focus =
  'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700'

export function Button({ primary, ...props }: ComponentProps<'button'> & { primary?: boolean }) {
  const color = primary
    ? 'bg-blue-700 text-white hover:bg-blue-800'
    : 'border border-slate-400 text-slate-800 hover:bg-slate-100 aria-pressed:border-blue-700 aria-pressed:bg-blue-50 aria-pressed:text-blue-900'
  return (
    <button
      type="button"
      {...props}
      className={`rounded px-3 py-1.5 text-sm font-medium disabled:opacity-60 ${color} ${focus}`}
    />
  )
}

export function TextLink(props: ComponentProps<typeof Link>) {
  return <Link {...props} className={`text-blue-800 underline hover:text-blue-950 ${focus}`} />
}

export const inputStyle = `mt-1 block w-full rounded border border-slate-500 bg-white px-2 py-1.5 font-normal ${focus}`

export function Field({ label, ...props }: ComponentProps<'input'> & { label: string }) {
  return (
    <label className="block text-sm font-medium text-slate-800">
      {label}
      <input required {...props} className={inputStyle} />
    </label>
  )
}

export function ErrorMessage({ error }: { error: Error | null }) {
  return (
    error && (
      <p role="alert" className="my-3 rounded border border-red-300 bg-red-50 p-3 text-red-800">
        {error.message}
      </p>
    )
  )
}

export function PageTitle({ children }: { children: string }) {
  return (
    <>
      <title>{`${children} · DeployWatch`}</title>
      <h1 className="text-2xl font-semibold break-words">{children}</h1>
    </>
  )
}

/** Pass <tr> elements as children. */
export function Table(props: { label: string; headings: string[]; children: ReactNode }) {
  return (
    // Focusable so keyboard users can scroll it on narrow screens.
    <div
      className={`mt-4 overflow-x-auto ${focus}`}
      tabIndex={0}
      role="region"
      aria-label={props.label}
    >
      <table className="w-full text-left text-sm">
        <thead className="border-b border-slate-400">
          <tr>
            {props.headings.map((heading) => (
              <th key={heading} scope="col" className="p-2 whitespace-nowrap">
                {heading}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{props.children}</tbody>
      </table>
    </div>
  )
}

type PagerProps = {
  label: string
  offset: number
  size: number
  total: number
  onChange: (offset: number) => void
}

export function Pager({ label, offset, size, total, onChange }: PagerProps) {
  if (total <= size && offset === 0) return null
  return (
    <nav aria-label={label} className="mt-3 flex items-center gap-3 text-sm">
      <Button disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - size))}>
        Newer
      </Button>
      <span>
        {Math.min(offset + 1, total)}–{Math.min(offset + size, total)} of {total}
      </span>
      <Button disabled={offset + size >= total} onClick={() => onChange(offset + size)}>
        Older
      </Button>
    </nav>
  )
}
