import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from django.conf import settings


def send_email(receiver, subject, body):
    # Without SMTP credentials (demo mode) the email is printed to the server log instead
    if settings.DEMO_MODE:
        print(f'[DEMO MODE] Email to {receiver}: {subject}\n{body}', flush=True)
        return
    message = MIMEMultipart()
    message['From'] = settings.EMAIL_HOST_USER
    message['To'] = receiver
    message['Subject'] = subject
    message.attach(MIMEText(body, 'plain'))
    server = smtplib.SMTP('smtp.gmail.com', 587)
    try:
        server.starttls()  # TLS before the password is sent
        server.login(settings.EMAIL_HOST_USER, settings.EMAIL_HOST_PASSWORD)
        server.sendmail(settings.EMAIL_HOST_USER, receiver, message.as_string())
    finally:
        server.quit()
