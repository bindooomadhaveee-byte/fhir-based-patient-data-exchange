"""Client that moves a patient's record from one FHIR node to another."""
import argparse
import json

import requests

HEADERS = {"Accept": "application/fhir+json",
           "Content-Type": "application/fhir+json"}


class ExchangeError(Exception):
    pass


class FhirClient:
    def __init__(self, base_url, timeout=10):
        self.base = base_url.rstrip("/")
        self.timeout = timeout

    def _check(self, r):
        if not r.ok:
            raise ExchangeError(f"{r.request.method} {r.url} -> {r.status_code}: {r.text}")
        return r.json() if r.content else None

    def get(self, path, **params):
        return self._check(requests.get(f"{self.base}/{path}", params=params,
                                        headers=HEADERS, timeout=self.timeout))

    def post(self, path, body):
        return self._check(requests.post(f"{self.base}/{path}", data=json.dumps(body),
                                         headers=HEADERS, timeout=self.timeout))

    def search_patients(self, **params):
        b = self.get("Patient", **params)
        return [e["resource"] for e in b.get("entry", [])]

    def everything(self, patient_id):
        b = self.get(f"Patient/{patient_id}/$everything")
        return [e["resource"] for e in b.get("entry", [])]


def strip_meta(resource):
    r = dict(resource)
    r.pop("meta", None)
    return r


def to_transaction(resources):
    """Build a transaction Bundle that preserves resource ids (PUT)."""
    return {
        "resourceType": "Bundle",
        "type": "transaction",
        "entry": [{
            "resource": strip_meta(r),
            "request": {"method": "PUT", "url": f"{r['resourceType']}/{r['id']}"},
        } for r in resources],
    }


def exchange_patient(source_url, dest_url, patient_id):
    """Pull Patient + Observations from source and push them to destination."""
    source, dest = FhirClient(source_url), FhirClient(dest_url)
    resources = source.everything(patient_id)
    result = dest.post("", to_transaction(resources))
    return {"transferred": len(resources), "response": result}


def main():
    ap = argparse.ArgumentParser(description="Exchange a patient between FHIR nodes")
    ap.add_argument("--source", required=True, help="e.g. http://localhost:5001")
    ap.add_argument("--dest", required=True, help="e.g. http://localhost:5002")
    ap.add_argument("--patient-id", required=True)
    a = ap.parse_args()
    print(json.dumps(exchange_patient(a.source, a.dest, a.patient_id), indent=2))


if __name__ == "__main__":
    main()
