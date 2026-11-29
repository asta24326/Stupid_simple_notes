FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Syntax
#
# FROM image:tag = base image to start from
#   python = official Python image on Docker Hub
#   3.14   = Python version, the same as in CI
#   slim   = reduced Debian without compilers and extra tools
#
# ENV NAME=value = environment variable, exists at build time and in the running container
#   \ at the end of a line = the instruction continues on the next line
#   PYTHONUNBUFFERED=1        = write output at once, no buffer (logs appear in docker logs immediately)
#   PYTHONDONTWRITEBYTECODE=1 = compile as usual, but do not save the bytecode cache (.pyc) to disk


WORKDIR /srv/backend
# WORKDIR /path = working directory, the base for the next instructions (created if missing)
#   /srv/backend, so db/migrations ends up in /srv/db/migrations, where migrate.py (parents[2]) expects it

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
# COPY source destination = copy files from the build context (repository root) into the image
#   ./ = current WORKDIR
#   only requirements.txt first: the install layer is rebuilt only when dependencies change (layer cache)
#
# RUN command = run a command at build time and keep the result as an image layer
#   pip install -r file  = install the packages listed in the file
#   --no-cache-dir       = do not keep pip's download cache in the image (smaller image)

RUN useradd --system --user-group --no-create-home --shell /usr/sbin/nologin app
# RUN useradd ... app = create a Linux user to run the app (not root)
#   --system          = service account, not for people
#   --user-group      = also create a group with the same name
#   --no-create-home  = no home directory
#   --shell /usr/sbin/nologin = login is refused (nobody can open a shell as this user)

COPY backend/app ./app
COPY db/migrations /srv/db/migrations
# COPY backend/app ./app = relative destination: /srv/backend/app
# COPY db/migrations /srv/db/migrations = absolute destination (starts with /)
#   files stay owned by root: readable by the app user, but the app cannot modify its own code

USER app
EXPOSE 8000
# USER app = from here on (and in the running container) run as this user, not root
#   placed after all RUN steps that need root rights
# EXPOSE 8000 = documentation only: the app listens on this port; it does not publish the port

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
# CMD ["program", "arg", ...] = default command of the container (compose can override it)
#   exec form (a list): the program is PID 1 and receives SIGTERM directly = graceful stop
#   app.main:app = module app/main.py, object "app" inside it
#   --host 0.0.0.0 = listen on all interfaces of the container