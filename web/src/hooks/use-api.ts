"use client"

import { useCallback, useEffect, useState } from "react"
import { api, ApiError } from "@/lib/api"

export interface ApiState<T> {
  data: T | null
  error: ApiError | null
  loading: boolean
  reload: () => void
}

interface Result<T> {
  key: string
  data: T | null
  error: ApiError | null
}

/** GET `path` on mount / when it changes; `reload()` refetches (old data stays visible meanwhile). */
export function useApi<T>(path: string | null): ApiState<T> {
  const [tick, setTick] = useState(0)
  const [result, setResult] = useState<Result<T>>({ key: "", data: null, error: null })
  const key = path === null ? "" : `${path}#${tick}`

  useEffect(() => {
    if (path === null) return
    const controller = new AbortController()
    api<T>(path, { signal: controller.signal })
      .then((data) => setResult({ key, data, error: null }))
      .catch((e: unknown) => {
        if (controller.signal.aborted) return
        const error = e instanceof ApiError ? e : new ApiError(0, "Could not reach the server")
        setResult((prev) => ({ key, data: prev.data, error }))
      })
    return () => controller.abort()
  }, [path, key])

  const reload = useCallback(() => setTick((t) => t + 1), [])
  return {
    data: result.data,
    error: result.error,
    loading: path !== null && result.key !== key,
    reload,
  }
}
