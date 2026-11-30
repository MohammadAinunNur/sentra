# SENTRA

SENTRA is a **social media comment monitoring and analysis** application built
with Django. It helps the PLN Nusantara Power Paiton team receive, classify,
prioritize, and follow up on public complaints and issues.

The project supports Instagram and YouTube synchronization, sentiment
classification, workflow automation, work tickets, PIC assignment, SLAs,
escalations, and notifications.

![SENTRA Dashboard](images/dashboard-preview.png)

## Key features

- **Operational dashboard** for data and activity summaries.
- **Mentions inbox** for viewing Instagram and YouTube comments and their handling status.
- **Sentiment analysis** using Amazon Bedrock or a keyword-based fallback.
- **Topic and priority classification** with recommended follow-up actions.
- **Automated workflows** for creating tickets and assigning units/PICs.
- **Work tickets** with status, PIC, SLA, history, photo uploads, and resolution notes.
- **SLAs and escalations** based on priority and configured rules.
- **Activity monitoring** for synchronization, AI processing, and pipeline execution.
- **Account and role management** for Managers, Technicians, and PICs.
- **Instagram/YouTube synchronization** through the respective platform APIs.

## Application screenshots

| Dashboard | Comments inbox | Sentiment analytics |
| --- | --- | --- |
| ![Dashboard](images/dashboard-preview.png) | ![Account comments](images/account-comments.png) | ![Sentiment analytics](images/sentiment-analytics.png) |

## Application modules

| Module | Purpose |
| --- | --- |
| `apps.accounts` | Authentication and user roles |
| `apps.core` | Dashboard, units, topics, keywords, and legacy comments |
| `apps.integrations` | Social media connections, collectors, Bedrock, and pipeline commands |
| `apps.inbox` | Mention storage and processing results |
| `apps.analytics` | Sentiment summaries and analytics |
| `apps.workflow` | Workflow rules, SLAs, escalations, and notifications |
| `apps.tickets` | Ticket creation, assignment, updates, and resolution |
| `apps.monitoring` | System status and activity logs |
| `apps.configuration` | Connection, user, workflow, SLA, AI, and master data settings |
| `apps.pic` | PIC-specific views |

## Technology stack

- Python
- Django `>=4.2,<6.0`, as specified in `requirements.txt`
- MySQL/MariaDB
- Instagram Graph API
- YouTube Data API
- Amazon Bedrock through `boto3`
- Django Templates, CSS, and JavaScript
- WhiteNoise for static files
- Pillow for image uploads
- PyMySQL as the MySQL driver
- Vercel through `config/wsgi.py` and `vercel.json`

## Requirements

- Python 3.11 or later
- MySQL/MariaDB
- For local XAMPP development: MySQL must be running and a database named `sentra` must exist
- Instagram/YouTube API accounts or credentials for the features you use
- AWS credentials if you want to enable Bedrock

## Local installation

### 1. Go to the project directory

```powershell
cd C:\xampp\htdocs\sentra
```

### 2. Create and activate a virtual environment

```powershell
py -m venv env
env\Scripts\activate
```

### 3. Install dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

`env/` and `.env` are excluded by Git and should not be committed.

### 4. Set up the local database

1. Start MySQL from the XAMPP Control Panel.
2. Create a database named `sentra`.
3. By default, the local database uses the `root` user with an empty password.

The default configuration is in `config/settings.py`:

- Host: `127.0.0.1`
- Port: `3306`
- Database: `sentra`
- User: `root`
- Password: empty

### 5. Create a `.env` file

```dotenv
# Local MySQL database
# If DB_* variables are not set, the app uses the local sentra database.

# Instagram
INSTAGRAM_ACCESS_TOKEN=
INSTAGRAM_USER_ID=
INSTAGRAM_ACCOUNT_ID=
INSTAGRAM_GRAPH_HOST=graph.facebook.com
INSTAGRAM_API_VERSION=v22.0

# YouTube
YOUTUBE_API_KEY=

# Amazon Bedrock
USE_BEDROCK=0
AWS_REGION=ap-southeast-3
BEDROCK_MODEL_ID=amazon.nova-micro-v1:0

# AWS (optional; you can also use an already configured IAM role/AWS credential)
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=

# Additional analysis through IndoBERT (used only by the ambil_komentar command)
INDOBERT_MODEL_NAME=mdhugol/indonesia-bert-sentiment-classification

# Email
EMAIL_HOST=
EMAIL_PORT=587
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=
EMAIL_USE_TLS=1
DEFAULT_FROM_EMAIL=SENTRA <no-reply@localhost>
```

Do not put real tokens or credentials in source code or in the README.

## Migrate and run the application

```powershell
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/`.

Available application pages:

| URL | Purpose |
| --- | --- |
| `/` | Dashboard |
| `/accounts/login/` | Login |
| `/inbox/` | Mentions inbox |
| `/tickets/` | Ticket list |
| `/analytics/` | Analytics |
| `/monitoring/` | Monitoring logs |
| `/settings/` | Configuration |
| `/pic/` | PIC dashboard |
| `/admin/` | Django Admin |

## Synchronization and pipeline

Run each command once:

```powershell
python manage.py fetch_mentions
python manage.py process_mentions
python manage.py check_sla
```

Or run all stages in sequence:

```powershell
python manage.py run_pipeline
```

Run the pipeline repeatedly every 15 minutes:

```powershell
python manage.py run_pipeline --every 15
```

Other available commands:

```powershell
python manage.py test_ai
python cek_bedrock.py
```

### Legacy Instagram synchronization with IndoBERT

The following commands use the `Komentar` model and the local IndoBERT pipeline:

```powershell
python manage.py ambil_komentar
python manage.py ambil_komentar --hybrid --max-posts 10
```

This feature requires the additional `transformers` and `torch` packages, as well
as `INSTAGRAM_ACCESS_TOKEN` and `INSTAGRAM_USER_ID`. These packages are not
included in `requirements.txt`; install them separately if you use this feature:

```powershell
pip install transformers torch
```

## Cloud database

When `DB_HOST` or `DATABASE_URL` is set, or when the application runs on Vercel,
Django automatically uses a cloud MySQL database with SSL.

Example using separate connection variables:

```dotenv
DB_HOST=mysql.example.com
DB_PORT=3306
DB_NAME=defaultdb
DB_USER=avnadmin
DB_PASSWORD=replace-with-password
DB_SSL_DISABLED=0
DB_SSL_CA=
```

Alternatively, use `DATABASE_URL` if supported by your hosting provider:

```dotenv
DATABASE_URL=mysql://<user>:<password>@<host>:3306/<database>
```

To import `sentra_backup.sql` into a cloud database:

```powershell
python import_database.py
```

The script interactively prompts for the host, port, user, password, and database
name. Make sure the SQL backup file is available, and do not store credentials
as command-line arguments.

## Deploy to Vercel

Deployment is configured in `vercel.json` and uses `config/wsgi.py` with the
Python 3.11 runtime.

Set the following environment variables in the Vercel dashboard:

- `DB_HOST`
- `DB_PORT`
- `DB_NAME`
- `DB_USER`
- `DB_PASSWORD`
- `INSTAGRAM_ACCESS_TOKEN`
- `INSTAGRAM_USER_ID`
- `YOUTUBE_API_KEY`
- `USE_BEDROCK`
- `AWS_REGION`
- `BEDROCK_MODEL_ID`

Static files are collected into `staticfiles_collected/` and served through
WhiteNoise. On Vercel, `MEDIA_ROOT` is set to `/tmp/media`, so uploaded media is
not persistent. Use external storage in production if persistence is required.
