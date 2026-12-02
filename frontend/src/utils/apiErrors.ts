import axios from 'axios'

type ErrorResponseBody = {
  detail?: unknown
}

export function getApiErrorStatus(error: unknown): number | undefined {
  if (!axios.isAxiosError(error)) return undefined
  return error.response?.status
}

export function getApiErrorMessage(error: unknown, fallback: string): string {
  if (axios.isAxiosError<ErrorResponseBody>(error)) {
    const detail = error.response?.data?.detail
    if (typeof detail === 'string' && detail.trim()) return detail.trim()
    if (!error.response) {
      return 'The server could not be reached. Check your connection and try again.'
    }
    return fallback
  }

  if (error instanceof Error && error.message.trim()) return error.message
  return fallback
}

export function getTaskCompletionErrorMessage(error: unknown): string {
  const status = getApiErrorStatus(error)

  if (status === 409) {
    return getApiErrorMessage(
      error,
      'This task is blocked until its prerequisite is completed.',
    )
  }
  if (status === 404) {
    return 'This task could not be found. Refresh the plan and try again.'
  }

  return getApiErrorMessage(error, 'The task could not be completed. Please try again.')
}
