import json

import pytest

from app.server import create_app
from client.exchange_client import to_transaction

H = {"Content-Type": "application/fhir+json"}
PATIENT = {"resourceType": "Patient", "name": [{"family": "Rao", "given": ["Ravi"]}],
           "gender": "male", "birthDate": "1990-01-01",
           "identifier": [{"value": "X1"}]}


@pytest.fixture
def client():
    return create_app().test_client()


def post(c, path, body):
    return c.post(path, data=json.dumps(body), headers=H)


def test_metadata(client):
    assert client.get("/metadata").get_json()["resourceType"] == "CapabilityStatement"


def test_create_read_update_delete(client):
    r = post(client, "/Patient", PATIENT)
    assert r.status_code == 201
    pid = r.get_json()["id"]
    assert client.get(f"/Patient/{pid}").get_json()["name"][0]["family"] == "Rao"
    upd = dict(PATIENT, gender="other")
    r = client.put(f"/Patient/{pid}", data=json.dumps(upd), headers=H)
    assert r.status_code == 200 and r.get_json()["meta"]["versionId"] == "2"
    assert client.delete(f"/Patient/{pid}").status_code == 204
    assert client.get(f"/Patient/{pid}").status_code == 404


def test_validation_rejects_bad_data(client):
    r = post(client, "/Patient", dict(PATIENT, gender="robot"))
    assert r.status_code == 422
    assert r.get_json()["resourceType"] == "OperationOutcome"


def test_search(client):
    post(client, "/Patient", PATIENT)
    assert client.get("/Patient?family=rao").get_json()["total"] == 1
    assert client.get("/Patient?family=nobody").get_json()["total"] == 0
    assert client.get("/Patient?identifier=X1").get_json()["total"] == 1


def test_everything_and_transaction_exchange(client):
    pid = post(client, "/Patient", PATIENT).get_json()["id"]
    obs = {"resourceType": "Observation", "status": "final",
           "code": {"coding": [{"code": "8867-4"}]},
           "subject": {"reference": f"Patient/{pid}"}}
    post(client, "/Observation", obs)
    resources = [e["resource"] for e in
                 client.get(f"/Patient/{pid}/$everything").get_json()["entry"]]
    assert len(resources) == 2

    other = create_app().test_client()
    r = other.post("/", data=json.dumps(to_transaction(resources)), headers=H)
    assert r.status_code == 200
    assert other.get(f"/Patient/{pid}/$everything").get_json()["total"] == 2


def test_transaction_is_all_or_nothing(client):
    bad = {"resourceType": "Bundle", "type": "transaction", "entry": [
        {"resource": PATIENT, "request": {"method": "PUT", "url": "Patient/a"}},
        {"resource": {"resourceType": "Observation"}, "request": {"method": "PUT", "url": "Observation/b"}},
    ]}
    assert client.post("/", data=json.dumps(bad), headers=H).status_code == 422
    assert client.get("/Patient/a").status_code == 404
