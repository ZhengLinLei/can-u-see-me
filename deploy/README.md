# Deploy on the robot's board

The board runs Linux (arm64) with 4 GB of RAM. Two ways to get the image there.

## 1. Build on the board

```bash
git clone <this repo> && cd can-u-see-me
cp .env.example .env                 # set VARIANT, robot adapter, etc.
./scripts/download_models.sh normal  # or mini
./BUILD.sh                           # ./BUILD.sh --mini, ./BUILD.sh --ros
./RUN.sh                             # starts on boot; ./RUN.sh --logs, ./RUN.sh --stop
```

## 2. Build elsewhere and copy it

On your computer (needs Docker buildx for arm64):

```bash
./BUILD.sh --platform linux/arm64
./EXPORT.sh tar                      # -> build/canuseeme_latest.tar.gz
# or: ./EXPORT.sh hub user/canuseeme
```

On the board, with this repo's `config/`, `models/`, `context/` and `.env`:

```bash
gunzip -c canuseeme_latest.tar.gz | docker load
./RUN.sh
```

## Docker Compose instead of RUN.sh

From the repo root:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml --profile normal up -d --build
docker compose --env-file .env -f deploy/docker-compose.yml --profile mini up -d --build
```

Both mount `config/` and `models/` read-only, `context/` read-only (edit
`context/context.txt` on the board and the robot picks it up) and `data/` for its memory.
