# signals.py
# The admin drives the counselling process by flipping flags on the single Set row.
# Each phase runs only when its flag is switched on (0 -> 1), so saving the Set row
# again for an unrelated change never re-runs an allotment.
from datetime import date
from django.db import transaction
from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver
from pages.models import Set, Student, RankList, ChoiceListTable, SeatMatrix, Previous

NOT_ALLOTTED = "Not Allotted"


def turned_on(instance, field):
    old = getattr(instance, '_old_flags', None)
    return getattr(instance, field) == 1 and (old is None or old.get(field) != 1)


@receiver(pre_save, sender=Set)
def remember_old_flags(sender, instance, **kwargs):
    old = Set.objects.filter(pk=instance.pk).values().first() if instance.pk else None
    instance._old_flags = old


def release_seat(stud):
    sm = SeatMatrix.objects.filter(pk=stud.Course_ID).first() if stud.Course_ID else None
    if sm:
        sm.Seats_Available += 1
        sm.save()
    stud.Course_ID = 0


@receiver(post_save, sender=Set)
def update_ranklist_on_flag(sender, instance, created, **kwargs):
    if not turned_on(instance, 'Allow_Create_CRL'):
        return
    with transaction.atomic():
        # Sort verified students: cut-off, then Maths, Physics, Chemistry, older first, name
        sorted_students = Student.objects.filter(Allow_Login=1).order_by('-Cut_Off_Marks', '-Maths_Marks', '-Physics_Marks', '-Chemistry_Marks', 'DOB', 'Name', 'Fathers_Name')

        RankList.objects.all().delete()
        Student.objects.update(Rank=0)

        for rank, student in enumerate(sorted_students, start=1):
            student.Rank = rank
            student.save(update_fields=['Rank'])
            RankList.objects.create(
                Rank=rank,
                ID=student.Student_ID,
                Name=student.Name,
                DOB=student.DOB,
                Fathers_Name=student.Fathers_Name,
                Maths_Marks=student.Maths_Marks,
                Physics_Marks=student.Physics_Marks,
                Chemistry_Marks=student.Chemistry_Marks,
                Cut_Off_Marks=student.Cut_Off_Marks,
            )


@receiver(post_save, sender=Set)
def allow_seat(sender, instance, created, **kwargs):
    # Round 1: in rank order, give each student their highest choice that still has a seat
    if not (turned_on(instance, 'Allot_Program') and instance.ReAllot == 0):
        return
    with transaction.atomic():
        # Undo any earlier run so the round is repeatable
        for stud in Student.objects.filter(Course_ID__gt=0):
            release_seat(stud)
            stud.save()
        Student.objects.update(Allotted_College='TBD', Allotted_Course='TBD', Choice_Number=0, Allot_Stat=1)

        for rank in RankList.objects.order_by('Rank'):
            stud = Student.objects.filter(Student_ID=rank.ID).first()
            if stud is None:
                continue
            allotted = False
            for choice in ChoiceListTable.objects.filter(Student_ID=rank.ID).order_by('Choice_Number'):
                sm = SeatMatrix.objects.filter(College_ID=choice.College_ID, Program=choice.Program).first()
                if sm and sm.Seats_Available > 0:
                    sm.Seats_Available -= 1
                    sm.save()
                    stud.Choice_Number = choice.Choice_Number
                    stud.Allotted_College = choice.College
                    stud.Allotted_Course = choice.Program
                    stud.Course_ID = sm.pk
                    allotted = True
                    break
            if not allotted:
                stud.Allotted_College = NOT_ALLOTTED
                stud.Allotted_Course = NOT_ALLOTTED
                stud.Course_ID = 0
                # Any choice counts as an upgrade in the next round
                stud.Choice_Number = SeatMatrix.objects.count() + 1
            stud.save()


@receiver(post_save, sender=Set)
def handle_reallot(sender, instance, created, **kwargs):
    # Round 2 (upward movement), based on each student's response to round 1:
    #   2 = accept & freeze, 3 = accept & upward, -1 = decline, -2 = decline & upward, 1 = no response
    if not turned_on(instance, 'ReAllot'):
        return
    with transaction.atomic():
        # Declined seats go back into the pool first
        for stud in Student.objects.filter(Allot_Stat__lt=0):
            release_seat(stud)
            stud.save()

        for rank in RankList.objects.order_by('Rank'):
            stud = Student.objects.filter(Student_ID=rank.ID).first()
            if stud is None:
                continue
            if stud.Allot_Stat == -1:
                stud.Allotted_College = "Declined Allotment"
                stud.Allotted_Course = "Declined Allotment"
                stud.save()
                continue
            if stud.Allot_Stat == 2:
                continue

            upgraded = False
            better_choices = ChoiceListTable.objects.filter(Student_ID=rank.ID, Choice_Number__lt=stud.Choice_Number).order_by('Choice_Number')
            for choice in better_choices:
                sm = SeatMatrix.objects.filter(College_ID=choice.College_ID, Program=choice.Program).first()
                if sm and sm.Seats_Available > 0:
                    release_seat(stud)  # give up the round-1 seat, if still held
                    sm.Seats_Available -= 1
                    sm.save()
                    stud.Choice_Number = choice.Choice_Number
                    stud.Allotted_College = choice.College
                    stud.Allotted_Course = choice.Program
                    stud.Course_ID = sm.pk
                    upgraded = True
                    break

            if not upgraded and stud.Allot_Stat == -2:
                stud.Allotted_College = "Lost Allotment"
                stud.Allotted_Course = "Lost Allotment"
            stud.save()

        # Archive this year's outcome for the "previous allotment" page (replacing any earlier archive of this year)
        year = date.today().year
        Previous.objects.filter(Year=year).delete()
        for stud in Student.objects.exclude(Rank=0):
            Previous.objects.create(Year=year, Rank=stud.Rank, CutOff=int(stud.Cut_Off_Marks or 0), College=stud.Allotted_College, Course=stud.Allotted_Course)
