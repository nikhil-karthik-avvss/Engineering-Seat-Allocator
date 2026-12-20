from django.shortcuts import render, redirect
from account.views import inr
from pages.models import Institute, SeatMatrix, Student, Set, RankList, image
from django.db.models import Count
from django.db.models import F
from django.db.models.functions import Coalesce
import random
from django.contrib import messages
from django.views.decorators.cache import never_cache

# Create your views here.
from functools import wraps


def institute_required(view):
    # Simple session check: only a logged-in institute may open these pages
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if request.session.get('role') != 'institute':
            return redirect('index')
        if 'c_id' not in request.session:
            institute = Institute.objects.get(College_ID=request.session['uname'])
            request.session['c_id'] = institute.College_ID
            request.session['clg_name'] = institute.College_Name
        return never_cache(view)(request, *args, **kwargs)
    return wrapper

@institute_required
def institute_home(request):
    institute = Institute.objects.filter(College_ID=request.session.get('uname')).first()
    if institute is None:
        return redirect("index")
    setv = Set.objects.first()
    data = {k: 'not-started' for k in ('registration', 'commonRankList', 'seatMatrix', 'choiceFilling', 'seatAllotment', 'admission')}
    if setv.Allow_Register == 1:
        data['registration'] = 'in-progress'
    if setv.Allow_CRL == 1:
        data['registration'] = data['commonRankList'] = 'completed'
    if setv.Allow_SM == 1:
        data['registration'] = data['seatMatrix'] = 'completed'
    if setv.Allow_CF == 1:
        data['registration'] = data['seatMatrix'] = 'completed'
        data['choiceFilling'] = 'in-progress'
    if setv.Show_Allotted == 1:
        data['registration'] = data['choiceFilling'] = data['seatAllotment'] = data['admission'] = 'completed'
    order = ['registration', 'commonRankList', 'seatMatrix', 'choiceFilling', 'seatAllotment', 'admission']
    done = sum(1 for k in order if data[k] == 'completed')

    matrix = list(SeatMatrix.objects.filter(College_ID=institute.College_ID).order_by('Program'))
    published = setv.Show_Allotted == 1
    allotted = Student.objects.filter(Allotted_College=institute.College_Name)
    by_program = {}
    if published:
        for row in allotted.values('Allotted_Course').annotate(n=Count('Student_ID')):
            by_program[row['Allotted_Course']] = row['n']
    # Seats_Available counts seats still open, so once seats are allotted the intake is open seats plus allotted students
    programmes = [{'name': r.Program, 'allotted': by_program.get(r.Program, 0), 'seats': r.Seats_Available + by_program.get(r.Program, 0)} for r in matrix]
    seats = sum(p['seats'] for p in programmes)
    filled = sum(p['allotted'] for p in programmes)
    for p in programmes:
        p['pct'] = round(100 * min(p['allotted'], p['seats']) / p['seats']) if p['seats'] else 0
    stats = {
        'programmes': len(matrix), 'seats': seats, 'ranked': RankList.objects.count(),
        'allotted': filled if published else None,
        'accepted': allotted.filter(Allot_Stat__in=(2, 3)).count() if published else None,
        'open': max(seats - filled, 0) if published else None,
    }
    return render(request, 'institute_home.html', {
        'institute': institute, 'step_status': data, 'fill': round(100 * min(done, 5) / 6, 1),
        'programmes': programmes, 'stats': stats, 'published': published, 'crl_open': setv.Allow_CRL == 1,
        'tuition': inr(institute.Tution_Fee), 'hostel_min': inr(institute.Hostel_Fee_min), 'hostel_max': inr(institute.Hostel_Fee_max), 'bus': inr(institute.Bus_Fee),
    })

@institute_required
def profile(request):
    uname = request.session.get('uname')
    institute = Institute.objects.filter(College_ID=uname).first()
    
    if institute:
        request.session['College_ID'] = institute.College_ID
        request.session['College_Image_URL'] = institute.College_Image_URL
        request.session['College_Name'] = institute.College_Name
        request.session['Address'] = institute.Address
        request.session['Administrator_Name'] = institute.Administrator_Name
        request.session['Contact_Number'] = institute.Contact_Number
        request.session['Tution_Fee'] = institute.Tution_Fee
        request.session['Hostel_Fee_Min'] = institute.Hostel_Fee_min
        request.session['Hostel_Fee_Max'] = institute.Hostel_Fee_max
        request.session['Bus_Fee'] = institute.Bus_Fee
        request.session['Mand_Bus'] = institute.Mand_Bus
        request.session['Mess_Inc'] = institute.Mess_Inc
        request.session['Web'] = institute.Web

    # Render the profile template
    return render(request, 'institute_profile.html')


@institute_required
def seatmatrix_success(request):
    c_id = request.session.get('c_id')
    sm = SeatMatrix.objects.filter(College_ID=c_id)
    return render(request,"seatmatrix_success.html",{'all_courses':sm})

@institute_required
def seatmatrix_input(request):
    if(request.method == "POST"):
        c_id = request.session.get('c_id')
        clg_name = request.session.get('clg_name')
        # The form posts numbered pairs: course1/seat_intake1, course2/seat_intake2, ...
        for key, course in request.POST.items():
            if key.startswith('course') and key[6:].isdigit() and course:
                intake = request.POST.get('seat_intake' + key[6:], '0')
                sm = SeatMatrix(College_ID=c_id, College_Name=clg_name, Program=course, Seats_Available=max(int(intake or 0), 0))
                sm.save()

        sm = SeatMatrix.objects.filter(College_ID=c_id)
        return render(request,"seatmatrix_success.html",{'all_courses':sm})
        
    c_id = request.session.get('c_id')
    sm = SeatMatrix.objects.filter(College_ID=c_id)
    if(sm):
        return render(request,"seatmatrix_success.html",{'all_courses':sm})
    courses = [
    'B.E. Computer Science and Engineering',
    'B.Tech. Computer Science and Engineering',
    'B.E. Information Technology',
    'B.Tech. Information Technology',
    'B.E. Artificial Intelligence and Machine Learning',
    'B.Tech. Artificial Intelligence and Machine Learning',
    'B.E. Data Science and Analytics',
    'B.Tech. Data Science and Analytics',
    'B.E. Cybersecurity',
    'B.Tech. Cybersecurity',
    'B.E. Electronics and Communication Engineering',
    'B.Tech. Electronics and Communication Engineering',
    'B.E. Robotics and Automation',
    'B.Tech. Robotics and Automation',
    'B.E. Biotechnology',
    'B.Tech. Biotechnology',
    'B.E. Nanotechnology',
    'B.Tech. Nanotechnology',
    'B.E. Renewable Energy Engineering',
    'B.Tech. Renewable Energy Engineering',
    'B.E. Aerospace Engineering',
    'B.Tech. Aerospace Engineering',
    'B.E. Gaming Technology',
    'B.Tech. Gaming Technology',
    'B.E. Mobile Application Development',
    'B.Tech. Mobile Application Development',
    'B.E. Augmented Reality and Virtual Reality',
    'B.Tech. Augmented Reality and Virtual Reality',
    'B.E. Internet of Things (IoT)',
    'B.Tech. Internet of Things (IoT)',
    'B.E. Biomedical Engineering',
    'B.Tech. Biomedical Engineering',
    'B.E. Environmental Engineering',
    'B.Tech. Environmental Engineering',
    'B.E. Petroleum Engineering',
    'B.Tech. Petroleum Engineering',
    'B.E. Mining Engineering',
    'B.Tech. Mining Engineering',
    'B.E. Nuclear Engineering',
    'B.Tech. Nuclear Engineering',
    'B.E. Software Engineering',
    'B.Tech. Software Engineering',
    'B.E. Systems Engineering',
    'B.Tech. Systems Engineering',
    'B.E. Telecommunication Engineering',
    'B.Tech. Telecommunication Engineering',
    'B.E. Instrumentation Engineering',
    'B.Tech. Instrumentation Engineering',
    'B.E. Power Engineering',
    'B.Tech. Power Engineering',
    'B.E. Civil Engineering',
    'B.Tech. Civil Engineering',
    'B.E. Electrical and Electronics Engineering',
    'B.Tech. Electrical and Electronics Engineering',
    'B.E. Mechanical Engineering',
    'B.Tech. Mechanical Engineering',
    'B.E. Industrial Engineering',
    'B.Tech. Industrial Engineering',
    'B.E. Electronics and Instrumentation Engineering',
    'B.Tech. Electronics and Instrumentation Engineering',
    'B.E. Chemical Engineering',
    'B.Tech. Chemical Engineering',
    'B.E. Textile Engineering',
    'B.Tech. Textile Engineering',
    'B.E. Agricultural Engineering',
    'B.Tech. Agricultural Engineering',
    'B.E. Food Technology',
    'B.Tech. Food Technology',
    'B.E. Marine Engineering',
    'B.Tech. Marine Engineering',
    'B.E. Nuclear Engineering',
    'B.Tech. Nuclear Engineering',
    'B.E. Telecommunication Engineering',
    'B.Tech. Telecommunication Engineering',
    'B.E. Instrumentation Engineering',
    'B.Tech. Instrumentation Engineering',
    'B.E. Power Engineering',
    'B.Tech. Power Engineering'
]

    courses = list(dict.fromkeys(courses))
    return render(request,"seat_matrix_get.html",{'courses':courses})

@institute_required
def view_crl_inst(request):
    setv = Set.objects.first()
    if(setv.Allow_CRL==0):
        return render(request,'ranklist_deny_inst.html')
    else:
        all_records = RankList.objects.all()
        return render(request,'ranklist_view_inst.html',{'students':all_records})

@institute_required
def logout(request):
    request.session.flush()
    messages.success(request, 'You have been signed out.')
    return redirect('index')

@institute_required
def view_allotment_inst(request):
    
    setv = Set.objects.first()
    if(setv.Show_Allotted==1):
        clg_name = request.session.get('clg_name')
        students = Student.objects.filter(Allotted_College=clg_name)
        return render(request,'show_allotment_inst.html',{'students':students})
    else:
        return render(request,'deny_allotment_inst.html')

@institute_required
def download_manual(request):
    imgs = image.objects.filter(flag=1)
    return render(request,'inst_manual.html',{'images':imgs})
