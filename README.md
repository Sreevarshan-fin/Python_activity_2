
# 🏥 Smart Healthcare Management System

A Python-based web application designed to streamline hospital operations by centralizing patient management, appointment scheduling, billing, and medicine inventory tracking in a single platform.

## 1. Problem Statement

Healthcare facilities manage large volumes of operational data, including patient registrations, doctor schedules, appointments, treatment records, billing transactions, and medicine inventory.

When these activities are handled manually or through disconnected spreadsheets, hospitals face several challenges:

- Difficulty maintaining and retrieving patient records.
- Appointment scheduling conflicts and inefficient queue management.
- Billing discrepancies and manual calculation errors.
- Limited visibility into medicine stock levels, leading to unexpected shortages.
- Lack of centralized operational reports and data analysis.

The system addresses these challenges by providing a centralized digital platform for managing hospital administrative and operational workflows.

## 2. Solution

The **Smart Healthcare Management System** is a browser-based application built using Python, HTML, CSS, and JavaScript.

It provides the following functionalities:

- **Dashboard:** Displays key performance indicators, including registered patients, today's appointments, paid revenue, pending payments, and low-stock medicine alerts.
- **Patient Management:** Register new patients and search existing records using patient ID, name, or phone number.
- **Appointment Management:** Schedule appointments by linking patients with doctors, track appointment status, and manage completed or cancelled visits.
- **Billing Management:** Generate itemized bills combining treatment charges and medicine costs, with payment status tracking.
- **Medicine Inventory:** Monitor medicine prices, available quantities, and reorder thresholds.
- **Reports:** Generate operational summaries of patient visits and revenue.
- **CSV Import:** Import external records in bulk to simplify data entry.

The backend processes requests, validates inputs using regular expressions, handles exceptions, and maintains persistent records using JSON files.

## 3. Tech Stack

| Technology | Purpose |
|---|---|
| Python 3 | Backend development and business logic |
| HTML5 | Frontend structure |
| CSS3 | UI styling and responsive layouts |
| JavaScript | Dynamic interactions and API communication |
| JSON | Persistent data storage |
| CSV | Bulk data import |
| Python HTTP Server | HTTP request handling |
| Regular Expressions (Regex) | Input validation |
| OOP | Modular backend implementation |
| Multithreading | Concurrent request handling |

### Architecture

The application follows a lightweight **Client–Server Architecture**.

1. Frontend: HTML, CSS, and JavaScript provide the browser-based interface.
2. Backend: Python HTTP Server processes GET and POST requests.
3. Validation and Business Logic: Python handles input validation, business operations, and exception handling.
4. Storage: JSON files maintain persistent application records.

## 4. Impact

The project demonstrates how Python programming can solve practical healthcare administration challenges through digital workflow automation.

- **Reduced Manual Work:** Centralizes patient registration, appointment scheduling, and billing processes.
- **Improved Data Accuracy:** Regex validation and exception handling help prevent invalid and duplicate records.
- **Better Inventory Visibility:** Low-stock alerts help hospital staff identify medicines that require replenishment.
- **Efficient Administration:** Dashboard KPIs provide quick visibility into patient visits, revenue, and pending payments.
- **Data Accessibility:** Centralized JSON storage and CSV import simplify record management and data exchange.
- **Operational Transparency:** Appointment statuses and itemized billing improve visibility into hospital activities.

### Future Enhancements

- Role-based access control for doctors, receptionists, pharmacists, and administrators.
- Database integration using SQLite or PostgreSQL.
- Automated SMS and email appointment reminders.
- PDF invoice and prescription generation.

---

## Project Details

**Project:** Smart Healthcare Management System  
**Category:** Python Programming | Web Application  
**Academic Year:** 2026–2027  
**Programme:** MCA – Artificial Intelligence and Machine Learning

### Contributors

- Kishore K
- Sree Varshan
- Mohamed Marvan

---

*Developed as part of Python Programming – Activity 3, MCA Programme.*
