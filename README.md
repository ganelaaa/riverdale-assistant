# Riverdale Park Code Assistant: setup guide

A web app that runs on your laptop. An officer describes what they saw, and the app shows the
Town Code Chapter 67 (Property Maintenance Code) subsections that may apply, with the exact
wording, a reason, the PDF page, and an "I don't know" answer when nothing fits.

It follows Vanessa's plan:

| Vanessa's step | File |
| --- | --- |
| Split Chapter 67 into numbered subsections (id, title, full text, page number). Split long ones into smaller chunks that keep their id | `prepare_data.py` |
| Make an embedding for each chunk with all-MiniLM-L6-v2 and store it locally | `build_embeddings.py` |
| Embed the description, use cosine similarity, take the top 5 subsections | `search.py` |
| Pass those 5 and the description to an LLM to find potentially applicable violations, explain why, and cite the code | `llm.py` (Gemini free tier) |
| (Optional) compare with a keyword approach | `evaluate.py` |

Other files: `app.py` runs the website, `templates/index.html` is your prototype design,
`test_set.csv` holds your test cases, `.env` holds your settings and API key.

---

## Part A: One-time setup (about 30 minutes)

### 1. Install Python
- Go to **python.org/downloads** and install **Python 3.12**.
- **Windows:** on the first install screen, tick **"Add python.exe to PATH"** before clicking Install.
- **Mac:** run the installer, then open the Python 3.12 folder in Applications and double-click **Install Certificates.command**.

### 2. Set up VS Code
- Open VS Code. Click the Extensions icon on the left (four squares), search **Python**, and install the one by Microsoft.
- Unzip `riverdale-assistant.zip` somewhere easy, like your Documents folder.
- In VS Code: **File > Open Folder** and choose the `riverdale-assistant` folder.
- Open a terminal: **Terminal > New Terminal**. All the commands below go in this terminal.

### 3. Create a virtual environment
This keeps the project's libraries separate from the rest of your computer.

**Windows:**
```
python -m venv .venv
.venv\Scripts\activate
```
If you see an error about "running scripts is disabled", run this once, then try the activate line again:
```
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

**Mac:**
```
python3 -m venv .venv
source .venv/bin/activate
```

You'll know it worked when the terminal line starts with **(.venv)**.
If VS Code asks "We noticed a new environment… select it for the workspace?", click **Yes**.

### 4. Install the libraries
```
pip install -r requirements.txt
```
This takes a few minutes. It downloads PyTorch, which the embedding model needs.

### 5. Get a free Gemini API key
1. Go to **aistudio.google.com** and sign in with a Google account.
2. Click **Get API key**, then **Create API key**. Copy it.
3. Make your settings file by copying the example:
   - **Windows:** `copy .env.example .env`
   - **Mac:** `cp .env.example .env`
4. Open `.env` in VS Code and replace `paste-your-key-here` with your key. Save.

Never share `.env` or upload it to GitHub. It contains your key.
The app still works without a key: it shows the top sections but no AI explanations.

### 6. Prepare Chapter 67
`data/chapter67.pdf` is already in the folder.
```
python prepare_data.py
```
You should see about 283 subsections and 317 chunks.
**Check the data:** open `data/sections.json` and compare 3 or 4 subsections (for example 302.4, 302.5, 308.1) with the PDF.
The id, title, text and page should all match.

### 7. Build the embeddings
```
python build_embeddings.py
```
The first time, it downloads the MiniLM model (about 90 MB).

### 8. Test the search on its own
```
python search.py "rats running near the trash cans"
```
You should see 5 subsections with scores. 302.5 Rodent harborage or 309.1 Infestation should be in the list. If they are not, tell your team: that is a finding for your evaluation.

### 9. Start the app
```
python app.py
```
Open **http://127.0.0.1:5000** in your browser. To stop the app, click in the terminal and press **Ctrl+C**.

---

## Part B: Every time after that

1. Open the folder in VS Code and open a terminal.
2. Activate the environment: `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (Mac).
3. Run `python app.py` and open http://127.0.0.1:5000.

---

## Part C: Testing the assistant (your evaluation)

1. Open `test_set.csv`. It has 20 **draft** test cases. Replace or add to them with real descriptions from officers,
   and have Ryan confirm the correct section for each. Use `NONE` when Chapter 67 doesn't cover it.
   Separate several correct sections with `;` like `302.5;309.1`.
2. Run:
   ```
   python evaluate.py
   ```
3. It prints, for embedding search vs. keyword search:
   - how often the correct section is #1 and in the top 5
   - average search time
   - how many "I don't know" cases it handled correctly
   It saves the details to `evaluation_results.csv`. It doesn't call Gemini, so it uses none of your free limit.
4. **Tune "I don't know":** the script prints the lowest score of the answerable cases and the highest score of
   the NONE cases. Set `MIN_SCORE` in `.env` between them, then restart the app.

## Where your data goes

| File | What's in it |
| --- | --- |
| `feedback.csv` | Every Applies / Doesn't apply / Not sure check, with notes and flags |
| `search_log.csv` | Every search: the description, the top 5 sections and scores, what was shown, and seconds taken |
| `data/chats.json` | Saved chats, so History survives a page refresh |

These files stay on your computer. Only the description and the 5 matched code sections are sent to Gemini.
Names and addresses are caught by the page before anything is sent.

## Changing things later

- **Use a different Gemini model:** change `GEMINI_MODEL` in `.env` (for the client demo, `gemini-3.8-flash`).
- **Switch to Claude Haiku once there's a budget:** only `llm.py` changes. Rerun `evaluate.py` and the test set afterwards.
- **A newer Chapter 67:** replace `data/chapter67.pdf`, then run `prepare_data.py` and `build_embeddings.py` again.

## If something goes wrong

| Problem | Fix |
| --- | --- |
| `python` is not recognized (Windows) | Reinstall Python and tick "Add python.exe to PATH". Close and reopen VS Code. |
| `ModuleNotFoundError` | The environment isn't active. Run the activate command (step 3), then try again. |
| `FileNotFoundError: data/embeddings.npy` | Run `python build_embeddings.py` first. |
| The page says "Can't reach the server" | `python app.py` isn't running. Start it in the terminal. |
| Results say "free-tier limit reached" | Gemini's free daily or per-minute limit was hit. Wait a minute, or switch to the Flash-Lite model. |
| Results say "model … not found" | The model name in `.env` is wrong. In AI Studio, open the model picker and copy the exact model id. |
| Every search says "I don't know" | `MIN_SCORE` is too high. Lower it in `.env` (see Part C) and restart the app. |

## Known limits

- Only Chapter 67 is loaded. Chapter 8 (a list of referenced standards) and Appendix A (boarding standard) are left out.
- The definitions in Section 202 are kept as one item, split into chunks.
- Page numbers are the page of the PDF file (in this PDF they match the printed page numbers).
- The plain-language summary on the section page appears for sections that came from a search.
- The app is a prototype for one computer. It has no logins and isn't set up for the public internet.
