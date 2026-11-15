"use client"

import { useRouter, useSearchParams } from "next/navigation"
import { useState } from "react"
import { Car, Eye, EyeOff, Loader2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { api, ApiError } from "@/lib/api"

/** Only allow same-site relative paths as the post-login destination. */
export function safeNext(next: string | null): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) return "/pipeline"
  if (next.startsWith("/login")) return "/pipeline"
  return next
}

export function LoginForm() {
  const router = useRouter()
  const params = useSearchParams()
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [showPassword, setShowPassword] = useState(false)

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setBusy(true)
    try {
      await api("/auth/login", { method: "POST", body: { email, password }, redirectOn401: false })
      router.replace(safeNext(params.get("next")))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not reach the server")
      setBusy(false)
    }
  }

  return (
    <Card className="rise-in relative w-full max-w-sm border-white/10 shadow-[0_24px_64px_rgb(2_6_23/0.5)]">
      <CardHeader className="items-center text-center">
        <span className="brand-gradient mb-2 flex size-12 items-center justify-center justify-self-center rounded-2xl text-white shadow-[0_8px_20px_rgb(79_70_229/0.4)]">
          <Car className="size-6" aria-hidden />
        </span>
        <CardTitle className="text-xl tracking-tight">Admin login</CardTitle>
        <CardDescription>Automotive Broker CRM</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <div className="space-y-2">
            <Label htmlFor="email">Email</Label>
            <Input id="email" type="email" autoComplete="username" required value={email}
              onChange={(e) => setEmail(e.target.value)} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="password">Password</Label>
            <div className="relative">
              <Input id="password" type={showPassword ? "text" : "password"} autoComplete="current-password" required
                value={password} className="pr-10" onChange={(e) => setPassword(e.target.value)} />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                aria-pressed={showPassword}
                className="absolute inset-y-0 right-0 flex w-10 items-center justify-center rounded-r-md text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                {showPassword ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />}
              </button>
            </div>
          </div>
          {error ? (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          ) : null}
          <Button type="submit" className="w-full" disabled={busy || !email || !password}>
            {busy ? <Loader2 className="animate-spin" aria-hidden /> : null}
            {busy ? "Signing in…" : "Sign in"}
          </Button>
        </form>
      </CardContent>
    </Card>
  )
}
