"use client";
import { useActionState } from "react";
import { confirmSubmittedAction, markReviewedAction, overrideShortlistAction, rejectAction } from "../actions";
import type { ActionResult } from "../../profile/actions";
import { Card, buttonClass, FormMessage, inputClass, subtleButtonClass } from "@/components/ui";
import type { OwnerAction } from "@/lib/pipeline/states";

type Props = { jobId: string; actions: OwnerAction[]; evaluationSha256: string | null; resumeVersion: number | null; cvSha256: string | null; hardConflict: boolean };

export function ReviewActions({ jobId, actions, evaluationSha256, resumeVersion, cvSha256, hardConflict }: Props) {
  const [revState, revAction, revPending] = useActionState<ActionResult | undefined, FormData>(markReviewedAction, undefined);
  const [subState, subAction, subPending] = useActionState<ActionResult | undefined, FormData>(confirmSubmittedAction, undefined);
  const [ovState, ovAction, ovPending] = useActionState<ActionResult | undefined, FormData>(overrideShortlistAction, undefined);
  const [rejState, rejAction, rejPending] = useActionState<ActionResult | undefined, FormData>(rejectAction, undefined);
  const has = (a: OwnerAction) => actions.includes(a);
  return (
    <div className="grid gap-4">
      {actions.length === 0 ? <Card title="Your decisions"><p className="text-sm text-zinc-500">No decision is open in this state.</p></Card> : null}
      {hardConflict ? (
        <Card title="Mandatory conflict">
          <p className="text-sm">This role fails a mandatory requirement. It cannot be moved to the shortlist; if the posting changes it is evaluated again.</p>
        </Card>
      ) : null}
      {has("mark_reviewed") ? (
        <Card title="I have reviewed the CV">
          <form action={revAction} className="grid gap-2 text-sm">
            <input type="hidden" name="job_id" value={jobId} />
            <input type="hidden" name="resume_version" value={resumeVersion ?? ""} />
            <input type="hidden" name="cv_sha256" value={cvSha256 ?? ""} />
            <p className="text-xs text-zinc-500">{resumeVersion && cvSha256 ? `Version ${resumeVersion}, PDF fingerprint ${cvSha256.slice(0, 12)}.` : "The CV version is not available in the web app yet, so this step cannot be recorded here."} Reviewing does not send anything to the employer.</p>
            <div><button className={buttonClass} disabled={revPending || !resumeVersion || !cvSha256}>{revPending ? "Saving…" : "Mark as reviewed"}</button></div>
            <FormMessage state={revState} />
          </form>
        </Card>
      ) : null}
      {has("confirm_submitted") ? (
        <Card title="I submitted this application myself">
          <form action={subAction} className="grid gap-2 text-sm">
            <input type="hidden" name="job_id" value={jobId} />
            <label>Date you submitted<input className={inputClass} name="confirmed_on" type="date" required /></label>
            <label>Your statement ({10}+ characters)<textarea className={inputClass} name="owner_statement" rows={2} placeholder="e.g. Submitted on the employer's careers site with CV version 1; confirmation e-mail received." /></label>
            <label className="flex items-start gap-2"><input name="confirm" type="checkbox" className="mt-1" /> <span>I confirm that I submitted this application myself. InternPilot did not submit it.</span></label>
            <p className="text-xs text-zinc-500">Opening the posting or downloading a CV never marks a role as submitted. Only this form does, and it is final.</p>
            <div><button className={buttonClass} disabled={subPending}>{subPending ? "Recording…" : "Record my submission"}</button></div>
            <FormMessage state={subState} />
          </form>
        </Card>
      ) : null}
      {has("override_shortlist") ? (
        <Card title="Move to the shortlist anyway">
          <form action={ovAction} className="grid gap-2 text-sm">
            <input type="hidden" name="job_id" value={jobId} />
            <input type="hidden" name="evaluation_sha256" value={evaluationSha256 ?? ""} />
            <label>Reason ({10}+ characters, kept in the audit log)<textarea className={inputClass} name="reason" rows={2} placeholder="e.g. The recruiter confirmed by e-mail that Master's students are accepted." /></label>
            <div><button className={subtleButtonClass} disabled={ovPending || !evaluationSha256}>{ovPending ? "Saving…" : "Override and shortlist"}</button></div>
            <FormMessage state={ovState} />
          </form>
        </Card>
      ) : null}
      {has("reject") ? (
        <Card title="Reject this role">
          <form action={rejAction} className="grid gap-2 text-sm">
            <input type="hidden" name="job_id" value={jobId} />
            <label>Reason ({10}+ characters)<input className={inputClass} name="reason" maxLength={500} placeholder="e.g. Not interested in this team." /></label>
            <div><button className={subtleButtonClass} disabled={rejPending}>{rejPending ? "Saving…" : "Reject"}</button></div>
            <FormMessage state={rejState} />
          </form>
        </Card>
      ) : null}
    </div>
  );
}
