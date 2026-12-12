import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import {
  Controller,
  useForm,
  type UseFormRegisterReturn,
} from "react-hook-form";
import { api, type Row } from "../lib/api";
import { fieldValue, getOperation, label, type Field } from "../lib/contracts";
import { useWorkspace } from "../app/session";
import { Button, Problem } from "./ui";
export interface Action {
  pattern: string;
  path: string;
  method: string;
  title: string;
  initial?: Row;
  key?: string;
  onResult?: (result: unknown) => void;
}

export function OperationForm({
  action,
  close,
}: {
  action: Action;
  close?: () => void;
}) {
  const { source } = useWorkspace();
  const op = getOperation(action.pattern, action.method);
  const fields = (op?.fields ?? []).filter(
    (f) => !["source", "source_type"].includes(f.name),
  );
  const defaults: Row = {};
  for (const field of fields) {
    const value = action.initial?.[field.name];
    if (value !== undefined && value !== null)
      defaults[field.name] = field.children
        ? value
        : typeof value === "object"
          ? JSON.stringify(value, null, 2)
          : String(value);
  }
  const { register, control, handleSubmit, setError, reset, formState } =
    useForm<Row>({ defaultValues: defaults });
  const [failure, setFailure] = useState<unknown>();
  const [done, setDone] = useState(false);
  const [verified, setVerified] = useState(false);
  const logicalId = useRef(action.key ?? crypto.randomUUID());
  const inProgress = useRef(false);
  const client = useQueryClient();
  const confirm = !["preview", "search", "predict", "assistant"].some((part) =>
    action.pattern.includes(part),
  );
  useEffect(() => {
    const before = (e: BeforeUnloadEvent) => {
      if (formState.isDirty) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", before);
    return () => window.removeEventListener("beforeunload", before);
  }, [formState.isDirty]);
  if (!op) return null;
  return (
    <form
      className="operation-form"
      onSubmit={handleSubmit(async (values) => {
        if (inProgress.current || done || (confirm && !verified)) return;
        const body: Row = {};
        let valid = true;
        for (const field of fields) {
          try {
            const value = fieldValue(field, values[field.name]);
            if (value !== undefined) body[field.name] = value;
          } catch (error) {
            setError(field.name, {
              message: error instanceof Error ? error.message : "Invalid field",
            });
            valid = false;
          }
        }
        if (!valid) return;
        if (op.fields.some((f) => f.name === "source")) body.source = source;
        if (op.fields.some((f) => f.name === "source_type"))
          body.source_type = source.toUpperCase();
        const query: Row = {};
        if (op.query.some((f) => f.name === "source")) query.source = source;
        if (op.query.some((f) => f.name === "source_type"))
          query.source_type = source.toUpperCase();
        let data: Row | File = body;
        if (op.rawUpload && body.document instanceof File) {
          data = body.document;
          query.filename = body.document.name;
        }
        setFailure(undefined);
        inProgress.current = true;
        try {
          const response = await api.request({
            method: action.method,
            url: action.path,
            data,
            params: query,
            headers: op.idempotent
              ? { "Idempotency-Key": logicalId.current }
              : op.rawUpload
                ? { "Content-Type": "application/octet-stream" }
                : undefined,
          });
          setDone(true);
          reset(values);
          action.onResult?.(response.data);
          void client.invalidateQueries();
        } catch (error) {
          setFailure(error);
        } finally {
          inProgress.current = false;
        }
      })}
    >
      {fields.map((field) =>
        field.children ? (
          <fieldset key={field.name}>
            <legend>
              {label(field.name)}
              {field.required ? " *" : ""}
            </legend>
            {field.children.map((child) => (
              <label key={child.name}>
                {label(child.name)}
                <FieldInput
                  field={child}
                  register={register(field.name + "." + child.name)}
                />
              </label>
            ))}
            {formState.errors[field.name]?.message && (
              <small role="alert">
                {String(formState.errors[field.name]?.message)}
              </small>
            )}
          </fieldset>
        ) : (
          <label key={field.name}>
            {label(field.name)}
            {field.required ? " *" : ""}
            {field.kind === "binary" ? (
              <Controller
                control={control}
                name={field.name}
                render={({ field: input }) => (
                  <input
                    type="file"
                    accept=".pdf,.docx,.txt,.md"
                    onChange={(e) => input.onChange(e.target.files?.[0])}
                  />
                )}
              />
            ) : (
              <FieldInput field={field} register={register(field.name)} />
            )}
            {formState.errors[field.name]?.message && (
              <small role="alert">
                {String(formState.errors[field.name]?.message)}
              </small>
            )}
          </label>
        ),
      )}
      {confirm && !done && (
        <label className="checkbox">
          <input
            type="checkbox"
            checked={verified}
            onChange={(e) => setVerified(e.target.checked)}
          />{" "}
          Confirm this action
        </label>
      )}
      {Boolean(failure) && (
        <>
          <Problem error={failure} />
          {op.idempotent && (
            <p className="form-note">
              Retrying this submission reuses its idempotency key. Review
              history before starting a different request.
            </p>
          )}
        </>
      )}
      {done && (
        <p role="status" className="success">
          Request completed.
        </p>
      )}
      <div className="form-buttons">
        {close && (
          <Button
            onClick={() => {
              if (
                !formState.isDirty ||
                window.confirm("Discard unsaved changes?")
              )
                close();
            }}
          >
            Close
          </Button>
        )}
        <Button
          type="submit"
          kind="primary"
          disabled={formState.isSubmitting || done || (confirm && !verified)}
        >
          {formState.isSubmitting ? "Submittingâ€¦" : action.title}
        </Button>
      </div>
    </form>
  );
}

function FieldInput({
  field,
  register,
}: {
  field: Field;
  register: UseFormRegisterReturn;
}) {
  const accessibleName = label(field.name) + (field.required ? " *" : "");
  if (field.values || field.kind === "boolean")
    return (
      <select aria-label={accessibleName} {...register}>
        <option value="">Selectâ€¦</option>
        {(field.values ?? ["true", "false"]).map((value) => (
          <option key={value} value={value}>
            {label(value)}
          </option>
        ))}
      </select>
    );
  if (field.kind === "array" || field.kind === "object")
    return (
      <textarea
        aria-label={accessibleName}
        rows={4}
        placeholder={field.kind === "array" ? "[ â€¦ ]" : "{ â€¦ }"}
        spellCheck={false}
        {...register}
      />
    );
  return (
    <input
      aria-label={accessibleName}
      type={
        field.kind === "date"
          ? "date"
          : field.kind === "email"
            ? "email"
            : "text"
      }
      inputMode={
        ["number", "decimal", "integer"].includes(field.kind)
          ? "decimal"
          : undefined
      }
      {...register}
    />
  );
}
