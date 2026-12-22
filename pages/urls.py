from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView
from . import registration, views

urlpatterns = [
    path('',views.index,name="index"),
    path('home/',include("account.urls")),
    path('institute_home/',include("institute.urls")),
    path('login/',views.login,name='login'),
    path('register/',registration.step_email,name='register_email'),
    path('register/verify/',registration.step_verify,name='register_verify'),
    path('register/resend/',registration.resend,name='register_resend'),
    path('register/about-you/',registration.step_personal,name='register_personal'),
    path('register/school/',registration.step_school,name='register_school'),
    path('register/documents/',registration.step_documents,name='register_documents'),
    path('register/review/',registration.step_review,name='register_review'),
    path('register/done/',registration.step_done,name='register_done'),
    path('register/restart/',registration.restart,name='register_restart'),
    path('emailenter/',RedirectView.as_view(pattern_name='register_email',permanent=True),name='emailenter'),  # old URL
    path('pass_enter/',views.pass_enter, name="pass_enter"),
    path('pass_enter/reset_password/',views.reset_password,name="reset_password"),
    path('institute_register/',views.institute_register,name='institute_register'),
    path('download_manual/',views.download_manual,name='download_manual')
    #path('pass_enter/pass_enter/',views.pass_enter,name="pass_enter")
]
