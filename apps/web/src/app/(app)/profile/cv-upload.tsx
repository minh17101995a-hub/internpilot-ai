"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { createClient } from "@/lib/supabase/client";
import { confirmUpload, requestUpload } from "./actions";
import { buttonClass, inputClass } from "@/components/ui";
import { DOCUMENT_KINDS, DOCUMENT_KIND_LABELS } from "@/lib/validation/profile";

async function sha256Hex(file: File): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  return Array.from(new Uint8Array(digest)).map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** Browser → signed upload URL (opaque key assigned by the DB) → confirm with SHA-256. The file never passes through the web server. */
export function CvUpload() {
  const router = useRouter();
  const [status, setStatus] = useState<string>("");
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const file = (form.elements.namedItem("file") as HTMLInputElement).files?.[0];
    const kind = (form.elements.namedItem("kind") as HTMLSelectElement).value;
    const label = (form.elements.namedItem("label") as HTMLInputElement).value;
    if (!file) return;
    setBusy(true);
    setStatus("Registering…");
    try {
      const grant = await requestUpload({ kind, content_type: file.type, size_bytes: file.size, label });
      if (!grant.ok || !grant.data) throw new Error(grant.ok ? "No grant" : grant.message);
      setStatus("Uploading to private storage…");
      const supabase = createClient();
      const up = await supabase.storage.from(grant.data.bucket).uploadToSignedUrl(grant.data.storage_key, grant.data.token, file, { contentType: file.type, upsert: false });
      if (up.error) throw new Error("Upload failed: " + up.error.message);
      setStatus("Hashing…");
      const sha = await sha256Hex(file);
      const done = await confirmUpload({ document_id: grant.data.document_id, sha256: sha });
      if (!done.ok) throw new Error(done.message);
      setStatus("Uploaded.");
      form.reset();
      router.refresh();
    } catch (err) {
      setStatus(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-2 text-sm md:grid-cols-[1fr_1fr_auto]">
      <label>Kind<select className={inputClass} name="kind" defaultValue="original_cv">{DOCUMENT_KINDS.map((k) => <option key={k} value={k}>{DOCUMENT_KIND_LABELS[k]}</option>)}</select></label>
      <label>Label (optional)<input className={inputClass} name="label" maxLength={120} /></label>
      <label className="md:col-span-2">File<input className={inputClass} name="file" type="file" accept="application/pdf,.pdf,.docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document,image/png,image/jpeg,.png,.jpg,.jpeg" required /></label>
      <div className="self-end"><button className={buttonClass} disabled={busy}>{busy ? "Working…" : "Upload"}</button></div>
      {status ? <p className="md:col-span-3 text-xs text-zinc-600 dark:text-zinc-300" role="status">{status}</p> : null}
    </form>
  );
}
