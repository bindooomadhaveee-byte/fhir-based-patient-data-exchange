"""Minimal FHIR R4 REST server (Patient + Observation)."""
from flask import Flask, Response, json, request

from .fhir_utils import (bundle, capability_statement, operation_outcome,
                         searchset_entry)
from .store import ResourceStore
from .validators import SUPPORTED_TYPES, validate

FHIR_JSON = "application/fhir+json"


def create_app(db_path=":memory:"):
    app = Flask(__name__)
    store = ResourceStore(db_path)
    app.config["STORE"] = store

    def reply(body, status=200, headers=None):
        resp = Response(json.dumps(body), status=status, mimetype=FHIR_JSON)
        for k, v in (headers or {}).items():
            resp.headers[k] = v
        return resp

    def error(status, code, msg, severity="error"):
        return reply(operation_outcome(severity, code, msg), status)

    def body_json():
        data = request.get_json(silent=True, force=True)
        return data

    # ---------- metadata ----------
    @app.get("/metadata")
    def metadata():
        return reply(capability_statement(request.host_url.rstrip("/")))

    # ---------- search helpers ----------
    def _match_patient(p, args):
        names = p.get("name", [])
        def any_name(pred):
            return any(pred(n) for n in names)
        if "family" in args and not any_name(
                lambda n: args["family"].lower() in n.get("family", "").lower()):
            return False
        if "given" in args and not any_name(
                lambda n: any(args["given"].lower() in g.lower() for g in n.get("given", []))):
            return False
        if "name" in args:
            q = args["name"].lower()
            if not any_name(lambda n: q in " ".join(
                    n.get("given", []) + [n.get("family", "")]).lower()):
                return False
        if "gender" in args and p.get("gender") != args["gender"]:
            return False
        if "birthdate" in args and not p.get("birthDate", "").startswith(args["birthdate"]):
            return False
        if "identifier" in args:
            wanted = args["identifier"].split("|")[-1]
            if not any(i.get("value") == wanted for i in p.get("identifier", [])):
                return False
        return True

    def _match_observation(o, args):
        subject = args.get("subject") or args.get("patient")
        if subject:
            if not subject.startswith("Patient/"):
                subject = f"Patient/{subject}"
            if (o.get("subject") or {}).get("reference") != subject:
                return False
        if "code" in args:
            wanted = args["code"].split("|")[-1]
            codings = (o.get("code") or {}).get("coding", [])
            if not any(c.get("code") == wanted for c in codings):
                return False
        return True

    # ---------- CRUD ----------
    def check_type(rtype):
        if rtype not in SUPPORTED_TYPES:
            return error(404, "not-supported", f"Resource type {rtype!r} not supported")

    @app.post("/<rtype>")
    def create(rtype):
        if (bad := check_type(rtype)):
            return bad
        data = body_json()
        errs = validate(data, rtype)
        if errs:
            return error(422, "invalid", "; ".join(errs))
        data.pop("id", None)
        stored = store.create(rtype, data)
        return reply(stored, 201, {"Location": f"/{rtype}/{stored['id']}",
                                   "ETag": f'W/"{stored["meta"]["versionId"]}"'})

    @app.get("/<rtype>/<rid>")
    def read(rtype, rid):
        if (bad := check_type(rtype)):
            return bad
        res = store.read(rtype, rid)
        if not res:
            return error(404, "not-found", f"{rtype}/{rid} not found")
        return reply(res, 200, {"ETag": f'W/"{res["meta"]["versionId"]}"'})

    @app.put("/<rtype>/<rid>")
    def update(rtype, rid):
        if (bad := check_type(rtype)):
            return bad
        data = body_json()
        errs = validate(data, rtype)
        if errs:
            return error(422, "invalid", "; ".join(errs))
        if data.get("id", rid) != rid:
            return error(400, "invalid", "Body id does not match URL id")
        stored, created = store.upsert(rtype, rid, data)
        return reply(stored, 201 if created else 200)

    @app.delete("/<rtype>/<rid>")
    def delete(rtype, rid):
        if (bad := check_type(rtype)):
            return bad
        if not store.delete(rtype, rid):
            return error(404, "not-found", f"{rtype}/{rid} not found")
        return Response(status=204)

    @app.get("/<rtype>")
    def search(rtype):
        if (bad := check_type(rtype)):
            return bad
        args = request.args.to_dict()
        matcher = _match_patient if rtype == "Patient" else _match_observation
        hits = [r for r in store.all(rtype) if matcher(r, args)]
        return reply(bundle("searchset", [searchset_entry(r) for r in hits], len(hits)))

    # ---------- $everything ----------
    @app.get("/Patient/<rid>/$everything")
    def everything(rid):
        patient = store.read("Patient", rid)
        if not patient:
            return error(404, "not-found", f"Patient/{rid} not found")
        obs = [o for o in store.all("Observation")
               if (o.get("subject") or {}).get("reference") == f"Patient/{rid}"]
        entries = [searchset_entry(r) for r in [patient] + obs]
        return reply(bundle("searchset", entries, len(entries)))

    # ---------- transaction / batch ----------
    @app.post("/")
    def transaction():
        data = body_json()
        if not isinstance(data, dict) or data.get("resourceType") != "Bundle" \
                or data.get("type") not in ("transaction", "batch"):
            return error(400, "invalid", "Expected a Bundle of type transaction or batch")

        entries = data.get("entry", [])
        plan = []
        for i, e in enumerate(entries):
            req, res = e.get("request", {}), e.get("resource")
            method, url = req.get("method", "").upper(), req.get("url", "")
            parts = url.strip("/").split("/")
            rtype = parts[0] if parts else ""
            if rtype not in SUPPORTED_TYPES or method not in ("POST", "PUT"):
                return error(400, "not-supported", f"entry[{i}]: unsupported request {method} {url}")
            errs = validate(res, rtype)
            if errs:  # validate everything first => all-or-nothing
                return error(422, "invalid", f"entry[{i}]: " + "; ".join(errs))
            if method == "PUT" and len(parts) != 2:
                return error(400, "invalid", f"entry[{i}]: PUT needs {rtype}/<id>")
            plan.append((method, rtype, parts[1] if len(parts) > 1 else None, res))

        out = []
        for method, rtype, rid, res in plan:
            if method == "PUT":
                stored, created = store.upsert(rtype, rid, res)
                status = "201 Created" if created else "200 OK"
            else:
                res = dict(res); res.pop("id", None)
                stored = store.create(rtype, res)
                status = "201 Created"
            out.append({"response": {"status": status,
                                     "location": f"{rtype}/{stored['id']}"}})
        result = bundle("batch-response" if data["type"] == "batch"
                        else "transaction-response", out)
        return reply(result)

    return app
