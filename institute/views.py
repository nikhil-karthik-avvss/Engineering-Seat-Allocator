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

    published = setv.Show_Allotted == 1
    allotted = Student.objects.filter(Allotted_College=institute.College_Name)
    programmes = programme_rows(institute, published)
    seats = sum(p['seats'] for p in programmes)
    filled = sum(p['allotted'] for p in programmes)
    stats = {
        'programmes': len(programmes), 'seats': seats, 'ranked': RankList.objects.count(),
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
    institute = Institute.objects.filter(College_ID=request.session.get('uname')).first()
    if institute is None:
        return redirect('index')
    return render(request, 'institute_profile.html', {
        'institute': institute,
        'tuition': inr(institute.Tution_Fee), 'hostel_min': inr(institute.Hostel_Fee_min),
        'hostel_max': inr(institute.Hostel_Fee_max), 'bus': inr(institute.Bus_Fee),
    })


def programme_rows(institute, published):
    """The college's seat matrix as rows. Seats_Available counts seats still open, so once seats have
    been allotted the intake is open seats plus the students holding a seat in that programme."""
    held = {}
    if published:
        for row in Student.objects.filter(Allotted_College=institute.College_Name).values('Allotted_Course').annotate(n=Count('Student_ID')):
            held[row['Allotted_Course']] = row['n']
    rows = []
    for r in SeatMatrix.objects.filter(College_ID=institute.College_ID).order_by('Program'):
        n = held.get(r.Program, 0)
        seats = r.Seats_Available + n
        rows.append({'name': r.Program, 'seats': seats, 'allotted': n, 'pct': round(100 * min(n, seats) / seats) if seats else 0})
    return rows


@institute_required
def seatmatrix_success(request):
    institute = Institute.objects.get(College_ID=request.session['uname'])
    published = Set.objects.first().Show_Allotted == 1
    rows = programme_rows(institute, published)
    if not rows:
        return redirect('seatmatrix_input')
    return render(request, 'seatmatrix_success.html', {
        'institute': institute, 'rows': rows, 'published': published,
        'seats': sum(r['seats'] for r in rows), 'allotted': sum(r['allotted'] for r in rows),
    })


@institute_required
def seatmatrix_input(request):
    institute = Institute.objects.get(College_ID=request.session['uname'])
    # The matrix is submitted once; after that the page only shows it
    if SeatMatrix.objects.filter(College_ID=institute.College_ID).exists():
        if request.method == 'POST':
            messages.error(request, 'Your seat matrix was already submitted and cannot be changed.')
        return redirect('seatmatrix_success')

    valid = [name for name, _ in SeatMatrix.PROGRAM_CHOICES]
    rows, error = [], None
    if request.method == 'POST':
        # The form posts numbered pairs: course1/seat_intake1, course2/seat_intake2, ...
        seen = set()
        for key in sorted((k for k in request.POST if k.startswith('course') and k[6:].isdigit()), key=lambda k: int(k[6:])):
            course = request.POST[key]
            raw = request.POST.get('seat_intake' + key[6:], '').strip()
            if not course and not raw:
                continue
            rows.append({'course': course, 'intake': raw})
            if course not in valid:
                error = 'Choose a programme from the list for every row.'
            elif course in seen:
                error = course + ' is listed twice. Keep one row per programme.'
            elif not raw.isdigit() or int(raw) < 1:
                error = 'Enter the seat intake for ' + course + ' as a whole number of at least 1.'
            seen.add(course)
        if not rows:
            error = 'Add at least one programme with its seat intake.'
        if error is None:
            SeatMatrix.objects.bulk_create([SeatMatrix(College_ID=institute.College_ID, College_Name=institute.College_Name,
                                                       Program=r['course'], Seats_Available=int(r['intake'])) for r in rows])
            messages.success(request, 'Seat matrix submitted. It is now final.')
            return redirect('seatmatrix_success')
    return render(request, 'seat_matrix_get.html', {'institute': institute, 'courses': valid, 'rows': rows or [{'course': '', 'intake': ''}], 'error': error})

@institute_required
def view_crl_inst(request):
    if Set.objects.first().Allow_CRL == 0:
        return render(request, 'ranklist_deny_inst.html')
    students = list(RankList.objects.order_by('Rank'))
    cuts = {'cut_high': students[0].Cut_Off_Marks, 'cut_low': students[-1].Cut_Off_Marks} if students else {}
    return render(request, 'ranklist_view_inst.html', {'students': students, **cuts})

@institute_required
def logout(request):
    request.session.flush()
    messages.success(request, 'You have been signed out.')
    return redirect('index')

STATUS_LABELS = {1: ('waiting', 'Awaiting response'), 2: ('accepted', 'Accepted'), 3: ('upward', 'Accepted, wants to move up')}

@institute_required
def view_allotment_inst(request):
    setv = Set.objects.first()
    if setv.Show_Allotted != 1:
        return render(request, 'deny_allotment_inst.html')
    institute = Institute.objects.get(College_ID=request.session['uname'])
    final = setv.ReAllot == 1
    students = []
    for st in Student.objects.filter(Allotted_College=institute.College_Name).order_by('Rank', 'Student_ID'):
        key, label = STATUS_LABELS.get(st.Allot_Stat, ('waiting', 'Awaiting response'))
        if final and key == 'upward':
            key, label = 'accepted', 'Accepted'  # round 2 has already moved them up
        students.append({'id': st.Student_ID, 'name': st.Name, 'rank': st.Rank, 'cut': st.Cut_Off_Marks,
                         'programme': st.Allotted_Course, 'status': key, 'label': label})
    counts = {k: sum(1 for x in students if x['status'] == k) for k in ('waiting', 'accepted', 'upward')}
    return render(request, 'show_allotment_inst.html', {
        'institute': institute, 'students': students, 'final': final, 'counts': counts,
        'programmes': sorted({x['programme'] for x in students}),
    })

@institute_required
def download_manual(request):
    # Each caption is stored as "title\nexplanation"
    steps = []
    for img in image.objects.filter(flag=1).order_by('id'):
        title, _, text = img.desc.partition('\n')
        steps.append({'title': title, 'text': text, 'url': img.img.url})
    return render(request, 'inst_manual.html', {'steps': steps})
