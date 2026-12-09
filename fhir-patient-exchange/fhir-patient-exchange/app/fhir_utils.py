"""Helpers to build FHIR response structures."""
from datetime import datetime, timezone


def operation_outcome(severity, code, diagnostics):
    return {
        "resourceType": "OperationOutcome",
        "issue": [{"severity": severity, "code": code, "diagnostics": diagnostics}],
    }


def bundle(btype, entries, total=None):
    b = {"resourceType": "Bundle", "type": btype,
         "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
         "entry": entries}
    if total is not None:
        b["total"] = total
    return b


def searchset_entry(resource):
    return {"fullUrl": f"{resource['resourceType']}/{resource['id']}",
            "resource": resource, "search": {"mode": "match"}}


def capability_statement(base_url):
    def res(t, params):
        return {"type": t,
                "interaction": [{"code": c} for c in
                                ("read", "create", "update", "delete", "search-type")],
                "searchParam": [{"name": n, "type": ty} for n, ty in params]}
    return {
        "resourceType": "CapabilityStatement",
        "status": "active",
        "date": datetime.now(timezone.utc).date().isoformat(),
        "kind": "instance",
        "fhirVersion": "4.0.1",
        "format": ["json"],
        "implementation": {"description": "Simple FHIR Patient Data Exchange node",
                           "url": base_url},
        "rest": [{
            "mode": "server",
            "resource": [
                res("Patient", [("family", "string"), ("given", "string"),
                                ("name", "string"), ("identifier", "token"),
                                ("gender", "token"), ("birthdate", "date")]),
                res("Observation", [("subject", "reference"), ("patient", "reference"),
                                    ("code", "token")]),
            ],
            "operation": [{"name": "everything", "definition": "Patient/$everything"}],
            "interaction": [{"code": "transaction"}, {"code": "batch"}],
        }],
    }
