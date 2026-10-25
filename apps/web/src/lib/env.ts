import { z } from "zod";

/**
 * Environment contract for the web tier (ADR-006): the browser-safe publishable key and the owner id only.
 * The service-role key, database URL, model key and OAuth tokens are worker-only and MUST NOT exist here.
 */
const publicSchema = z.object({
  NEXT_PUBLIC_SUPABASE_URL: z.string().url(),
  NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: z.string().min(10),
});

const serverSchema = publicSchema.extend({
  OWNER_USER_ID: z.string().uuid(),
  APP_BASE_URL: z.string().url().default("http://localhost:3000"),
  CRON_SECRET: z.string().min(16).optional(),
  SUBMISSION_MODE: z.enum(["disabled", "assisted", "permitted_browser", "authorized_api"]).default("disabled"),
  NODE_ENV: z.enum(["development", "test", "production"]).default("development"),
});

export type PublicEnv = z.infer<typeof publicSchema>;
export type ServerEnv = z.infer<typeof serverSchema>;

const FORBIDDEN_ON_WEB = ["SUPABASE_SECRET_KEY", "SUPABASE_DATABASE_URL", "ANTHROPIC_API_KEY", "CLAUDE_API_KEY", "SUPABASE_SERVICE_ROLE_KEY"] as const;

export function getPublicEnv(): PublicEnv {
  return publicSchema.parse({
    NEXT_PUBLIC_SUPABASE_URL: process.env.NEXT_PUBLIC_SUPABASE_URL,
    NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY,
  });
}

/** Server-only. Throws at first use if a worker secret leaked into the web environment. */
export function getServerEnv(): ServerEnv {
  const leaked = FORBIDDEN_ON_WEB.filter((k) => process.env[k]);
  if (leaked.length > 0 && process.env.NODE_ENV === "production") {
    throw new Error(`Refusing to start: worker-only secrets present in web environment: ${leaked.join(", ")}`);
  }
  const env = serverSchema.parse(process.env);
  if (env.SUBMISSION_MODE !== "disabled") {
    // docs/SUBMISSION_POLICY.md: the web tier never runs with a live mode in P1–P5.
    throw new Error("SUBMISSION_MODE must be 'disabled' in this phase");
  }
  return env;
}

export function submissionModeForDisplay(): string {
  return process.env.SUBMISSION_MODE ?? "disabled";
}
