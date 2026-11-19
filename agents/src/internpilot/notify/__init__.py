"""Owner notifications for InternPilot 2.0: a daily digest of new relevant opportunities and a CV-ready alert.

Email is independent of application submission: nothing here applies to anything. Delivery defaults to dry-run (a
message file is written locally and nothing is sent). Messages carry the official posting link and links into the
authenticated app only; they never contain CV text, contact details, storage links or signed URLs.
"""

from internpilot.notify.messages import (
    CvReadyInput,
    DigestInput,
    Message,
    NotifyBlocked,
    OpportunityItem,
    cv_ready_message,
    digest_message,
)
from internpilot.notify.outbox import DeliveryResult, DryRunSender, InMemoryOutbox, deliver

__all__ = ["CvReadyInput", "DeliveryResult", "DigestInput", "DryRunSender", "InMemoryOutbox", "Message", "NotifyBlocked",
           "OpportunityItem", "cv_ready_message", "deliver", "digest_message"]
