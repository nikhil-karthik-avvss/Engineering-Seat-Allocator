"""Populate the database with consistent demo data.

Every seeded student has matching mock Aadhaar + 12th marksheet records whose QR codes
are embedded in the uploaded document images, exactly as a real registration would
produce. Unregistered applicants (with ready-to-upload documents in demo_docs/) are
also created so registration can be demonstrated live.
"""
import io
import random
import shutil
from datetime import date
from pathlib import Path

import qrcode
from PIL import Image, ImageDraw, ImageFont
from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.core.management.color import no_style
from django.db import connection, transaction

from pages.models import (Aadhar, ChoiceListTable, Institute, MarkSheets, Previous, RankList,
                          SeatMatrix, Serv_Files, Set, Student, image)

STUDENT_PASSWORD = 'student123'
INSTITUTE_PASSWORD = 'college123'
# Hashing is slow on purpose, so hash each demo password once and share it between the demo accounts
STUDENT_HASH = make_password(STUDENT_PASSWORD)
INSTITUTE_HASH = make_password(INSTITUTE_PASSWORD)
ADMIN_USER, ADMIN_PASSWORD = 'admin', 'admin123'
YEAR_12 = date.today().year
DEMO_DOCS_DIR = Path(settings.BASE_DIR) / 'demo_docs'
SEED_PREFIX = 'seed_'

# Student manual walkthrough: (screenshot file in media/media/photos, title, one-line explanation)
STUDENT_MANUAL = [
    ('manual_01_sign-in.png', 'Sign in', 'Enter your student ID and password on the home page. The portal takes you to your own area automatically.'),
    ('manual_02_home.png', 'Your home page', 'See your rank, how far counselling has got, and the one thing you need to do next.'),
    ('manual_03_rank-list.png', 'Common Rank List', 'Find your row, highlighted in orange. Search by name or student ID.'),
    ('manual_04_seat-matrix.png', 'Seat Matrix', "Every college's seats by programme. Select a college name for its fees and contact details."),
    ('manual_05_institute.png', 'Institute details', 'Compare tuition, hostel and bus fees, and see the seats on offer.'),
    ('manual_06_choices.png', 'Choice Filling', 'Pick a college and programme for each choice. Use the arrows to put your favourite first.'),
    ('manual_07_review.png', 'Review and submit', 'Check the order once more. Submitting is final.'),
    ('manual_08_allotment.png', 'Allotment Order', 'See your seat, then accept it, move upward, or decline.'),
    ('manual_09_previous.png', 'Previous Counselling Allotment', 'Closing ranks from earlier years show which colleges your rank could reach.'),
    ('manual_10_profile.png', 'User Profile', 'Check your details and open the documents you uploaded.'),
]

INSTITUTE_MANUAL = [
    ('imanual_01_sign-in.png', 'Sign in', 'Enter your College ID and password on the home page. The portal takes you to the institute area automatically.'),
    ('imanual_02_home.png', 'Your home page', 'See where counselling stands, what to do next, and your seats and fees at a glance.'),
    ('imanual_03_profile.png', 'Profile', 'Check the details students see: address, contact, fees and facilities.'),
    ('imanual_04_seat-matrix-entry.png', 'Seat Matrix: enter your seats', 'Add one row per programme with its seat intake. You can submit once, so check the totals first.'),
    ('imanual_05_seat-matrix.png', 'Seat Matrix: your submitted seats', 'After you submit, this page lists your programmes and seats. It cannot be edited.'),
    ('imanual_06_rank-list.png', 'Common Rank List', 'The merit order of every verified student. Search by name or student ID.'),
    ('imanual_07_allotment.png', 'Allotment Order', 'See the students placed at your college, their programme and whether they accepted.'),
]

# Fictional colleges, roughly from most to least sought after
COLLEGES = [
    ('Kaveri Institute of Technology', 'Guindy, Chennai - 600025', 'Dr. R. Meenakshi', 85000, 'Yes', 'No'),
    ('Marina College of Engineering', 'Adyar, Chennai - 600020', 'Dr. S. Venkatesan', 120000, 'No', 'Yes'),
    ('Nilgiri Engineering College', 'Peelamedu, Coimbatore - 641004', 'Dr. K. Lakshmi', 95000, 'No', 'Yes'),
    ('Vaigai Institute of Engineering', 'Thiruparankundram, Madurai - 625015', 'Dr. M. Arumugam', 75000, 'Yes', 'Yes'),
    ('Palar Valley Engineering College', 'Katpadi, Vellore - 632014', 'Dr. P. Geetha', 70000, 'No', 'No'),
    ('Coromandel College of Engineering', 'Vallam, Thanjavur - 613403', 'Dr. T. Raghavan', 65000, 'Yes', 'Yes'),
    ('Bhavani Institute of Technology', 'Perundurai, Erode - 638052', 'Dr. N. Kavitha', 60000, 'No', 'Yes'),
    ('Thamirabarani College of Technology', 'Palayamkottai, Tirunelveli - 627002', 'Dr. A. Selvaraj', 55000, 'Yes', 'No'),
]

# Programs in order of popularity
PROGRAMS = [
    'B.E. Computer Science and Engineering',
    'B.Tech. Information Technology',
    'B.Tech. Artificial Intelligence and Machine Learning',
    'B.E. Electronics and Communication Engineering',
    'B.E. Electrical and Electronics Engineering',
    'B.E. Mechanical Engineering',
    'B.E. Civil Engineering',
]

FIRST_NAMES = ['Arjun', 'Priya', 'Karthik', 'Divya', 'Vignesh', 'Lakshmi', 'Surya', 'Keerthana', 'Harish', 'Sneha',
               'Pranav', 'Nandhini', 'Rahul', 'Swetha', 'Gokul', 'Aishwarya', 'Dinesh', 'Kavya', 'Ashwin', 'Janani',
               'Sanjay', 'Meera', 'Bharath', 'Pooja', 'Naveen', 'Revathi', 'Hari', 'Sowmya', 'Vishal', 'Anitha',
               'Manoj', 'Deepika', 'Rohit', 'Ishwarya', 'Akash', 'Varsha']
FATHER_NAMES = ['Ramesh', 'Suresh', 'Murugan', 'Ganesan', 'Senthil', 'Kumar', 'Rajendran', 'Balaji', 'Mohan',
                'Saravanan', 'Shankar', 'Elango', 'Palani', 'Sekar', 'Natarajan', 'Raghu']
MOTHER_NAMES = ['Lakshmi', 'Kamala', 'Vasanthi', 'Shanthi', 'Malathi', 'Revathi', 'Selvi', 'Jaya', 'Uma',
                'Geetha', 'Padma', 'Radha', 'Sudha', 'Valli']
CITIES = ['Chennai', 'Coimbatore', 'Madurai', 'Tiruchirappalli', 'Salem', 'Tirunelveli', 'Erode', 'Vellore',
          'Thanjavur', 'Dindigul']
SCHOOLS = ['Government Higher Secondary School', 'St. Joseph\'s Matriculation School', 'Kendriya Vidyalaya',
           'Vidya Mandir Senior Secondary School', 'Bharathi Matriculation Higher Secondary School',
           'Sri Sankara Senior Secondary School']
BOARDS_12 = ['TNBHSE', 'TNBHSE', 'TNBHSE', 'CBSE', 'CBSE', 'CISCE']
BOARD_10 = {'TNBHSE': 'TNBSE', 'CBSE': 'CBSE', 'CISCE': 'CISCE'}

# Applicants with valid documents but no account yet: used to demo registration live
LIVE_APPLICANTS = 2


def font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def make_document(title, colour, lines, qr_number):
    """Render a mock ID / certificate card with a QR code holding its record number."""
    card = Image.new('RGB', (900, 520), 'white')
    draw = ImageDraw.Draw(card)
    draw.rectangle([0, 0, 900, 70], fill=colour)
    draw.text((24, 18), title, fill='white', font=font(30))
    draw.text((24, 480), 'SPECIMEN - generated for the Engineering Seat Allocator demo', fill='#888', font=font(16))
    y = 100
    for label, value in lines:
        draw.text((24, y), f'{label}:', fill='#555', font=font(20))
        draw.text((230, y), str(value), fill='black', font=font(22))
        y += 42
    qr = qrcode.make(str(qr_number), box_size=8, border=2).convert('RGB').resize((260, 260))
    card.paste(qr, (610, 120))
    buf = io.BytesIO()
    card.save(buf, format='JPEG', quality=95)
    return buf.getvalue()


def make_photo(name, colour):
    img = Image.new('RGB', (300, 360), colour)
    draw = ImageDraw.Draw(img)
    initials = ''.join(part[0] for part in name.split()[:2]).upper()
    draw.text((150, 180), initials, fill='white', font=font(110), anchor='mm')
    buf = io.BytesIO()
    img.save(buf, format='JPEG', quality=90)
    return buf.getvalue()


def make_marks(rng):
    """Marks with an integral TNEA cut-off: Maths + (Physics + Chemistry) / 2, out of 200."""
    ability = rng.uniform(55, 99)
    m = min(100, max(35, round(rng.gauss(ability, 4))))
    p = min(100, max(35, round(rng.gauss(ability, 5))))
    c = min(100, max(35, round(rng.gauss(ability, 5))))
    if (p + c) % 2:
        c = c - 1 if c > 35 else c + 1
    return m, p, c, m + (p + c) // 2


def preference_list(rng, cutoff, offered):
    """Order (college_index, program) pairs the way an applicant with this cut-off might.

    Everyone ranks better colleges and popular programs higher, but applicants also aim
    realistically: a lower cut-off skips the most competitive options and lists more
    safer ones.
    """
    def appeal(item):
        college, program = item
        return college * 1.0 + PROGRAMS.index(program) * 0.7 + rng.uniform(0, 2.5)
    ranked = sorted(offered, key=appeal)
    skip = int(max(0, 192 - cutoff) / 5) + rng.randint(0, 2)
    skip = min(skip, len(ranked) - 8)
    return ranked[skip:skip + rng.randint(7, 11)]


class Command(BaseCommand):
    help = 'Wipe and repopulate the database with consistent demo data'

    def add_arguments(self, parser):
        parser.add_argument('--students', type=int, default=40)

    @transaction.atomic
    def handle(self, *args, **opts):
        rng = random.Random(2026)
        self.wipe()

        Set.objects.create(Allow_Register=1, Allow_CF=0, Allow_SM=0, Allow_Create_CRL=0, Allow_CRL=0,
                           Allot_Program=0, ReAllot=0, Finish=0, DelRecords=0, Show_Allotted=0)
        User.objects.create_superuser(ADMIN_USER, 'admin@esa.local', ADMIN_PASSWORD)

        offered = self.seed_colleges(rng)
        students = self.seed_students(rng, opts['students'], offered)
        self.seed_live_applicants(rng)
        for years_ago in (1, 2, 3):
            self.seed_previous_year(rng, offered, YEAR_12 - years_ago)
        self.seed_manuals()

        self.stdout.write(self.style.SUCCESS(
            f'Seeded {Institute.objects.count()} colleges, {SeatMatrix.objects.count()} seat-matrix rows '
            f'({sum(SeatMatrix.objects.values_list("Seats_Available", flat=True))} seats), '
            f'{len(students)} students, {ChoiceListTable.objects.count()} choices, '
            f'{Previous.objects.count()} results from earlier years.'))

    def wipe(self):
        for model in (ChoiceListTable, RankList, Student, SeatMatrix, Institute, Aadhar, MarkSheets,
                      Previous, Set, image, Serv_Files):
            model.objects.all().delete()
        User.objects.filter(username=ADMIN_USER).delete()
        media = Path(settings.MEDIA_ROOT)
        for f in media.rglob(f'{SEED_PREFIX}*'):
            f.unlink()
        shutil.rmtree(DEMO_DOCS_DIR, ignore_errors=True)

    def seed_colleges(self, rng):
        offered = []
        for idx, (name, address, admin, fee, bus, mess) in enumerate(COLLEGES):
            inst = Institute.objects.create(
                College_ID=idx + 1,  # fixed IDs so college logins are always 1..8
                College_Image_URL='/static/images/' + ('classrom.png', 'classroom2.png', 'classroom3.png', 'classroom4.png')[idx % 4],
                College_Name=name, Address=address, Password=INSTITUTE_HASH, Administrator_Name=admin,
                Email_ID=f'admissions@{name.split()[0].lower()}.edu.in', Contact_Number=f'9{rng.randint(100000000, 999999999)}',
                Tution_Fee=fee, Hostel_Fee_min=fee // 2, Hostel_Fee_max=fee // 2 + 40000, Bus_Fee=rng.choice([25000, 30000, 35000]),
                Mand_Bus=bus, Mess_Inc=mess, Web=f'https://www.{name.split()[0].lower()}.edu.in', Flag=1)
            # Top colleges offer more programs; seats are kept small so competition is visible
            for program in PROGRAMS[:rng.randint(3, 5) if idx > 1 else 5]:
                SeatMatrix(College_ID=inst.College_ID, College_Name=name, Program=program,
                           Seats_Available=rng.randint(1, 2)).save()
                offered.append((idx, program))
        # Keep the auto-increment sequence ahead of the explicit IDs (needed on PostgreSQL)
        with connection.cursor() as cursor:
            for sql in connection.ops.sequence_reset_sql(no_style(), [Institute]):
                cursor.execute(sql)
        return offered

    def person(self, rng, used):
        while True:
            name = f'{rng.choice(FIRST_NAMES)} {rng.choice(FATHER_NAMES)[0]}'
            if name not in used:
                used.add(name)
                break
        father = f'{rng.choice(FATHER_NAMES)} {rng.choice(FATHER_NAMES)[0]}'
        mother = rng.choice(MOTHER_NAMES)
        dob = date(YEAR_12 - 18, rng.randint(1, 12), rng.randint(1, 28))
        city = rng.choice(CITIES)
        address = f'{rng.randint(1, 120)}, {rng.choice(["Gandhi", "Nehru", "Bharathi", "Kamarajar", "Anna"])} Street, {city}'
        return dict(name=name, father=father, mother=mother, dob=dob, address=address)

    def create_records(self, rng, p, n, mismatch=False):
        """Create the mock government records for one person and return their document images."""
        aadhar_no = 400000000000 + rng.randint(0, 99999999999)
        m, ph, ch, cutoff = make_marks(rng)
        board = rng.choice(BOARDS_12)
        school = f'{rng.choice(SCHOOLS)}, {p["address"].split(", ")[-1]}'
        qr_a, qr_m = 1000 + n, 5000 + n
        Aadhar.objects.create(QR_Number=qr_a, Aadhar_Number=aadhar_no,
                              Name=p['name'] + ('n' if mismatch else ''),  # a typo makes verification fail
                              DOB=p['dob'], Fathers_Name=p['father'], Mothers_Name=p['mother'], Address=p['address'])
        MarkSheets.objects.create(QR_Number=qr_m, Aadhar_Number=aadhar_no, Maths=m, Physics=ph, Chemistry=ch,
                                  Cutoff=cutoff, Name=p['name'], School=school, Board=board, Year=YEAR_12)
        aadhar_img = make_document('AADHAAR (Mock UIDAI)', '#c0392b', [
            ('Name', p['name'] + ('n' if mismatch else '')), ('DOB', p['dob'].strftime('%d-%m-%Y')),
            ('Father', p['father']), ('Mother', p['mother']), ('Aadhaar No', f'{aadhar_no:012d}'),
            ('Address', p['address'][:30])], qr_a)
        mark_img = make_document(f'HSC Marksheet {YEAR_12} ({board})', '#1f4e79', [
            ('Name', p['name']), ('School', school[:30]), ('Mathematics', m), ('Physics', ph),
            ('Chemistry', ch), ('Cut-off (/200)', cutoff)], qr_m)
        tenth_img = make_document(f'SSLC Certificate {YEAR_12 - 2}', '#27693e', [
            ('Name', p['name']), ('School', school[:30]), ('Board', BOARD_10[board]), ('Result', 'PASS')], 9000 + n)
        tc_img = make_document('Transfer Certificate', '#6c4f9c', [
            ('Name', p['name']), ('School', school[:30]), ('Conduct', 'Good'), ('Year of leaving', YEAR_12)], 9500 + n)
        return dict(aadhar_no=aadhar_no, m=m, p=ph, c=ch, cutoff=cutoff, board=board, school=school, aadhar=aadhar_img, mark=mark_img,
                    tenth=tenth_img, tc=tc_img, photo=make_photo(p['name'], rng.choice(['#2e86c1', '#16a085', '#8e44ad', '#d35400'])))

    def seed_students(self, rng, count, offered):
        used, students = set(), []
        for n in range(count):
            p = self.person(rng, used)
            # Two applicants have a name mismatch on their Aadhaar, so verification blocks them
            mismatch = n in (count - 2, count - 1)
            r = self.create_records(rng, p, n, mismatch)
            ok = not mismatch
            slug = SEED_PREFIX + p['name'].replace(' ', '_').lower()
            stud = Student(
                Allow_Login=1 if ok else 0, Email_ID=f'{p["name"].split()[0].lower()}{n + 1}@example.com',
                Password=STUDENT_HASH, Name=p['name'], DOB=p['dob'], Address=p['address'],
                Fathers_Name=p['father'], Mothers_Name=p['mother'], School_Name12th=r['school'], Board_12th=r['board'],
                Maths_Marks=r['m'] if ok else 0, Physics_Marks=r['p'] if ok else 0,
                Chemistry_Marks=r['c'] if ok else 0, Cut_Off_Marks=r['cutoff'] if ok else 0,
                School_Name10th=r['school'], Board_10th=BOARD_10[r['board']], tenth_year=YEAR_12 - 2,
                twelfth_year=YEAR_12, Aadhar_Number=r['aadhar_no'])
            stud.Aadhar_Card.save(f'{slug}_aadhar.jpg', ContentFile(r['aadhar']), save=False)
            stud.Certificate_12th.save(f'{slug}_12th.jpg', ContentFile(r['mark']), save=False)
            stud.Certificate_10th.save(f'{slug}_10th.jpg', ContentFile(r['tenth']), save=False)
            stud.TC.save(f'{slug}_tc.jpg', ContentFile(r['tc']), save=False)
            stud.Passport_Photo.save(f'{slug}_photo.jpg', ContentFile(r['photo']), save=False)
            stud.save()
            students.append(stud)

            # Student #1 is the presenter's account and fills choices live; the rest are pre-filled
            if ok and n > 0:
                for cn, (cidx, program) in enumerate(preference_list(rng, r['cutoff'], offered), start=1):
                    inst = Institute.objects.get(College_Name=COLLEGES[cidx][0])
                    ChoiceListTable.objects.create(Student_Rank=0, Student_ID=stud.Student_ID, College=inst.College_Name,
                                                   Program=program, Choice_Number=cn, College_ID=inst.College_ID)
        return students

    def seed_live_applicants(self, rng):
        DEMO_DOCS_DIR.mkdir(exist_ok=True)
        used = set(Student.objects.values_list('Name', flat=True))
        notes = ['Ready-to-upload documents for demonstrating registration live.',
                 'Use any email address; in demo mode the OTP is shown on screen.',
                 'Type the details exactly as below. Marks are read from the marksheet QR code, not the form.', '']
        cases = [(f'applicant_{i + 1}', False) for i in range(LIVE_APPLICANTS)] + [('applicant_mismatch', True)]
        for i, (folder, mismatch) in enumerate(cases):
            p = self.person(rng, used)
            r = self.create_records(rng, p, 100 + i, mismatch)
            d = DEMO_DOCS_DIR / folder
            d.mkdir()
            for fname, key in [('aadhar.jpg', 'aadhar'), ('12th_marksheet.jpg', 'mark'), ('10th_certificate.jpg', 'tenth'),
                               ('transfer_certificate.jpg', 'tc'), ('photo.jpg', 'photo')]:
                (d / fname).write_bytes(r[key])
            notes += [f'== {folder}' + (' (Aadhaar name has a typo -> registration is rejected with the reason)' if mismatch else ''),
                      f'Name: {p["name"]}', f'DOB: {p["dob"].isoformat()}', f'Address: {p["address"]}',
                      f'Father\'s name: {p["father"]}', f'Mother\'s name: {p["mother"]}',
                      f'12th: {r["school"]} / {r["board"]} / {YEAR_12}  (M {r["m"]}, P {r["p"]}, C {r["c"]})',
                      f'10th: {r["school"]} / {BOARD_10[r["board"]]} / {YEAR_12 - 2}',
                      f'Expected cut-off: {r["cutoff"]}', '']
        (DEMO_DOCS_DIR / 'README.txt').write_text('\n'.join(notes))

    def seed_previous_year(self, rng, offered, year):
        """Simulate an earlier year's counselling with the same algorithm so the history is realistic."""
        seats = {(cidx, prog): 2 for cidx, prog in offered}
        applicants = sorted((make_marks(rng)[3] for _ in range(40)), reverse=True)
        for rank, cutoff in enumerate(applicants, start=1):
            college = course = 'Not Allotted'
            for key in preference_list(rng, cutoff, offered):
                if seats[key] > 0:
                    seats[key] -= 1
                    college, course = COLLEGES[key[0]][0], key[1]
                    break
            Previous.objects.create(Year=year, Rank=rank, CutOff=cutoff, College=college, Course=course)

    def seed_manuals(self):
        photos = Path(settings.MEDIA_ROOT) / 'media' / 'photos'
        # Student manual: current screenshots, each with a "title\nexplanation" caption
        for filename, title, text in STUDENT_MANUAL:
            if (photos / filename).exists():
                image.objects.create(flag=0, img=f'media/photos/{filename}', desc=f'{title}\n{text}')
        # Institute manual: same "title\nexplanation" captions
        for filename, title, text in INSTITUTE_MANUAL:
            if (photos / filename).exists():
                image.objects.create(flag=1, img=f'media/photos/{filename}', desc=f'{title}\n{text}')
