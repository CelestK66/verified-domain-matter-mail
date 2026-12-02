import json
import os
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"Infrai request rejected: {code}")
        self.code, self.detail, self.status = code, detail, status


class InfraiClient:
    def __init__(self, api_key: str, base_url: str = "https://api.infrai.cc/v1"):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    def request(self, method: str, path: str, payload: Optional[Dict[str, Any]] = None,
                query: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = self.base_url + path
        if query:
            url += "?" + urlencode(query)
        body = json.dumps(payload).encode() if payload is not None else None
        req = Request(url, data=body, method=method,
                      headers={"Authorization": f"Bearer {self.api_key}",
                               "Content-Type": "application/json"})
        for attempt in range(3):
            try:
                with urlopen(req, timeout=20) as response:
                    status, raw = response.status, response.read()
            except HTTPError as exc:
                status, raw = exc.code, exc.read()
            except URLError as exc:
                if attempt == 2:
                    raise RuntimeError(f"network error: {exc.reason}") from exc
                time.sleep(2 ** attempt)
                continue
            env = json.loads(raw.decode() or "{}")
            if not env.get("ok"):
                error = env.get("error") or {"code": "UNKNOWN", "message": "request rejected"}
                if status == 429 and attempt < 2:
                    time.sleep(2 ** attempt)
                    continue
                raise InfraiError(error.get("code", "UNKNOWN"), error, status)
            return env
        raise RuntimeError("request retry budget exhausted")

    def add_domain(self, domain: str) -> Dict[str, Any]:
        return self.request("POST", "/dns/domain/add", {"domain": domain})

    def upsert_record(self, zone_id: str, record_type: str, name: str, content: str,
                      ttl: int = 300, priority: Optional[int] = None) -> Dict[str, Any]:
        data: Dict[str, Any] = {"zone_id": zone_id, "record_type": record_type,
                                "name": name, "content": content, "ttl": ttl}
        if priority is not None:
            data["priority"] = priority
        return self.request("PUT", "/dns/record/upsert", data)

    def verify_domain(self, domain: str) -> Dict[str, Any]:
        return self.request("POST", "/email/domain/verify", {"domain": domain})


@dataclass
class MatterIntake:
    matter_id: str
    client_email: str
    deadline: str
    document_name: str


def follow_up_needed(matter: MatterIntake, today: str) -> bool:
    """A follow-up is due when the deadline is today or earlier."""
    return matter.deadline <= today


def deliver_signed_document(matter: MatterIntake, domain: str, client: InfraiClient) -> Dict[str, Any]:
    verification = client.verify_domain(domain)
    verification_data = verification.get("data") or {}
    domain_result = client.add_domain(domain)
    data = domain_result.get("data") or {}
    zone_id = data.get("zone_id")
    if not zone_id:
        raise ValueError("dns.domain.add response did not include zone_id")
    for record in verification_data.get("dns_records") or []:
        client.upsert_record(
            zone_id, record.get("record_type") or record["type"], record["name"],
            record.get("content") if "content" in record else record["value"],
            ttl=record.get("ttl", 300), priority=record.get("priority"))
    verification = client.verify_domain(domain)
    status = (verification.get("data") or {}).get("status")
    if status is None:
        raise ValueError("email.domain.verify response did not include status")
    nameservers = data.get("nameservers") or data.get("name_servers") or []
    return {"matter_id": matter.matter_id, "to": matter.client_email,
            "document": matter.document_name, "domain": domain,
            "verification_status": status, "nameservers": nameservers,
            "registrar_action": (
                "Delegate the domain to these nameservers at your registrar, wait for "
                "DNS propagation, then rerun verification."
                if nameservers and (data.get("state") or data.get("status")) != "active" else None),
            "follow_up_due": follow_up_needed(matter, time.strftime("%Y-%m-%d"))}


def main() -> None:
    key = os.environ.get("INFRAI_API_KEY")
    if not key:
        raise SystemExit("Set INFRAI_API_KEY before running")
    domain = os.environ.get("INFRAI_DEMO_DOMAIN")
    recipient = os.environ.get("INFRAI_DEMO_RECIPIENT")
    if not domain or not recipient:
        raise SystemExit("Set INFRAI_DEMO_DOMAIN and INFRAI_DEMO_RECIPIENT before running")
    matter = MatterIntake("MAT-1042", recipient, "2026-09-20", "settlement.pdf")
    result = deliver_signed_document(matter, domain, InfraiClient(key))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
