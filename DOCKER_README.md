# Run MILA with Docker

This guide is for a fresh clone of MILA. The root `docker-compose.yml` starts two development services:

- `backend`: Django, available on host port `8000`.
- `frontend`: Next.js, available on host port `3001` by default (container port `3000`).

The project does **not** start a PostgreSQL container. Each developer connects the backend to their own cloud PostgreSQL database with `DATABASE_URL`. If that variable is empty, Django falls back to a local SQLite file in the backend container.

## 1. Prerequisites

Install Docker Desktop (Windows or macOS) or Docker Engine (Linux), including Docker Compose v2. Compose v2 is used as `docker compose` with a space.

Open a terminal and check the Docker command and Compose plugin:

```sh
docker --version
docker compose version
```

Docker must also be running. This command checks that the Docker daemon can be reached:

```sh
docker info
```

If it reports that it cannot connect to the daemon, start Docker Desktop or the Docker Engine service, then retry.

## 2. Get the project

Replace the URL below with the actual MILA GitHub repository URL if it differs:

```sh
git clone <MILA_GITHUB_REPOSITORY_URL>
cd mila
```

The Docker Compose file is at the repository root. Run the Docker Compose commands in this guide from that directory.

## 3. Set up environment variables

Create your private local `.env` from the checked-in example:

```sh
cp .env.example .env
```

On Windows PowerShell, use:

```powershell
Copy-Item .env.example .env
```

Open `.env` in a text editor and replace the example values. Each developer should use their own cloud PostgreSQL database URL. A typical URL has this shape:

```text
postgresql://USERNAME:PASSWORD@DATABASE_HOST:5432/DATABASE_NAME?sslmode=require
```

Use the host, port, database name, username, password, and SSL requirements supplied by your database provider. If the username or password contains URL-reserved characters, URL-encode them before putting them in the URL. Keep the complete URL on one line and do not add quotes unless your provider specifically requires them as part of the value.

| Variable | What to set |
| --- | --- |
| `DATABASE_URL` | Your individual cloud PostgreSQL connection URL. This is the intended team setup. If left blank, Django uses SQLite instead. |
| `SECRET_KEY` | A long, random, private Django secret for your local environment. Do not reuse a production secret. |
| `DEBUG` | `true` for local development. |
| `ALLOWED_HOSTS` | Comma-separated hostnames Django accepts. The example includes `localhost`, `127.0.0.1`, and the Compose service hostname `backend`. |
| `CORS_ALLOWED_ORIGINS` | Comma-separated browser origins allowed to make cross-origin requests. The example permits the frontend at `http://localhost:3001` and `http://127.0.0.1:3001`. |
| `FRONTEND_PORT` | Host port for the frontend. It defaults to `3001`, which maps to port `3000` in the container. Change it if host port 3001 is already taken. |

Compose reads the root `.env` file automatically for variable substitution. The root `.gitignore` excludes `.env` files while allowing `.env.example`. Never commit your `.env`, paste credentials into issues or chat, or place real credentials in Dockerfiles. If credentials are exposed, rotate them with the database provider.

## 4. Build and start the project

From the repository root, run:

```sh
docker compose up --build
```

This builds both images if needed, then runs the Django and Next.js development servers in the foreground. To run them in the background instead:

```sh
docker compose up --build -d
```

Open these local addresses:

- Frontend: [http://localhost:3001](http://localhost:3001) by default. If you changed `FRONTEND_PORT`, use that port instead.
- Django admin: [http://localhost:8000/admin/](http://localhost:8000/admin/).

The backend URL root has no application route configured at present; `/admin/` is the configured Django route. The Compose services are named `frontend` and `backend`.

## 5. Database setup

The backend uses the PostgreSQL engine when `DATABASE_URL` is set. When the URL is empty, it uses SQLite. No PostgreSQL container is needed or configured.

The container does **not** apply migrations when it starts. After the team has committed the migrations you need, apply them to your own database with:

```sh
docker compose exec backend python manage.py migrate
```

This runs Django's `migrate` command inside the already-running `backend` service. Confirm `.env` points to your own database before running it.

The repository currently has no seed-data fixture, seed script, or documented seed command. If the team provides standardized seed data separately, follow the database lead's instructions for loading it. Do not guess at or create a seed process independently.

**Do not run `makemigrations` or independently change shared models.** The database lead owns shared models and migration files. Developers apply committed migrations with the command above.

## 6. Daily development

Run commands from the repository root.

### Start and stop

```sh
docker compose up
```

Starts the services using already-built images. Add `-d` to run in the background.

```sh
docker compose stop
```

Stops the containers but keeps them so they can be started again.

```sh
docker compose start
```

Starts previously created, stopped containers.

```sh
docker compose down
```

Stops and removes the service containers and Compose network. It does not remove the named frontend volumes.

### Restart and rebuild

```sh
docker compose restart
```

Restarts both services. To restart only one, use `docker compose restart backend` or `docker compose restart frontend`.

```sh
docker compose up --build
```

Rebuilds images and starts the services. This is useful after changing dependencies or a Dockerfile. Normal Python and frontend source edits are mounted from your computer and generally do not need an image rebuild.

### Check status and view logs

```sh
docker compose ps
docker compose logs -f
```

`ps` shows service state and port mappings. `logs -f` follows logs from both services; press Ctrl+C to stop following logs (the containers continue running if started with `-d`). To follow one service:

```sh
docker compose logs -f backend
docker compose logs -f frontend
```

### Open a shell in a running container

```sh
docker compose exec backend sh
docker compose exec frontend sh
```

Both images provide `sh`. The project directory inside each container is `/app`. For example, to run a one-off Django command without opening a shell:

```sh
docker compose exec backend python manage.py check
```

### Code changes and hot reloading

Compose bind-mounts `./mila_backend` to `/app` in the backend and `./mila-frontend` to `/app` in the frontend. Django's `runserver` watches for Python changes; Next.js runs its development server, with file polling enabled for Docker. Changes should appear without rebuilding the images. The frontend's `node_modules` and `.next` directories use named Docker volumes so the source bind mount does not hide the dependencies installed in the image.

## 7. Troubleshooting

### Docker is not running

If a command says it cannot connect to Docker, start Docker Desktop or Docker Engine and check again:

```sh
docker info
```

### A port is already in use

The frontend's host port defaults to `3001`. If that port is occupied, set a different `FRONTEND_PORT` in `.env`, for example:

```dotenv
FRONTEND_PORT=3002
CORS_ALLOWED_ORIGINS=http://localhost:3002,http://127.0.0.1:3002
```

Then recreate the services:

```sh
docker compose down
docker compose up --build
```

Open the frontend at `http://localhost:3002`. Django is mapped to host port `8000` with no Compose variable for changing it. If port 8000 is occupied, stop the other process/container before starting MILA.

### PostgreSQL connection fails

Check that `DATABASE_URL` in the root `.env` is correct, belongs to your own database, and includes the provider's required SSL options. Check that the cloud database is running and permits network connections from your current network. Then recreate the backend so Compose reloads `.env` values:

```sh
docker compose up -d --force-recreate backend
docker compose logs -f backend
```

Do not share the URL in logs or support messages because it contains credentials. `docker compose exec backend python manage.py check` checks Django configuration, but does not prove the database is reachable. A database-backed command such as `migrate` requires a working connection.

### Missing or stale environment values

Confirm the `.env` file is at the repository root (next to `docker-compose.yml`) and has the exact variable names shown above. After editing it, recreate the relevant service:

```sh
docker compose up -d --force-recreate backend
```

Compose supplies development defaults for the other settings. An empty `DATABASE_URL` selects SQLite, which may not contain the team's shared data.

### Image build fails

Check network access to Docker image registries and package registries, then retry:

```sh
docker compose build --no-cache
```

If the build still fails, inspect the full build output for the failing dependency or Docker step. Do not modify dependency versions as a local workaround without coordinating with the team.

## 8. Team conventions

- Each developer connects to their own cloud PostgreSQL database through `DATABASE_URL`.
- No local PostgreSQL container is required; Compose contains only `backend` and `frontend`.
- The database lead manages shared models and migration files.
- Do not run `makemigrations` or independently modify shared models. Apply committed migrations with `docker compose exec backend python manage.py migrate`.
- No seed fixture or seed command is currently present in this repository. Ask the database lead for the team's standardized seed data procedure if you need it.
- Docker configuration is maintained centrally in the root `docker-compose.yml`, the service Dockerfiles, and their `.dockerignore` files. Keep personal credentials in your ignored `.env` file and never commit it.
