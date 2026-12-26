import type { ComponentProps } from 'react'

const focus = 'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700'

export function Button({ primary, ...props }: ComponentProps<'button'> & { primary?: boolean }) {
  const color = primary
    ? 'bg-blue-700 text-white hover:bg-blue-800'
    : 'border border-slate-400 text-slate-800 hover:bg-slate-100'
  return (
    <button
      type="button"
      {...props}
      className={`rounded px-3 py-1.5 text-sm font-medium disabled:opacity-60 ${color} ${focus}`}
    />
  )
}

export function Field({ label, ...props }: ComponentProps<'input'> & { label: string }) {
  return (
    <label className="block text-sm font-medium text-slate-800">
      {label}
      <input
        required
        {...props}
        className={`mt-1 block w-full rounded border border-slate-500 px-2 py-1.5 font-normal ${focus}`}
      />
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
