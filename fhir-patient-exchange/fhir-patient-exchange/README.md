# FHIR-Based Patient Data Exchange (Base Project)

A small, dependency-light reference project showing how two healthcare systems
can exchange patient records using the **HL7 FHIR R4** standard.

## What's included
| Part | Description |
|------|-------------|
| `app/` | FHIR REST server (Flask + SQLite) for `Patient` and `Observation` |
| `client/exchange_client.py` | Pulls `Patient/$everything` from one node and pushes it to another as a FHIR **transaction Bundle** |
| `demo.py` | Spins up "Hospital A" and "Hospital B" and exchanges a patient between them |
| `tests/` | pytest suite |
| `sample_data/` | Example Patient and Observation JSON |

## Supported FHIR interactions
- `GET /metadata` - CapabilityStatement
- `POST /{type}`, `GET /{type}/{id}`, `PUT /{type}/{id}`, `DELETE /{type}/{id}`
- `GET /Patient?family=&given=&name=&gender=&birthdate=&identifier=`
- `GET /Observation?subject=Patient/{id}&code=`
- `GET /Patient/{id}/$everything`
- `POST /` with a `transaction` / `batch` Bundle (all-or-nothing validation)

## Quick start
```bash
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt

python demo.py          # full A -> B exchange demo
pytest                  # run tests
```

### Run two nodes manually
```bash
python run_node.py --port 5001 --db hospital_a.db
python run_node.py --port 5002 --db hospital_b.db

curl -X POST localhost:5001/Patient -H "Content-Type: application/fhir+json" -d @sample_data/patient.json
python -m client.exchange_client --source http://localhost:5001 --dest http://localhost:5002 --patient-id <ID>
curl localhost:5002/Patient/<ID>
```

## Exchange flow
```
Hospital A (FHIR server)                  Hospital B (FHIR server)
   Patient + Observations                       |
        | GET /Patient/{id}/$everything         |
        v                                       |
   exchange client --- transaction Bundle (PUT, ids preserved) ---> POST /
```

## Next steps (production hardening)
- Authentication/authorization: SMART on FHIR / OAuth2, TLS
- Full profile validation (HL7 validator, `fhir.resources`, US Core / ABDM profiles)
- More resources: Encounter, Condition, MedicationRequest, AllergyIntolerance
- Consent, audit logging (AuditEvent), Provenance, and patient identity matching
- Replace SQLite with PostgreSQL or a production FHIR server (HAPI FHIR)
- Disclaimer: educational base project, not certified for clinical use.
