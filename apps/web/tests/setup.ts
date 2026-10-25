import { vi } from "vitest";
// "server-only" is a Next.js marker package; make it a no-op in unit tests.
vi.mock("server-only", () => ({}));
process.env.NEXT_PUBLIC_SUPABASE_URL = "https://example-project.supabase.co";
process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY = "sb_publishable_test_key_not_real";
process.env.OWNER_USER_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1";
process.env.APP_BASE_URL = "http://localhost:3000";
