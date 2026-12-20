from django.contrib import admin
from django.urls import path, include
from . import views

urlpatterns = [
    path('',views.index,name="index"),
    path('home/',include("account.urls")),
    path('institute_home/',include("institute.urls")),
    path('emailenter/',views.emailenter,name="emailenter"),
    path('login/',views.login,name='login'),
    path('emailenter/email_verify/',views.email_verify,name="email_verify"),
    path('emailenter/email_verify/verify_otp/',views.verify_otp,name="verify_otp"),
    path('emailenter/email_verify/verify_otp/register/',views.register_db,name="register_db"),
    path('pass_enter/',views.pass_enter, name="pass_enter"),
    path('pass_enter/reset_password/',views.reset_password,name="reset_password"),
    path('institute_register/',views.institute_register,name='institute_register'),
    path('download_manual/',views.download_manual,name='download_manual')
    #path('pass_enter/pass_enter/',views.pass_enter,name="pass_enter")
]
