import os
import re
from datetime import date

from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from PIL import Image

from .models import Student

NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'\-]{1,99}$")
MAX_UPLOAD = 5 * 1024 * 1024
ALLOWED_EXT = {'.jpg', '.jpeg', '.png'}


def squash(value):
    return ' '.join(value.split())


def person_name(value, label):
    value = squash(value)
    if not NAME_RE.match(value):
        raise ValidationError(f'Enter {label} using letters, spaces, dots, hyphens or apostrophes only.')
    return value


class EmailForm(forms.Form):
    email = forms.EmailField(label='Email address', max_length=254, widget=forms.EmailInput(attrs={'autocomplete': 'email', 'autofocus': True}), error_messages={'required': 'Enter your email address.', 'invalid': 'Enter a valid email address.'})

    def clean_email(self):
        return self.cleaned_data['email'].strip().lower()


class OtpForm(forms.Form):
    otp = forms.RegexField(r'^\d{6}$', label='6-digit code', widget=forms.TextInput(attrs={'inputmode': 'numeric', 'autocomplete': 'one-time-code', 'maxlength': 6, 'autofocus': True, 'placeholder': '000000'}), error_messages={'required': 'Enter the 6-digit code.', 'invalid': 'The code is 6 digits.'})

    def clean_otp(self):
        return self.cleaned_data['otp'].strip()


class PersonalForm(forms.Form):
    name = forms.CharField(label='Full name', max_length=100, widget=forms.TextInput(attrs={'autocomplete': 'name', 'autofocus': True}), error_messages={'required': 'Enter your full name.'})
    dob = forms.DateField(label='Date of birth', input_formats=['%Y-%m-%d'], widget=forms.DateInput(attrs={'type': 'date', 'autocomplete': 'bday'}, format='%Y-%m-%d'), error_messages={'required': 'Enter your date of birth.', 'invalid': 'Enter a valid date of birth.'})
    father_name = forms.CharField(label="Father's name", max_length=100, error_messages={'required': "Enter your father's name."})
    mother_name = forms.CharField(label="Mother's name", max_length=100, error_messages={'required': "Enter your mother's name."})
    address = forms.CharField(label='Address', max_length=500, widget=forms.Textarea(attrs={'rows': 3, 'autocomplete': 'street-address'}), error_messages={'required': 'Enter your address.'})

    def clean_name(self):
        return person_name(self.cleaned_data['name'], 'your name')

    def clean_father_name(self):
        return person_name(self.cleaned_data['father_name'], "your father's name")

    def clean_mother_name(self):
        return person_name(self.cleaned_data['mother_name'], "your mother's name")

    def clean_address(self):
        value = squash(self.cleaned_data['address'])
        if len(value) < 10:
            raise ValidationError('Enter your full address, including street and city.')
        return value

    def clean_dob(self):
        dob = self.cleaned_data['dob']
        today = date.today()
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        if age < 15 or age > 30:
            raise ValidationError('Check the year: applicants are between 15 and 30 years old.')
        return dob


class SchoolForm(forms.Form):
    twelfth_school = forms.CharField(label='School', max_length=100, error_messages={'required': 'Enter the name of your 12th standard school.'})
    twelfth_board = forms.ChoiceField(label='Board', choices=[('', 'Select a board')] + Student.BOARD_CHOICES_12TH, error_messages={'required': 'Select your 12th board.', 'invalid_choice': 'Select a board from the list.'})
    twelfth_year = forms.IntegerField(label='Year of passing', widget=forms.NumberInput(attrs={'inputmode': 'numeric', 'placeholder': 'For example 2025'}), error_messages={'required': 'Enter the year you passed 12th.', 'invalid': 'Enter the year as a number, for example 2025.'})
    tenth_school = forms.CharField(label='School', max_length=100, error_messages={'required': 'Enter the name of your 10th standard school.'})
    tenth_board = forms.ChoiceField(label='Board', choices=[('', 'Select a board')] + Student.BOARD_CHOICES_10TH, error_messages={'required': 'Select your 10th board.', 'invalid_choice': 'Select a board from the list.'})
    tenth_year = forms.IntegerField(label='Year of passing', widget=forms.NumberInput(attrs={'inputmode': 'numeric', 'placeholder': 'For example 2023'}), error_messages={'required': 'Enter the year you passed 10th.', 'invalid': 'Enter the year as a number, for example 2023.'})

    def clean_twelfth_school(self):
        return squash(self.cleaned_data['twelfth_school'])

    def clean_tenth_school(self):
        return squash(self.cleaned_data['tenth_school'])

    def clean(self):
        data = super().clean()
        this_year = date.today().year
        t12, t10 = data.get('twelfth_year'), data.get('tenth_year')
        if t12 is not None and not (this_year - 6 <= t12 <= this_year):
            self.add_error('twelfth_year', f'Enter a year between {this_year - 6} and {this_year}.')
        elif t12 is not None and t10 is not None and t10 >= t12:
            self.add_error('tenth_year', 'You passed 10th before 12th. Check the two years.')
        elif t10 is not None and t10 < this_year - 12:
            self.add_error('tenth_year', 'Check the year you passed 10th.')
        return data


def check_image(upload):
    ext = os.path.splitext(upload.name)[1].lower()
    if ext not in ALLOWED_EXT:
        raise ValidationError('Upload a JPG or PNG image.')
    if upload.size > MAX_UPLOAD:
        raise ValidationError('The file is larger than 5 MB. Upload a smaller image.')
    try:
        Image.open(upload).verify()
    except Exception:
        raise ValidationError('This file is not a readable image.')
    finally:
        upload.seek(0)
    return upload


class DocumentsForm(forms.Form):
    """Five uploads. A file already stored for this registration counts as provided, so a student fixing one
    document does not have to upload the other four again."""
    FIELDS = {
        'aadhar': 'your Aadhaar card',
        'certificate12': 'your 12th marksheet',
        'certificate10': 'your 10th certificate',
        'tc': 'your transfer certificate',
        'photo': 'a passport-size photo',
    }
    aadhar = forms.FileField(required=False, widget=forms.FileInput(attrs={'accept': 'image/png,image/jpeg'}))
    certificate12 = forms.FileField(required=False, widget=forms.FileInput(attrs={'accept': 'image/png,image/jpeg'}))
    certificate10 = forms.FileField(required=False, widget=forms.FileInput(attrs={'accept': 'image/png,image/jpeg'}))
    tc = forms.FileField(required=False, widget=forms.FileInput(attrs={'accept': 'image/png,image/jpeg'}))
    photo = forms.FileField(required=False, widget=forms.FileInput(attrs={'accept': 'image/png,image/jpeg'}))

    def __init__(self, *args, existing=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.existing = existing or {}

    def clean(self):
        data = super().clean()
        for key, label in self.FIELDS.items():
            upload = data.get(key)
            if upload:
                try:
                    check_image(upload)
                except ValidationError as err:
                    self.add_error(key, err)
            elif key not in self.existing and key not in self.errors:
                self.add_error(key, f'Upload {label}.')
        return data


class AccountForm(forms.Form):
    password = forms.CharField(label='Password', widget=forms.PasswordInput(render_value=False, attrs={'autocomplete': 'new-password'}), error_messages={'required': 'Choose a password.'})
    confirm = forms.CharField(label='Confirm password', widget=forms.PasswordInput(render_value=False, attrs={'autocomplete': 'new-password'}), error_messages={'required': 'Type the password again.'})
    agree = forms.BooleanField(label='The details above are correct and the documents are mine.', error_messages={'required': 'Confirm that the details are correct before you submit.'})

    def clean_password(self):
        password = self.cleaned_data['password']
        validate_password(password)  # Django's rules from settings: length, common passwords, all digits
        return password

    def clean(self):
        data = super().clean()
        if data.get('password') and data.get('confirm') and data['password'] != data['confirm']:
            self.add_error('confirm', 'The two passwords are different.')
        return data
