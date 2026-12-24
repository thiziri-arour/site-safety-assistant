import { HardHat } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Navigate } from "react-router-dom";

import { useAuth } from "../lib/auth";
import { useDemo } from "../lib/demo";

export function Login() {
  const { user, login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const demo = useDemo();

  if (user) return <Navigate to="/" replace />;

  const signIn = async (address: string, secret: string) => {
    setBusy(true);
    setError("");
    try {
      await login(address, secret);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setBusy(false);
    }
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    signIn(email, password);
  };

  return (
    <div className="grid min-h-screen bg-slate-50 lg:grid-cols-[1.1fr_1fr]">
      <section className="relative hidden flex-col justify-between overflow-hidden bg-slate-900 p-12 text-slate-300 lg:flex">
        <div className="pointer-events-none absolute -right-40 -top-40 h-[520px] w-[520px] rounded-full bg-brand-500/20 blur-3xl" />
        <div className="relative flex items-center gap-2.5 text-white">
          <span className="flex h-8 w-8 items-center justify-center rounded-[10px] bg-white/10 text-brand-500">
            <HardHat size={16} />
          </span>
          <span className="text-[15px] font-medium tracking-tight">Site Safety</span>
        </div>
        <div className="relative max-w-md">
          <p className="eyebrow !text-slate-400">Computer vision for construction sites</p>
          <h2 className="mt-4 text-[40px] font-light leading-[1.1] tracking-tight text-white">
            Safer sites, <span className="text-brand-500">one shift</span> at a time.
          </h2>
          <p className="mt-5 text-sm leading-relaxed text-slate-400">
            Helmets, vests and danger zones checked on every camera, with one clear list of what to handle today.
          </p>
        </div>
        <p className="relative text-xs text-slate-500">Faces are pixelated on every image and video. Access is logged.</p>
      </section>

      <div className="flex items-center justify-center p-6">
        <form onSubmit={submit} className="w-full max-w-sm">
          <div className="mb-10 flex items-center gap-2.5 lg:hidden">
            <span className="flex h-8 w-8 items-center justify-center rounded-[10px] bg-slate-900 text-brand-500">
              <HardHat size={16} />
            </span>
            <span className="text-[15px] font-medium tracking-tight">Site Safety</span>
          </div>
          <h1 className="text-[28px] font-medium tracking-tight text-slate-900">Welcome back</h1>
          <p className="mb-8 mt-1.5 text-sm text-slate-500">Sign in to your site.</p>
          {demo?.demo && (
            <div className="mb-8 rounded-2xl border border-slate-200 bg-white p-5">
              <p className="eyebrow">Public demo</p>
              <p className="mt-2 text-sm text-slate-600">
                Sign in as a safety manager and try the workflow. The demo data resets regularly.
              </p>
              <p className="mt-3 font-mono text-xs text-slate-500">
                {demo.email} · {demo.password}
              </p>
              <button type="button" className="btn-primary mt-4 w-full py-2.5" disabled={busy} onClick={() => signIn(demo.email, demo.password)}>
                Try the demo
              </button>
            </div>
          )}
          <label className="label" htmlFor="email">Email</label>
          <input id="email" type="email" autoComplete="username" className="input mb-5" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <label className="label" htmlFor="password">Password</label>
          <input id="password" type="password" autoComplete="current-password" className="input mb-6" value={password} onChange={(e) => setPassword(e.target.value)} required />
          {error && <p className="mb-5 rounded-xl border border-brand-200 bg-brand-50 px-3 py-2 text-sm text-brand-700">{error}</p>}
          <button className="btn-primary w-full py-2.5" disabled={busy}>
            {busy ? "Signing in..." : "Sign in"}
          </button>
          <p className="mt-8 text-xs text-slate-400 lg:hidden">Faces are pixelated on every image and video. Access is logged.</p>
        </form>
      </div>
    </div>
  );
}
