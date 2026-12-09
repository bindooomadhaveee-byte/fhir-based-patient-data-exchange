"""Lightweight validation of the FHIR resources this project supports.

This is NOT full FHIR validation (use the HL7 validator or `fhir.resources`
for that) - it checks the essentials so bad data is rejected early.
"""
import re

SUPPORTED_TYPES = {"Patient", "Observation"}
GENDERS = {"male", "female", "other", "unknown"}
OBS_STATUS = {"registered", "preliminary", "final", "amended", "corrected",
              "cancelled", "entered-in-error", "unknown"}
DATE_RE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")


def validate(resource, expected_type=None):
    """Return a list of error strings (empty list = valid)."""
    errors = []
    if not isinstance(resource, dict):
        return ["Body must be a JSON object"]
    rtype = resource.get("resourceType")
    if rtype not in SUPPORTED_TYPES:
        return [f"Unsupported or missing resourceType: {rtype!r}"]
    if expected_type and rtype != expected_type:
        errors.append(f"resourceType {rtype!r} does not match endpoint {expected_type!r}")

    if rtype == "Patient":
        errors += _validate_patient(resource)
    elif rtype == "Observation":
        errors += _validate_observation(resource)
    return errors


def _validate_patient(p):
    errors = []
    if "gender" in p and p["gender"] not in GENDERS:
        errors.append(f"Patient.gender must be one of {sorted(GENDERS)}")
    if "birthDate" in p and not DATE_RE.match(str(p["birthDate"])):
        errors.append("Patient.birthDate must be YYYY, YYYY-MM or YYYY-MM-DD")
    names = p.get("name", [])
    if not isinstance(names, list) or not all(isinstance(n, dict) for n in names):
        errors.append("Patient.name must be a list of HumanName objects")
    elif not names:
        errors.append("Patient.name is required (this server requires at least one)")
    return errors


def _validate_observation(o):
    errors = []
    if o.get("status") not in OBS_STATUS:
        errors.append(f"Observation.status is required, one of {sorted(OBS_STATUS)}")
    if not isinstance(o.get("code"), dict):
        errors.append("Observation.code is required (CodeableConcept)")
    ref = (o.get("subject") or {}).get("reference", "")
    if not re.match(r"^Patient/[A-Za-z0-9\-\.]{1,64}$", ref):
        errors.append("Observation.subject.reference must look like 'Patient/<id>'")
    return errors
