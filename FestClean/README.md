# FestClean — AI-Powered Smart Festival Waste Management

A Flask mini-project with student/admin accounts, AI-assisted waste image classification, report tracking, cleaning assignments and category analytics.

## Requirements
- Windows 10/11
- Python 3.11 recommended
- Internet connection for the first AI model download
- About 5–8 GB free disk space recommended for Python packages and cached models (actual use varies)

## Run on Windows (PowerShell)

1. Extract `FestClean.zip`.
2. Open the extracted `FestClean` folder in VS Code.
3. Open **Terminal → New Terminal**.
4. Create a virtual environment:

   ```powershell
   py -3.11 -m venv venv
   ```

5. Activate it:

   ```powershell
   .\venv\Scripts\Activate.ps1
   ```

   If PowerShell blocks activation, run this once in that terminal and activate again:

   ```powershell
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   .\venv\Scripts\Activate.ps1
   ```

6. Install packages:

   ```powershell
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

7. Start FestClean:

   ```powershell
   python app.py
   ```

8. Open **http://127.0.0.1:5000** in your browser.

The first AI detection downloads two Hugging Face models (the waste classifier and CLIP image relevance validator). Keep the terminal open and wait for the model loading messages. Later runs use the local model cache.

## Demo accounts

**Administrator** (created automatically on first run):
- Email: `admin@festclean.local`
- Password: `FestClean@123`

**Student:** Use “Create a student account” on the login screen. Student registration creates a student role only; it cannot create administrators.

For a classroom demo, change the demo admin password before sharing the project beyond your team. The default Flask secret key is also for local demonstration only; set a unique `FESTCLEAN_SECRET` environment variable for deployment.

## Features
- Student registration and login; administrator login
- Role-protected student and admin operations
- AI image relevance check followed by waste category classification
- Non-waste/uncertain images are rejected with a message
- Student waste reports and status tracking
- Admin report management, staff assignment and completion
- Dashboard counts and category analytics
- SQLite persistence for users and report metadata
- Uploaded images are processed in memory and are **not** saved to disk or stored in the database

## Important AI limitation
The app uses pretrained models; the team has not trained a new model. CLIP is used as a first-pass relevance gate and the specialist classifier predicts the waste class. Image models can still make mistakes, particularly on mixed, blurry, distant or unusual images. The UI asks the student to verify the predicted category. Test with a varied set of waste and non-waste images and document the observed results in your project report. Do not claim perfect accuracy.

## Data
The SQLite database `festclean.db` is created automatically in the project folder on first launch. It stores account details (password hashes) and report metadata only. It does not store uploaded photos. Back up this file if you need to preserve demo records. To reset demo data, stop the server and delete `festclean.db`; it will be recreated next time.

## Troubleshooting
- `py is not recognized`: install Python 3.11 and enable “Add Python to PATH”, then reopen VS Code.
- `No module named ...`: activate `venv` and run `pip install -r requirements.txt` again.
- Model download errors: check internet access, retry `python app.py`, and allow Hugging Face downloads through your network.
- Slow first prediction: expected; the models are downloaded and loaded on first use.
- Port 5000 busy: close the other process using it, or change the port in the final `app.run(...)` line of `app.py`.
- The app is intended for local academic demonstration, not public production deployment without additional security hardening.
