"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { AuthResult } from "@/lib/types";
import { AuthLayout } from "@/components/auth-layout";
import {
  FieldError,
  FormError,
  PasswordInput,
  inputClass,
  labelClass,
  primaryButtonClass,
} from "@/components/ui";

interface Errors {
  name?: string;
  email?: string;
  password?: string;
  organization_name?: string;
}

function validate(values: Record<keyof Errors, string>): Errors {
  const errors: Errors = {};
  if (values.name.trim().length < 2) errors.name = "Please enter your name.";
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(values.email.trim()))
    errors.email = "Please enter a valid email address.";
  const password = values.password;
  if (password.length < 10)
    errors.password = "Password must be at least 10 characters.";
  else if (!/[a-z]/.test(password) || !/[A-Z]/.test(password) || !/\d/.test(password))
    errors.password =
      "Password needs upper and lower case letters and a number.";
  if (values.organization_name.trim().length < 2)
    errors.organization_name = "Please enter your organization name.";
  return errors;
}

export default function RegisterPage() {
  const router = useRouter();
  const { signIn } = useAuth();
  const [values, setValues] = useState({
    name: "",
    email: "",
    password: "",
    organization_name: "",
  });
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  function update(field: keyof Errors, value: string) {
    setValues((v) => ({ ...v, [field]: value }));
    setErrors((e) => ({ ...e, [field]: undefined }));
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const found = validate(values);
    setErrors(found);
    setFormError(null);
    if (Object.keys(found).length > 0) return;
    setSubmitting(true);
    try {
      const result = await api<AuthResult>("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({
          name: values.name.trim(),
          email: values.email.trim(),
          password: values.password,
          organization_name: values.organization_name.trim(),
        }),
      });
      signIn(result);
      router.replace("/dashboard");
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.details?.length) {
          const mapped: Errors = {};
          for (const detail of error.details) {
            if (detail.field in values) {
              mapped[detail.field as keyof Errors] = detail.message.replace(
                /^Value error,\s*/i,
                "",
              );
            }
          }
          setErrors(mapped);
          if (Object.keys(mapped).length === 0) setFormError(error.message);
        } else {
          setFormError(error.message);
        }
      } else {
        setFormError("Registration did not go through. Check the form and try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthLayout
      title="Create your workspace"
      subtitle="One workspace for your organization. You will be its admin, and you can add your team later."
    >
      <form onSubmit={onSubmit} noValidate className="space-y-5">
        <FormError message={formError} />
        <div>
          <label htmlFor="name" className={labelClass}>
            Your name
          </label>
          <input
            id="name"
            name="name"
            autoComplete="name"
            value={values.name}
            onChange={(e) => update("name", e.target.value)}
            aria-invalid={Boolean(errors.name)}
            className={inputClass}
            placeholder="Ayesha Khan"
          />
          <FieldError message={errors.name} />
        </div>
        <div>
          <label htmlFor="email" className={labelClass}>
            Email
          </label>
          <input
            id="email"
            name="email"
            type="email"
            autoComplete="email"
            value={values.email}
            onChange={(e) => update("email", e.target.value)}
            aria-invalid={Boolean(errors.email)}
            className={inputClass}
            placeholder="you@company.com"
          />
          <FieldError message={errors.email} />
        </div>
        <div>
          <label htmlFor="organization" className={labelClass}>
            Organization name
          </label>
          <input
            id="organization"
            name="organization_name"
            autoComplete="organization"
            value={values.organization_name}
            onChange={(e) => update("organization_name", e.target.value)}
            aria-invalid={Boolean(errors.organization_name)}
            className={inputClass}
            placeholder="Khan Traders"
          />
          <FieldError message={errors.organization_name} />
        </div>
        <div>
          <label htmlFor="password" className={labelClass}>
            Password
          </label>
          <PasswordInput
            id="password"
            name="password"
            autoComplete="new-password"
            value={values.password}
            onChange={(e) => update("password", e.target.value)}
            aria-invalid={Boolean(errors.password)}
            aria-describedby="password-hint"
            placeholder="Choose a strong password"
          />
          <p id="password-hint" className="mt-1.5 text-sm text-[var(--muted)]">
            At least 10 characters, with upper and lower case letters and a
            number.
          </p>
          <FieldError message={errors.password} />
        </div>
        <button
          type="submit"
          disabled={submitting}
          className={`${primaryButtonClass} w-full`}
        >
          {submitting && (
            <Loader2 size={18} className="animate-spin" aria-hidden />
          )}
          {submitting ? "Creating your workspace…" : "Create your workspace"}
        </button>
        <p className="text-center text-[15px] text-[var(--muted)]">
          Already have an account?{" "}
          <Link
            href="/login"
            className="font-semibold text-[var(--secondary-strong)] hover:underline"
          >
            Sign in
          </Link>
        </p>
      </form>
    </AuthLayout>
  );
}
