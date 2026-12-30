# Django SMS Sender

**IT 120 – Integrative Programming and Technologies · Group Assignment**
*Build a Django Application for Sending SMS*

A Django web application that lets a user type a recipient's phone number and a
message, validates the input, sends the message through an **SMS gateway API**
and shows clear success or error feedback. The gateway is configurable:
**TextBee** (free, used for this project because a Twilio free trial was not available to us
in the Philippines), **Semaphore** (Philippine SMS gateway) or **Twilio**. Every attempt is saved so the user
can review the history and check whether the provider has confirmed delivery.

---

## 1. Application objectives

| | |
|---|---|
| **Purpose** | Provide a simple, secure web page for sending SMS messages through an SMS gateway API (TextBee, Semaphore or Twilio). |
| **Users** | Students, teachers or small offices who need to send short announcements or notifications to authorized (verified) recipients. |
| **SMS functionality** | Compose a message, validate the number and text, submit it to the SMS gateway's REST API, show the result, keep a history, and track delivery status. |

## 2. Group members and responsibilities

This project was completed individually (one-member group, allowed by the "maximum of 3 members" rule).

| Member | Responsibility |
|---|---|
| **MA. FE PALEN** (201-01709) | All roles: Django project setup, views, URLs and application logic; user interface, forms, validation and feedback; Twilio integration, testing, documentation, GitHub repository and demonstration video. |

Work breakdown (the three suggested roles, all done by the same member):

* **Setup and logic** – `sms_project/settings.py`, `sms_app/views.py`, `sms_app/urls.py`, `sms_app/models.py`.
* **Interface and validation** – `sms_app/forms.py`, `sms_app/templates/`, `sms_app/static/`.
* **SMS integration, testing and documentation** – `sms_app/services.py`, `sms_app/tests.py`, `README.md`, demo video.

## 3. Main features

**Core features**

* **SMS composition form** – recipient phone number, message box and *Send SMS* button.
* **Sending through an SMS gateway** – the message is submitted to the provider's REST API. Three providers are supported and chosen with one setting (`SMS_BACKEND`): **TextBee** (`requests` + REST API), **Semaphore** (`requests` + REST API) and **Twilio** (official `twilio` library).
* **Input validation** – empty number, empty/whitespace-only message, invalid phone format and messages over 1,600 characters are rejected with clear messages. Local numbers such as `0917 123 4567` are converted automatically to E.164 (`+639171234567`).
* **Error handling** – missing credentials, wrong credentials, network problems, unverified trial recipients, invalid numbers and other provider errors are shown as friendly messages. Secrets and stack traces are never shown.
* **Honest status reporting** – a successful API call is reported as *"Submitted to the SMS provider"*, not *"Delivered"*. The app only says *Delivered* when Twilio confirms it.

**Additional features**

* **Character and segment counter** – live count of characters, SMS segments (160/153 GSM-7, 70/67 Unicode) and encoding.
* **Live message preview** – a chat-bubble preview of the message and recipient.
* **Message history dashboard** – totals for attempts, submitted, delivery-confirmed and failed messages, with filters.
* **Message status tracking** – *Refresh status* asks the provider for the latest status (pending → sent → delivered / failed).
* **Contact management** – save, pick, and delete contacts; numbers are validated and duplicates are blocked.
* **Offline test mode** – `SMS_BACKEND=console` runs the whole app without any SMS account (nothing is sent).
* **Double-submit protection** – the *Send* button is disabled with a spinner while a message is being sent.

## 4. Technologies and dependencies

| Technology | Use |
|---|---|
| Python 3.10+ | Programming language |
| Django 5.2 (LTS) | Web framework (views, forms, templates, ORM, CSRF protection, admin) |
| requests | HTTP client used to call the TextBee and Semaphore REST APIs |
| TextBee (textbee.dev) | SMS gateway used for the live demo (free plan, sends through an Android phone) |
| twilio 9.x | Official Twilio library (optional provider) |
| python-dotenv | Loads secrets from a local `.env` file into environment variables |
| SQLite | Stores message history and contacts |
| Bootstrap 5.3 (bundled in `static/`) | Responsive user interface |
| HTML, CSS, JavaScript | Templates, styling, counter and preview |

The full list with exact versions is in [`requirements.txt`](requirements.txt).

## 5. Project structure

```
sms_project/                 <- repository root
├── manage.py
├── requirements.txt
├── .env.example             <- safe template, placeholders only
├── .gitignore               <- excludes .env, venv, db.sqlite3, __pycache__
├── README.md
├── docs/
│   ├── DEMO_VIDEO_SCRIPT.md
│   ├── HOW_TO_FINISH_ALONE.md
│   └── SUBMISSION_EMAIL.md
├── sms_project/             <- Django project (settings, root URLs)
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py / wsgi.py
└── sms_app/                 <- Django application
    ├── models.py            <- SmsMessage (history) and Contact
    ├── forms.py             <- SmsForm, ContactForm, phone validation
    ├── services.py          <- TextBee / Semaphore / Twilio integration and error translation
    ├── views.py             <- send, history, refresh status, contacts
    ├── urls.py
    ├── admin.py
    ├── context_processors.py
    ├── tests.py             <- 41 automated tests (providers are mocked)
    ├── migrations/
    ├── templates/sms_app/   <- base, send_sms, history, contacts
    └── static/sms_app/      <- style.css, app.js, vendor/bootstrap
```

## 6. SMS workflow

1. The user opens the SMS application (`/`).
2. The user enters a recipient phone number (or picks a saved contact).
3. The user composes a message (the counter and preview update live).
4. The user presses **Send SMS**. Django checks the CSRF token and validates the form:
   * phone number present and in valid international format;
   * message not empty and at most 1,600 characters.
   If invalid, the form is shown again with the error under the field.
5. `services.send_sms()` checks that the API key is configured, then sends the request to the selected
   provider, e.g. for TextBee: `POST https://api.textbee.dev/api/v1/gateway/send-sms` with
   header `x-api-key` and JSON `{"recipients": ["+639..."], "message": "..."}`.
6. The result is saved in the database and shown to the user:
   * **Accepted by the provider** → green message: *"submitted to the SMS provider (status: pending). Delivery is not yet confirmed."*
   * **Error** → red message explaining the problem (e.g. *"TextBee has no enabled phone. Open the TextBee app on your Android phone..."*).
7. On the **History** page the user can press **Refresh status** to fetch the latest status from the provider. Only `delivered` is shown as *Delivered (confirmed by provider)*.

```
[Browser form] --POST + CSRF--> [send_sms_view] --> [SmsForm validation]
                                       |                    | invalid -> show field errors
                                       v
                              [services.send_sms] --HTTPS--> [SMS gateway API]   
                                       |                          |
                         SmsError <----+---- SID + status <-------+
                                       v
                       [SmsMessage saved] -> success / error message -> [History dashboard]
```

## 7. Installation and setup

> Windows commands are shown. On macOS/Linux use `python3` and `source venv/bin/activate`.

```bash
# 1. Get the code
git clone https://github.com/<your-account>/<your-repo>.git
cd <your-repo>

# 2. Create and activate a virtual environment
python -m venv venv
venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Create your local settings file
copy .env.example .env        # macOS/Linux: cp .env.example .env
#    then open .env and fill in your values (see section 8)

# 5. Create the database tables
python manage.py migrate

# 6. (Optional) create an admin account for /admin
python manage.py createsuperuser
```

## 8. Configuring the SMS provider

Choose the provider with `SMS_BACKEND` in `.env`. All keys go in `.env` only, never in the code.

### Option A – TextBee (recommended, free, works in the Philippines)

TextBee turns an Android phone into an SMS gateway: the Django app calls the TextBee API,
and TextBee tells your phone to send the SMS using its own SIM. The free plan allows
50 messages per day / 300 per month, which is enough for testing and the demo.

1. Sign up at <https://textbee.dev> and verify your email.
2. On your Android phone (with a SIM that has load or an unli-text promo), download and install the TextBee app from <https://textbee.dev/download>.
3. In the dashboard click **Generate API Key**, copy it (it is shown only once), then register the phone by scanning the QR code with the app.
4. In the app, allow SMS permissions (Android 15+: open *App info → ⋮ → Allow restricted settings* first) and set battery to *Unrestricted*. Keep the phone on and online.
5. Optional: copy the device ID from the dashboard if you have more than one phone.
6. In `.env`:

```env
SMS_BACKEND=textbee
TEXTBEE_API_KEY=your_textbee_api_key_here
TEXTBEE_DEVICE_ID=
```

The recipient can be any number (for example your own number or a family member's phone that agreed to receive test messages).

### Option B – Semaphore (Philippine SMS gateway, paid)

1. Sign up at <https://semaphore.co> and buy credits (about ₱0.56 per SMS).
2. Copy your API key from the dashboard. Optionally register a sender name (approval can take up to 5 business days).
3. In `.env`: `SMS_BACKEND=semaphore`, `SEMAPHORE_API_KEY=...`, `SEMAPHORE_SENDER_NAME=` (blank = account default).
4. Semaphore ignores messages that start with the word "TEST", so the app blocks those with a clear message.

### Option C – Twilio

1. Sign up at <https://www.twilio.com/try-twilio> (trial availability depends on your country).
2. Copy the **Account SID**, **Auth Token** and your Twilio phone number from the Console. Trial accounts can only send to verified numbers.
3. In `.env`: `SMS_BACKEND=twilio`, `TWILIO_ACCOUNT_SID=...`, `TWILIO_AUTH_TOKEN=...`, `TWILIO_PHONE_NUMBER=+1...`.

### Environment variables

| Variable | Required | Description |
|---|---|---|
| `DJANGO_SECRET_KEY` | yes (production) | Django secret key. Generate one with `python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"` |
| `DJANGO_DEBUG` | no | `True` for development, `False` for deployment |
| `DJANGO_ALLOWED_HOSTS` | no | Comma-separated host names |
| `SMS_BACKEND` | yes | `textbee`, `semaphore`, `twilio` or `console` (offline test mode, the default) |
| `TEXTBEE_API_KEY` | for `textbee` | API key from the TextBee dashboard |
| `TEXTBEE_DEVICE_ID` | no | Which phone to send from (blank = default device) |
| `TEXTBEE_SIM_SLOT` | no | Dual-SIM phones: `0` = SIM 1, `1` = SIM 2 (blank = phone default) |
| `SEMAPHORE_API_KEY` | for `semaphore` | API key from the Semaphore dashboard |
| `SEMAPHORE_SENDER_NAME` | no | Approved sender name (blank = account default) |
| `TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN` | for `twilio` | From the Twilio Console |
| `TWILIO_PHONE_NUMBER` or `TWILIO_MESSAGING_SERVICE_SID` | for `twilio` | Twilio sender |
| `SMS_DEFAULT_COUNTRY_CODE` | no | Used to convert local numbers; default `63` (Philippines) |

**No SMS account yet?** Set `SMS_BACKEND=console`. The app works the same way, but the message is only printed in the terminal and a grey *Test mode* banner is shown.

## 9. Running the application

```bash
venv\Scripts\activate
python manage.py runserver
```

Open <http://127.0.0.1:8000/> in a browser.

| Page | URL |
|---|---|
| Send SMS | `/` |
| History dashboard | `/history/` |
| Contacts | `/contacts/` |
| Django admin | `/admin/` |

## 10. Security measures

* Credentials are read only from environment variables / `.env` (`python-dotenv`); nothing is hard-coded.
* `.env`, the virtual environment and `db.sqlite3` are in `.gitignore`; only `.env.example` with placeholders is committed.
* All forms use Django's **CSRF protection** (`{% csrf_token %}` + `CsrfViewMiddleware`); state-changing actions (send, refresh, delete) accept POST only.
* Provider errors are translated into safe messages; the Auth Token and Account SID are never shown to the user (covered by a test).
* Django's template auto-escaping prevents HTML/script injection through messages or contact names.
* Clickjacking protection (`X_FRAME_OPTIONS = "DENY"`) and secure cookies when `DEBUG=False`.
* SMS is only sent to authorized, verified test recipients, following the provider's messaging policy.

## 11. Testing procedures and results

### Automated tests

The tests mock the TextBee, Semaphore and Twilio APIs, so they need no credentials, no internet and send no real SMS.

```bash
python manage.py test sms_app
```

Result: **41 tests, all passed** (`Ran 41 tests ... OK`).

### Test cases required by the assignment

| # | Test case | Steps | Expected result | Actual result | Status |
|---|---|---|---|---|---|
| 1 | Valid phone number and message | Enter `+639171234567` and "Hello from Django!", press Send | App sends the request and shows the provider's response | Shows *"submitted to the SMS provider (status: queued)"*; saved in History | Pass |
| 2 | Empty phone number | Leave number blank, type a message | Rejected with validation message | *"Please enter the recipient's phone number or choose a saved contact."*; nothing sent | Pass |
| 3 | Empty message | Enter number, leave message blank / only spaces | Rejected with validation message | *"The message cannot be empty."*; nothing sent | Pass |
| 4 | Invalid phone number | Enter `12ab` | Validation error or provider rejection handled | *"Enter a valid phone number in international format..."*; Twilio error 21211 also handled | Pass |
| 5 | Incorrect or missing credentials | Remove `TEXTBEE_API_KEY` / use a wrong key | Error handled without exposing secrets | *"The SMS provider is not configured. Missing setting(s): TEXTBEE_API_KEY."* / *"TextBee rejected the API key"*; key never displayed | Pass |
| 6 | Provider or network error | Disconnect internet / provider error | Understandable failure message | *"Could not connect to the SMS provider. Check your internet connection and try again."*; typed message kept | Pass |
| 7 | Successful provider response | Send to a verified number | Confirms submission without falsely claiming delivery | Shows *Submitted, awaiting delivery (queued)*; only shows *Delivered* after Refresh status returns `delivered` | Pass |

### Additional tests

| Test | Result |
|---|---|
| Message longer than 1,600 characters is rejected | Pass |
| TextBee: phone offline / no enabled device shows a clear message | Pass |
| TextBee: daily/monthly limit (HTTP 429) shows a clear message | Pass |
| TextBee: refresh status `delivered` / `failed` | Pass |
| Semaphore: send, invalid number, "TEST" word blocked, refresh status (`sent` is not shown as delivered) | Pass |
| Twilio: unverified number on a trial account (error 21608) shows a clear message | Pass |
| Twilio: unknown error code shows a generic provider error | Pass |
| POST without CSRF token is rejected (HTTP 403) | Pass |
| Local number `0917-123-4567` is converted to `+639171234567` | Pass |
| Messaging Service SID is used when configured | Pass |
| Console test mode never contacts any provider | Pass |
| History dashboard counts and filters | Pass |
| Refresh status: `delivered` → *Delivered*, `undelivered` → *Not delivered* | Pass |
| Contacts: add, duplicate blocked, invalid number blocked, send to contact, delete | Pass |

### Live test with TextBee

Tested with a real TextBee account and Android phone (middle digits hidden for privacy):

| Date | Recipient (verified) | Result shown in app | Status after Refresh | Received on phone? |
|---|---|---|---|---|
| Dec 30, 2026 | +63907\*\*\*\*\*18 | Submitted to the SMS provider | Delivered (confirmed by provider) | Yes |

## 12. Known limitations

* **TextBee** sends through a real Android phone, so the phone must be on, online and have SIM load. Normal SMS charges of your SIM apply. The free plan is limited to 50 SMS per day and 300 per month.
* Some Philippine carriers do not return delivery reports, so a TextBee message can stay at *sent* or *unknown* even if it arrived. The app never claims *Delivered* unless the provider confirms it.
* Twilio free trials are not available for all countries (including the Philippines at the time of writing); Semaphore requires paid credits.
* Delivery status is fetched on demand with **Refresh status**. Automatic updates (provider webhooks) would need a public URL such as an ngrok tunnel or a deployed server.
* Some Philippine carriers may filter or delay messages from international sender numbers.
* The app has no user login; anyone who can open the page can send SMS. It is meant to be run locally or behind authentication.
* SQLite is used for simplicity; a production deployment should use PostgreSQL/MySQL and `DEBUG=False`.

## 13. Uploading to GitHub

```bash
git init
git add .
git commit -m "Initial Django SMS sender project"
git branch -M main
git remote add origin https://github.com/<your-account>/<your-repo>.git
git push -u origin main
```

Before pushing, run `git status` and make sure **`.env` is not listed**.
Commit the work in several meaningful steps (for example: project setup, models and forms, SMS service, templates, tests, README) so the commit history shows how the project was built.

---

*Reference: "Build a Django Web Application to Send SMS using Twilio" (video tutorial provided by the instructor) and the TextBee, Semaphore and Twilio API documentation.*
