# 🐾 PetOkra

PetOkra is a Django-based web MVP for pet owners. It brings pet profiles and a lightweight social feed together, with a public discovery page for owners who choose to make a pet profile visible.

> **Project status:** Web MVP in active development. This repository does not currently contain the planned Flutter mobile app or Firebase integration.

## Current web MVP

- Account registration, login and logout
- Owner-managed pet profiles, including direct photo uploads and public/private visibility
- Public pet discovery with name, species and city filters
- Public owner profile pages that hide private pet profiles
- Photo and video posts, optionally associated with one of the owner's pet profiles
- Likes, comments, reels and user follows
- In-app notifications for new follows, likes and comments, with unread counts and read status
- Turkish and English interface strings
- Private user and post reporting with duplicate protection and Django admin moderation
- Django REST Framework endpoints for accounts, pets and posts
- PostgreSQL-backed development environment with Docker Compose

Public pet discovery intentionally returns only basic profile data. Private notes and birth dates are excluded from the public API. Pet management and the private pet API are restricted to the authenticated owner.

### Notifications

The web MVP stores in-app notifications for new follows, likes and comments. Users can open a private notification inbox, follow notification links to the related profile or post, mark all notifications as read, and see an unread count that refreshes while the page is open. Browser/mobile push notifications and notification emails are not configured yet; they require a push subscription/service worker or a real email provider.

### Reporting and moderation

Authenticated users can report another account from its profile or report a post from the dashboard feed, post detail page or Reels. Reports include a reason and optional details. A reporter cannot report their own account or posts, and repeated reports for the same target are blocked while an earlier report is pending or under review. The reported user is never shown the reporter's identity or report details.

Staff review reports in Django admin at `/admin/pets/report/`. Moderators can mark reports as under review, record that action was taken, or dismiss them. The initial workflow records and routes reports for review; it does not automatically hide posts or suspend accounts.

## Run locally with Docker

Requirements: Docker Desktop with the Linux container engine enabled.

1. Copy `.env.example` to `.env` in the repository root. The supplied values are for local development only. In PowerShell, run `Copy-Item .env.example .env`. The real `.env` file is ignored by Git and must stay on your computer.
2. Build and start the services:

   ```powershell
   docker compose up -d --build
   ```

3. Apply database migrations:

   ```powershell
   docker compose exec backend python src/manage.py migrate
   ```

4. Run Django's system checks and tests:

   ```powershell
   docker compose exec backend python src/manage.py check
   docker compose exec backend python src/manage.py test
   ```

5. Open the app at http://localhost:8000/.

### Test the web app on an iPhone or another device on your Wi-Fi

1. Connect the phone and computer to the same non-guest Wi-Fi network.
2. Find the computer's current Wi-Fi IPv4 address with `ipconfig`. In this setup the current address is `192.168.1.103`; it can change when the router renews the DHCP lease.
3. In the repository-root `.env` file, keep `DJANGO_ALLOWED_HOSTS=*` for local development and include the computer's current HTTP origin in `DJANGO_CSRF_TRUSTED_ORIGINS`:

   ```dotenv
   DJANGO_ALLOWED_HOSTS=*
   DJANGO_CSRF_TRUSTED_ORIGINS=http://localhost:8000,http://127.0.0.1:8000,http://192.168.1.103:8000
   ```

   Replace `192.168.1.103` with the current Wi-Fi IPv4 address if it changes. Do not add spaces between comma-separated origins.
4. Recreate the backend so it reads the environment: `docker compose up -d --force-recreate backend`.
5. Open `http://192.168.1.103:8000/` in the phone browser.

If the phone cannot connect, run PowerShell as Administrator once and add a private-network-only firewall rule for devices on the local subnet:

```powershell
New-NetFirewallRule -DisplayName "PetOkra local Wi-Fi test" -Direction Inbound -Protocol TCP -LocalPort 8000 -RemoteAddress LocalSubnet -Profile Private -Action Allow
```

The phone and computer must be on the same non-guest Wi-Fi network, and the router must allow devices to communicate with one another (client/AP isolation must be off). The wildcard host setting is for local development only: the Django settings deliberately reject it when `DEBUG=False`, so production must use an explicit host list.

The PostgreSQL port is bound to the computer's loopback interface only. Redis is available to the Docker network and is not published to the LAN.

Optional: create an administrator account:

```powershell
docker compose exec backend python src/manage.py createsuperuser
```

Useful local pages:

- Home: http://localhost:8000/
- Discover: http://localhost:8000/kesfet/
- Dashboard: http://localhost:8000/panelim/
- Public discovery API: http://localhost:8000/api/pets/discover/
- Django admin: http://localhost:8000/admin/

The default email backend writes outgoing email content to the backend container logs. Configure a real email provider before enabling password-reset flows for public users.

## Development checks

GitHub Actions runs Django checks, migration-drift checks and the automated test suite against PostgreSQL for pushes and pull requests targeting the main development branches.

## Deployment readiness

The Compose file is a **local development configuration** and runs Django's development server. Before a public production launch, configure and verify all of the following:

- A production WSGI/ASGI server and reverse proxy with HTTPS
- Strong, unique Django and PostgreSQL secrets supplied outside source control
- Production database backups, migrations and monitoring
- Persistent object storage/CDN for uploaded media and a deliberate media access policy
- A real transactional email provider and verified password-reset delivery
- Production static-file collection/serving and Django deployment checks
- Rate limiting, abuse reporting/moderation, account recovery and privacy/retention policies
- End-to-end tests on the actual hosting environment

Redis is provisioned in the local stack for planned background work and caching, but the current Django code does not yet integrate it. Map-based playdates, in-app messaging, vet verification and the Flutter/Firebase mobile application remain future product work; they are not represented as implemented features.
