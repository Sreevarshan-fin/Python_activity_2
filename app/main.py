
import csv
import io
import json
import re
import sys
import threading
import webbrowser
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# -------------------- PATHS --------------------
BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
DATA.mkdir(exist_ok=True)

TEMPLATE = BASE / "templates" / "index.html"
HOSPITAL_CSV = BASE / "output_2.csv"
MEDICINE_CSV = BASE / "medicine_dataset.csv"

KEYS = ["patients", "doctors", "appointments", "treatments", "billing", "medicines"]
FILES = {k: DATA / f"{k}.json" for k in KEYS}
LOCK = threading.RLock()


# -------------------- HELPERS --------------------
def norm(value):
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def value(row, *names, default=""):
    row_map = {norm(k): v for k, v in row.items()}
    for name in names:
        result = row_map.get(norm(name))
        if result is not None and str(result).strip():
            return result
    return default


def number(x, default=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def integer(x, default=0):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return default


# Data lives in memory while the server runs (fast). Changes are written to the
# JSON files in the background a moment later, and again when the server stops.
CACHE = {}
DIRTY = set()


def load(key):
    if key not in CACHE:
        path = FILES[key]
        if not path.exists():
            path.write_text("[]", encoding="utf-8")
        try:
            records = json.loads(path.read_text(encoding="utf-8"))
            CACHE[key] = records if isinstance(records, list) else []
        except (json.JSONDecodeError, OSError):
            CACHE[key] = []
    return CACHE[key]


def save(key, records):
    CACHE[key] = records
    DIRTY.add(key)


def flush():
    with LOCK:
        keys = list(DIRTY)
        DIRTY.clear()
        for key in keys:
            path = FILES[key]
            temp = path.with_suffix(".tmp")
            temp.write_text(json.dumps(CACHE[key], ensure_ascii=False, separators=(",", ":"), default=str), encoding="utf-8")
            temp.replace(path)


def flush_loop():
    while True:
        threading.Event().wait(0.5)
        try:
            flush()
        except OSError:
            pass


def next_id(records, field, prefix):
    highest = 0
    for record in records:
        match = re.search(r"(\d+)$", str(record.get(field, "")))
        if match:
            highest = max(highest, int(match.group(1)))
    return f"{prefix}{highest + 1:03d}"


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


# -------------------- CSV IMPORT --------------------
def parse_csv(text):
    return list(csv.DictReader(io.StringIO(text.lstrip("﻿"))))


def hospital_from_rows(rows):
    patients, doctors, treatments = {}, {}, {}
    appointments, billing = [], []

    for r in rows:
        pid = value(r, "patient_id")
        if pid:
            patients[str(pid)] = {
                "patient_id": str(pid),
                "first_name": value(r, "first_name_x", "first_name"),
                "last_name": value(r, "last_name_x", "last_name"),
                "gender": value(r, "gender"),
                "date_of_birth": value(r, "date_of_birth"),
                "phone_number": value(r, "contact_number", "phone_number"),
                "email": value(r, "email_x", "email"),
                "address": value(r, "address"),
                "registration_date": value(r, "registration_date"),
                "insurance_provider": value(r, "insurance_provider"),
                "insurance_number": value(r, "insurance_number"),
            }

        did = value(r, "doctor_id")
        if did:
            name = value(r, "doctor_name", "name")
            if not name:
                name = f"{value(r, 'doctor_first_name')} {value(r, 'doctor_last_name')}".strip()
            doctors[str(did)] = {
                "doctor_id": str(did),
                "name": name or str(did),
                "specialization": value(r, "specialization"),
                "phone_number": value(r, "doctor_phone", "phone_number"),
                "email": value(r, "doctor_email", "email"),
                "years_experience": value(r, "years_experience"),
            }

        tid = value(r, "treatment_id")
        if tid:
            treatments[str(tid)] = {
                "treatment_id": str(tid),
                "treatment_type": value(r, "treatment_type"),
                "description": value(r, "description"),
                "cost": number(value(r, "cost")),
            }

        aid = value(r, "appointment_id")
        if aid:
            appointments.append({
                "appointment_id": str(aid),
                "patient_id": str(value(r, "patient_id")),
                "doctor_id": str(value(r, "doctor_id")),
                "appointment_date": value(r, "appointment_date"),
                "appointment_time": value(r, "appointment_time"),
                "reason_for_visit": value(r, "reason_for_visit"),
                "status": value(r, "status", default="Scheduled"),
                "treatment_id": str(value(r, "treatment_id")),
                "treatment_type": value(r, "treatment_type"),
            })

        bid = value(r, "bill_id")
        if bid:
            amount = number(value(r, "amount"))
            billing.append({
                "bill_id": str(bid),
                "patient_id": str(value(r, "patient_id")),
                "appointment_id": str(value(r, "appointment_id")),
                "bill_date": value(r, "bill_date"),
                "treatment_type": value(r, "treatment_type"),
                "treatment_cost": number(value(r, "cost")),
                "medicines": [],
                "medicine_total": 0,
                "total_amount": amount,
                "amount": amount,
                "payment_method": value(r, "payment_method"),
                "payment_status": value(r, "payment_status", default="Pending"),
            })

    return {
        "patients": list(patients.values()),
        "doctors": list(doctors.values()),
        "treatments": list(treatments.values()),
        "appointments": appointments,
        "billing": billing,
    }


def medicines_from_rows(rows):
    medicines = []
    for r in rows:
        name = value(r, "medicine_name", "medicine", "drug_name", "name", "product_name", "item_name")
        if not name:
            continue
        medicines.append({
            "medicine_id": str(value(r, "medicine_id", "med_id", "item_id", "id")),
            "medicine_name": str(name),
            "unit_price": number(value(r, "unit_price", "price", "selling_price", "cost", "medicine_price", "mrp")),
            "stock_quantity": integer(value(r, "stock_quantity", "stock", "quantity", "available_stock", "current_stock", "inventory")),
            "reorder_level": integer(value(r, "reorder_level", "minimum_stock", default=10), 10),
        })
    for m in medicines:
        if not m["medicine_id"] or m["medicine_id"] == "None":
            m["medicine_id"] = next_id(medicines, "medicine_id", "MED")
    return medicines


# -------------------- SAMPLE DATA (used when no CSV file exists) --------------------
def sample_hospital():
    d0 = date.today().isoformat()
    d2 = (date.today() + timedelta(days=2)).isoformat()
    return {
        "patients": [
            {"patient_id": "PAT001", "first_name": "Aarav", "last_name": "Sharma", "gender": "Male", "date_of_birth": "1988-04-12", "phone_number": "9876500011", "email": "aarav@example.com", "address": "12 MG Road, Pune", "registration_date": "2025-11-02", "insurance_provider": "Star Health", "insurance_number": "SH-44120"},
            {"patient_id": "PAT002", "first_name": "Meera", "last_name": "Iyer", "gender": "Female", "date_of_birth": "1992-09-30", "phone_number": "9876500022", "email": "meera@example.com", "address": "4 Lake View, Chennai", "registration_date": "2025-12-14", "insurance_provider": "", "insurance_number": ""},
            {"patient_id": "PAT003", "first_name": "Rohan", "last_name": "Kulkarni", "gender": "Male", "date_of_birth": "1975-01-19", "phone_number": "9876500033", "email": "", "address": "88 Park Street, Mumbai", "registration_date": "2026-02-08", "insurance_provider": "HDFC Ergo", "insurance_number": "HE-90213"},
            {"patient_id": "PAT004", "first_name": "Sana", "last_name": "Khan", "gender": "Female", "date_of_birth": "2001-06-05", "phone_number": "9876500044", "email": "sana@example.com", "address": "21 Banjara Hills, Hyderabad", "registration_date": "2026-05-21", "insurance_provider": "", "insurance_number": ""},
        ],
        "doctors": [
            {"doctor_id": "DOC001", "name": "Dr. Anita Rao", "specialization": "Cardiology", "phone_number": "9800000001", "email": "anita.rao@clinic.in", "years_experience": 14},
            {"doctor_id": "DOC002", "name": "Dr. Vikram Sethi", "specialization": "Orthopedics", "phone_number": "9800000002", "email": "vikram.sethi@clinic.in", "years_experience": 9},
            {"doctor_id": "DOC003", "name": "Dr. Neha Joshi", "specialization": "General Medicine", "phone_number": "9800000003", "email": "neha.joshi@clinic.in", "years_experience": 6},
        ],
        "treatments": [
            {"treatment_id": "TRT001", "treatment_type": "Consultation", "description": "General consultation", "cost": 500},
            {"treatment_id": "TRT002", "treatment_type": "ECG", "description": "12-lead ECG", "cost": 800},
            {"treatment_id": "TRT003", "treatment_type": "X-Ray", "description": "Single view X-ray", "cost": 1200},
            {"treatment_id": "TRT004", "treatment_type": "Blood Test", "description": "CBC panel", "cost": 650},
        ],
        "appointments": [
            {"appointment_id": "APT001", "patient_id": "PAT001", "doctor_id": "DOC001", "appointment_date": d0, "appointment_time": "10:00", "reason_for_visit": "Chest discomfort", "status": "Scheduled", "treatment_id": "TRT002", "treatment_type": "ECG"},
            {"appointment_id": "APT002", "patient_id": "PAT002", "doctor_id": "DOC003", "appointment_date": d0, "appointment_time": "11:30", "reason_for_visit": "Fever and cough", "status": "Scheduled", "treatment_id": "TRT001", "treatment_type": "Consultation"},
            {"appointment_id": "APT003", "patient_id": "PAT003", "doctor_id": "DOC002", "appointment_date": d2, "appointment_time": "15:00", "reason_for_visit": "Knee pain", "status": "Scheduled", "treatment_id": "TRT003", "treatment_type": "X-Ray"},
        ],
        "billing": [
            {"bill_id": "BILL001", "patient_id": "PAT001", "bill_date": d0 + "T09:15:00", "treatment_type": "Consultation", "treatment_cost": 500, "medicines": [], "medicine_total": 0, "total_amount": 500, "amount": 500, "payment_method": "UPI", "payment_status": "Paid"},
            {"bill_id": "BILL002", "patient_id": "PAT003", "bill_date": d0 + "T09:40:00", "treatment_type": "Blood Test", "treatment_cost": 650, "medicines": [{"medicine_id": "MED001", "medicine_name": "Paracetamol 500mg", "quantity": 10, "unit_price": 2.5, "line_total": 25}], "medicine_total": 25, "total_amount": 675, "amount": 675, "payment_method": "Card", "payment_status": "Pending"},
        ],
    }


def sample_medicines():
    return [
        {"medicine_id": "MED001", "medicine_name": "Paracetamol 500mg", "unit_price": 2.5, "stock_quantity": 240, "reorder_level": 50},
        {"medicine_id": "MED002", "medicine_name": "Amoxicillin 250mg", "unit_price": 8, "stock_quantity": 35, "reorder_level": 40},
        {"medicine_id": "MED003", "medicine_name": "Cetirizine 10mg", "unit_price": 3, "stock_quantity": 120, "reorder_level": 30},
        {"medicine_id": "MED004", "medicine_name": "Atorvastatin 20mg", "unit_price": 12, "stock_quantity": 8, "reorder_level": 25},
        {"medicine_id": "MED005", "medicine_name": "ORS Sachet", "unit_price": 15, "stock_quantity": 90, "reorder_level": 20},
    ]


def initialize():
    for key in KEYS:
        load(key)

    # Existing JSON files are kept. Data is created only for empty collections.
    if not any(load(k) for k in ("patients", "doctors", "appointments")):
        if HOSPITAL_CSV.exists():
            imported = hospital_from_rows(parse_csv(HOSPITAL_CSV.read_text(encoding="utf-8-sig")))
        else:
            imported = sample_hospital()
        for key, records in imported.items():
            save(key, records)

    if not load("medicines"):
        if MEDICINE_CSV.exists():
            save("medicines", medicines_from_rows(parse_csv(MEDICINE_CSV.read_text(encoding="utf-8-sig"))))
        else:
            save("medicines", sample_medicines())


# -------------------- API ACTIONS --------------------
def get_all(_body=None):
    return {k: load(k) for k in KEYS}


def add_patient(body):
    first = str(body.get("first_name", "")).strip()
    last = str(body.get("last_name", "")).strip()
    phone = str(body.get("phone_number", "")).strip()
    if not first or not last or not phone:
        raise ApiError("Enter first name, last name and phone number.")
    patients = load("patients")
    pid = next_id(patients, "patient_id", "PAT")
    patients.append({
        "patient_id": pid, "first_name": first, "last_name": last,
        "date_of_birth": str(body.get("date_of_birth", "")), "gender": str(body.get("gender", "")),
        "phone_number": phone, "email": str(body.get("email", "")).strip(),
        "address": str(body.get("address", "")).strip(),
        "registration_date": date.today().isoformat(),
        "insurance_provider": str(body.get("insurance_provider", "")).strip(),
        "insurance_number": str(body.get("insurance_number", "")).strip(),
    })
    save("patients", patients)
    return {"id": pid, "add": {"patients": [patients[-1]]}}


def book_appointment(body):
    appointments = load("appointments")
    doctor_id, day, clock = str(body.get("doctor_id", "")), str(body.get("date", ""))[:10], str(body.get("time", ""))[:5]
    if not body.get("patient_id") or not doctor_id or not day or not clock:
        raise ApiError("Choose a patient, doctor, date and time.")
    busy = any(
        str(a.get("doctor_id")) == doctor_id
        and str(a.get("appointment_date", ""))[:10] == day
        and str(a.get("appointment_time", ""))[:5] == clock
        and str(a.get("status", "")).lower() != "cancelled"
        for a in appointments
    )
    if busy:
        raise ApiError("This doctor already has an appointment at that time.")
    treatment = next((t for t in load("treatments") if str(t.get("treatment_id")) == str(body.get("treatment_id", ""))), {})
    aid = next_id(appointments, "appointment_id", "APT")
    appointments.append({
        "appointment_id": aid, "patient_id": str(body["patient_id"]), "doctor_id": doctor_id,
        "appointment_date": day, "appointment_time": clock,
        "reason_for_visit": str(body.get("reason", "")), "status": "Scheduled",
        "treatment_id": treatment.get("treatment_id", ""), "treatment_type": treatment.get("treatment_type", ""),
    })
    save("appointments", appointments)
    return {"id": aid, "add": {"appointments": [appointments[-1]]}}


def set_appointment_status(body):
    status = body.get("status")
    if status not in ("Scheduled", "Completed", "Cancelled"):
        raise ApiError("Unknown status.")
    appointments = load("appointments")
    for a in appointments:
        if str(a.get("appointment_id")) == str(body.get("id")):
            a["status"] = status
            save("appointments", appointments)
            return {"id": a["appointment_id"], "status": status, "update": {"appointments": [a]}}
    raise ApiError("Appointment not found.", 404)


def create_bill(body):
    patients, billing, medicines = load("patients"), load("billing"), load("medicines")
    if not any(str(p.get("patient_id")) == str(body.get("patient_id")) for p in patients):
        raise ApiError("Choose a patient.")
    wanted = {}
    for item in body.get("items", []):
        name, qty = item.get("medicine_name"), integer(item.get("quantity"))
        if name and qty > 0:
            wanted[name] = wanted.get(name, 0) + qty

    bill_items, med_total = [], 0.0
    by_name = {m.get("medicine_name"): m for m in medicines}
    for name, qty in wanted.items():
        med = by_name.get(name)
        if med is None:
            raise ApiError(f"Unknown medicine: {name}.")
        stock = integer(med.get("stock_quantity"))
        if qty > stock:
            raise ApiError(f"Insufficient stock for {name}. Available: {stock}.")
        price = number(med.get("unit_price"))
        line_total = price * qty
        med_total += line_total
        bill_items.append({"medicine_id": med.get("medicine_id", ""), "medicine_name": name,
                           "quantity": qty, "unit_price": price, "line_total": line_total})

    treatment = next((t for t in load("treatments") if str(t.get("treatment_id")) == str(body.get("treatment_id", ""))), {})
    treatment_cost = number(treatment.get("cost", 0))
    total = treatment_cost + med_total
    bid = next_id(billing, "bill_id", "BILL")
    billing.append({
        "bill_id": bid, "patient_id": str(body["patient_id"]),
        "bill_date": datetime.now().isoformat(timespec="seconds"),
        "treatment_type": treatment.get("treatment_type", ""), "treatment_cost": treatment_cost,
        "medicines": bill_items, "medicine_total": med_total,
        "total_amount": total, "amount": total,
        "payment_method": str(body.get("payment_method", "Cash")),
        "payment_status": str(body.get("payment_status", "Pending")),
    })
    for item in bill_items:
        by_name[item["medicine_name"]]["stock_quantity"] = integer(by_name[item["medicine_name"]].get("stock_quantity")) - item["quantity"]
    save("billing", billing)
    save("medicines", medicines)
    return {"id": bid, "total": total, "add": {"billing": [billing[-1]]},
            "update": {"medicines": [by_name[i["medicine_name"]] for i in bill_items]}}


def save_medicine(body):
    name = str(body.get("medicine_name", "")).strip()
    if not name:
        raise ApiError("Enter a medicine name.")
    medicines = load("medicines")
    fields = {"unit_price": number(body.get("unit_price")), "stock_quantity": integer(body.get("stock_quantity")),
              "reorder_level": integer(body.get("reorder_level"), 10)}
    existing = next((m for m in medicines if str(m.get("medicine_name", "")).lower() == name.lower()), None)
    if existing:
        existing.update(fields)
        record, kind = existing, "update"
    else:
        record, kind = {"medicine_id": next_id(medicines, "medicine_id", "MED"), "medicine_name": name, **fields}, "add"
        medicines.append(record)
    save("medicines", medicines)
    return {kind: {"medicines": [record]}}


def import_hospital_upload(text):
    rows = parse_csv(text)
    if not rows:
        raise ApiError("The file has no rows.")
    imported = hospital_from_rows(rows)
    for key, records in imported.items():
        save(key, records)
    return {"reload": True, "summary": f"{len(imported['patients'])} patients, {len(imported['doctors'])} doctors, "
                       f"{len(imported['appointments'])} appointments, {len(imported['billing'])} bills"}


def import_medicine_upload(text):
    rows = parse_csv(text)
    medicines = medicines_from_rows(rows)
    if not medicines:
        raise ApiError("No medicine names were found in that file.")
    save("medicines", medicines)
    return {"reload": True, "summary": f"{len(medicines)} medicines"}


def reset_all(_body=None):
    for key in KEYS:
        save(key, [])
    initialize()
    return {"reload": True}


JSON_ROUTES = {
    "/api/patients": add_patient,
    "/api/appointments": book_appointment,
    "/api/appointments/status": set_appointment_status,
    "/api/billing": create_bill,
    "/api/medicines": save_medicine,
    "/api/reset": reset_all,
}
TEXT_ROUTES = {
    "/api/import/hospital": import_hospital_upload,
    "/api/import/medicines": import_medicine_upload,
}


# -------------------- WEB SERVER --------------------
def page():
    return TEMPLATE.read_text(encoding="utf-8")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # keep the terminal quiet

    def _send(self, status, body, content_type="application/json; charset=utf-8"):
        raw = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            self._send(200, page().encode("utf-8"), "text/html; charset=utf-8")
        elif path == "/api/data":
            with LOCK:
                self._send(200, get_all())
        else:
            self._send(404, {"error": "Not found."})

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length)
            with LOCK:
                if path in JSON_ROUTES:
                    body = json.loads(raw.decode("utf-8") or "{}")
                    result = JSON_ROUTES[path](body)
                elif path in TEXT_ROUTES:
                    result = TEXT_ROUTES[path](raw.decode("utf-8-sig"))
                else:
                    raise ApiError("Not found.", 404)
            self._send(200, {"ok": True, **result})
        except ApiError as exc:
            self._send(exc.status, {"error": str(exc)})
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send(400, {"error": "That request could not be read."})
        except Exception as exc:  # unexpected problem: report it instead of crashing the server
            self._send(500, {"error": f"Server error: {exc}"})


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    if not TEMPLATE.exists():
        sys.exit("templates/index.html is missing. Keep the templates folder next to app.py.")
    initialize()
    threading.Thread(target=flush_loop, daemon=True).start()
    server = None
    for p in range(port, port + 20):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", p), Handler)
            port = p
            break
        except OSError:
            continue
    if server is None:
        sys.exit("Could not find a free port. Try: python app.py 9000")
    url = f"http://localhost:{port}"
    print(f"Smart Healthcare System is running at {url}")
    print("Press Ctrl+C to stop.")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        flush()


if __name__ == "__main__":
    main()
