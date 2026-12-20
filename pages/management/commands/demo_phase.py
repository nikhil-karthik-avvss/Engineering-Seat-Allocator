"""Move the counselling process to a given phase by flipping the flags on the Set row.

This does what the admin would do by hand in Django admin (/admin/pages/set/).
Moving forward steps through every intermediate phase so each signal fires in order.
"""
import random

from django.core.management.base import BaseCommand, CommandError

from pages.models import Set, Student

OFF = dict(Allow_Register=0, Allow_Create_CRL=0, Allow_CRL=0, Allow_SM=0, Allow_CF=0,
           Allot_Program=0, Show_Allotted=0, ReAllot=0)
PHASES = {
    'registration': dict(OFF, Allow_Register=1),
    'ranklist': dict(OFF, Allow_Create_CRL=1, Allow_CRL=1),
    'seatmatrix': dict(OFF, Allow_Create_CRL=1, Allow_CRL=1, Allow_SM=1),
    'choices': dict(OFF, Allow_Create_CRL=1, Allow_CRL=1, Allow_SM=1, Allow_CF=1),
    'allotment': dict(OFF, Allow_Create_CRL=1, Allow_CRL=1, Allow_SM=1, Allot_Program=1, Show_Allotted=1),
    'reallot': dict(OFF, Allow_Create_CRL=1, Allow_CRL=1, Allow_SM=1, Allot_Program=1, Show_Allotted=1, ReAllot=1),
}
ORDER = list(PHASES)
DESCRIPTIONS = {
    'registration': 'Registration open',
    'ranklist': 'Registration closed, common rank list published',
    'seatmatrix': 'Seat matrix published',
    'choices': 'Choice filling open',
    'allotment': 'Round 1 allotment published; students can accept / decline / opt for upward movement',
    'reallot': 'Round 2 (upward movement) published',
}


def current_phase(setv):
    if setv.ReAllot == 1:
        return 'reallot'
    if setv.Allot_Program == 1:
        return 'allotment'
    if setv.Allow_CF == 1:
        return 'choices'
    if setv.Allow_SM == 1:
        return 'seatmatrix'
    if setv.Allow_CRL == 1:
        return 'ranklist'
    return 'registration'


def simulate_responses(presenter_id):
    """Students who haven't responded to round 1 get a plausible response (the presenter's own is kept)."""
    rng = random.Random(7)
    choices = [2] * 4 + [3] * 4 + [-1] * 1 + [-2] * 1  # accept, accept & upward, decline, decline & upward
    for stud in Student.objects.filter(Allot_Stat=1, Course_ID__gt=0).exclude(Student_ID=presenter_id):
        stud.Allot_Stat = rng.choice(choices)
        stud.save(update_fields=['Allot_Stat'])


class Command(BaseCommand):
    help = 'Move the counselling process to a phase: ' + ', '.join(ORDER)

    def add_arguments(self, parser):
        parser.add_argument('phase', nargs='?', help='Target phase (omit to show the current one)')

    def handle(self, *args, **opts):
        setv = Set.objects.first()
        if setv is None:
            raise CommandError('No Set row found - run "manage.py seed_demo" first.')
        now = current_phase(setv)
        target = opts['phase']
        if not target:
            self.stdout.write(f'Current phase: {now} - {DESCRIPTIONS[now]}')
            return
        if target == 'next':
            target = ORDER[min(ORDER.index(now) + 1, len(ORDER) - 1)]
        if target not in PHASES:
            raise CommandError(f'Unknown phase "{target}". Choose from: next, {", ".join(ORDER)}')

        steps = ORDER[ORDER.index(now) + 1:ORDER.index(target) + 1] or [target]
        presenter = Student.objects.order_by('Student_ID').first()
        for step in steps:
            if step == 'reallot':
                simulate_responses(presenter.Student_ID if presenter else None)
            for field, value in PHASES[step].items():
                setattr(setv, field, value)
            setv.save()  # signals in account/signals.py run the rank list / allotment rounds
            self.stdout.write(self.style.SUCCESS(f'-> {step}: {DESCRIPTIONS[step]}'))
