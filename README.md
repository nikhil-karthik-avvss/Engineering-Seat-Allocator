# Engineering Seat Allocator

A Django web application that simulates single-window engineering admission counselling (in the style of TNEA):
student registration with document verification, a common merit rank list, college seat matrices, choice filling,
and rank-based seat allotment with an upward-movement second round.

---

## Tech Stack
- **Backend**: Python, Django
- **Frontend**: HTML, CSS, JavaScript
- **Database**: SQLite by default, PostgreSQL optional (via Django ORM)
- **Document verification**: OpenCV QR-code decoding

---

## Quick start (demo)

```bash
./start.sh          # creates the virtualenv, installs dependencies, migrates, seeds demo data, starts the server
./stop.sh           # stops the server (data is kept)
./start.sh --reset  # start again from fresh demo data
```

The app runs at **http://localhost:8080/** (set `PORT=...` to change it). `start.sh` prints the demo logins:

| Role | Login | Password |
|---|---|---|
| Admin (Django admin) | `admin` | `admin123` |
| Student | Student ID, e.g. `2600001` | `student123` |
| College | College ID `1`–`8` | `college123` |

### Counselling phases
The admin moves the process forward by flipping switches on the `Set` row in Django admin, or from the terminal:

```bash
./phase.sh            # show current phase
./phase.sh next       # advance one phase
./phase.sh allotment  # jump to: registration | ranklist | seatmatrix | choices | allotment | reallot
```

| Phase | What happens |
|---|---|
| `registration` | Students register (email OTP, QR-verified Aadhaar and 12th marksheet) |
| `ranklist` | Common rank list generated: cut-off, then Maths, Physics, Chemistry, age, name |
| `seatmatrix` | Colleges' seat matrices published |
| `choices` | Students fill ordered college/program preferences |
| `allotment` | Round 1: in rank order, each student gets their highest choice with a free seat |
| `reallot` | Round 2: declined seats are released; students who opted for upward movement may move up |

### Demo data
`seed_demo` creates 8 fictional colleges, 40 students with matching mock Aadhaar and marksheet records
(2 of them blocked because their documents don't match), pre-filled preference lists, last year's results,
and user-manual images. The first student (`2600001`) has no choices yet, so you can fill them in live.

To demo registration, use the ready-made documents in `demo_docs/` (details to type are in `demo_docs/README.txt`).
Without email credentials the app runs in **demo mode**: OTPs are shown on screen and in `.run/server.log`.

---

## Configuration
Copy `.env.example` to `.env` to set the secret key, a Gmail app password for real OTP emails, or PostgreSQL
(`DB_ENGINE=postgres` plus `DB_*` settings).

## Manual setup

```bash
python3 -m venv esa_env && source esa_env/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```
