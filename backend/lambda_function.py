"""
A-Link USA - "Submit Request" form backend.

Flow: Browser form -> API Gateway (HTTP API, POST /requests) -> this Lambda
      -> DynamoDB (every request is saved first)
      -> Salesforce Lead (optional, when SF_ENABLED=true)

Runtime: Python 3.15. Uses only the standard library + boto3 (built into Lambda),
so it can be pasted straight into the Lambda console editor.

Environment variables:
  TABLE_NAME  = alink-requests
  SF_ENABLED  = false  (set to true after Step 8)

SSM Parameter Store (needed only when SF_ENABLED=true):
  /alink/sf/domain         String        e.g. https://yourname-dev-ed.develop.my.salesforce.com
  /alink/sf/client_id      SecureString  External Client App consumer key
  /alink/sf/client_secret  SecureString  External Client App consumer secret
"""

import base64
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone

import boto3

TABLE = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
SSM = boto3.client("ssm")

SF_API_VERSION = "v62.0"
SERVICES = {"Translation", "Recruitment", "HR Consulting", "Other"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Kept between invocations while the Lambda container is warm.
_sf_cache = {}


def lambda_handler(event, context):
    try:
        data = _parse_body(event)
    except ValueError:
        return _response(400, {"error": "Invalid JSON"})

    # Honeypot: real users never see or fill the hidden "website" field.
    if data.get("website"):
        return _response(200, {"ok": True})

    error = _validate(data)
    if error:
        return _response(400, {"error": error})

    item = {
        "id": str(uuid.uuid4()),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "name": data["name"].strip(),
        "email": data["email"].strip().lower(),
        "phone": (data.get("phone") or "").strip(),
        "company": (data.get("company") or "").strip(),
        "service": data["service"],
        "message": data["message"].strip(),
        "language": (data.get("language") or "en")[:5],
        "page": (data.get("page") or "")[:200],
        "sf_status": "disabled",
    }
    TABLE.put_item(Item=item)

    if os.environ.get("SF_ENABLED") == "true":
        try:
            lead_id = _create_lead(item)
            _update_sf_status(item["id"], "created", lead_id=lead_id)
        except Exception as exc:  # the request is already saved, so never fail the user
            print(f"Salesforce error for {item['id']}: {exc}")
            _update_sf_status(item["id"], "error", error=str(exc)[:500])

    return _response(200, {"ok": True, "id": item["id"]})


# ---------- helpers ----------

def _parse_body(event):
    body = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode("utf-8")
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError("body must be a JSON object")
    return data


def _validate(d):
    name = (d.get("name") or "").strip()
    email = (d.get("email") or "").strip()
    message = (d.get("message") or "").strip()
    if not 1 <= len(name) <= 100:
        return "Name is required (max 100 characters)."
    if not EMAIL_RE.match(email) or len(email) > 200:
        return "A valid email is required."
    if d.get("service") not in SERVICES:
        return "Please choose a service."
    if not 1 <= len(message) <= 3000:
        return "Message is required (max 3000 characters)."
    if len(d.get("phone") or "") > 40 or len(d.get("company") or "") > 150:
        return "Phone or company is too long."
    return None


def _response(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def _update_sf_status(item_id, status, lead_id=None, error=None):
    expr = "SET sf_status = :s"
    values = {":s": status}
    if lead_id:
        expr += ", sf_lead_id = :l"
        values[":l"] = lead_id
    if error:
        expr += ", sf_error = :e"
        values[":e"] = error
    TABLE.update_item(Key={"id": item_id}, UpdateExpression=expr, ExpressionAttributeValues=values)


def _param(name):
    return SSM.get_parameter(Name=name, WithDecryption=True)["Parameter"]["Value"]


def _sf_token():
    """OAuth 2.0 Client Credentials flow against the org's My Domain."""
    if _sf_cache.get("expires", 0) > time.time():
        return _sf_cache["token"], _sf_cache["instance"]

    domain = _param("/alink/sf/domain").rstrip("/")
    form = urllib.parse.urlencode({
        "grant_type": "client_credentials",
        "client_id": _param("/alink/sf/client_id"),
        "client_secret": _param("/alink/sf/client_secret"),
    }).encode()
    req = urllib.request.Request(f"{domain}/services/oauth2/token", data=form, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        tok = json.load(resp)

    _sf_cache.update(token=tok["access_token"], instance=tok["instance_url"],
                     expires=time.time() + 25 * 60)
    return _sf_cache["token"], _sf_cache["instance"]


def _create_lead(item):
    token, instance = _sf_token()
    first, _, last = item["name"].rpartition(" ")
    lead = {
        "FirstName": first[:40] or None,
        "LastName": last[:80],
        "Company": item["company"] or "Individual",
        "Email": item["email"],
        "Phone": item["phone"] or None,
        "LeadSource": "Web",
        "Description": (
            f"Service: {item['service']}\n"
            f"Language: {item['language']}\n"
            f"Page: {item['page']}\n"
            f"DynamoDB id: {item['id']}\n\n"
            f"{item['message']}"
        )[:32000],
    }
    lead = {k: v for k, v in lead.items() if v is not None}

    req = urllib.request.Request(
        f"{instance}/services/data/{SF_API_VERSION}/sobjects/Lead",
        data=json.dumps(lead).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.load(resp)["id"]
    except urllib.error.HTTPError as exc:
        if exc.code == 401:  # token expired early: clear cache so the next call re-authenticates
            _sf_cache.clear()
        raise RuntimeError(f"{exc.code}: {exc.read().decode()[:400]}") from exc
