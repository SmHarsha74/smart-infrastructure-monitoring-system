# SmartInfra Monitor

Infrastructure development monitoring built with Flask, SQLite and YOLO-based
computer vision. Projects collect site photos and videos, run object detection /
tracking, and surface progress, alerts and reports.

## Run locally

```powershell
# from the project folder
venv\Scripts\activate
python app.py
```

Open <http://127.0.0.1:5000>.

> The first run loads the YOLO model in `yolo11m.pt`; startup can take a moment.

## Main screens

| Route | Purpose |
| --- | --- |
| `/dashboard` | Portfolio KPIs, charts, priority alerts and quick actions |
| `/projects` | Create, search, filter and open projects |
| `/project-monitoring/<id>` | Per-project status and media gallery |
| `/upload` | Drag-and-drop media upload with AI analysis results |
| `/media` | Searchable gallery of all uploaded media |
| `/ai-analysis` | Re-run detection across a project's media |
| `/alerts` | Projects marked at risk or delayed |
| `/reports` | Printable portfolio report |
| `/reports/export.csv` | Download the project portfolio as a CSV file |
| `/settings` | Profile, password, appearance, notification, workspace and data preferences |

## UI structure

- `static/css/app.css` — design tokens and the shared component system
  (sidebar, top bar, cards, badges, progress, tables, forms, auth pages, print).
- `static/js/app.js` — responsive sidebar, flash dismissal, collapsible panels,
  gallery/project filtering, upload preview and password toggles.
- `templates/base.html` — shared application shell with active navigation.
- `templates/macros.html` — inline SVG icons, status badges, progress bars.
- `templates/login.html` / `register.html` — standalone split-screen auth layout.

## Notes

- Progress thresholds: below 40% is **Delayed**, 40–69% is **At Risk**, 70%+
  is **On Track**.
- AI activity scores are estimates of visible activity, not verified
  construction completion or safety compliance.
- Uploads are limited to 512 MB per request (`MAX_CONTENT_LENGTH`).
- Per-account preferences (accent colour, density, start page, date format,
  notification switches and sidebar options) are stored in the `user_settings`
  table and applied on every request.
- `/settings/export` downloads a JSON copy of your profile, preferences,
  projects and media index.
