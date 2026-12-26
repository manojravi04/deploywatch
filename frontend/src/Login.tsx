import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from './api'
import { Button, ErrorMessage, Field } from './ui'

export function Login() {
  const client = useQueryClient()
  const login = useMutation({
    mutationFn: (password: string) => api('POST', '/session', { password }),
    onSuccess: () => client.setQueryData(['session'], true),
  })

  return (
    <form
      className="mt-6 max-w-sm space-y-4"
      onSubmit={(event) => {
        event.preventDefault()
        login.mutate(String(new FormData(event.currentTarget).get('password')))
      }}
    >
      <Field
        label="Administrator password"
        name="password"
        type="password"
        autoComplete="current-password"
      />
      <ErrorMessage error={login.error} />
      <Button type="submit" primary disabled={login.isPending}>
        Log in
      </Button>
    </form>
  )
}
