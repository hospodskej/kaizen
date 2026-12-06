# deploy: running Kaizen in Docker

The whole server side (backend with the built web app, ML service, MQTT broker) runs in
containers. The same files run on your laptop and on a server, so "moving to a server" is
just running the same commands somewhere else.

```
compose.yaml             the services, their isolation and their healthchecks
.env.example             per-machine settings (copy to .env, which is git-ignored)
mosquitto/mosquitto.conf MQTT broker settings
```

To *run* Kaizen, a machine only needs **Docker, git and make**. Node, Go and Python are
needed only for development (live reload, tests): the images build everything inside
containers.

## 1. Install Docker (Ubuntu-based Linux, e.g. Tsurugi)

Docker's own packages are newer than the distribution's. They are built per Ubuntu
release, so first check which one your system is based on:

```bash
grep UBUNTU_CODENAME /etc/os-release
```

It should print a name such as `jammy` (22.04) or `noble` (24.04). Then:

```bash
sudo apt update
```

If `apt update` reports errors about *other* repositories (for example an expired key,
`EXPKEYSIG`), carry on: they don't affect the packages below. Fix those keys separately.

```bash
sudo apt install -y ca-certificates curl git make
```

```bash
sudo install -m 0755 -d /etc/apt/keyrings && sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
```

```bash
. /etc/os-release && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${UBUNTU_CODENAME} stable" | sudo tee /etc/apt/sources.list.d/docker.list
```

```bash
sudo apt update
```

```bash
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

To use `docker` without `sudo`, add yourself to the `docker` group, then log out and back
in. Be aware that this group is effectively root on the machine. Skipping it is fine:
prefix the commands below with `sudo`.

```bash
sudo usermod -aG docker $USER
```

Check: `docker run --rm hello-world`.

## 2. Run it

From the repository root:

```bash
cp deploy/.env.example deploy/.env
```

```bash
make up
```

The first build takes a few minutes. Later ones take seconds, because Docker caches each
step. `make up` waits until every service reports healthy, then prints the address:
http://127.0.0.1:8080.

| Command | Does |
|---|---|
| `make up` | Build the images from the current code and (re)start whatever changed |
| `make ps` | List the services and their health |
| `make logs` | Follow the logs (Ctrl+C stops following, not the services) |
| `make down` | Stop and remove the containers. Volumes (data) are kept. |

The services restart by themselves after a crash or a reboot, until you run `make down`.

## How it's isolated

Every container:

- runs as an unprivileged user, never root
- has a read-only filesystem, so it can't modify its own programs
- has all of root's special powers (capabilities) dropped, and can never gain new ones
- keeps at most 30 MB of logs

Network: only the backend is published, and only on 127.0.0.1 by default. The ML service
has no published port at all; only the other containers can reach it. MQTT is published
on 127.0.0.1 only, until devices have passwords and TLS.

## Data and backups

Everything that must survive lives in **named volumes**: `kaizen_kaizen-data` (your
planner) and `kaizen_mqtt-data` (the broker). Containers and images are disposable: `make down` and a
rebuild never touch volumes. Only `docker volume rm` or `docker compose down -v` deletes
them.

To back up your planner to a file in the current folder (the same works for
`kaizen_mqtt-data`):

```bash
docker run --rm -v kaizen_kaizen-data:/data:ro -v "$PWD":/backup alpine:3.22 tar czf /backup/kaizen-data.tgz -C /data .
```

To restore it (with the stack stopped):

```bash
docker run --rm -v kaizen_kaizen-data:/data -v "$PWD":/backup alpine:3.22 tar xzpf /backup/kaizen-data.tgz -C /data
```

The backup holds your personal data: keep it somewhere private.

## 3. Moving to a server

On the server (any Linux with Docker, set up as in step 1):

1. `git clone` the repository and `cd` into it.
2. `cp deploy/.env.example deploy/.env`
3. Copy your volume backups over (`scp`) and restore them, as above.
4. `make up`

To update later: `git pull && make up`.

To ship prebuilt images instead (for a small or offline server), build on the laptop and
stream the images over SSH:

```bash
docker save kaizen-backend kaizen-ml | gzip | ssh you@server 'gunzip | docker load'
```

Then run `docker compose -f deploy/compose.yaml up -d` on the server.

## Before exposing it

Kaizen has **no login yet**, so keep it unreachable from other machines:

- **Reach it remotely through Tailscale, not an open port.** Keep `KAIZEN_BIND=127.0.0.1`,
  and let Tailscale serve it to your own devices only, with HTTPS:
  `sudo tailscale serve --bg 8080`.
- Set `KAIZEN_BIND=0.0.0.0` (every network interface) only once there is a login and HTTPS
  in front.
- Before any real device connects to MQTT: per-device passwords, ACLs and TLS (see
  `mosquitto/mosquitto.conf`).
- On a server: enable the firewall (`sudo ufw allow OpenSSH && sudo ufw enable`).

  Docker's published ports bypass ufw. That's one more reason to publish on 127.0.0.1 only.
