# Supervisor login setup

- Supervisor self-registration and Supervisor OTP login endpoints have been removed.
- The frontend exposes only the shared email/password login for the Supervisor role.
- Configure `DEMO_SUPERVISOR_ID=nutansurawase@gmail.com`.
- Configure `DEMO_SUPERVISOR_PASSWORD` directly as a strong secret in the hosting provider environment. It is intentionally blank in `.env.example` and is not committed to source control.
- Configure `CIVICRESOLVE_SUPERVISOR_EMAIL=nutansurawase@gmail.com` for escalation notifications. If unset, the notification worker falls back to `DEMO_SUPERVISOR_ID`.
- Real email delivery still requires valid `BREVO_API_KEY` and `BREVO_SENDER_EMAIL` settings.
- Do not put passwords in source files, ZIP archives, screenshots, or Git commits. Because a password was pasted into chat, rotate it before production use and configure the replacement directly in the hosting dashboard.
