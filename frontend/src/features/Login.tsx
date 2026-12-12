import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowRight, Eye, EyeOff, Layers3, LockKeyhole } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Navigate } from "react-router-dom";
import { z } from "zod";
import { useWorkspace } from "../app/session";
import { Button, Problem } from "../components/ui";

const schema = z.object({
  email: z.email("Enter a valid email address"),
  password: z.string().min(1, "Enter your password"),
});
export default function Login() {
  const { admin, login } = useWorkspace();
  const [visible, setVisible] = useState(false);
  const [error, setError] = useState<unknown>();
  const { register, handleSubmit, formState } = useForm<z.infer<typeof schema>>(
    { resolver: zodResolver(schema) },
  );
  if (admin) return <Navigate to="/dashboard" replace />;
  return (
    <main className="login-layout">
      <section className="login-brand">
        <div className="brand">
          <span>
            <Layers3 size={23} />
          </span>{" "}
          Inventra AI
        </div>
        <div className="login-story">
          <div className="login-mark">
            <Layers3 size={85} strokeWidth={0.8} />
          </div>
          <h1>
            Inventory intelligence.
            <br />
            Built for operations.
          </h1>
          <p>
            Manage stock, orders, analytics, and advisory workflows from one
            workspace.
          </p>
        </div>
      </section>
      <section className="login-content">
        <form
          onSubmit={handleSubmit(async (values) => {
            setError(undefined);
            try {
              await login(values.email, values.password);
            } catch (err) {
              setError(err);
            }
          })}
        >
          <div className="tile">
            <LockKeyhole size={22} />
          </div>
          <h2>Sign in to Inventra AI</h2>
          <p>Use your Admin credentials to open the workspace.</p>
          <label>
            Email address
            <input
              type="email"
              autoComplete="username"
              placeholder="admin@example.com"
              {...register("email")}
            />
            {formState.errors.email && (
              <small role="alert">{formState.errors.email.message}</small>
            )}
          </label>
          <label>
            Password
            <div className="password">
              <input
                type={visible ? "text" : "password"}
                autoComplete="current-password"
                {...register("password")}
              />
              <Button
                kind="quiet"
                aria-label={visible ? "Hide password" : "Show password"}
                onClick={() => setVisible(!visible)}
              >
                {visible ? <EyeOff size={18} /> : <Eye size={18} />}
              </Button>
            </div>
            {formState.errors.password && (
              <small role="alert">{formState.errors.password.message}</small>
            )}
          </label>
          {Boolean(error) && <Problem error={error} />}
          <Button
            kind="primary"
            type="submit"
            disabled={formState.isSubmitting}
          >
            {formState.isSubmitting ? "Signing in…" : "Sign in"}
            <ArrowRight size={17} />
          </Button>
        </form>
      </section>
    </main>
  );
}
