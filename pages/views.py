from django.shortcuts import render, redirect
from django.conf import settings
import random
from datetime import datetime
from .mail import send_email
from .models import Student, Institute, RankList, Set, Serv_Files
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth import authenticate, login as auth_login


send_otp = send_email  # the password reset below still sends its code through the same helper


# Create your views here.
def index(request):
    # Someone who is already signed in goes straight to their own home page
    role = request.session.get('role')
    if role == 'student':
        return redirect('home')
    if role == 'institute':
        return redirect('institute_home')
    return render(request,'index.html')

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
