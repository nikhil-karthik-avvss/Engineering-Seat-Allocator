from django.shortcuts import render, get_object_or_404, redirect
from pages.models import Student, SeatMatrix, Set, RankList, Institute, ChoiceListTable, image, Previous
from datetime import date
from django.db.models import Sum, Count
import json
from decimal import Decimal
from django.http import JsonResponse, HttpResponse
from django.contrib.auth import logout as auth_logout
from django.views.decorators.http import require_POST
from django.contrib import messages

from functools import wraps


def student_required(view):
    # Simple session check: only a logged-in student may open these pages
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if request.session.get('role') != 'student':
            return redirect('index')
        return view(request, *args, **kwargs)
    return wrapper

def file_url(field):
    return field.url if field else ''

@student_required
def home(request):
    '''uname = request.POST['uname']
    pasw = request.POST['pasw']'''
    my_date = date.today()
    uname = request.session.get('uname')
    def decimal_to_str(decimal_obj):
        return str(decimal_obj) if isinstance(decimal_obj, Decimal) else decimal_obj
    student = get_object_or_404(Student, Student_ID=uname)
    request.session['uname'] = student.Student_ID
    request.session['email'] = student.Email_ID
    request.session['pasw'] = student.Password
    request.session['name'] = student.Name
    request.session['dob'] = student.DOB.isoformat()
    request.session['address'] = student.Address
    request.session['fname'] = student.Fathers_Name
    request.session['mname'] = student.Mothers_Name
    request.session['aadhar'] = file_url(student.Aadhar_Card)
    request.session['sch12'] = student.School_Name12th
    request.session['brd12'] = student.Board_12th
    request.session['cer12'] = file_url(student.Certificate_12th)
    request.session['maths'] = decimal_to_str(student.Maths_Marks)
    request.session['physics'] = decimal_to_str(student.Physics_Marks)
    request.session['chemistry'] = decimal_to_str(student.Chemistry_Marks)
    request.session['cutoff'] = decimal_to_str(student.Cut_Off_Marks)
    request.session['sch10'] = student.School_Name10th
    request.session['brd10'] = student.Board_10th
    request.session['cer10'] = file_url(student.Certificate_10th)
    request.session['tc'] = file_url(student.TC)
    request.session['photo'] = file_url(student.Passport_Photo)
    request.session['year10'] = decimal_to_str(student.tenth_year)
    request.session['year12'] = decimal_to_str(student.twelfth_year)
    request.session['rank'] = student.Rank
    request.session['college'] = student.Allotted_College
    request.session['seat'] = student.Allotted_Course
    setv = Set.objects.first()
    '''
    data = {
        'registration': 'completed',
        'commonRankList': 'in-progress',
        'seatMatrix': 'not-started',
        'choiceFilling': 'not-started',
        'seatAllotment': 'not-started',
        'admission': 'not-started'
    }
    '''
    data = {
        'registration': 'not-started',
        'commonRankList': 'not-started',
        'seatMatrix': 'not-started',
        'choiceFilling': 'not-started',
        'seatAllotment': 'not-started',
        'admission': 'not-started'
    }
    if(setv.Allow_Register==1):
        data['registration']='in-progress'
    else:
        data['registration']='not-started'
    if(setv.Allow_CRL==1):
        data['registration']='completed'
        data['commonRankList']='completed'
    if(setv.Allow_SM==1):
        data['registration']='completed'
        data['seatMatrix']='completed'
    if(setv.Allow_CF==1):
        data['registration']='completed'
        data['seatMatrix']='completed'
        data['choiceFilling']='in-progress'
    if(setv.Show_Allotted==1):
        data['registration']='completed'
        data['choiceFilling']='completed'
        data['seatAllotment']='completed'
        data['admission']='completed'
    
    request.session['step_status'] = data
    # Journey track fill: reaches the node after the last completed stage (capped at the final node)
    order = ['registration', 'commonRankList', 'seatMatrix', 'choiceFilling', 'seatAllotment', 'admission']
    done = sum(1 for k in order if data[k] == 'completed')
    fill = 100 * min(done, 5) / 6
    sm = SeatMatrix.objects.aggregate(colleges=Count('College_ID', distinct=True), programmes=Count('id'), seats=Sum('Seats_Available'))
    my_choices = ChoiceListTable.objects.filter(Student_ID=student.Student_ID).order_by('Choice_Number')
    return render(request,'home.html',{'choice_total': my_choices.count(), 'choice_top': my_choices[:5], 'snapshot': sm, 'step_status': data, 'student': student, 'total': RankList.objects.count(), 'fill': round(fill, 1)})

@student_required
def user_profile(request):
    return render(request,'student_profile.html')

@student_required
def view_sm(request):
    setv = Set.objects.first()
    if(setv.Allow_SM == 0):
        return render(request,'deny_sm_stud.html')
    # Group the seat matrix by college, with a seat total for each
    colleges = {}
    for row in SeatMatrix.objects.order_by('College_Name', 'Program'):
        c = colleges.setdefault(row.College_ID, {'id': row.College_ID, 'name': row.College_Name, 'programs': [], 'seats': 0})
        c['programs'].append(row)
        c['seats'] += row.Seats_Available
    groups = sorted(colleges.values(), key=lambda c: c['name'])
    summary = {
        'colleges': len(groups),
        'programmes': sum(len(c['programs']) for c in groups),
        'seats': sum(c['seats'] for c in groups),
        'max_seats': max((r.Seats_Available for c in groups for r in c['programs']), default=0),
    }
    return render(request,'view_seat_matric_stud.html',{'groups': groups, 'summary': summary})

@student_required
def view_crl(request):
    setv = Set.objects.first()
    if(setv.Allow_CRL==0):
        return render(request,'ranklist_deny.html')
    else:
        all_records = list(RankList.objects.order_by('Rank'))
        cuts = {'cut_high': all_records[0].Cut_Off_Marks, 'cut_low': all_records[-1].Cut_Off_Marks} if all_records else {}
        return render(request,'ranklist_view.html',{'students':all_records, **cuts})

@student_required
def choice(request):
    sid = request.session.get('uname')
    student = get_object_or_404(Student, Student_ID=sid)
    setv = Set.objects.first()
    my_choices = ChoiceListTable.objects.filter(Student_ID=sid).order_by('Choice_Number')

    # Choices are final once submitted
    if my_choices.exists():
        return render(request, 'choice_show.html', {'choices': my_choices})
    if setv.Allow_CF != 1:
        return render(request, 'deny_cf.html')

    # Every valid (college, programme) pair, with the college name taken from the seat matrix
    seats = {(r.College_ID, r.Program): r for r in SeatMatrix.objects.all()}

    if request.method == 'POST':
        # The form posts college_id_N / program_N for each choice, in the order chosen
        numbers = sorted(int(k.rsplit('_', 1)[1]) for k in request.POST if k.startswith('college_id_') and k.rsplit('_', 1)[1].isdigit())
        picked, seen = [], set()
        for n in numbers:
            cid, program = request.POST.get(f'college_id_{n}', ''), request.POST.get(f'program_{n}', '')
            row = seats.get((int(cid), program)) if cid.isdigit() else None
            if row is not None and (row.College_ID, row.Program) not in seen:
                seen.add((row.College_ID, row.Program))
                picked.append(row)
        if picked:
            for cn, row in enumerate(picked, start=1):
                ChoiceListTable.objects.create(Student_Rank=student.Rank or 0, Student_ID=int(sid), College=row.College_Name,
                                               Program=row.Program, Choice_Number=cn, College_ID=row.College_ID)
            return render(request, 'choice_show.html', {'choices': ChoiceListTable.objects.filter(Student_ID=sid).order_by('Choice_Number')})

    # Seat matrix as {college_id: {name, programs: [{name, seats}]}} for the form's dropdowns
    matrix = {}
    for row in sorted(seats.values(), key=lambda r: (r.College_Name, r.Program)):
        c = matrix.setdefault(str(row.College_ID), {'name': row.College_Name, 'programs': []})
        c['programs'].append({'name': row.Program, 'seats': row.Seats_Available})
    return render(request, 'choice_fill.html', {'matrix': matrix, 'student': student, 'error': request.method == 'POST'})

def get_college_name(request):
    college_id = request.GET.get('college_id')
    college = Institute.objects.get(College_ID=college_id)
    return JsonResponse({'college_name': college.College_Name})

def get_programs(request):
    college_id = request.GET.get('college_id')
    programs = SeatMatrix.objects.filter(College_ID=college_id)
    program_list = list(programs.values('College_ID', 'Program'))
    print(program_list)
    return JsonResponse({'programs': program_list})

@student_required
def logout_stud(request):
    uname = request.session.get('uname')
    print(uname)
    student = Student.objects.filter(Student_ID=uname).first()
    student.Log_Stat=0
    student.save()
    request.session.flush()
    auth_logout(request)
    return render(request,'logout.html')

# Allot_Stat values: 1 = no response yet, 2 = accept and freeze, 3 = accept and move upward,
# -1 = decline, -2 = decline and move upward
RESPONSE_CODES = {'accept': 2, 'accept_upward': 3, 'decline': -1, 'decline_upward': -2}
NO_SEAT_TEXT = {'Not Allotted': 'none', 'Declined Allotment': 'declined', 'Lost Allotment': 'lost', 'TBD': 'none'}

@student_required
def view_allotment_stud(request):
    setv = Set.objects.first()
    if setv.Show_Allotted != 1:
        return render(request, 'deny_allotment.html')
    stud = get_object_or_404(Student, Student_ID=request.session.get('uname'))
    outcome = NO_SEAT_TEXT.get(stud.Allotted_College, 'seat')
    final = setv.ReAllot == 1
    current = {v: k for k, v in RESPONSE_CODES.items()}.get(stud.Allot_Stat, '')
    return render(request, 'show_allotment.html', {
        'stud': stud, 'outcome': outcome, 'final': final,
        'can_respond': outcome == 'seat' and not final,
        'current': current,
    })

@require_POST
@student_required
def update_allotment(request):
    setv = Set.objects.first()
    stud = get_object_or_404(Student, Student_ID=request.session.get('uname'))
    code = RESPONSE_CODES.get(request.POST.get('action', ''))
    # Responses are only accepted while round 1 is open, and only for a student who holds a seat
    if setv.Show_Allotted == 1 and setv.ReAllot == 0 and stud.Course_ID > 0 and code is not None:
        stud.Allot_Stat = code
        stud.save(update_fields=['Allot_Stat'])
        messages.success(request, 'Your response has been saved. You can change it until round 2 is published.')
    else:
        messages.error(request, 'Your response could not be saved.')
    return redirect('view_allotment_stud')

@student_required
def view_manual(request):
    imgs = image.objects.filter(flag=0)
    print(imgs)
    return render(request,'stud_manual.html',{'images':imgs})

def inr(amount):
    # 1234567 -> '12,34,567' (Indian digit grouping)
    digits = str(int(amount))
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ','.join(parts + [tail])

@student_required
def college_list(request):
    totals = {r['College_ID']: r for r in SeatMatrix.objects.values('College_ID').annotate(programmes=Count('id'), seats=Sum('Seats_Available'))}
    colleges = []
    for c in Institute.objects.order_by('College_Name'):
        t = totals.get(c.College_ID, {})
        colleges.append({'obj': c, 'tuition': inr(c.Tution_Fee), 'programmes': t.get('programmes', 0), 'seats': t.get('seats') or 0})
    return render(request, 'college_list.html', {'colleges': colleges})

@student_required
def college_detail(request, college_id):
    college = get_object_or_404(Institute, pk=college_id)
    seat_matrix = SeatMatrix.objects.filter(College_ID=college_id).order_by('Program')
    fees = {k: inr(getattr(college, f)) for k, f in [('tuition', 'Tution_Fee'), ('hostel_min', 'Hostel_Fee_min'), ('hostel_max', 'Hostel_Fee_max'), ('bus', 'Bus_Fee')]}
    return render(request, 'college_detail.html', {'college': college, 'fees': fees, 'seat_matrix': seat_matrix,
                                                   'seat_total': sum(r.Seats_Available for r in seat_matrix),
                                                   'max_seats': max((r.Seats_Available for r in seat_matrix), default=0)})

NO_SEAT = ('Not Allotted', 'Declined Allotment', 'Lost Allotment', 'TBD')

@student_required
def prev_allotment(request):
    # Earlier counselling results, one block per year (newest first)
    by_year = {}
    for r in Previous.objects.exclude(Rank=0).order_by('Year', 'Rank'):
        by_year.setdefault(r.Year, []).append(r)
    years = []
    for year in sorted(by_year, reverse=True):
        rows = by_year[year]
        seated = [r for r in rows if r.College not in NO_SEAT]
        # Closing rank and cut-off for each college and programme: the last student who got a seat there
        closing = {}
        for r in seated:
            c = closing.setdefault(r.College, {}).setdefault(r.Course, {'course': r.Course, 'count': 0, 'rank': 0, 'cutoff': r.CutOff})
            c['count'] += 1
            if r.Rank >= c['rank']:
                c['rank'], c['cutoff'] = r.Rank, r.CutOff
        colleges = [{'name': name, 'seats': sum(p['count'] for p in progs.values()),
                     'programs': sorted(progs.values(), key=lambda p: p['rank'])}
                    for name, progs in closing.items()]
        colleges.sort(key=lambda c: min(p['rank'] for p in c['programs']))
        years.append({'year': year, 'total': len(rows), 'seated': len(seated), 'cutoff_high': rows[0].CutOff,
                      'cutoff_low': seated[-1].CutOff if seated else None, 'colleges': colleges, 'rows': rows})
    return render(request, 'prev_allotment_stud.html', {'years': years})

@student_required
def curr_allotment(request):
    setv = Set.objects.first()
    if(setv.Show_Allotted==1):
        stud = Student.objects.exclude(Rank=0).order_by('Rank')
        return render(request, 'curr_allotment_stud.html',{'students':stud})
    else:
        return render(request, 'deny_allotment.html')



