import { type InputHTMLAttributes, type TextareaHTMLAttributes, useId } from "react";

type FieldProps = {
  label: string;
  error?: string;
  hint?: string;
  /** Render a <textarea>. Forms here are uncontrolled, so no onChange typing is needed. */
  multiline?: boolean;
  rows?: number;
} & InputHTMLAttributes<HTMLInputElement>;

/** Label, control and its messages, wired together for screen readers. */
export function Field({ label, error, hint, multiline, rows, ...props }: FieldProps) {
  const id = useId();
  const described = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ") || undefined;
  const shared = { id, "aria-invalid": error ? true : undefined, "aria-describedby": described, ...props };
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {multiline ? <textarea rows={rows} {...(shared as TextareaHTMLAttributes<HTMLTextAreaElement>)} /> : <input {...shared} />}
      {hint && (
        <p className="field-hint" id={`${id}-hint`}>
          {hint}
        </p>
      )}
      {error && (
        <p className="field-error" id={`${id}-error`}>
          {error}
        </p>
      )}
    </div>
  );
}

export function FormError({ message }: { message?: string }) {
  return (
    <p className="form-error" role="alert" hidden={!message}>
      {message}
    </p>
  );
}

/** Moves focus to the first invalid field after a failed submit. */
export function focusFirstError(form: HTMLFormElement | null) {
  requestAnimationFrame(() => form?.querySelector<HTMLElement>("[aria-invalid='true']")?.focus());
}
