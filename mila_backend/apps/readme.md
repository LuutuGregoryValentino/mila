# Applications Directory (`apps/`)

This directory houses all modular domain applications for the **MILA backend**. We follow a **multi-app architecture** to keep feature logic isolated, simplify team collaboration, and minimize code conflicts across the repository.

---

## Architecture Overview

Instead of putting all models, views, and logic into a single monolithic Django app, **each major system feature lives in its own app** inside this folder.

```text
mila_backend/
└── apps/
    ├── <your_app_name>/
    │   ├── __init__.py
    │   ├── admin.py
    │   ├── apps.py
    │   ├── models.py
    │   ├── serializers.py
    │   ├── views.py
    │   └── urls.py
    └── readme.md
```

---

## Initializing Your Assigned App

When starting work on your feature module:

**1. Create the app folder and run `startapp`**

```bash
mkdir apps/<app_name>
python manage.py startapp <app_name> apps/<app_name>
```

**2. Configure app registration (`apps.py`)**

Make sure the `name` attribute includes the `apps.` prefix so Django locates it correctly within this subfolder:

```python
from django.apps import AppConfig

class YourAppConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.<app_name>'
```

**3. Register in project settings**

Add `'apps.<app_name>'` to `INSTALLED_APPS` inside `config/settings.py`.

---

## ⚠️⚠️⚠️ Database & Migration Rules ⚠️⚠️⚠️

These rules exist to prevent split migration trees, broken schema states, and `git merge` conflicts across the team. **They are not optional.**

### 1. Schema ownership (`models.py`)
- All database schema design, field changes, and relationships across **every** app are owned and approved solely by **Norbert (Database Lead)**.
- Need a new field, relation, or table? **Coordinate with Norbert first** so it can be integrated into the master schema — don't just write it into your `models.py`.

### 2.🚫🚫🚫 Migrations 🚫🚫🚫
- Do **not**🚫 run `python manage.py makemigrations`.
- Do **not**🚫 commit migration files.
- Migration files are generated, tested, and committed **exclusively by Norbert** to keep the database history unified.

### 3. What's actually yours to build
You're fully responsible for, within your own app:
- `serializers.py`
- DRF viewsets / views (`views.py`)
- Business logic
- URL routing (`urls.py`)
- Tests

All of the above should **reference the models Norbert has already established**  you build on top of the schema, you don't design it.

---

## ✅ Quick Checklist Before You Push

- App lives inside `apps/<app_name>/`
- `apps.py` uses the `apps.<app_name>` prefix
- App is registered in `INSTALLED_APPS`
- No `makemigrations` run, no migration files committed
- Any new/changed model fields were coordinated with Norbert first
- Your views/serializers/urls/tests reference the approved models only