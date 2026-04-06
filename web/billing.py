"""
Stripe integration: checkout sessions, webhook handling, billing portal.
"""

import logging
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Optional

import stripe

from config import settings
from config.constants import PAYMENT_GRACE_PERIOD_DAYS

logger = logging.getLogger(__name__)

# Configure Stripe
stripe.api_key = settings.STRIPE_SECRET_KEY


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ── Idempotency ──────────────────────────────────────────────────────────


def _is_event_processed(event_id: str) -> bool:
    """Check if a webhook event has already been processed."""
    conn = _get_conn()
    try:
        row = conn.execute(
            "SELECT 1 FROM processed_webhooks WHERE event_id = ?", (event_id,)
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def _mark_event_processed(event_id: str, event_type: str) -> None:
    """Record a webhook event as processed."""
    conn = _get_conn()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO processed_webhooks (event_id, event_type) VALUES (?, ?)",
            (event_id, event_type),
        )
        conn.commit()
    finally:
        conn.close()


# ── Checkout ─────────────────────────────────────────────────────────────


def create_checkout_session(user_id: str, price_id: str) -> Optional[str]:
    """
    Create a Stripe Checkout Session for the given user and price.
    Returns the checkout session URL, or None on failure.
    """
    from web.subscriber_db import get_user_by_id

    user = get_user_by_id(user_id)
    if not user:
        logger.error("Cannot create checkout: user %s not found", user_id)
        return None

    try:
        session = stripe.checkout.Session.create(
            mode="subscription",
            payment_method_types=["card"],
            line_items=[{"price": price_id, "quantity": 1}],
            customer_email=user["email"] if not user.get("stripe_customer_id") else None,
            customer=user.get("stripe_customer_id") or None,
            success_url=f"{settings.BASE_URL}/account?checkout=success",
            cancel_url=f"{settings.BASE_URL}/pricing?checkout=cancelled",
            metadata={"user_id": user_id},
        )
        return session.url
    except stripe.StripeError as exc:
        logger.error("Stripe checkout error for user %s: %s", user_id, exc)
        return None


# ── Webhook handling ─────────────────────────────────────────────────────


def handle_webhook(payload: bytes, signature: str) -> dict:
    """
    Validate and process a Stripe webhook event.
    Returns {"status": "ok"|"skipped"|"error", "detail": ...}.
    """
    # Verify signature
    try:
        event = stripe.Webhook.construct_event(
            payload, signature, settings.STRIPE_WEBHOOK_SECRET
        )
    except stripe.SignatureVerificationError:
        logger.warning("Webhook signature verification failed")
        return {"status": "error", "detail": "Invalid signature"}
    except ValueError:
        logger.warning("Invalid webhook payload")
        return {"status": "error", "detail": "Invalid payload"}

    event_id = event["id"]
    event_type = event["type"]

    # Idempotency check
    if _is_event_processed(event_id):
        logger.info("Webhook event %s already processed, skipping", event_id)
        return {"status": "skipped", "detail": "Already processed"}

    # Dispatch
    handler = _EVENT_HANDLERS.get(event_type)
    if handler:
        try:
            handler(event)
            _mark_event_processed(event_id, event_type)
            logger.info("Processed webhook event %s (%s)", event_id, event_type)
            return {"status": "ok", "detail": event_type}
        except Exception as exc:
            logger.error("Error processing webhook %s: %s", event_id, exc, exc_info=True)
            return {"status": "error", "detail": str(exc)}
    else:
        logger.debug("Unhandled webhook event type: %s", event_type)
        _mark_event_processed(event_id, event_type)
        return {"status": "skipped", "detail": f"Unhandled event type: {event_type}"}


# ── Event handlers ───────────────────────────────────────────────────────


def _handle_checkout_completed(event: dict) -> None:
    """checkout.session.completed -> upgrade user tier."""
    from web.subscriber_db import link_stripe, update_user_tier

    session = event["data"]["object"]
    user_id = session.get("metadata", {}).get("user_id")
    customer_id = session.get("customer")

    if not user_id:
        logger.warning("Checkout completed without user_id in metadata")
        return

    # Determine tier from price
    line_items = session.get("line_items", {}).get("data", [])
    price_id = None
    if line_items:
        price_id = line_items[0].get("price", {}).get("id")

    # Fallback: check subscription metadata
    if not price_id:
        subscription_id = session.get("subscription")
        if subscription_id:
            try:
                sub = stripe.Subscription.retrieve(subscription_id, expand=["items.data"])
                if sub["items"]["data"]:
                    price_id = sub["items"]["data"][0]["price"]["id"]
            except stripe.StripeError:
                pass

    tier = _price_id_to_tier(price_id)

    if customer_id:
        link_stripe(user_id, customer_id)

    update_user_tier(user_id, tier)
    logger.info("User %s upgraded to %s after checkout", user_id, tier)


def _handle_invoice_paid(event: dict) -> None:
    """invoice.paid -> extend access (renewal confirmation)."""
    from web.subscriber_db import update_user_tier

    invoice = event["data"]["object"]
    customer_id = invoice.get("customer")

    if not customer_id:
        return

    user = _get_user_by_stripe_customer(customer_id)
    if not user:
        logger.warning("Invoice paid for unknown customer %s", customer_id)
        return

    # Determine tier from invoice lines
    lines = invoice.get("lines", {}).get("data", [])
    price_id = None
    if lines:
        price_id = lines[0].get("price", {}).get("id")

    tier = _price_id_to_tier(price_id)
    update_user_tier(user["id"], tier)
    logger.info("Renewed user %s at tier %s", user["id"], tier)


def _handle_invoice_payment_failed(event: dict) -> None:
    """invoice.payment_failed -> start grace period (keep current tier)."""
    invoice = event["data"]["object"]
    customer_id = invoice.get("customer")

    if not customer_id:
        return

    user = _get_user_by_stripe_customer(customer_id)
    if not user:
        return

    grace_end = datetime.now(timezone.utc) + timedelta(days=PAYMENT_GRACE_PERIOD_DAYS)
    logger.warning(
        "Payment failed for user %s (customer %s). Grace period until %s",
        user["id"],
        customer_id,
        grace_end.isoformat(),
    )
    # Note: actual grace-period enforcement would check this date before
    # downgrading. For now we log and keep the current tier.


def _handle_subscription_deleted(event: dict) -> None:
    """customer.subscription.deleted -> downgrade to free."""
    from web.subscriber_db import update_user_tier

    subscription = event["data"]["object"]
    customer_id = subscription.get("customer")

    if not customer_id:
        return

    user = _get_user_by_stripe_customer(customer_id)
    if not user:
        logger.warning("Subscription deleted for unknown customer %s", customer_id)
        return

    update_user_tier(user["id"], "free")
    logger.info("Downgraded user %s to free after subscription deletion", user["id"])


_EVENT_HANDLERS = {
    "checkout.session.completed": _handle_checkout_completed,
    "invoice.paid": _handle_invoice_paid,
    "invoice.payment_failed": _handle_invoice_payment_failed,
    "customer.subscription.deleted": _handle_subscription_deleted,
}


# ── Helpers ──────────────────────────────────────────────────────────────


def _price_id_to_tier(price_id: Optional[str]) -> str:
    """Map a Stripe price ID to a tier name."""
    if price_id == settings.STRIPE_PREMIUM_PRICE_ID:
        return "premium"
    if price_id == settings.STRIPE_PRO_PRICE_ID:
        return "pro"
    return "pro"  # Default to pro if price mapping unclear


def _get_user_by_stripe_customer(customer_id: str) -> Optional[dict]:
    """Look up a user by Stripe customer ID."""
    conn = _get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM users WHERE stripe_customer_id = ?", (customer_id,)
        ).fetchone()
        if row:
            from web.subscriber_db import _row_to_user
            return _row_to_user(row)
        return None
    finally:
        conn.close()


# ── Billing portal ───────────────────────────────────────────────────────


def get_billing_portal_url(customer_id: str) -> Optional[str]:
    """
    Create a Stripe Billing Portal session and return its URL.
    Returns None on failure.
    """
    try:
        session = stripe.billing_portal.Session.create(
            customer=customer_id,
            return_url=f"{settings.BASE_URL}/account",
        )
        return session.url
    except stripe.StripeError as exc:
        logger.error("Stripe portal error for customer %s: %s", customer_id, exc)
        return None
