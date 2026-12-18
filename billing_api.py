import hashlib
import hmac
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


class APIError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


def required_env(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def public_url(value):
    if value.startswith(("https://", "http://")):
        return value.rstrip("/")
    return f"https://{value.rstrip('/')}"


def json_request(url, method="GET", headers=None, body=None):
    request = Request(url, data=body, headers=headers or {}, method=method)
    try:
        with urlopen(request, timeout=15) as response:
            response_body = response.read()
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise APIError(f"Upstream request failed ({error.code}): {detail}", error.code) from error
    except URLError as error:
        raise APIError(f"Upstream service unavailable: {error.reason}") from error
    try:
        return json.loads(response_body) if response_body else {}
    except json.JSONDecodeError as error:
        raise APIError("Upstream service returned invalid JSON") from error


def get_authenticated_user(access_token):
    supabase_url = required_env("SUPABASE_URL").rstrip("/")
    anon_key = required_env("SUPABASE_ANON_KEY")
    try:
        user = json_request(
            f"{supabase_url}/auth/v1/user",
            headers={
                "apikey": anon_key,
                "Authorization": f"Bearer {access_token}",
            },
        )
    except APIError as error:
        raise APIError("Invalid or expired login session", 401) from error
    if not user.get("id") or not user.get("email"):
        raise APIError("Login session has no verified user identity", 401)
    return user


def get_subscription_record(user_id):
    supabase_url = required_env("SUPABASE_URL").rstrip("/")
    service_key = required_env("SUPABASE_SERVICE_ROLE_KEY")
    result = json_request(
        f"{supabase_url}/rest/v1/subscriptions?"
        "select=subscription_status,stripe_customer_id,stripe_subscription_id"
        f"&user_id=eq.{quote(user_id, safe='')}",
        headers={
            "apikey": service_key,
            "Authorization": f"Bearer {service_key}",
        },
    )
    return result[0] if result else {}


def get_stripe_subscription(subscription_id):
    return json_request(
        f"https://api.stripe.com/v1/subscriptions/{quote(subscription_id, safe='')}",
        headers={"Authorization": f"Bearer {required_env('STRIPE_SECRET_KEY')}"},
    )


def create_checkout_session(access_token):
    user = get_authenticated_user(access_token)
    subscription = get_subscription_record(user["id"])
    if subscription.get("subscription_status") in ("active", "trialing"):
        raise APIError("This account already has an active subscription", 409)
    app_url = public_url(required_env("APP_URL"))
    checkout_parameters = {
        "mode": "subscription",
        "line_items[0][price]": required_env("STRIPE_PRICE_ID"),
        "line_items[0][quantity]": "1",
        "success_url": f"{app_url}/?subscription=success",
        "cancel_url": f"{app_url}/?subscription=cancelled",
        "client_reference_id": user["id"],
        "metadata[supabase_user_id]": user["id"],
        "subscription_data[metadata][supabase_user_id]": user["id"],
    }
    if subscription.get("stripe_customer_id"):
        checkout_parameters["customer"] = subscription["stripe_customer_id"]
    else:
        checkout_parameters["customer_email"] = user["email"]
    form = urlencode(checkout_parameters).encode()
    try:
        session = json_request(
            "https://api.stripe.com/v1/checkout/sessions",
            method="POST",
            headers={
                "Authorization": f"Bearer {required_env('STRIPE_SECRET_KEY')}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            body=form,
        )
    except APIError as error:
        raise APIError("Could not start Stripe Checkout") from error
    if not session.get("url"):
        raise APIError("Stripe did not return a checkout URL")
    return {"url": session["url"]}


def create_portal_session(access_token):
    user = get_authenticated_user(access_token)
    subscription = get_subscription_record(user["id"])
    if not subscription.get("stripe_customer_id"):
        raise APIError("No Stripe customer is associated with this account", 404)
    form = urlencode({
        "customer": subscription["stripe_customer_id"],
        "return_url": public_url(required_env("APP_URL")),
    }).encode()
    try:
        portal = json_request(
            "https://api.stripe.com/v1/billing_portal/sessions",
            method="POST",
            headers={
                "Authorization": f"Bearer {required_env('STRIPE_SECRET_KEY')}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            body=form,
        )
    except APIError as error:
        raise APIError("Could not open the Stripe billing portal") from error
    if not portal.get("url"):
        raise APIError("Stripe did not return a billing portal URL")
    return {"url": portal["url"]}


def verify_stripe_signature(payload, signature_header, now=None):
    timestamp = None
    signatures = []
    for item in signature_header.split(","):
        key, separator, value = item.partition("=")
        if not separator:
            continue
        if key == "t":
            timestamp = value
        elif key == "v1":
            signatures.append(value)
    if not timestamp or not signatures:
        raise APIError("Missing or malformed Stripe signature", 400)
    try:
        timestamp_int = int(timestamp)
    except ValueError as error:
        raise APIError("Malformed Stripe signature timestamp", 400) from error
    if abs((now if now is not None else time.time()) - timestamp_int) > 300:
        raise APIError("Expired Stripe webhook signature", 400)

    signed_payload = timestamp.encode() + b"." + payload
    expected = hmac.new(
        required_env("STRIPE_WEBHOOK_SECRET").encode(),
        signed_payload,
        hashlib.sha256,
    ).hexdigest()
    if not any(hmac.compare_digest(expected, signature) for signature in signatures):
        raise APIError("Invalid Stripe webhook signature", 400)


def upsert_subscription(user_id, subscription_status, customer_id, subscription_id):
    supabase_url = required_env("SUPABASE_URL").rstrip("/")
    service_key = required_env("SUPABASE_SERVICE_ROLE_KEY")
    body = json.dumps({
        "user_id": user_id,
        "subscription_status": subscription_status,
        "stripe_customer_id": customer_id,
        "stripe_subscription_id": subscription_id,
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }).encode()
    json_request(
        f"{supabase_url}/rest/v1/subscriptions?on_conflict=user_id",
        method="POST",
        headers={
            "apikey": service_key,
            "Authorization": f"Bearer {service_key}",
            "Content-Type": "application/json",
            "Prefer": "resolution=merge-duplicates,return=minimal",
        },
        body=body,
    )


def handle_stripe_event(event):
    if not isinstance(event, dict):
        raise APIError("Invalid Stripe event", 400)
    event_type = event.get("type")
    data = event.get("data", {}).get("object", {})

    def sync_subscription(user_id, status, customer_id, subscription_id):
        current = get_subscription_record(user_id)
        if (
            current.get("subscription_status") in ("active", "trialing")
            and current.get("stripe_subscription_id") != subscription_id
        ):
            return
        try:
            upsert_subscription(user_id, status, customer_id, subscription_id)
        except APIError as error:
            raise APIError("Subscription status could not be saved", 500) from error

    if event_type in ("customer.subscription.created", "customer.subscription.updated",
                      "customer.subscription.deleted"):
        subscription = get_stripe_subscription(data.get("id", ""))
        user_id = subscription.get("metadata", {}).get("supabase_user_id")
        if not user_id:
            raise APIError("Subscription event is missing its user reference", 400)
        status = subscription.get("status", "canceled")
        sync_subscription(
            user_id,
            status,
            subscription.get("customer"),
            subscription.get("id"),
        )


class BillingHandler(BaseHTTPRequestHandler):
    def send_json(self, status, payload):
        encoded = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        if self.path == "/health":
            self.send_json(200, {"status": "ok"})
        else:
            self.send_json(404, {"error": "Not found"})

    def do_POST(self):
        if self.path not in ("/checkout", "/portal", "/webhook"):
            self.send_json(404, {"error": "Not found"})
            return
        try:
            try:
                content_length = int(self.headers.get("Content-Length", "0"))
            except ValueError as error:
                raise APIError("Invalid request size", 400) from error
            if content_length <= 0 or content_length > 1_000_000:
                raise APIError("Invalid request size", 400)
            body = self.rfile.read(content_length)
            if self.path in ("/checkout", "/portal"):
                authorization = self.headers.get("Authorization", "")
                scheme, _, token = authorization.partition(" ")
                if scheme.lower() != "bearer" or not token:
                    raise APIError("A valid login session is required", 401)
                if self.path == "/checkout":
                    response = create_checkout_session(token)
                else:
                    response = create_portal_session(token)
                self.send_json(200, response)
                return

            verify_stripe_signature(body, self.headers.get("Stripe-Signature", ""))
            try:
                event = json.loads(body)
            except json.JSONDecodeError as error:
                raise APIError("Invalid webhook JSON", 400) from error
            handle_stripe_event(event)
            self.send_json(200, {"received": True})
        except APIError as error:
            self.send_json(error.status, {"error": str(error)})
        except (ValueError, RuntimeError) as error:
            print(f"Billing configuration or request error: {error}")
            self.send_json(500, {"error": "Billing service is not configured correctly"})

    def log_message(self, format_string, *args):
        print(f"{self.address_string()} - {format_string % args}")


def main():
    for name in (
        "SUPABASE_URL",
        "SUPABASE_ANON_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
        "STRIPE_SECRET_KEY",
        "STRIPE_PRICE_ID",
    ):
        required_env(name)
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), BillingHandler)
    print(f"Billing API listening on port {port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
