import { useQueryClient } from "@tanstack/react-query";
import { type FormEvent, type ReactNode, useRef, useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";

import { ApiError, type User, api } from "../api";
import { Field, FormError, focusFirstError } from "../components/Field";
import { useMe } from "../session";

function safeNext(value: string | null): string {
  // Only same-site paths: never redirect to another origin after sign-in.
  return value && value.startsWith("/") && !value.startsWith("//") ? value : "/tickets";
}

function AuthLayout({ title, intro, stubLabel, children, footer }: { title: string; intro: string; stubLabel: string; children: ReactNode; footer: ReactNode }) {
  const { data: me } = useMe();
  const [params] = useSearchParams();
  if (me) return <Navigate to={safeNext(params.get("next"))} replace />;
  return (
    <main className="auth" id="main">
      <div className="auth-stub">
        <div className="auth-tab" aria-hidden="true">
          <span className="auth-tab-text">{stubLabel}</span>
        </div>
        <div className="auth-body">
          <h1>{title}</h1>
          <p className="auth-intro">{intro}</p>
          {children}
          <p className="auth-footer">{footer}</p>
        </div>
      </div>
    </main>
  );
}

function useAuthSubmit(path: string) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [error, setError] = useState<ApiError | null>(null);
  const [pending, setPending] = useState(false);
  const form = useRef<HTMLFormElement>(null);

  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      const user = await api<User>(path, { method: "POST", body: Object.fromEntries(new FormData(event.currentTarget)) });
      client.setQueryData(["me"], user);
      navigate(safeNext(params.get("next")), { replace: true });
    } catch (e) {
      setError(e as ApiError);
      setPending(false);
      focusFirstError(form.current);
    }
  };
  return { form, onSubmit, error, pending };
}

export function SignIn() {
  const { form, onSubmit, error, pending } = useAuthSubmit("/auth/sign-in");
  return (
    <AuthLayout
      title="Sign In"
      intro="Pick up your company's ticket queue where you left it."
      stubLabel="Helpdesk"
      footer={
        <>
          New here? <Link to="/sign-up">Register your company</Link>
        </>
      }
    >
      <form ref={form} onSubmit={onSubmit} noValidate>
        <Field label="Email" name="email" type="email" autoComplete="email" spellCheck={false} required placeholder="you@company.com…" error={error?.fields.email} />
        <Field label="Password" name="password" type="password" autoComplete="current-password" required error={error?.fields.password} />
        <FormError message={error && !Object.keys(error.fields).length ? error.message : undefined} />
        <button className="button primary wide" type="submit" disabled={pending}>
          {pending ? "Signing In…" : "Sign In"}
        </button>
      </form>
    </AuthLayout>
  );
}

export function SignUp() {
  const { form, onSubmit, error, pending } = useAuthSubmit("/auth/sign-up");
  return (
    <AuthLayout
      title="Register Your Company"
      intro="Your company gets its own private ticket queue. You'll be its administrator and can add your agents next."
      stubLabel="Admit one company"
      footer={
        <>
          Already registered? <Link to="/sign-in">Sign in</Link>
        </>
      }
    >
      <form ref={form} onSubmit={onSubmit} noValidate>
        <Field label="Company name" name="company_name" autoComplete="organization" required maxLength={200} placeholder="Acme Repairs…" error={error?.fields.company_name} />
        <Field label="Your name" name="display_name" autoComplete="name" required maxLength={200} error={error?.fields.display_name} />
        <Field label="Work email" name="email" type="email" autoComplete="email" spellCheck={false} required placeholder="you@company.com…" error={error?.fields.email} />
        <Field
          label="Password"
          name="password"
          type="password"
          autoComplete="new-password"
          required
          minLength={10}
          hint="At least 10 characters. A short phrase is easiest to remember."
          error={error?.fields.password}
        />
        <FormError message={error && !Object.keys(error.fields).length ? error.message : undefined} />
        <button className="button primary wide" type="submit" disabled={pending}>
          {pending ? "Registering…" : "Register Company"}
        </button>
      </form>
    </AuthLayout>
  );
}
