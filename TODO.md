# Open work

## Needs a person
- [ ] Schedule `scripts/backup.ps1 -Keep 14` daily, and keep a copy somewhere other than this computer
- [ ] When hosting: let the https proxy compress with Brotli (the site itself uses gzip)
- [ ] Run `python scripts/setup_email.py` with a Gmail app password, and register once with a real address
- [ ] Host the site on https before opening registration, and set `COOKIE_SECURE=true`
- [ ] Have someone who knows Nepal's privacy law read the privacy section
- [ ] Find an official source (Nepal Gazette) for Article 286(5), where the Nepali and English differ
- [ ] Verify the 124 evaluation questions, and write a separate held-out set
- [ ] Review the glossary, plain-language notes, subject groupings and 24 written quiz questions (held back until approved)
- [ ] Confirm the current amendment status with the Nepal Gazette
- [ ] Choose a licence for the code, and ask the Law Commission about redistributing the PDFs

## Engineering
- [ ] Build and run the Docker images (written and validated only)
- [ ] OCR for scanned uploads (currently rejected with a clear error)
- [ ] Shared rate limiting if the API runs as several processes
- [ ] Tune or drop BM25 once there is a held-out question set
- [ ] Stream answers
