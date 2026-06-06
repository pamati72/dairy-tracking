"""Email notifications via Amazon SES (with a stdout fallback for dev).

Sent when a matched pair is approved → the AP workflow's "payment due"
notification (per the v1 spec). Failure to send is non-fatal — the event
log is the source of truth; email is a convenience.
"""
from __future__ import annotations

import logging
import os

from app.core.config import settings

logger = logging.getLogger(__name__)


class StdoutNotifier:
    """Dev/test fallback that logs the email to stdout."""
    name = "stdout"

    def send(self, *, to: list[str], subject: str, body: str) -> bool:
        logger.info(
            "[stdout-notifier] to=%s subject=%s\n%s", to, subject, body
        )
        return True


class SESNotifier:
    """Amazon SES via boto3."""
    name = "ses"

    def __init__(self) -> None:
        self._client = None

    def _get_client(self):
        if self._client is None:
            try:
                import boto3  # type: ignore
            except ImportError as e:
                raise RuntimeError("boto3 is required for SES") from e
            region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
            self._client = boto3.client("ses", region_name=region) if region else boto3.client("ses")
        return self._client

    def send(self, *, to: list[str], subject: str, body: str) -> bool:
        if not settings.NOTIFICATION_FROM_EMAIL:
            logger.warning("NOTIFICATION_FROM_EMAIL not set; skipping send")
            return False
        try:
            self._get_client().send_email(
                Source=settings.NOTIFICATION_FROM_EMAIL,
                Destination={"ToAddresses": to},
                Message={
                    "Subject": {"Data": subject},
                    "Body": {"Text": {"Data": body}},
                },
            )
            return True
        except Exception as e:
            logger.exception("SES send_email failed: %s", e)
            return False


_notifier = None


def get_notifier():
    global _notifier
    if _notifier is None:
        if settings.NOTIFICATION_BACKEND == "ses":
            _notifier = SESNotifier()
        else:
            _notifier = StdoutNotifier()
    return _notifier


def notify_payment_due(
    *,
    to: list[str],
    vendor_name: str,
    total_amount: float | None,
    reference_number: str | None,
    document_match_id: int,
) -> bool:
    if not to:
        logger.info("notify_payment_due skipped: no recipients")
        return False
    amount_str = f"${total_amount:,.2f}" if total_amount is not None else "(amount not set)"
    ref_str = f" ref {reference_number}" if reference_number else ""
    subject = f"Payment due: {vendor_name} — {amount_str}"
    body = (
        f"A matched delivery receipt and invoice from {vendor_name} have been "
        f"approved for payment.\n\n"
        f"Amount: {amount_str}{ref_str}\n"
        f"Match ID: {document_match_id}\n\n"
        f"Review and mark as paid in the app: /payment-due"
    )
    return get_notifier().send(to=to, subject=subject, body=body)
