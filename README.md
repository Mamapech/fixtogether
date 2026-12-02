# FixTogether

A web app for reporting broken roads. People take a photo of a pothole or crack, pin it on a map and send it in. A model I trained looks at the photo and says whether the road is actually damaged, what kind of damage it is, how bad it is, and roughly how much the repair will cost. The local office then approves the case, sends a repair team, checks the before/after photos and closes the job. The person who reported it can follow every step and rate the repair at the end.

This started as a group project in my Systems Analysis and Design class. We wrote the analysis (DFD, use cases, class/state/sequence diagrams, data dictionary) and built a prototype. My part was the AI damage assessment. Afterwards I rebuilt the whole system in Python on my own so every function from the report actually works, with a real PostgreSQL database behind it.

Backend is FastAPI with Jinja templates, the database is PostgreSQL (psycopg 3, plain SQL), and the model is a ResNet18 fine-tuned with PyTorch.

![officer dashboard](docs/screenshots/dashboard.png)

## What it does

There are three kinds of users.

**Citizens** can

- sign up with their national ID and phone number, then confirm with a 6 digit OTP
- report damage: photo (or a sample photo), description, an optional voice note for people who don't like typing, GPS button and a draggable pin on a map that switches between a street map and a satellite view (OpenStreetMap and Esri imagery)
- see the AI result right away before sending, including a heatmap of where the model "looked"
- follow all their cases with a timeline of every status change, cancel a case that hasn't been reviewed yet
- get notifications when something changes, and rate the repair (1 to 5 stars) after the case is closed

**Officers** (the local office, e.g. a municipality) get a dashboard with

- KPI cards: total cases, waiting for review, being repaired, closed, approved budget, average rating
- a map of every case in their area, colored by status, with the same street/satellite toggle, and a donut chart of severity from the AI reports
- a case table with a status filter
- approve / reject / cancel a case, or ask the AI to evaluate the photo again
- issue a work order: pick a repair team, set the budget (prefilled with the AI estimate), deadline and instructions
- inspect finished work with before and after photos side by side, then either close the case or send it back for fixes
- monthly history (cases in, cases closed, budget)

**Repair teams** see only their own work orders, filtered by status. They can open navigation to the spot, start the job, and submit a photo of the finished repair with notes. If the officer sends it back, the reason shows up on the card.

Each case is routed automatically to the office whose area covers the GPS point (distance from the office's center, with a radius per office).

| Report with AI preview | Case detail and AI report |
| --- | --- |
| ![](docs/screenshots/report.png) | ![](docs/screenshots/case.png) |
| Case history | Repair team work orders |
| ![](docs/screenshots/history.png) | ![](docs/screenshots/technician.png) |

## The AI part

This is the part I'm responsible for, so here is how it works in more detail.

### What the model answers

For each photo the model gives a probability for every class it was trained on. The default classes are `normal`, `pothole`, `crack` and `depression` (sunken road surface), but it simply uses whatever folder names are in the dataset.

From those probabilities the app answers three questions:

1. **Is the road damaged?** I add up the probabilities of all the damage classes. If that's 0.5 or more, it's damaged. So a photo that is 30% crack and 30% pothole still counts as damaged, even though `normal` might be the single biggest class.
2. **What kind of damage?** The damage class with the highest probability.
3. **How sure is it?** The probability behind the yes/no decision. If it's below `CONFIDENCE_THRESHOLD` (0.6 by default), the case is flagged "should be checked again" for the officer.

### Where the damage is and how bad it is

A plain classifier can't tell you where the damage is, so I use **Grad-CAM** on the last convolution block of the ResNet. It takes the gradient of the chosen damage class with respect to that block's feature maps, uses it to weight the maps, and gives a heatmap of which parts of the photo pushed the model toward that answer. That heatmap is what you see overlaid on the photo.

From the heatmap I take the share of pixels above 0.5 as the damaged area, and the center of those pixels to say where it is in the photo (for example "lower left").

Severity comes from that area with different cut-offs per damage type (`ai/estimate.py`), e.g. for a pothole: under 8% is low, 8 to 20% medium, 20 to 35% high, above that critical. A crack has to cover more of the photo to count as severe.

The budget is `base cost + damaged m² × cost per m² for that type × severity factor`, rounded to 500 baht. Damaged m² is the area share times how much road a normal phone photo covers (about 9 m²). Repair days come from severity. All of these numbers are constants in one file so they're easy to change. They are rough estimates for the officer to start from, not real engineering costs, and the officer can always change the budget.

Finally the app writes a short description in Thai, like "พบหลุมบ่อ บริเวณส่วนล่างด้านซ้ายของภาพ กินพื้นที่ประมาณ 18% ของภาพ ความรุนแรงระดับสูง (มั่นใจว่าเสียหาย 94%)", plus a suggested repair method for that type and severity.

### Training

`ai/train.py` does transfer learning from ImageNet:

1. Freeze the whole ResNet18 and train only a new last layer for a few epochs (`--head-epochs`, default 3). The pretrained features already know edges and textures, so this part learns fast.
2. Unfreeze `layer3` and `layer4` and keep training with a 10x smaller learning rate so the model adapts to road textures without forgetting what it learned.

Other details:

- augmentation: random crop, flip, small rotation, brightness/contrast changes (photos are taken in different light and angles)
- class weights in the loss, so a class with fewer photos doesn't get ignored
- the dataset is split 70/15/15 per class (or use your own `train/ val/ test/` folders)
- it keeps the checkpoint with the best validation accuracy and stops early if validation stops improving
- at the end it tests on the held-out test set and prints accuracy, precision/recall/F1 per class, the confusion matrix, and two numbers that matter more here: damaged vs not damaged accuracy, and the share of damaged roads the model called normal (the mistake I care most about, because that case could be ignored)

The checkpoint saves the class names and training info with the weights, so the app doesn't need any extra config.

### Data

Put photos in one folder per class:

```
data/road_damage/
  normal/       good road
  pothole/
  crack/
  depression/
```

A few hundred photos per class is a reasonable start. Public datasets that work well are RDD2022 (road damage from 6 countries, you'd crop the labelled boxes into images) and the pothole classification sets on Kaggle. Photos from your own area help a lot because roads look different everywhere.

If you just want to check that everything runs, `python -m ai.make_demo_data` draws fake road images (gray noise with drawn cracks and holes). A model trained on those works on the sample images in the app but is useless on real photos, so only use it for testing.

## Running it locally

You need Python 3.11+ and PostgreSQL 14+.

### 1. Database

Create an empty database:

```bash
createdb -U postgres fixtogether
```

or run `docker compose up -d` to start Postgres in Docker (user/password `postgres`/`postgres`). Don't run both: the Docker one also uses port 5432.

If you installed Postgres with the EnterpriseDB installer on macOS, `psql` and `createdb` aren't on your PATH. They're in `/Library/PostgreSQL/<version>/bin/`, so use the full path, for example:

```bash
/Library/PostgreSQL/18/bin/createdb -h localhost -U postgres fixtogether
```

### 2. Install

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

Open `.env` and set `DATABASE_URL` to your real Postgres user and password. The password is the one you chose when you installed Postgres (the same one pgAdmin asks for), not necessarily `postgres`. The example uses `postgres`/`postgres`, which only matches the Docker setup; with any other install you'll get `password authentication failed` until you change it. Also change `SECRET_KEY`, and `ADMIN_PASSWORD` if you want the officer accounts to have their own password.

### 3. Train the model

With real photos:

```bash
python -m ai.train --data data/road_damage
```

Or just to try the app:

```bash
python -m ai.make_demo_data --out data/demo
python -m ai.train --data data/demo --epochs 10
```

On a laptop CPU this takes a few minutes for a small dataset. A GPU is used automatically if there is one. The model is saved to `ai/weights/road_damage.pt` and the training history to `ai/weights/road_damage.json`.

To check a trained model on another folder of photos:

```bash
python -m ai.evaluate --data path/to/photos
```

The trained model isn't in the repository (`ai/weights/*.pt` is in `.gitignore` because it's about 40 MB), so after cloning you need to train one or copy `road_damage.pt` into `ai/weights/` yourself.

The app still works without a model. Cases are saved without an AI report and the officer can run the AI later from the case page.

### 4. Create tables and sample data

```bash
python -m scripts.setup_db
```

This creates all the tables, two offices, three repair teams, two citizens and six sample cases in different states (it runs the real AI on them if a model exists). Running it again resets everything. Use `--empty` to skip the sample cases.

### 5. Start

```bash
uvicorn app.main:app --reload
```

Open http://localhost:8000. Demo accounts:

| Role | Username | Password |
| --- | --- | --- |
| Citizen | `somchai`, `paada` | `demo1234` |
| Officer | `officer01` (Sriracha), `officer02` (Bang Phra) | `ADMIN_PASSWORD` from `.env` (`demo1234` in `.env.example`) |
| Repair team | `tech01`, `tech02`, `tech03` | `demo1234` |

When you sign up a new account, the OTP is printed in the server log and shown on the page, since there's no SMS provider connected (`SMS_MODE=console`).

### Tests

```bash
createdb -U postgres fixtogether_test
pytest
```

The tests cover the state rules, the cost estimate, the metrics, sign up with OTP, and one case going through the whole flow (report, approve, assign, start, submit, send back, resubmit, close, rate). They use a separate database (`TEST_DATABASE_URL`) and skip the database tests if it isn't there.

## Troubleshooting

- **`password authentication failed for user "postgres"`**: the password in `DATABASE_URL` is wrong. Put in the one you set when you installed Postgres.
- **"This site can't be reached" on localhost:8000**: uvicorn isn't running. Start it with `uvicorn app.main:app --reload` (virtualenv activated) and keep that terminal open.
- **`address already in use`**: another uvicorn is already on port 8000. Stop it, or start this one with `--port 8001`.
- **`database "fixtogether" does not exist`**: create it again with `createdb`, then run `python -m scripts.setup_db`.
- **Login hangs or gives a 500 right after you fixed the database**: the server still holds its old connections. Restart uvicorn.
- **Grey map tiles**: usually an ad blocker on localhost, or no internet. The tiles come from OpenStreetMap and Esri.
- **The AI box says there is no model (ยังไม่มีโมเดล AI)**: there's no `ai/weights/road_damage.pt` yet. Run `python -m ai.train` first (see step 3).
- **Running `python -m scripts.setup_db` again** wipes all data and puts back only the sample data.

## How the system fits together

```
browser ──> FastAPI routes ──> services ──> PostgreSQL
                                  │
                                  └──> ai/analyzer.py (PyTorch model + Grad-CAM)
```

- `app/routes/` has one file per user type plus auth and a small JSON API (`/api/analyze` for the live preview, `/api/model` for model status, docs at `/api/docs`)
- `app/services/` holds the actual logic: creating cases, moving them through statuses, work orders, OTP, matching a GPS point to an office, notifications, dashboard numbers
- `app/status.py` is the state machine from our state diagrams. Every status change goes through it, so a case can't jump from "waiting for review" to "closed" no matter what request comes in
- `ai/` is separate from the web app and can be used on its own

### Case status

```
pending_review ──approve──> case_created ──work order──> assigned ──start──> in_progress
      │                          │                                               │
   reject / cancel            cancel                                          submit
      v                          v                                               v
 rejected / cancelled        cancelled          closed <──pass── under_inspection
                                                                   │      ^
                                                                 revise  resubmit
                                                                   v      │
                                                                  revision ┘
```

Work orders have their own smaller version: assigned, in_progress, submitted, revision, closed.

### Database

The tables follow the data dictionary from our report: `users`, `citizens`, `organizations`, `technicians`, `damage_reports`, `ai_reports`, `work_orders`, `repair_results`, `feedbacks`. I added `case_logs` (the timeline), `notifications` and `otp_codes`. IDs look like the ones in the report (`CASE-0001`, `WO-0001`, `TECH-001`) and come from Postgres sequences.

A few things worth pointing out:

- every status change locks the row first (`SELECT ... FOR UPDATE`) inside a transaction, so two people clicking at the same time can't push a case into a wrong state
- a case can have several AI reports (one per evaluation) and the newest one is shown
- all SQL uses parameters, passwords are hashed with bcrypt, OTP codes are stored as HMAC hashes with an expiry and attempt limit
- uploaded photos are opened with Pillow and saved again as JPEG, so anything that isn't a real image is rejected
- the login cookie is signed, and "remember me" keeps it for 30 days

## Project structure

```
ai/                 model, training, evaluation, Grad-CAM, severity and cost rules
app/
  routes/           pages and API
  services/         business logic
  templates/        Jinja pages
  static/           CSS, JS (basemap.js sets up the street/satellite maps), sample photos, Leaflet and Chart.js
db/schema.sql       tables
scripts/            setup_db.py (tables + sample data), make_samples.py
tests/
```

## What I'd do next

- train on a bigger set of real Thai road photos and compare with a small object detector like YOLO, which gives boxes instead of a heatmap
- use the before/after photos to check the repair automatically
- real SMS and push notifications
