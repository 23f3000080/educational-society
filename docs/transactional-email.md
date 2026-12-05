# Transactional email

The backend sends transactional email through the Resend API. Configure these values in the backend environment:

```dotenv
RESEND_API_KEY=re_your_resend_api_key
EMAIL_FROM=noreply@notify.educationalsociety.in
EMAIL_FROM_NAME=Educational Society
OTP_EXPIRY_MINUTES=5
```

The sending domain `notify.educationalsociety.in` must remain verified in Resend. Keep the existing `SECRET_KEY` stable and private; the backend uses it as the HMAC key for OTP storage. Do not put credentials in source control or expose the Resend key to the frontend. The backend no longer requires Gmail SMTP credentials.

Signup verification and password-reset codes expire after five minutes by default. An email code can be requested once per address and purpose every 60 seconds, with at most five requests in a 15-minute window. Verification allows five attempts per code. Email OTPs are generated with a cryptographically secure random source, are stored only as keyed hashes, are invalidated on successful verification, and are never included in API responses or application logs. Verified signup/reset proofs cannot be reused; request counters remain long enough to enforce cooldowns and rate limits. Mobile verification remains unchanged.

Set the environment values in the deployment platform, provide a long, random `SECRET_KEY` (for example, generate one with `openssl rand -hex 32`), install the pinned backend requirements, and apply database migrations before deploying the application:

```sh
cd backend
pip install -r requirements.txt
flask --app app:create_app db upgrade
```

The application still calls `db.create_all()` at startup. Run migrations as part of deployment so existing plaintext OTP/reset-code columns are removed and their outstanding values invalidated. Email delivery failures return an explicit service error; provider response details and email contents are not logged.

Run the backend tests with:

```sh
cd backend
./venv/bin/python -m unittest discover -s tests
```
