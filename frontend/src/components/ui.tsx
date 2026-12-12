import * as Dialog from "@radix-ui/react-dialog";
import { AlertCircle, Inbox, X } from "lucide-react";
import { cva } from "class-variance-authority";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { message, scalar } from "../lib/api";

export const button = cva("button", {
  variants: {
    kind: { primary: "primary", secondary: "secondary", quiet: "quiet" },
  },
  defaultVariants: { kind: "secondary" },
});
export function Button({
  kind,
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  kind?: "primary" | "secondary" | "quiet";
}) {
  return (
    <button type="button" {...props} className={button({ kind, className })} />
  );
}
export function PageTitle({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children?: ReactNode;
}) {
  return (
    <header className="page-title">
      <div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {children}
    </header>
  );
}
export function Empty({
  title = "No records to show",
  detail = "Results will appear here when they become available.",
}) {
  return (
    <div className="empty">
      <span className="empty-icon">
        <Inbox size={20} />
      </span>
      <strong>{title}</strong>
      <p>{detail}</p>
    </div>
  );
}
export function Problem({
  error,
  retry,
}: {
  error: unknown;
  retry?: () => void;
}) {
  return (
    <div className="problem" role="alert">
      <AlertCircle size={17} />
      <span>{message(error)}</span>
      {retry && <Button onClick={retry}>Retry</Button>}
    </div>
  );
}
export function Loading() {
  return (
    <div className="loading" role="status" aria-label="Loading">
      <i />
      <i />
      <i />
    </div>
  );
}
export function Badge({ value }: { value: unknown }) {
  return (
    <span
      className={
        "badge " +
        String(value)
          .toLowerCase()
          .replace(/[^a-z]/g, "")
      }
    >
      {scalar(value)}
    </span>
  );
}
export function Modal({
  title,
  description,
  children,
  close,
}: {
  title: string;
  description: string;
  children: ReactNode;
  close: () => void;
}) {
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) close();
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="overlay" />
        <Dialog.Content className="dialog">
          <div className="dialog-heading">
            <Dialog.Title>{title}</Dialog.Title>
            <Dialog.Close asChild>
              <Button kind="quiet" aria-label="Close dialog">
                <X size={18} />
              </Button>
            </Dialog.Close>
          </div>
          <Dialog.Description>{description}</Dialog.Description>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
