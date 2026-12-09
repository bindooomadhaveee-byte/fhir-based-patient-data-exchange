"""Run one FHIR node:  python run_node.py --port 5001 --db hospital_a.db"""
import argparse

from app.server import create_app

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=5001)
    ap.add_argument("--db", default=":memory:")
    a = ap.parse_args()
    create_app(a.db).run(host="127.0.0.1", port=a.port)
