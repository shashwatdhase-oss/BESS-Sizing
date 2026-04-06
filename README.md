# BESS Sizing Calculator

A Battery Energy Storage System (BESS) sizing and simulation tool built with a self-contained Flask backend (serves its own HTML UI) and an optional Next.js frontend.

---

## 📁 Project Structure

```
bess_calculator/
├── app.py              # Self-contained Flask app (backend + embedded HTML UI)
├── next.config.js      # Next.js API proxy config (if using Next.js frontend)
├── package.json        # Next.js dependencies (if using Next.js frontend)
├── tsconfig.json       # TypeScript config (if using Next.js frontend)
└── README.md
```

---

## 🚀 Quickstart (Standalone Flask — Recommended)

The simplest way to run the calculator is the all-in-one Flask app:

### Step 1 — Install Python dependencies
```bash
pip install flask openpyxl
```

### Step 2 — Run the app
```bash
python app.py
```

### Step 3 — Open in your browser
```
http://localhost:5050
```

That's it. No Node.js required for the standalone version.

---

## 🌐 Optional: Next.js Frontend

If you prefer the Next.js frontend (separate React UI):

### Step 1 — Start the Flask backend (in one terminal)
```bash
pip install flask openpyxl
python app.py
# → Running on http://localhost:5050
```

### Step 2 — Install Node dependencies
```bash
npm install
```

### Step 3 — Run in development mode
```bash
npm run dev
# → Open http://localhost:3000
```

### Step 4 — Build for production
```bash
npm run build
npm start
```

---

## ⚙️ How the proxy works

`next.config.js` rewrites:
- `/api/calculate` → `http://localhost:5050/calculate`
- `/api/export`    → `http://localhost:5050/export`

---

## 🛠 Requirements

- Python 3.8+
- pip packages: `flask`, `openpyxl`
- Node.js 18+ and npm 9+ (only if using the Next.js frontend)

---

## 📊 Features

- BESS container sizing calculation
- 26-year performance simulation with degradation model
- Up to 5 augmentation events (auto-optimised scheduling)
- Round-trip efficiency (RTE) analysis
- Excel report export
- Interactive charts (dischargeable capacity vs guarantee)
