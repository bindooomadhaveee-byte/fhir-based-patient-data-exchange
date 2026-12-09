"""End-to-end demo: Hospital A -> Hospital B patient data exchange."""
import json
import threading

from werkzeug.serving import make_server

from app.server import create_app
from client.exchange_client import FhirClient, exchange_patient


def start(port):
    srv = make_server("127.0.0.1", port, create_app())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{port}"


def load(name):
    with open(f"sample_data/{name}") as f:
        return json.load(f)


if __name__ == "__main__":
    srv_a, url_a = start(5001)
    srv_b, url_b = start(5002)
    a, b = FhirClient(url_a), FhirClient(url_b)

    print("1) Registering patient at Hospital A ...")
    patient = a.post("Patient", load("patient.json"))
    pid = patient["id"]
    obs = load("observation.json")
    obs["subject"]["reference"] = f"Patient/{pid}"
    a.post("Observation", obs)
    print(f"   Patient/{pid} created with 1 observation")

    print("2) Exchanging record A -> B ...")
    result = exchange_patient(url_a, url_b, pid)
    print(f"   {result['transferred']} resources transferred")

    print("3) Verifying at Hospital B ...")
    for r in b.everything(pid):
        print("  ", r["resourceType"], r["id"], "v" + r["meta"]["versionId"])
    print("   Search by family name 'Sharma' at B:",
          [p["id"] for p in b.search_patients(family="Sharma")])

    srv_a.shutdown(); srv_b.shutdown()
