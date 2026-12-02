"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { Logo } from "./logo";
import { Button } from "@/components/ui/button";
import { Card, ErrorState, Input, Label } from "@/components/ui/primitives";
import { ApiError } from "@/services/api";
import { useAuth } from "@/services/auth";

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const { login, register } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const validate = (): string | null => {
    if (mode === "register" && name.trim().length < 2) return "Please enter your name.";
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return "Please enter a valid email address.";
    if (mode === "register") {
      if (password.length < 10) return "Password must be at least 10 characters.";
      if (!/[a-zA-Z]/.test(password) || !/\d/.test(password)) return "Password must contain letters and numbers.";
    } else if (!password) return "Please enter your password.";
    return null;
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const v = validate();
    setError(v);
    if (v) return;
    setBusy(true);
    try {
      if (mode === "login") await login(email, password);
      else {
        const u = await register(name, email, password);
        toast.success(u.role === "admin" ? "Account created — you are the administrator." : "Account created.");
      }
      const next = params.get("next");
      router.replace(next && next.startsWith("/") && !next.startsWith("//") ? next : "/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not reach the server.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-b from-brand-50 to-white px-4">
      <div className="w-full max-w-sm">
        <div className="mb-8 flex justify-center"><Logo /></div>
        <Card className="p-7">
          <h1 className="text-xl font-semibold">{mode === "login" ? "Sign in" : "Create your account"}</h1>
          <p className="mt-1 text-sm text-muted">
            {mode === "login" ? "Access is limited to authorised users." : "The first account becomes the administrator."}
          </p>
          <form onSubmit={submit} className="mt-6 space-y-4" noValidate>
            {mode === "register" && (
              <div>
                <Label htmlFor="name">Full name</Label>
                <Input id="name" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} required />
              </div>
            )}
            <div>
              <Label htmlFor="email">Email</Label>
              <Input id="email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
            </div>
            <div>
              <Label htmlFor="password">Password</Label>
              <Input id="password" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"}
                value={password} onChange={(e) => setPassword(e.target.value)} required
                aria-describedby={mode === "register" ? "pw-hint" : undefined} />
              {mode === "register" && <p id="pw-hint" className="mt-1 text-xs text-muted">At least 10 characters with letters and numbers.</p>}
            </div>
            {error && <ErrorState message={error} />}
            <Button type="submit" className="w-full" loading={busy}>{mode === "login" ? "Sign in" : "Create account"}</Button>
          </form>
        </Card>
        <p className="mt-6 text-center text-sm text-muted">
          {mode === "login" ? (
            <>No account? <Link href="/register" className="font-medium text-brand-700 hover:underline">Register</Link></>
          ) : (
            <>Already registered? <Link href="/login" className="font-medium text-brand-700 hover:underline">Sign in</Link></>
          )}
        </p>
      </div>
    </div>
  );
}
