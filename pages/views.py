from django.shortcuts import render, redirect
from django.conf import settings
import random
import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from .models import Student, Institute, RankList, Set, Aadhar, MarkSheets, Serv_Files
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth import authenticate, login as auth_login
import cv2
import numpy as np


def decode_qr_code(image_data):
    # Uses OpenCV's built-in QR detector, so no system zbar library is needed
    if image_data is None:
        return None
    img = cv2.imdecode(np.frombuffer(image_data.read(), np.uint8), cv2.IMREAD_COLOR)
    image_data.seek(0)  # rewind so the file can still be saved to the model
    if img is None:
        return None
    data, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
    try:
        return int(data)
    except ValueError:
        return None


def send_otp(receiver_email, subject, body):
    # Without SMTP credentials (demo mode) the OTP is printed to the server log instead
    if settings.DEMO_MODE:
        print(f'[DEMO MODE] Email to {receiver_email}: {subject}\n{body}', flush=True)
        return
    message = MIMEMultipart()
    message['From'] = settings.EMAIL_HOST_USER
    message['To'] = receiver_email
    message['Subject'] = subject
    message.attach(MIMEText(body, 'plain'))

    server = smtplib.SMTP('smtp.gmail.com', 587)
    server.starttls()  # Enable TLS encryption
    server.login(settings.EMAIL_HOST_USER, settings.EMAIL_HOST_PASSWORD)
    server.sendmail(settings.EMAIL_HOST_USER, receiver_email, message.as_string())
    server.quit()


# Create your views here.
def index(request):
    # Someone who is already signed in goes straight to their own home page
    role = request.session.get('role')
    if role == 'student':
        return redirect('home')
    if role == 'institute':
        return redirect('institute_home')
    return render(request,'index.html')

def emailenter(request):
    setv = Set.objects.first()
    if(setv.Allow_Register==0):
        return render(request,'blocked_register.html')
    return render(request,'emailenter.html')

def email_verify(request):
    receiver_email = request.POST['email']
    # Check for an existing account before sending any OTP
    if Student.objects.filter(Email_ID=receiver_email).exists():
        return render(request,'email_exists.html',{'email_id':receiver_email,'contact_email':settings.EMAIL_HOST_USER})

    otp = random.randint(100000,999999)
    subject = 'OTP for Engineering Seat Allocation (Student Project)'
    body = f"""
Greetings,

We are delighted to inform you that we have received your request to register on our website. As part of the registration process, we have generated a One-Time Password (OTP) exclusively for you. This OTP is a crucial step in verifying your email address and ensuring the security of your account.

Please find your unique OTP below:
{otp}

Kindly enter this OTP on our website to complete the verification process and finalize your registration. Should you have any questions or need further assistance, please don't hesitate to reach out to our support team.

Thank you for choosing us, and we look forward to welcoming you to our platform!

Best regards,
Engineering Seat Allocation Software (Student Project)"""
    send_otp(receiver_email, subject, body)

    # The OTP stays on the server; the browser never sees it
    request.session['reg_otp'] = otp
    request.session['reg_email'] = receiver_email
    demo_otp = otp if settings.DEMO_MODE else None
    return render(request,'email_verify.html',{'email':receiver_email,'demo_otp':demo_otp})

def verify_otp(request):
    otpe = request.POST.get('otp', '').strip()
    otpv = request.session.get('reg_otp')
    email = request.session.get('reg_email')
    if otpv is not None and otpe.isdigit() and int(otpe) == otpv:
        del request.session['reg_otp']
        request.session['reg_verified'] = True
        board_choices = ['CBSE', 'CISCE','NIOS','MSBSHSE','TNBHSE','UPMSP']
        context = {'board_choices': board_choices, 'email':email}
        return render(request,'register.html',context)
    else:
        return render(request,"email_verification_failure.html")

def register_db(request):
    # Only an email address verified through the OTP step may register
    email = request.session.get('reg_email')
    if not (request.method == 'POST' and email and request.session.get('reg_verified')):
        return redirect('emailenter')
    name = request.POST['name']
    password = request.POST['password']
    school12th = request.POST['twelfth_school']
    board12th = request.POST['twelfth_board']
    certificate12th = request.FILES.get('twelfth_certificate')
    year12th = request.POST['twelfth_year']
    school10th = request.POST['tenth_school']
    board10th = request.POST['tenth_board']
    certificate10th = request.FILES.get('tenth_certificate')
    year10th = request.POST['tenth_year']
    photo = request.FILES.get('photo')
    aadhar = request.FILES.get('aadhar')
    dob = datetime.strptime(request.POST['dob'], '%Y-%m-%d').date()
    address = request.POST['address']
    father_name = request.POST['father_name']
    mother_name = request.POST['mother_name']
    tc = request.FILES.get('tc')

    # Verify the uploaded documents against the (mock) Aadhaar and board records via their QR codes
    QR12th = decode_qr_code(certificate12th)
    QR_Aadhar = decode_qr_code(aadhar)
    adr_obj = Aadhar.objects.filter(QR_Number=QR_Aadhar).first()
    mrk_obj = MarkSheets.objects.filter(QR_Number=QR12th).first()
    if not (adr_obj and mrk_obj):
        return render(request,'invalid_docs.html')

    if(adr_obj.DOB==dob and adr_obj.Aadhar_Number==mrk_obj.Aadhar_Number and name.lower()==adr_obj.Name.lower() and  name.lower()==mrk_obj.Name.lower() and int(year12th)==mrk_obj.Year and adr_obj.Fathers_Name.lower()==father_name.lower() and adr_obj.Mothers_Name.lower()==mother_name.lower()):
        flag=1
        maths = mrk_obj.Maths
        physics = mrk_obj.Physics
        chemistry = mrk_obj.Chemistry
        cutoff = mrk_obj.Cutoff
    else:
        maths=physics=chemistry=cutoff=0
        flag=0
    stud_user = Student(Allow_Login=flag,Email_ID = email, Password = make_password(password), Name = name, DOB = dob, Address = address, Fathers_Name = father_name, Mothers_Name = mother_name, Aadhar_Card = aadhar, School_Name12th = school12th, Board_12th = board12th, Certificate_12th = certificate12th, Maths_Marks = maths, Physics_Marks = physics, Chemistry_Marks = chemistry, Cut_Off_Marks = cutoff, School_Name10th = school10th, Board_10th = board10th, Certificate_10th = certificate10th, TC = tc, Passport_Photo = photo, tenth_year = year10th, twelfth_year = year12th)
    stud_user.save()
    for key in ('reg_email', 'reg_verified'):
        request.session.pop(key, None)
    return render(request,'success_create.html',{'user_id':stud_user.Student_ID})

def login(request):
    # Single sign-in: the ID and password decide whether this is a student, an institute or an admin
    if request.method != 'POST':
        return redirect('index')
    uname = request.POST.get('username', '').strip()
    pasw = request.POST.get('password', '')

    if uname.isdigit():
        student = Student.objects.filter(Student_ID=uname).first()
        if student is not None and student.check_password(pasw):
            if student.Allow_Login == 0:
                return render(request, 'blocked_login.html')
            request.session.flush()
            request.session['role'] = 'student'
            request.session['uname'] = student.Student_ID
            return redirect('home')

        institute = Institute.objects.filter(College_ID=uname).first()
        if institute is not None and institute.check_password(pasw):
            request.session.flush()
            request.session['role'] = 'institute'
            request.session['uname'] = institute.College_ID
            return redirect('institute_home')

    user = authenticate(request, username=uname, password=pasw)
    if user is not None and user.is_staff:
        request.session.flush()
        auth_login(request, user)
        return redirect('admin:index')

    return render(request, 'index.html', {'error': 'Invalid ID or password.', 'username': uname})

def pass_enter(request):
    if(request.method == "GET"):
        return render(request, 'pass_enter.html')
    receiver_email = request.POST['email']
    if not Student.objects.filter(Email_ID=receiver_email).exists():
        return render(request,'email_not_found.html')
    otp = random.randint(100000,999999)
    subject = 'OTP for Engineering Seat Allocation (Student Project)'
    body = f'''
Dear user,

We have received a request to reset the password associated with your account. To proceed with the password reset process, please use the following One-Time Password (OTP):

OTP: {otp}

Please enter this OTP on the password reset page to create a new password for your account. If you did not request this password reset, please disregard this message and ensure your account security.

Thank you,
Engineering Seat Allocation Student Project Team'''
    send_otp(receiver_email, subject, body)
    request.session['emaile'] = receiver_email
    request.session['otpg'] = otp
    demo_otp = otp if settings.DEMO_MODE else None
    return render(request,'otp_enter.html',{'demo_otp':demo_otp})

def reset_password(request):
    otpe = request.POST.get('otp', '').strip()
    pasw = request.POST['password']
    otpg = request.session.get('otpg')
    emaile = request.session.get('emaile')
    if otpg is not None and otpe.isdigit() and int(otpe) == otpg:
        obj = Student.objects.get(Email_ID = emaile)
        obj.set_password(pasw)
        obj.save()
        del request.session['otpg']
        return render(request,'password_successful.html')
    else:
        return render(request,'otp_fail.html')

def institute_register(request):
    return render(request,'institute_register.html')

def download_manual(request):
    return render(request,'view_manual.html')
