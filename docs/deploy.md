# Deploy to AWS (one EC2 server, Docker Compose)

The whole stack runs on one virtual server (EC2) in Docker Compose, the same `docker-compose.yml` as on a laptop plus `docker-compose.prod.yml` with HTTPS. The server clones the branch from GitHub, builds the image itself and serves the site over HTTPS on a free name (DuckDNS).

```
browser ──HTTPS :443──▶ [ Security Group ] ──▶ EC2 (Ubuntu 24.04, Docker)
                                                └─ Compose: caddy ──▶ nginx ──▶ app, db, redis, graphite, grafana (+ migrate once)
you ──SSH :22 (only from your IP)──▶ the same server
app ──HTTPS──▶ NVIDIA API (the model of the assistant)
```

The AWS parts were made in AWS CloudShell (a terminal in the browser with the `aws` command). CloudShell is **not** the server: it only creates the server and the rules around it.

## What was chosen and why

| Choice | Why |
|---|---|
| region `eu-north-1` (Stockholm) | close to the author; any region works, the key pair must be in the same one |
| instance `t3.medium` (2 CPUs, 4 GB) | the memory limits of the stack add up to about 2 GB; measured on the running server: 987 MB used, swap untouched |
| disk 30 GB gp3 | measured: 8 GB used (images 3.2 GB, volumes 0.1 GB, the system and a 2 GB swap file); 20 GB would be enough; a disk cannot be made smaller later, only bigger |
| Ubuntu 24.04 LTS | long support; the image id is read from AWS at the moment of the launch |
| one server, no load balancer | the cheapest thing that shows the whole stack |
| HTTPS with a free name (DuckDNS) and **Caddy** | browsers call plain HTTP "not secure", which scares reviewers; a certificate needs a name, not a bare IP; Caddy gets the Let's Encrypt certificate and renews it by itself, so there is no cron job and no manual step |
| branch `production` as the deploy branch | it is the default branch of the repository, so what the server runs is what a reader sees on GitHub; updating is a merge into `production` and a `git pull` on the server |

## What you need

- an AWS account and a key pair for SSH (EC2 → Key pairs); the private part is a `.pem` file kept on your computer (`chmod 400`), never in git
- the repository is public, so the server clones it without a password
- a key for the model of the assistant (build.nvidia.com), optional

## 1. Firewall (Security Group)

In CloudShell. `<MY_IP>` is the public address of your computer (`curl -s https://checkip.amazonaws.com` on it, not in CloudShell).

```bash
VPC=$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true --query 'Vpcs[0].VpcId' --output text)
SG=$(aws ec2 create-security-group --group-name notes-app-sg \
  --description "Notes app: web and ssh" --vpc-id $VPC --query GroupId --output text)

aws ec2 authorize-security-group-ingress --group-id $SG --protocol tcp --port 80 --cidr 0.0.0.0/0
aws ec2 authorize-security-group-ingress --group-id $SG --protocol tcp --port 22 --cidr <MY_IP>/32
```

Port 80 is open to everyone (the site); port 22 only to one address. Grafana (3000) and the database are **not** opened: Grafana listens on `127.0.0.1` of the server, and the database is only inside the Compose network. If your home address changes, SSH stops working: update the rule.

## 2. The server

```bash
AMI=$(aws ssm get-parameter \
  --name /aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id \
  --query Parameter.Value --output text)

cat > userdata.sh <<'EOF'
#!/bin/bash
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab
apt-get update -y
apt-get install -y git curl ca-certificates
curl -fsSL https://get.docker.com | sh
usermod -aG docker ubuntu
EOF

ID=$(aws ec2 run-instances \
  --image-id $AMI --instance-type t3.medium \
  --key-name notes-key --security-group-ids $SG \
  --block-device-mappings 'DeviceName=/dev/sda1,Ebs={VolumeSize=30,VolumeType=gp3}' \
  --metadata-options HttpTokens=required,HttpEndpoint=enabled \
  --user-data file://userdata.sh \
  --tag-specifications 'ResourceType=instance,Tags=[{Key=Name,Value=notes-app}]' \
  --query 'Instances[0].InstanceId' --output text)

aws ec2 wait instance-running --instance-ids $ID
aws ec2 describe-instances --instance-ids $ID \
  --query 'Reservations[0].Instances[0].PublicIpAddress' --output text
```

| Part | What it does |
|---|---|
| `userdata.sh` | runs once at the first start: a 2 GB swap file (a reserve of memory on the disk, so a build does not die from lack of memory), Docker and Git; `usermod` lets the user `ubuntu` run Docker without `sudo` |
| `HttpTokens=required` | IMDSv2: the data of the server cannot be read by a simple request from a program running on it |
| the tag `Name=notes-app` | to find the server in the console |

The public address changes every time the server is stopped and started (an Elastic IP would keep it, but a public IPv4 address costs a little per hour in any case).

## 3. Log in and start the stack

On your computer (`<SERVER_IP>` is the address printed above):

```bash
ssh -i ~/.ssh/notes-key.pem ubuntu@<SERVER_IP>
```

On the server:

```bash
cloud-init status --wait          # status: done (Docker is installed)
git clone --branch production --single-branch \
  https://github.com/asta24326/Stupid_simple_notes.git notes
cd notes

cp .env.example .env
sed -i "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 16)/" .env
sed -i "s/^GRAFANA_ADMIN_PASSWORD=.*/GRAFANA_ADMIN_PASSWORD=$(openssl rand -hex 16)/" .env
sed -i "s/^GLITCHTIP_DB_PASSWORD=.*/GLITCHTIP_DB_PASSWORD=$(openssl rand -hex 16)/" .env
sed -i "s/^GLITCHTIP_SECRET_KEY=.*/GLITCHTIP_SECRET_KEY=$(openssl rand -hex 32)/" .env
chmod 600 .env

docker compose -f docker-compose.yml up -d --build --wait
```

- `.env` is made on the server with random passwords and is never in git. The GlitchTip values are filled although the tracker is not started: Compose requires them to be set.
- `-f docker-compose.yml` uses only the main file. The local `docker-compose.override.yml` would publish the database port, and the server must not do that.
- `--build` builds the image of the app on the server (the first time it takes a few minutes), `--wait` returns when the containers are healthy.

Check:

```bash
docker compose -f docker-compose.yml ps        # app, db, redis healthy; nginx, grafana, graphite up
curl -s localhost/api/health                   # {"status":"ok"}
```

Then open `http://<SERVER_IP>` in a browser. This first start is plain HTTP; step 4 puts HTTPS on top of it (after that Nginx is no longer published and the site is reached through Caddy).

## 4. HTTPS

A certificate is issued for a **name**, so two things come first: a fixed address and a name that points at it.

**A fixed address (Elastic IP).** The ordinary public address changes after every stop. In CloudShell (`$ID` is the id of the instance):

```bash
ALLOC=$(aws ec2 allocate-address --domain vpc --query AllocationId --output text)
aws ec2 associate-address --instance-id $ID --allocation-id $ALLOC
aws ec2 describe-addresses --allocation-ids $ALLOC --query 'Addresses[0].PublicIp' --output text
```

The old address stops working, log in to the new one. While the server runs, a fixed address costs the same as an ordinary public one; while the server is stopped it still costs a little. Release it when you remove the server (`aws ec2 release-address --allocation-id $ALLOC`).

**A name.** On duckdns.org (sign in with GitHub or Google) choose a free name such as `notes-demo.duckdns.org` and put the fixed address into its IP field. The DuckDNS token is a secret: keep it out of git and out of chat.

**Firewall.** Port 443 is added (and 443/udp for HTTP/3, optional); port 80 stays open: Let's Encrypt checks the name over it, and Caddy redirects visitors from `http://` to `https://`:

```bash
aws ec2 authorize-security-group-ingress --group-id $SG --protocol tcp --port 443 --cidr 0.0.0.0/0
aws ec2 authorize-security-group-ingress --group-id $SG --protocol udp --port 443 --cidr 0.0.0.0/0
```

**On the server**, in the folder `notes`:

```bash
git pull
echo 'DOMAIN=notes-demo.duckdns.org' >> .env       # your name
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build --wait
```

What the second file changes (`docker-compose.prod.yml`):

| Change | Why |
|---|---|
| a new service `caddy` publishes 80 and 443, `Caddyfile` passes everything to Nginx | Caddy asks Let's Encrypt for a certificate for `DOMAIN` at the first start (it takes a few seconds), renews it before it expires and redirects `http://` to `https://` |
| the ports of `nginx` are removed | from outside only Caddy can reach Nginx |
| `nginx/real_ip.conf` is mounted into Nginx | every request now comes from Caddy; the file makes Nginx take the address of the visitor from `X-Forwarded-For` (set by Caddy, a header sent by a visitor is overwritten), so the limit of questions per visitor still counts every visitor apart |
| the volume `caddy_data` | keeps the certificates, so a restart does not ask Let's Encrypt again (it limits how often) |

The main file alone (laptop, CI) does not change: Nginx publishes port 80 and there is no Caddy. Without `DOMAIN` the production file refuses to start with a clear message.

Check from your computer:

```bash
curl -s -o /dev/null -w "%{http_code} -> %{redirect_url}\n" http://notes-demo.duckdns.org/   # 308 -> https://...
curl -s https://notes-demo.duckdns.org/api/health                                            # {"status":"ok"}
```

and open the name in a browser: the lock must show a valid certificate. If the certificate does not come, read `docker compose -f docker-compose.yml -f docker-compose.prod.yml logs caddy`: the usual causes are a name that does not yet point at the server or port 80 closed in the firewall.

## 5. The assistant (optional)

Without a key the assistant answers `503 not configured`, and the rest of the app works: this is the switch. To turn it on, type the key on the server (the input is hidden and does not stay in the shell history):

```bash
read -rs -p "NVIDIA key: " K; echo
printf 'NVIDIA_API_KEY=%s\nLLM_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b\n' "$K" >> .env
unset K
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

The same key is used for the embeddings of the search by meaning (see [agent.md](agent.md)): at this start the one-shot job `index-docs` embeds `README.md` and `docs/*.md`, and a background job of the app embeds the notes. Without a key both do nothing and the stack still starts.

Protection from strangers is described in [agent.md](agent.md): Nginx allows about 6 questions per minute per IP address. Check that Nginx sees the real address of a visitor and that the limit works (from your computer):

```bash
# on the server: the line starts with the visitor's address, not with 172.x.x.x
docker compose -f docker-compose.yml -f docker-compose.prod.yml logs nginx --tail 3

# five answers 422 (the app rejects an empty question, the model is not asked), then 429
for i in $(seq 1 8); do curl -s -o /dev/null -w "%{http_code} " -X POST https://<YOUR_NAME>/api/agent/ask \
  -H 'Content-Type: application/json' -d '{"question":""}'; done; echo
```

## 6. Budget alert

An alert, not a limit: the server does not stop itself, and the data about spending arrive with a delay of up to a day. Expected cost of a server that runs all day: roughly 35–40 USD per month (see the AWS pricing page), so the budget is 40 USD with alerts at 50% and 80% of the spent money and at a forecast above 100%:

```bash
MAIL=you@example.com
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)

cat > budget.json <<EOF
{"BudgetName":"notes-monthly","BudgetLimit":{"Amount":"40","Unit":"USD"},"TimeUnit":"MONTHLY","BudgetType":"COST"}
EOF
cat > notify.json <<EOF
[
 {"Notification":{"NotificationType":"ACTUAL","ComparisonOperator":"GREATER_THAN","Threshold":50,"ThresholdType":"PERCENTAGE"},"Subscribers":[{"SubscriptionType":"EMAIL","Address":"$MAIL"}]},
 {"Notification":{"NotificationType":"ACTUAL","ComparisonOperator":"GREATER_THAN","Threshold":80,"ThresholdType":"PERCENTAGE"},"Subscribers":[{"SubscriptionType":"EMAIL","Address":"$MAIL"}]},
 {"Notification":{"NotificationType":"FORECASTED","ComparisonOperator":"GREATER_THAN","Threshold":100,"ThresholdType":"PERCENTAGE"},"Subscribers":[{"SubscriptionType":"EMAIL","Address":"$MAIL"}]}
]
EOF
aws budgets create-budget --account-id $ACCOUNT \
  --budget file://budget.json --notifications-with-subscribers file://notify.json
```

## Demo data and imitated traffic

The imitated users (`scripts/simulate_users.py`, Compose profile `demo`) create notes that look like the notes of a real person: a title and a paragraph or a list (texts in `scripts/demo_notes.py`, 25 written by hand, and `scripts/demo_notes_more.py`, about 130 more), and add lines like "Update: done." to them. Their actions are 70% reads and 30% writes (create, change, delete). They talk to Nginx inside the Compose network, so the traffic never leaves the server and costs nothing extra: the price of the server does not depend on the number of requests.

**Fill a fresh server with notes (the seeder).** The list shows 50 notes per page, so to show the button "Load more" the server needs more than 50: 140 is a good number (the set has about 160 texts; the note about a trip in 2025, the example for the assistant, is always among them). The job `seed` puts them into an **empty** database before the app starts, and does nothing when the database already has notes, so it is safe to leave it on. Put the number into `.env` of the server before the first start:

```bash
echo 'SEED_NOTES_COUNT=140' >> .env
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build --wait
```

On a server that is already running with an empty database, `docker compose -f docker-compose.yml -f docker-compose.prod.yml run --rm -e SEED_NOTES_COUNT=140 seed` does the same. A database that already has notes (your own, or the notes of an earlier run) is skipped; to add the notes anyway: `... run --rm seed python -m app.seed --count 140 --always` (a second run repeats the texts, so the same note can appear twice). The dates of the notes are spread over the last 30 days.

Every seeded note gets its embedding from the background job (16 notes every 10 seconds, so 140 notes take about 90 seconds), and only then the search by meaning finds it; the search by words works at once.

(The older way, through the API with `scripts/simulate_users.py --seed 140`, still works and creates the notes with the time of now.)

**Traffic for the Grafana dashboard, on demand and limited in time** (the terminal is busy for the given minutes; Ctrl+C stops it, and the users delete their notes at the end):

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile demo run --rm simulator \
  python -u /scripts/simulate_users.py --url http://nginx --users 3 --minutes 30
```

Do not start the simulator with `up -d` and leave it: it sends about 4 requests per second with 7 users, every request writes log lines (the logs of Docker are not rotated yet) and every created note stays in the database (a delete only marks it), so the disk and the notes of the reviewers would be mixed with the bots after some days.

## The demo for reviewers: a button, the dashboard, errors on purpose

The link goes by e-mail and nobody knows when it will be opened, so the reviewer starts the activity himself. The page has two things in its top bar: the button **Start demo** and the link **Dashboard** (Grafana). They work on a laptop (`docker compose up`) and on the server alike; the page asks the service of the demo for its status and hides both if the service does not answer.

What a visitor sees: he presses **Start demo**, for 2 minutes 3 imitated users work on the site (the list of notes fills with notes and empties again, with a countdown on the button), the dashboard in the other tab shows the requests per minute, the answer times, the cache and the notes, and a few errors on purpose: the panel "Errors per minute" gets spikes. When the run is over the users delete their notes.

| Part | What it is |
|---|---|
| `demo-runner` (`scripts/demo_runner.py`, in `docker-compose.yml`) | a small service (the standard library, 64 MB): `POST /api/demo/start` starts `simulate_users.py` with fixed numbers, `GET /api/demo/status` tells the state for the countdown and the address of the dashboard. It has no access to Docker and takes nothing from the visitor |
| the errors on purpose | `POST /api/demo/fail` in the app (`DEMO_ENDPOINTS_ENABLED`, on in `docker-compose.yml`, off in the code when the variable is missing): raises one of **our real errors** (unexpected 500, database busy 503, database unreachable 503, model timeout 504, model unavailable 503) and so goes through the same handlers, log, metrics and tracker report as a real failure. The script calls it directly on the app inside the network; the app publishes no port, and Nginx answers `404` to a visitor who asks for it |
| the link "Dashboard" | the address comes from the service (`DEMO_DASHBOARD_URL`): on a laptop `http://localhost:3000/d/...`, on the server `/grafana/d/...` (set by `docker-compose.prod.yml`); both open without a login |
| Grafana for viewing | an anonymous visitor is a **Viewer** (set in `docker-compose.yml`): sees the dashboard, cannot change it, cannot reach the admin API, Explore is off, nobody can sign up; the admin logs in at `/login` with the password from `.env`. On the server Grafana is reached through Nginx at `/grafana/` (`nginx/grafana_location.conf`); on a laptop its port 3000 is open only to the laptop itself (`127.0.0.1`) |

How a visitor is kept from doing harm:

| Risk | Protection |
|---|---|
| a big or endless load | one run at a time, 2 minutes, 3 users, a pause of 5 minutes after a run, at most 24 runs per day (so at most 48 minutes of activity per day) |
| clicks in a loop | Nginx: 3 starts per minute per visitor (`demo_start`), 30 status requests per minute (`demo_status`) |
| errors on purpose from outside | the route is not passed by Nginx; it exists only where the demo is switched on |
| the server controlled from outside | the service can start one fixed script, nothing else; there is no Docker socket |

The numbers can be changed in `.env` on the server: `DEMO_DURATION_SECONDS` (120), `DEMO_COOLDOWN_SECONDS` (300), `DEMO_DAILY_LIMIT` (24), `DEMO_USERS` (3), `DEMO_FAILURES` (4). If the container of the service is stopped or restarted during a run, the script gets the stop signal and still deletes the notes of its users (checked for a restart and for a forced recreate). The state of the rules (a run in progress, the pause, the count of the day) lives in the memory of the service, so a restart of the service starts the day again; only the owner can restart it.

To see what the reviewer sees, open the site on the server, press **Start demo** and then **Dashboard** (a new tab).

## Update the running site

Merge into `production`, then on the server:

```bash
cd notes
git pull
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

The first start after a change of the database image or of a service also runs the one-shot jobs `migrate` and `index-docs` (they exit with 0 when they are done; see `docker compose ... ps -a`).

**A server that was cloned from another branch** (the clone has `--single-branch`, so `git fetch` does not know `production`):

```bash
git remote set-branches --add origin production
git fetch origin
git checkout production
git pull
```

A change only in `frontend/` or `nginx/default.conf` needs no build: Nginx reads the folder `frontend/` directly (`git pull` is enough; for the Nginx config also `docker compose -f docker-compose.yml -f docker-compose.prod.yml restart nginx`).

## Grafana

Grafana listens only on `127.0.0.1:3000` of the server. Open it through an SSH tunnel:

```bash
ssh -i ~/.ssh/notes-key.pem -L 3000:localhost:3000 ubuntu@<SERVER_IP>
```

and then `http://localhost:3000` on your computer. The password is the value of `GRAFANA_ADMIN_PASSWORD` in `.env` on the server (`grep GRAFANA_ADMIN_PASSWORD .env`).

## Stop, start and remove

| Action | How | Result |
|---|---|---|
| stop (save money) | EC2 console → Stop instance (or `aws ec2 stop-instances --instance-ids $ID`) | the disk stays and costs a little; the public address is released |
| start | Start instance | the fixed address stays (the name keeps working); the containers come back by themselves (`restart: unless-stopped`) |
| smaller server | stop, change the instance type, start | no data lost; `t3.small` (2 GB) is probably enough for the measured 1 GB, but it was not tried |
| remove everything | `aws ec2 terminate-instances --instance-ids $ID`, release the fixed address (`aws ec2 release-address --allocation-id $ALLOC`), delete the security group and the budget | the disk with the data is deleted with the server; a forgotten fixed address keeps costing |

## Limits of this deploy

- **The demo button is public**: anyone who opens the site can start the imitated users, within the limits above. The worst case is 48 minutes of light traffic a day; the price of the server does not depend on the traffic. During a run the notes of the bots are visible in the common list of notes (and a bot may delete a note a visitor has just opened: the bots delete only their own notes).
- **The error tracker (GlitchTip) is not shown**: it has no read-only role, so a public view would need a proxy that blocks all changes, a second name and a manual first setup; the dashboard shows the errors, GlitchTip is a possible next step.
- **A free name** (DuckDNS) is enough for a valid certificate, but it is not an own domain: it depends on that service.
- **No backups.** The database lives in a Docker volume on the disk of the server; if the server is removed, the data are gone.
- **One server**, no redundancy; the image is built on the server, not pulled from a registry.
- **The assistant** sends the questions to a third-party service (the free trial endpoint of NVIDIA, which may use what is sent).
- **The limit per visitor** is per IP address: people behind one shared address share it.
- SSH is open only to one address; when that address changes the rule must be updated.
