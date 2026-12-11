"""Email notifications via AWS SES."""

import logging
import os
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)


def get_ses_client():
    return boto3.client(
        'ses',
        region_name=os.getenv('AWS_REGION', 'us-east-1'),
        aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
        aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY'),
    )


def send_email(to, subject, html_body, plain_body=None, attachments=None):
    """Send an email via SES. Returns True on success.

    attachments: optional list of (filename, bytes, mimetype) tuples.
    """
    sender_name = os.getenv('SES_SENDER_NAME', 'Granite State CPR Challenge')
    sender_email = os.getenv('SES_SENDER_EMAIL', 'info@cprchallengenh.com')

    body = MIMEMultipart('alternative')
    if plain_body:
        body.attach(MIMEText(plain_body, 'plain'))
    body.attach(MIMEText(html_body, 'html'))

    if attachments:
        msg = MIMEMultipart('mixed')
        msg.attach(body)
        for filename, content, mimetype in attachments:
            subtype = (mimetype or 'application/octet-stream').split('/', 1)[-1]
            part = MIMEApplication(content, _subtype=subtype)
            part.add_header('Content-Disposition', 'attachment', filename=filename)
            msg.attach(part)
    else:
        msg = body

    msg['Subject'] = subject
    msg['From'] = f'{sender_name} <{sender_email}>'
    msg['To'] = to
    msg['Reply-To'] = sender_email
    msg['List-Unsubscribe'] = f'<mailto:{sender_email}?subject=unsubscribe>'
    msg['List-Unsubscribe-Post'] = 'List-Unsubscribe=One-Click'

    try:
        client = get_ses_client()
        client.send_raw_email(
            Source=f'{sender_name} <{sender_email}>',
            Destinations=[to],
            RawMessage={'Data': msg.as_string()},
        )
        return True
    except ClientError as e:
        logger.error("SES error sending to %s: %s", to, e)
        return False


def _email_wrapper(html):
    """Wrap HTML content in a styled email template."""
    return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>
<body style="margin:0;padding:0;background:#f4f4f5;font-family:Arial,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#f4f4f5;padding:20px;">
<tr><td align="center">
<table width="600" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:8px;overflow:hidden;">
<tr><td style="background:#1e3a5f;padding:24px;text-align:center;">
<h1 style="color:#ffffff;margin:0;font-size:22px;">Granite State CPR Challenge</h1>
<p style="color:#d4a843;margin:4px 0 0;font-size:14px;">EMS Week 2026 &middot; May 17&ndash;23</p>
</td></tr>
<tr><td style="padding:32px 24px;">{html}</td></tr>
<tr><td style="background:#f8fafc;padding:16px 24px;text-align:center;font-size:12px;color:#64748b;">
Granite State CPR Challenge 2026<br>
A bipartisan initiative of the New Hampshire Executive Council
</td></tr>
</table>
</td></tr></table>
</body></html>"""


def send_rsvp_confirmation(rsvp, training):
    """Send RSVP confirmation to attendee."""
    app_url = os.getenv('APP_URL', 'https://cprchallengenh.com')
    html = _email_wrapper(f"""
<h2 style="color:#1e3a5f;margin-top:0;">You're Registered!</h2>
<p>Hi {rsvp.name},</p>
<p>You're signed up for a free Hands-Only CPR training session. Here are the details:</p>
<table style="width:100%;border-collapse:collapse;margin:16px 0;">
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Date</td>
<td style="padding:8px;">{training.date.strftime('%A, %B %d, %Y')}</td></tr>
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Time</td>
<td style="padding:8px;">{training.start_time or 'TBD'}{(' - ' + training.end_time) if training.end_time else ''}</td></tr>
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Location</td>
<td style="padding:8px;">{training.location_name}<br>{training.address or ''}, {training.city or ''}</td></tr>
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Host</td>
<td style="padding:8px;">{training.organization or training.host_name}</td></tr>
</table>
<p><strong>What to expect:</strong> A quick 15-20 minute session where you'll learn the two steps of Hands-Only CPR: (1) Call 911, and (2) Push hard and fast in the center of the chest. No prior experience needed.</p>
<p>After attending, you'll receive a certificate of participation.</p>
<p style="text-align:center;margin-top:24px;">
<a href="{app_url}/trainings" style="display:inline-block;padding:12px 24px;background:#d4a843;color:#ffffff;text-decoration:none;border-radius:6px;font-weight:bold;">View All Trainings</a>
</p>
""")
    return send_email(rsvp.email, 'Your CPR Training is Confirmed!', html)


def send_rsvp_notification_to_host(rsvp, training):
    """Notify host that someone RSVPed."""
    html = _email_wrapper(f"""
<h2 style="color:#1e3a5f;margin-top:0;">New RSVP!</h2>
<p>Hi {training.host_name},</p>
<p>Someone has signed up for your CPR training on {training.date.strftime('%B %d')}:</p>
<ul>
<li><strong>Name:</strong> {rsvp.name}</li>
<li><strong>Email:</strong> {rsvp.email}</li>
{f'<li><strong>Phone:</strong> {rsvp.phone}</li>' if rsvp.phone else ''}
</ul>
<p>You now have <strong>{training.rsvps.count()}</strong> of {training.capacity} spots filled.</p>
""")
    return send_email(training.host_email, f'New RSVP for your CPR training - {rsvp.name}', html)


def send_host_application_received(training):
    """Confirm to host that their application was received."""
    html = _email_wrapper(f"""
<h2 style="color:#1e3a5f;margin-top:0;">Application Received</h2>
<p>Hi {training.host_name},</p>
<p>Thank you for applying to host a free Hands-Only CPR training through the Granite State CPR Challenge! We've received your application and will review it shortly.</p>
<table style="width:100%;border-collapse:collapse;margin:16px 0;">
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Location</td>
<td style="padding:8px;">{training.location_name}</td></tr>
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Date</td>
<td style="padding:8px;">{training.date.strftime('%A, %B %d, %Y')}</td></tr>
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">City</td>
<td style="padding:8px;">{training.city or 'Not specified'}</td></tr>
</table>
<p>You'll receive another email once your training has been approved and is listed on the website.</p>
<p style="color:#64748b;font-size:13px;">If you have any questions, reply to this email.</p>
""")
    return send_email(training.host_email, 'CPR Training Application Received', html)


def send_training_approved(training):
    """Notify host their training was approved. Includes host portal link."""
    app_url = os.getenv('APP_URL', 'https://cprchallengenh.com')
    html = _email_wrapper(f"""
<h2 style="color:#1e3a5f;margin-top:0;">Your Training is Approved!</h2>
<p>Hi {training.host_name},</p>
<p>Great news! Your CPR training has been approved and is now listed on the Granite State CPR Challenge website.</p>
<table style="width:100%;border-collapse:collapse;margin:16px 0;">
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Date</td>
<td style="padding:8px;">{training.date.strftime('%A, %B %d, %Y')}</td></tr>
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Location</td>
<td style="padding:8px;">{training.location_name}</td></tr>
</table>
<p><strong>On the day of your training</strong>, use the check-in page to tap each person in as they arrive — you can also add walk-ins. When you're done, tap "End Training" to finalize attendance and automatically issue certificates.</p>
<p style="text-align:center;margin-top:24px;">
<a href="{app_url}/host/checkin/{training.host_token}" style="display:inline-block;padding:12px 24px;background:#1e3a5f;color:#ffffff;text-decoration:none;border-radius:6px;font-weight:bold;">Open Check-In Page</a>
</p>
<p>If you'd rather report the total afterward instead of using check-in:</p>
<p style="text-align:center;">
<a href="{app_url}/host/report/{training.host_token}" style="display:inline-block;padding:10px 20px;background:#d4a843;color:#1e3a5f;text-decoration:none;border-radius:6px;font-weight:bold;font-size:14px;">Report Attendance (After Event)</a>
</p>
<p style="color:#64748b;font-size:13px;">Keep these links private — they're your unique portal for managing your training event.</p>
""")
    return send_email(training.host_email, 'Your CPR Training Has Been Approved!', html)


def send_admin_new_host_application(training):
    """Notify admin that a new host training application was submitted."""
    admin_email = os.getenv('ADMIN_EMAIL', '')
    if not admin_email:
        logger.warning("ADMIN_EMAIL not set, skipping admin notification")
        return
    app_url = os.getenv('APP_URL', 'https://cprchallengenh.com')
    html = _email_wrapper(f"""
<h2 style="color:#1e3a5f;margin-top:0;">New Host Application</h2>
<p>A new training application has been submitted and needs review.</p>
<table style="width:100%;border-collapse:collapse;margin:16px 0;">
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Host</td>
<td style="padding:8px;">{training.host_name}</td></tr>
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Email</td>
<td style="padding:8px;">{training.host_email}</td></tr>
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Organization</td>
<td style="padding:8px;">{training.organization or 'N/A'}</td></tr>
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Location</td>
<td style="padding:8px;">{training.location_name}, {training.city or ''}</td></tr>
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Date</td>
<td style="padding:8px;">{training.date.strftime('%A, %B %d, %Y')}</td></tr>
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">District</td>
<td style="padding:8px;">{training.district}</td></tr>
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Capacity</td>
<td style="padding:8px;">{training.capacity}</td></tr>
</table>
<p style="text-align:center;margin-top:24px;">
<a href="{app_url}/admin/trainings" style="display:inline-block;padding:12px 24px;background:#1e3a5f;color:#ffffff;text-decoration:none;border-radius:6px;font-weight:bold;">Review in Admin</a>
</p>
""")
    send_email(admin_email, f'New CPR Training Application — {training.host_name}', html)


def send_subscriber_training_notification(subscriber_email, training):
    """Notify a subscriber that a new training is available in their district."""
    app_url = os.getenv('APP_URL', 'https://cprchallengenh.com')
    html = _email_wrapper(f"""
<h2 style="color:#1e3a5f;margin-top:0;">New CPR Training Near You!</h2>
<p>A free Hands-Only CPR training has been scheduled in your area during EMS Week 2026.</p>
<table style="width:100%;border-collapse:collapse;margin:16px 0;">
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Date</td>
<td style="padding:8px;">{training.date.strftime('%A, %B %d, %Y')}</td></tr>
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Time</td>
<td style="padding:8px;">{training.start_time or 'TBD'}{(' - ' + training.end_time) if training.end_time else ''}</td></tr>
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Location</td>
<td style="padding:8px;">{training.location_name}<br>{training.address or ''}, {training.city or ''}</td></tr>
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Hosted by</td>
<td style="padding:8px;">{training.organization or training.host_name}</td></tr>
</table>
<p>Spots are limited — sign up now to reserve your place!</p>
<p style="text-align:center;margin-top:24px;">
<a href="{app_url}/rsvp/{training.id}" style="display:inline-block;padding:12px 24px;background:#d4a843;color:#ffffff;text-decoration:none;border-radius:6px;font-weight:bold;">RSVP Now</a>
</p>
<p style="color:#64748b;font-size:13px;">You're receiving this because you signed up for CPR training notifications at cprchallengenh.com.</p>
""")
    return send_email(subscriber_email, f'New CPR Training in {training.city} — {training.date.strftime("%B %d")}', html)


def send_training_cancelled_to_rsvp(rsvp, training):
    """Notify an attendee that a training they RSVPed for has been cancelled."""
    app_url = os.getenv('APP_URL', 'https://cprchallengenh.com')
    html = _email_wrapper(f"""
<h2 style="color:#1e3a5f;margin-top:0;">Training Cancelled</h2>
<p>Hi {rsvp.name},</p>
<p>We're sorry to let you know that the CPR training you signed up for has been cancelled.</p>
<table style="width:100%;border-collapse:collapse;margin:16px 0;">
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Date</td>
<td style="padding:8px;">{training.date.strftime('%A, %B %d, %Y')}</td></tr>
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Location</td>
<td style="padding:8px;">{training.location_name}, {training.city or ''}</td></tr>
</table>
<p>Please check the website for other available trainings in your area.</p>
<p style="text-align:center;margin-top:24px;">
<a href="{app_url}/trainings" style="display:inline-block;padding:12px 24px;background:#d4a843;color:#ffffff;text-decoration:none;border-radius:6px;font-weight:bold;">Find Another Training</a>
</p>
""")
    return send_email(rsvp.email, 'CPR Training Cancelled', html)


def send_host_post_event_reminder(training):
    """Remind host to submit attendance count after their event."""
    app_url = os.getenv('APP_URL', 'https://cprchallengenh.com')
    if not training.host_token:
        return
    html = _email_wrapper(f"""
<h2 style="color:#1e3a5f;margin-top:0;">How Did It Go?</h2>
<p>Hi {training.host_name},</p>
<p>Your CPR training at <strong>{training.location_name}</strong> was scheduled for yesterday. Thank you for hosting!</p>
<p>Please take a moment to report how many people attended. This helps us track the CPR Challenge progress and issue certificates to participants.</p>
<p style="text-align:center;margin-top:24px;">
<a href="{app_url}/host/report/{training.host_token}" style="display:inline-block;padding:12px 24px;background:#d4a843;color:#ffffff;text-decoration:none;border-radius:6px;font-weight:bold;">Report Attendance</a>
</p>
<p style="color:#64748b;font-size:13px;">If you already submitted your report, you can ignore this email. Thank you!</p>
""")
    send_email(training.host_email, 'How did your CPR training go? Please report attendance', html)


def send_rsvp_reminder(rsvp, training):
    """Send a 24-hour reminder to an attendee before their training."""
    app_url = os.getenv('APP_URL', 'https://cprchallengenh.com')
    date_str = training.date.strftime('%A, %B %-d, %Y')
    time_str = training.start_time or 'TBD'
    if training.end_time:
        time_str = f'{time_str} – {training.end_time}'
    addr = ', '.join(p for p in [training.address, training.city] if p)
    html = _email_wrapper(f"""
<h2 style="color:#1e3a5f;margin-top:0;">Reminder: your CPR training is tomorrow</h2>
<p>Hi {rsvp.name},</p>
<p>This is a quick reminder that you're signed up for a free Hands-Only CPR training tomorrow. Here are the details:</p>
<table style="width:100%;border-collapse:collapse;margin:16px 0;">
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;width:30%;">Date</td><td style="padding:8px;">{date_str}</td></tr>
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Time</td><td style="padding:8px;">{time_str}</td></tr>
<tr><td style="padding:8px;font-weight:bold;color:#1e3a5f;">Location</td><td style="padding:8px;"><strong>{training.location_name}</strong><br>{addr}</td></tr>
</table>
<p><strong>What to expect:</strong> About 15 minutes total. You'll learn the two steps of Hands-Only CPR: (1) Call 911, and (2) Push hard and fast in the center of the chest. No prior experience needed.</p>
<p>After attending, you'll receive a certificate of participation by email along with quick-reference PDFs on CPR and AED use.</p>
<p>If you can no longer attend, please reply to this email so we can free up your spot.</p>
<p>See you tomorrow!</p>
<p>&mdash; Granite State CPR Challenge</p>
""")
    return send_email(rsvp.email, f'Reminder: your CPR training is tomorrow at {training.location_name}', html)


def _certificate_attachment(rsvp, certificate):
    """Build a lightweight PDF certificate attachment tuple for an attendee."""
    from certificates import generate_certificate, EMAIL_BG
    pdf = generate_certificate(
        name=rsvp.name,
        date_str=rsvp.training.date.strftime('%B %d, %Y'),
        location=rsvp.training.location_name,
        certificate_number=certificate.certificate_number,
        bg_path=EMAIL_BG,
    )
    filename = f'CPR_Certificate_{certificate.certificate_number}.pdf'
    return (filename, pdf.read(), 'application/pdf')


def send_certificate_ready(rsvp, certificate):
    """Notify attendee their certificate is available, with the PDF attached.

    The PDF is attached directly (not just linked) so attendees behind
    workplace firewalls that block the website can still get their certificate.
    """
    app_url = os.getenv('APP_URL', 'https://cprchallengenh.com')
    html = _email_wrapper(f"""
<h2 style="color:#1e3a5f;margin-top:0;">Your Certificate is Ready!</h2>
<p>Hi {rsvp.name},</p>
<p>Thank you for participating in the Granite State CPR Challenge! <strong>Your certificate of participation is attached to this email as a PDF</strong> &mdash; you can open, print, or save it directly.</p>
<p><strong>Certificate #:</strong> {certificate.certificate_number}</p>
<p>If you'd prefer to download it from the web instead, use the button below:</p>
<p style="text-align:center;margin-top:24px;">
<a href="{app_url}/certificate/{certificate.certificate_number}" style="display:inline-block;padding:12px 24px;background:#d4a843;color:#ffffff;text-decoration:none;border-radius:6px;font-weight:bold;">Download Certificate</a>
</p>
<h3 style="color:#1e3a5f;margin-top:32px;">Take these with you</h3>
<p>Two quick-reference PDFs to share with family, neighbors, or keep on hand:</p>
<ul>
<li><a href="{app_url}/static/flyers/cpr-flyer.pdf" style="color:#1e3a5f;"><strong>Hands-Only CPR Quick-Reference</strong></a> &mdash; the two steps you just practiced, in one page you can post on the fridge or share at work</li>
<li><a href="{app_url}/static/flyers/aed-flyer.pdf" style="color:#1e3a5f;"><strong>AED Quick-Reference</strong></a> &mdash; how to use an AED, plus how to register one in New Hampshire</li>
</ul>
<p>If you'd like to help your community get even safer, check whether your workplace, gym, school, or church has a registered AED. In NH, AEDs can be registered at <a href="https://aed.new" style="color:#1e3a5f;">aed.new</a> in about two minutes.</p>
<h3 style="color:#1e3a5f;margin-top:32px;">Ready for full CPR certification?</h3>
<p>Hands-Only CPR is awareness training. For a full certification (with rescue breaths, AED hands-on practice, infant/child CPR, and two-rescuer techniques), here are independent providers to consider:</p>
<ul>
<li><a href="https://www.redcross.org/take-a-class" style="color:#1e3a5f;"><strong>American Red Cross</strong></a> &mdash; in-person and online certification courses</li>
<li><a href="https://cpr.heart.org/en/course-catalog-search" style="color:#1e3a5f;"><strong>American Heart Association</strong></a> &mdash; BLS, Heartsaver, ACLS</li>
<li><a href="https://www.nhcpr.com" style="color:#1e3a5f;"><strong>NH CPR</strong></a> &mdash; five NH training locations offering CPR and First Aid certification</li>
<li>Your local fire department or EMS service &mdash; many offer community CPR classes</li>
</ul>
<p style="color:#64748b;font-size:13px;">Note: This certificate recognizes your participation in Hands-Only CPR awareness training. It is not an official CPR certification. The Granite State CPR Challenge is an initiative of the New Hampshire Executive Council and is not affiliated with NH CPR, LLC or any private CPR training company.</p>
""")
    try:
        attachments = [_certificate_attachment(rsvp, certificate)]
    except Exception as e:  # never block the email if PDF generation hiccups
        logger.error("Cert PDF attach failed for %s: %s", certificate.certificate_number, e)
        attachments = None
    return send_email(rsvp.email, 'Your CPR Challenge Certificate is Ready!', html, attachments=attachments)


def send_certificate_bundle(to_email, to_name, rsvps_with_certs, org_label=None):
    """Email one recipient a single PDF containing many attendees' certificates.

    Used when a host/coordinator needs printable copies for a group whose
    workplace firewall blocks the download links. rsvps_with_certs is a list of
    (rsvp, certificate) tuples; all certs are merged into one multi-page PDF.
    """
    from certificates import generate_certificate_bundle
    items = [{
        'name': rsvp.name,
        'date_str': rsvp.training.date.strftime('%B %d, %Y'),
        'location': rsvp.training.location_name,
        'certificate_number': cert.certificate_number,
    } for rsvp, cert in rsvps_with_certs]
    pdf = generate_certificate_bundle(items)
    count = len(items)
    label = f' for {org_label}' if org_label else ''
    html = _email_wrapper(f"""
<h2 style="color:#1e3a5f;margin-top:0;">Certificates{label}</h2>
<p>Hi {to_name},</p>
<p>Attached is a single PDF containing <strong>{count} participation certificate{'s' if count != 1 else ''}</strong> for your group's Hands-Only CPR training during the Granite State CPR Challenge. Each certificate is on its own page, ready to print and hand out.</p>
<p>We're sending these as an attachment because some workplace networks block the certificate download links. If anyone would still like their own copy by email, just let us know.</p>
<p style="color:#64748b;font-size:13px;">Thank you for everything you did to make these trainings happen.</p>
<p style="color:#64748b;font-size:13px;">Note: These certificates recognize participation in Hands-Only CPR awareness training. They are not official CPR certifications.</p>
""")
    filename = f'CPR_Certificates_{count}.pdf'
    attachments = [(filename, pdf.read(), 'application/pdf')]
    return send_email(to_email, f'CPR Challenge Certificates{label} ({count})', html, attachments=attachments)
