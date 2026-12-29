# Deployment notes

Local run: Docker Compose from the project root (see the project
README for the exact PowerShell commands and the sample file).

- Three services: MongoDB (named volume `mongo_data`, health check),
  backend on port 8000, frontend on port 3000. All restart unless
  stopped, and the frontend waits for a healthy backend.
- Set a long random `JWT_SECRET` in `.env` before any real use and
  never share it. `LLM_API_KEY` is optional and empty by default.
- The first build needs internet. Later rebuilds can work offline
  from the images and packages already on the machine.
- Data survives `docker compose down`. It is deleted only if you also
  remove the volume (`docker compose down -v`), so take a backup
  before doing that.

This is not production-ready yet. Before a public deployment: move
the login token to httpOnly cookies, add password-reset email, use a
shared store for rate limiting, run `npm audit`, and put the app
behind HTTPS. The README lists the full limitations.
