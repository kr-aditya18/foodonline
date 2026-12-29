# FoodOnline

<p align="center"><img src="./images/readme-banner.svg" alt="FoodOnline: order from many restaurants in one checkout" width="100%"></p>

A multi-vendor food delivery marketplace with geospatial restaurant discovery, a custom AI chatbot, and a self-managed AWS deployment.

**Live:** [foodonline.online](https://foodonline.online)
**Author:** [Aditya Verma](https://github.com/kr-aditya18)

---

## Overview

FoodOnline is a Django marketplace where customers order from multiple vendors in one checkout, with location-based restaurant discovery and a built-in AI assistant. It runs on AWS infrastructure built from scratch: a private database, a containerized app server and Nginx with HTTPS.

**Want to try it on your own computer?** Jump to [Run it on your computer](#run-it-on-your-computer). It takes about 10 minutes.

## Architecture

<p align="center"><img src="./images/aws-architecture-animated.svg" alt="Animated simple view of the FoodOnline AWS architecture" width="100%"></p>

*Simple animated view. The full original diagram is below.*

![AWS Architecture Diagram](./images/aws-architecture.png)

- Custom VPC (`ap-south-1`) with public and private subnets
- EC2 running the Dockerized Django app behind Nginx, SSL via Let's Encrypt
- RDS PostgreSQL/PostGIS in a private subnet, reachable only from EC2
- S3 for media storage via a scoped IAM user
- GitHub Actions builds and deploys on every push to `main`

## Features

**Customer**
- Geospatial restaurant discovery, sorted by distance (PostGIS)
- Multi-vendor cart with split checkout
- Razorpay / PayPal payments
- Live order tracking and photo reviews

**Vendor**
- Admin-approved onboarding
- Revenue and order analytics
- Menu builder with opening-hours validation
- AI-assisted listing generation from a short description

**AI Chatbot**
- Built without a third-party chatbot SDK
- Mood-based recommendations, conversational order tracking and reorder
- Vendor-side competitor price comparison
- Database-backed rate limiting, no Redis dependency

## New look

The redesigned interface lives in `templates_v2/` and is switched on with one setting, `NEW_UI=True`. When it is off, the original site is unchanged.

- Follows your device: light or dark, whichever your phone or computer uses
- Pages that search engines can read
- A landing page for restaurant owners
- The same design on phone, tablet and computer

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Django 6, GeoDjango |
| Database | PostgreSQL + PostGIS (AWS RDS) |
| Infrastructure | AWS (EC2, RDS, S3, VPC, IAM), Docker, Nginx |
| CI/CD | GitHub Actions |
| AI / LLM | OpenRouter API (5-model fallback chain) |
| Payments | Razorpay, PayPal Sandbox |
| Frontend | Vanilla JS, Web Speech API |

## Engineering Notes

- **Silent S3 upload failure:** Django 4.2+'s `STORAGES` setting silently overrode `DEFAULT_FILE_STORAGE`, so uploads wrote to the container's local disk and were lost on redeploy with no errors raised. Found by testing `boto3` directly.
- **Port unreachable externally:** security group rules were correct, but the app was still unreachable outside EC2. Root cause was the ISP throttling non-standard ports; resolved by routing through Nginx on 80/443.
- **Nginx multi-domain conflict:** overlapping `server_name` blocks from multi-domain Certbot caused silent 404s on the bare IP. Resolved by consolidating routing config.
- **Emails said "sent" but never arrived:** the sender address was missing from the server settings, so the app used a placeholder sender that the email service had not verified. Nothing crashed, the emails just never left. Fixed by setting a verified sender address.
- **Site opened on some devices and not others:** old DNS answers were cached on a home router and on a phone network. The site was fine. Waiting for the cache to expire, or switching DNS, fixed it.

## Run it on your computer

You will use Docker, so you do not need to install Python or PostgreSQL yourself.

**You need:** [Docker Desktop](https://www.docker.com/products/docker-desktop/) and [Git](https://git-scm.com/downloads). Open Docker Desktop and wait until it says it is running.

### Step 1. Get the code

```bash
git clone https://github.com/kr-aditya18/foodonline.git
cd foodonline
```

### Step 2. Turn on the new look (optional)

Create a file named `.env.local` in the `foodonline` folder with this one line:

```
NEW_UI=True
```

Skip this step if you want to see the original design.

### Step 3. Start the app

```bash
docker compose -f docker-compose.local.yml up --build
```

The first run takes a few minutes. When you see `Starting development server`, it is ready.

### Step 4. Open it

Go to [http://localhost:8000](http://localhost:8000).

### Step 5. Make an admin account

Open a **second** terminal in the same folder and run:

```bash
docker compose -f docker-compose.local.yml exec web python manage.py createsuperuser
```

Type an email, a username and a password when asked. The admin page is at [http://localhost:8000/admin/](http://localhost:8000/admin/).

### Stop and start again

- Stop: press `Ctrl + C` in the first terminal.
- Start again: run the command from Step 3 again. Your data is kept.
- Start fresh with an empty database: `docker compose -f docker-compose.local.yml down -v`

<details>
<summary><b>Something not working?</b></summary>

- **"Cannot connect to the Docker daemon":** Docker Desktop is not running. Open it and wait a minute.
- **Port 8000 is already in use:** close the other program that uses it, or stop any old copy of this app.
- **I registered but got no email:** locally, emails are printed in the terminal instead of being sent. Run `docker compose -f docker-compose.local.yml logs web`, find the activation link in the text, and open it in your browser.
- **The AI assistant does not answer:** it needs an API key. Add `OPENROUTER_API_KEY=your-key` to `.env.local`, then start the app again. Everything else works without it.
</details>

<details>
<summary><b>Prefer to run it without Docker?</b></summary>

You need Python 3.12 or newer and PostgreSQL with the PostGIS extension.

```bash
git clone https://github.com/kr-aditya18/foodonline.git
cd foodonline
python -m venv env
source env/bin/activate        # Windows: env\Scripts\activate
pip install -r requirements.txt
cp .env-sample .env            # then fill in your database details
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Then open `http://127.0.0.1:8000`.
</details>

---

Built by [Aditya Verma](https://github.com/kr-aditya18)
