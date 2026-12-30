# WatchAI Stitch Website

The Stitch-exported WatchAI pages are served by Vite:

- `/` opens the landing page.
- `/screens/auth/Login.html` opens operator sign-in.
- `/screens/command-minimal/CommandMinimal.html` opens the operations console.
- `/screens/audit-report/AuditReport.html` opens an analysis audit report.
- `/screens/tutorial/TutorialModal.html` opens the quick-start tutorial.
- `/screens/command-atelier/CommandAtelier.html` is a compatibility route to the operations console.

After the sign-in screen navigates to the console, the tutorial opens once for that session. Operators can dismiss it with the close button, **Got It, Continue**, or `Escape`.

Start the website with `npm --prefix frontend/web run dev`. The required page images are served from `/images/` and `/screens/assets/`.
