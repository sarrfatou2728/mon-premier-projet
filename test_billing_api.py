import hashlib
import hmac
import os
import unittest
from unittest.mock import patch

import billing_api


class StripeWebhookTests(unittest.TestCase):
    def test_accepts_valid_recent_signature(self):
        payload = b'{"type":"ignored"}'
        timestamp = 1_700_000_000
        secret = "test-webhook-secret"
        signed = str(timestamp).encode() + b"." + payload
        signature = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()

        with patch.dict(os.environ, {"STRIPE_WEBHOOK_SECRET": secret}):
            billing_api.verify_stripe_signature(
                payload, f"t={timestamp},v1={signature}", now=timestamp
            )

    def test_rejects_invalid_or_expired_signature(self):
        payload = b'{"type":"ignored"}'
        with patch.dict(os.environ, {"STRIPE_WEBHOOK_SECRET": "test-webhook-secret"}):
            with self.assertRaises(billing_api.APIError):
                billing_api.verify_stripe_signature(payload, "t=1700000000,v1=bad", now=1700000000)
            with self.assertRaises(billing_api.APIError):
                billing_api.verify_stripe_signature(payload, "t=1,v1=bad", now=1000)

    def test_subscription_events_update_entitlement(self):
        event = {
            "type": "customer.subscription.updated",
            "data": {"object": {
                "id": "sub-1",
            }},
        }
        active_subscription = {
            "status": "active",
            "metadata": {"supabase_user_id": "user-1"},
            "customer": "cus-1",
            "id": "sub-1",
        }
        canceled_subscription = {
            **active_subscription,
            "status": "canceled",
        }
        with (
            patch.object(billing_api, "upsert_subscription") as upsert,
            patch.object(
                billing_api,
                "get_stripe_subscription",
                side_effect=[active_subscription, canceled_subscription],
            ),
            patch.object(
                billing_api,
                "get_subscription_record",
                side_effect=[
                    {},
                    {"subscription_status": "active", "stripe_subscription_id": "sub-1"},
                ],
            ),
        ):
            billing_api.handle_stripe_event(event)
            upsert.assert_called_once_with("user-1", "active", "cus-1", "sub-1")

            event["type"] = "customer.subscription.deleted"
            billing_api.handle_stripe_event(event)
            self.assertEqual(upsert.call_args.args, ("user-1", "canceled", "cus-1", "sub-1"))

    def test_ignores_checkout_event_until_subscription_event(self):
        event = {
            "type": "checkout.session.completed",
            "data": {"object": {"mode": "subscription"}},
        }
        with (
            patch.object(billing_api, "upsert_subscription") as upsert,
            patch.object(billing_api, "get_stripe_subscription") as get_stripe_subscription,
        ):
            billing_api.handle_stripe_event(event)
        upsert.assert_not_called()
        get_stripe_subscription.assert_not_called()

    def test_stale_subscription_event_cannot_replace_current_subscription(self):
        event = {
            "type": "customer.subscription.deleted",
            "data": {"object": {"id": "sub-old"}},
        }
        with (
            patch.object(billing_api, "upsert_subscription") as upsert,
            patch.object(
                billing_api,
                "get_stripe_subscription",
                return_value={
                    "id": "sub-old",
                    "status": "canceled",
                    "metadata": {"supabase_user_id": "user-1"},
                },
            ),
            patch.object(
                billing_api,
                "get_subscription_record",
                return_value={
                    "subscription_status": "active",
                    "stripe_subscription_id": "sub-new",
                },
            ),
        ):
            billing_api.handle_stripe_event(event)
        upsert.assert_not_called()

    def test_active_subscriber_cannot_start_another_checkout(self):
        with (
            patch.object(billing_api, "get_authenticated_user", return_value={"id": "user-1"}),
            patch.object(
                billing_api,
                "get_subscription_record",
                return_value={"subscription_status": "active"},
            ),
        ):
            with self.assertRaises(billing_api.APIError) as error:
                billing_api.create_checkout_session("access-token")
        self.assertEqual(error.exception.status, 409)


if __name__ == "__main__":
    unittest.main()
