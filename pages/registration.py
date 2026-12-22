"""Student registration: a six-step wizard.

Email -> Verify (one-time code) -> About you -> School -> Documents -> Review and create the account.
Everything the student types is kept in the session until the last step. Uploaded documents are kept in a
private temporary folder and only become part of a Student row when the account is created.
"""
import hmac
import hashlib
import os
import secrets
import shutil
import time
from datetime import date, datetime
from functools import wraps
from pathlib import Path

import cv2
import numpy as np
from django.conf import settings
from django.core.files import File
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .forms import AccountForm, DocumentsForm, EmailForm, OtpForm, PersonalForm, SchoolForm, squash
from .mail import send_email
from .models import Aadhar, MarkSheets, Set, Student

STEPS = [('email', 'Email'), ('verify', 'Verify'), ('personal', 'About you'), ('school', 'School'), ('documents', 'Documents'), ('review', 'Review')]
ORDER = [key for key, _ in STEPS]
OTP_TTL = 10 * 60        # a code works for ten minutes
OTP_ATTEMPTS = 5         # wrong guesses before the code is thrown away
RESEND_WAIT = 30         # seconds between codes
MAX_SENDS = 5            # codes per hour for one browser session
TMP_ROOT = Path(settings.MEDIA_ROOT) / 'registration_tmp'
DOC_LABELS = {'aadhar': 'Aadhaar card', 'certificate12': '12th marksheet', 'certificate10': '10th certificate', 'tc': 'Transfer certificate', 'photo': 'Passport photo'}


# ---- session state ---------------------------------------------------------------------------------------------

def get_state(request):
    return request.session.get('reg', {})


def save_state(request, st):
    request.session['reg'] = st
    request.session.modified = True


def first_open(st):
    done = [bool(st.get('email')), bool(st.get('verified')), 'personal' in st, 'school' in st, bool(st.get('docs_ok'))]
    for key, ok in zip(ORDER, done):
        if not ok:
            return key
    return 'review'


def wizard(step):
    """Registration must be open, the visitor signed out, and the earlier steps finished."""
    def decorate(view):
        @wraps(view)
        @never_cache
        def wrapper(request, *args, **kwargs):
            if request.session.get('role') in ('student', 'institute'):
                return redirect('index')
            if Set.objects.first().Allow_Register != 1:
                return render(request, 'register/closed.html')
            st = get_state(request)
            target = first_open(st)
            if ORDER.index(step) > ORDER.index(target):
                return redirect('register_' + target)
            return view(request, st, *args, **kwargs)
        return wrapper
    return decorate


def page(request, st, step, template, **ctx):
    reach = ORDER.index(first_open(st))
    steps = []
    for i, (key, label) in enumerate(STEPS):
        state = 'current' if key == step else ('done' if i < ORDER.index(step) else 'todo')
        steps.append({'key': key, 'label': label, 'state': state, 'url': 'register_' + key if i <= reach and key != step and i > 1 else None, 'n': i + 1})
    ctx.update(steps=steps, step=step, step_no=ORDER.index(step) + 1, step_total=len(STEPS))
    return render(request, template, ctx)


# ---- one-time code -----------------------------------------------------------------------------------------------

def otp_digest(email, code):
    return hmac.new(settings.SECRET_KEY.encode(), f'{email}:{code}'.encode(), hashlib.sha256).hexdigest()


def issue_code(st, email, force=False):
    """Create and email a new code. Returns an error message, or None when a code is on its way."""
    now = time.time()
    sends = [t for t in st.get('sends', []) if now - t < 3600]
    if st.get('email') == email and st.get('otp_hash') and sends and now - sends[-1] < RESEND_WAIT:
        if force:
            return f'Wait {int(RESEND_WAIT - (now - sends[-1])) + 1} seconds before asking for another code.'
        return None  # the code just sent is still fresh; carry on to the verify step
    if len(sends) >= MAX_SENDS:
        return f'Too many codes were requested. Try again in {int((3600 - (now - sends[0])) // 60) + 1} minutes.'
    code = f'{secrets.randbelow(900000) + 100000}'
    send_email(email, 'Your Engineering Seat Allocator verification code', (
        f'Your verification code is {code}.\n\n'
        f'It works for {OTP_TTL // 60} minutes. If you did not ask to register, ignore this email.\n'))
    sends.append(now)
    if st.get('email') != email:
        st.clear()  # a different address starts a fresh registration
    st.update(email=email, otp_hash=otp_digest(email, code), otp_exp=now + OTP_TTL, attempts=0, verified=False, sends=sends)
    if settings.DEMO_MODE:
        st['demo_otp'] = code
    else:
        st.pop('demo_otp', None)
    return None


# ---- documents ---------------------------------------------------------------------------------------------------

def decode_qr_code(image_file):
    """Read the number in an uploaded document's QR code with OpenCV (no system library needed)."""
    img = cv2.imdecode(np.frombuffer(image_file.read(), np.uint8), cv2.IMREAD_COLOR)
    image_file.seek(0)
    if img is None:
        return None
    data, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
    try:
        return int(data)
    except ValueError:
        return None


def tmp_dir(st):
    return TMP_ROOT / st['token']


def purge_old_uploads():
    if not TMP_ROOT.exists():
        return
    cutoff = time.time() - 24 * 3600
    for entry in TMP_ROOT.iterdir():
        if entry.is_dir() and entry.stat().st_mtime < cutoff:
            shutil.rmtree(entry, ignore_errors=True)


def same(a, b):
    return squash(str(a)).casefold() == squash(str(b)).casefold()


def verify_documents(st):
    """Check the stored Aadhaar and marksheet against the government records and against what was typed.
    Returns (problems, facts). Each problem is a plain sentence saying what to fix."""
    personal, school, docs = st['personal'], st['school'], st.get('docs', {})
    problems = []
    records = {}
    for key, model, label in (('aadhar', Aadhar, 'Aadhaar card'), ('certificate12', MarkSheets, '12th marksheet')):
        path = tmp_dir(st) / docs[key]['file']
        with open(path, 'rb') as fh:
            qr = decode_qr_code(fh)
        if qr is None:
            problems.append(f'We could not read the QR code on your {label}. Upload a sharper, uncropped image of the whole page.')
            continue
        record = model.objects.filter(QR_Number=qr).first()
        if record is None:
            problems.append(f'The QR code on your {label} is not in the records. Check that you uploaded the right document.')
            continue
        records[key] = record
    if len(records) < 2:
        return problems, None
    adr, mrk = records['aadhar'], records['certificate12']
    if adr.Aadhar_Number != mrk.Aadhar_Number:
        problems.append('Your Aadhaar card and your 12th marksheet belong to different people.')
        return problems, None
    if not same(personal['name'], adr.Name):
        problems.append('The name you entered does not match your Aadhaar card.')
    if not same(personal['name'], mrk.Name):
        problems.append('The name you entered does not match your 12th marksheet.')
    if date.fromisoformat(personal['dob']) != adr.DOB:
        problems.append('The date of birth you entered does not match your Aadhaar card.')
    if not same(personal['father_name'], adr.Fathers_Name):
        problems.append("The father's name you entered does not match your Aadhaar card.")
    if not same(personal['mother_name'], adr.Mothers_Name):
        problems.append("The mother's name you entered does not match your Aadhaar card.")
    if int(school['twelfth_year']) != mrk.Year:
        problems.append('The 12th year you entered does not match your marksheet.')
    if Student.objects.filter(Aadhar_Number=adr.Aadhar_Number).exists():
        problems.append('An account already exists for this Aadhaar card. Sign in, or reset your password if you have forgotten it.')
    if problems:
        return problems, None
    return [], {'aadhar_number': adr.Aadhar_Number, 'maths': mrk.Maths, 'physics': mrk.Physics, 'chemistry': mrk.Chemistry, 'cutoff': mrk.Cutoff}


# ---- steps -------------------------------------------------------------------------------------------------------

@wizard('email')
def step_email(request, st):
    form = EmailForm(request.POST if request.method == 'POST' else None, initial={'email': st.get('email', '')})
    existing = False
    if request.method == 'POST' and form.is_valid():
        email = form.cleaned_data['email']
        if Student.objects.filter(Email_ID__iexact=email).exists():
            existing = True  # the page explains this with links to sign in and reset the password
        else:
            error = issue_code(st, email)
            save_state(request, st)
            if error:
                form.add_error('email', error)
            else:
                return redirect('register_verify')
    return page(request, st, 'email', 'register/email.html', form=form, existing=existing)


@wizard('verify')
def step_verify(request, st):
    form = OtpForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        now = time.time()
        if st.get('attempts', 0) >= OTP_ATTEMPTS:
            form.add_error('otp', 'Too many wrong codes. Ask for a new code.')
        elif now > st.get('otp_exp', 0):
            form.add_error('otp', 'This code has expired. Ask for a new code.')
        elif hmac.compare_digest(otp_digest(st['email'], form.cleaned_data['otp']), st.get('otp_hash', '')):
            for key in ('otp_hash', 'otp_exp', 'attempts', 'demo_otp'):
                st.pop(key, None)
            st['verified'] = True
            st['token'] = secrets.token_urlsafe(16)
            save_state(request, st)
            return redirect('register_personal')
        else:
            st['attempts'] = st.get('attempts', 0) + 1
            save_state(request, st)
            left = OTP_ATTEMPTS - st['attempts']
            form.add_error('otp', 'That code is not right.' + (f' {left} tries left.' if left else ' Ask for a new code.'))
    sends = st.get('sends', [])
    wait = max(0, int(RESEND_WAIT - (time.time() - sends[-1]))) if sends else 0
    return page(request, st, 'verify', 'register/verify.html', form=form, email=st['email'], wait=wait, demo_otp=st.get('demo_otp'), ttl=OTP_TTL // 60)


@require_POST
@wizard('verify')
def resend(request, st):
    from django.contrib import messages
    error = issue_code(st, st['email'], force=True)
    save_state(request, st)
    messages.error(request, error) if error else messages.success(request, 'A new code is on its way.')
    return redirect('register_verify')


@wizard('personal')
def step_personal(request, st):
    form = PersonalForm(request.POST if request.method == 'POST' else None, initial=st.get('personal'))
    if request.method == 'POST' and form.is_valid():
        data = {k: (v.isoformat() if isinstance(v, date) else v) for k, v in form.cleaned_data.items()}
        if data != st.get('personal'):
            st['docs_ok'] = False  # what was typed changed, so the documents must be checked again
        st['personal'] = data
        save_state(request, st)
        return redirect('register_school')
    return page(request, st, 'personal', 'register/personal.html', form=form)


@wizard('school')
def step_school(request, st):
    form = SchoolForm(request.POST if request.method == 'POST' else None, initial=st.get('school'))
    if request.method == 'POST' and form.is_valid():
        if form.cleaned_data != st.get('school'):
            st['docs_ok'] = False
        st['school'] = form.cleaned_data
        save_state(request, st)
        return redirect('register_documents')
    return page(request, st, 'school', 'register/school.html', form=form)


@wizard('documents')
def step_documents(request, st):
    docs = st.setdefault('docs', {})
    form = DocumentsForm(request.POST if request.method == 'POST' else None, request.FILES if request.method == 'POST' else None, existing=docs)
    problems = []
    if request.method == 'POST' and form.is_valid():
        purge_old_uploads()
        folder = tmp_dir(st)
        folder.mkdir(parents=True, exist_ok=True)
        for key in DocumentsForm.FIELDS:
            upload = form.cleaned_data.get(key)
            if upload:
                ext = os.path.splitext(upload.name)[1].lower()
                name = f'{key}{ext}'
                if key in docs and docs[key]['file'] != name:
                    (folder / docs[key]['file']).unlink(missing_ok=True)
                with open(folder / name, 'wb') as out:
                    for chunk in upload.chunks():
                        out.write(chunk)
                docs[key] = {'file': name, 'orig': os.path.basename(upload.name)}
        problems, facts = verify_documents(st)
        st['docs_ok'] = not problems
        save_state(request, st)
        if not problems:
            return redirect('register_review')
    elif request.method == 'GET' and len(docs) == len(DocumentsForm.FIELDS):
        problems, _ = verify_documents(st)  # coming back after an edit: show what is wrong now
        st['docs_ok'] = not problems
        save_state(request, st)
    return page(request, st, 'documents', 'register/documents.html', form=form, problems=problems,
                rows=[{'key': k, 'label': DOC_LABELS[k], 'field': form[k], 'have': docs.get(k)} for k in DocumentsForm.FIELDS])


@wizard('review')
def step_review(request, st):
    problems, facts = verify_documents(st)
    if problems:
        st['docs_ok'] = False
        save_state(request, st)
        return redirect('register_documents')
    form = AccountForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        if Student.objects.filter(Email_ID__iexact=st['email']).exists():
            form.add_error(None, 'An account already uses this email address.')
        else:
            student = create_student(st, facts, form.cleaned_data['password'])
            if student is None:
                form.add_error(None, 'We could not create your account just now. Try again in a moment.')
            else:
                shutil.rmtree(tmp_dir(st), ignore_errors=True)
                request.session.pop('reg', None)
                request.session['reg_done'] = {'id': student.Student_ID, 'name': student.Name, 'email': student.Email_ID}
                send_email(student.Email_ID, 'Your Engineering Seat Allocator Student ID', (
                    f'Hello {student.Name},\n\nYour registration is complete.\n\nStudent ID: {student.Student_ID}\n\n'
                    'Sign in with this ID and the password you chose.\n'))
                return redirect('register_done')
    personal, school = st['personal'], st['school']
    details = [
        ('Name', personal['name']), ('Date of birth', datetime.strptime(personal['dob'], '%Y-%m-%d').strftime('%d %B %Y')),
        ("Father's name", personal['father_name']), ("Mother's name", personal['mother_name']), ('Address', personal['address']),
    ]
    school_rows = [
        ('12th', f"{school['twelfth_school']}, {school['twelfth_board']}, {school['twelfth_year']}"),
        ('10th', f"{school['tenth_school']}, {school['tenth_board']}, {school['tenth_year']}"),
    ]
    docs = [(DOC_LABELS[k], st['docs'][k]['orig']) for k in DocumentsForm.FIELDS]
    photo_url = f"{settings.MEDIA_URL}registration_tmp/{st['token']}/{st['docs']['photo']['file']}"
    return page(request, st, 'review', 'register/review.html', form=form, email=st['email'], details=details,
                school_rows=school_rows, docs=docs, facts=facts, photo_url=photo_url)


def create_student(st, facts, password):
    personal, school, docs = st['personal'], st['school'], st['docs']
    for _ in range(3):  # the ID is the next free number; retry if someone else just took it
        student = Student(
            Allow_Login=1, Email_ID=st['email'], Name=personal['name'], DOB=date.fromisoformat(personal['dob']),
            Address=personal['address'], Fathers_Name=personal['father_name'], Mothers_Name=personal['mother_name'],
            School_Name12th=school['twelfth_school'], Board_12th=school['twelfth_board'], tenth_year=school['tenth_year'],
            School_Name10th=school['tenth_school'], Board_10th=school['tenth_board'], twelfth_year=school['twelfth_year'],
            Maths_Marks=facts['maths'], Physics_Marks=facts['physics'], Chemistry_Marks=facts['chemistry'],
            Cut_Off_Marks=facts['cutoff'], Aadhar_Number=facts['aadhar_number'])
        student.set_password(password)
        fields = {'aadhar': student.Aadhar_Card, 'certificate12': student.Certificate_12th, 'certificate10': student.Certificate_10th, 'tc': student.TC, 'photo': student.Passport_Photo}
        handles = []
        try:
            for key, field in fields.items():
                fh = open(tmp_dir(st) / docs[key]['file'], 'rb')
                handles.append(fh)
                field.save(f"{student.Student_ID}_{docs[key]['file']}", File(fh), save=False)
            with transaction.atomic():
                student.save(force_insert=True)
            return student
        except IntegrityError:
            continue
        finally:
            for fh in handles:
                fh.close()
    return None


@never_cache
def step_done(request):
    done = request.session.get('reg_done')
    if not done:
        return redirect('register_email')
    return render(request, 'register/done.html', {'done': done})


@require_POST
def restart(request):
    st = get_state(request)
    if st.get('token'):
        shutil.rmtree(tmp_dir(st), ignore_errors=True)
    request.session.pop('reg', None)
    return redirect('register_email')
