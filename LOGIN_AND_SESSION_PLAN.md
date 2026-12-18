# Login System & Session Management — Implementation Plan

This document explains how **Sign Up, Login, Logout, and Server-Side Session Management** will be added to **Knowledge Studio** (FastAPI + HTML/jQuery) following the exact concepts from **Lecture 12 (HTTP Status Codes, Common Headers, Cookies, and Sessions)**.

---

## 1. Core Idea (From Lecture 12)

HTTP is **stateless** — the server forgets everything between requests. To keep a user logged in safely, we use **Session-Based State** rather than storing user details directly inside a cookie:

1. **Cookie holds only a `sessionId`**: A random, hard-to-guess ID sent to the browser via the `Set-Cookie` header.
2. **Server holds the Session Store**: Actual session data (`user_id`, `username`, `expires_at`) stays on the server, where the user cannot read or tamper with it.
3. **Automatic browser behavior**: Once `Set-Cookie` is received on login, the browser automatically sends the `Cookie: sessionId=...` header on every future request to the server.

### Login & Session Flow

```text
User / Browser                                      FastAPI Server & Session Store
--------------                                      ------------------------------
1. POST /api/v1/auth/signup (username, password) -> Validate & save user (hashed password)
                                                 <- 201 Created

2. POST /api/v1/auth/login  (username, password) -> Verify credentials against database
                                                 -> Create session { user_id, username }
                                                 <- 200 OK + Set-Cookie: sessionId=... (HttpOnly)

3. GET /api/v1/knowledge-bases (or /chat)        -> Look up sessionId in Server Session Store
   (Browser sends Cookie: sessionId=... auto)    <- 200 OK (if valid) OR 401 Unauthorized (if missing/expired)

4. POST /api/v1/auth/logout                      -> Destroy session on server + Clear cookie
                                                 <- 200 OK
```

---

## 2. Lecture Concepts Applied

### HTTP Status Codes Used
| Status Code | Meaning | Where We Will Use It |
| :--- | :--- | :--- |
| **`200 OK`** | Request succeeded | Successful login, logout, and checking current user (`/auth/me`) |
| **`201 Created`** | New resource created | Successful user registration (`/auth/signup`) |
| **`302 Found`** | Temporary redirect | Redirecting unauthenticated browser visits from `chat.html` / `knowledge-base.html` to `login.html` (`Location` header) |
| **`400 Bad Request`** | Missing/malformed input | Empty username or password submitted |
| **`401 Unauthorized`** | Authentication required | Wrong username/password, or accessing protected routes without a valid session |
| **`409 Conflict`** | Resource state conflict | Trying to sign up with a username that is already taken |

### HTTP Headers Used
- **`Content-Type: application/json`**: Used by `$.ajax` requests and FastAPI JSON responses.
- **`Set-Cookie`**: Sent by the server on login to store `sessionId` in the browser, and on logout to clear it.
- **`Cookie`**: Sent automatically by the browser on every subsequent request.
- **`Cache-Control: no-store`**: Added on auth/session responses so the browser never caches private login state.
- **`Location`**: Sent automatically with `302 Found` redirects to `/login.html`.

### Cookie Attributes & Security Rules (Slide 23, 28 & 32)
- **`httponly=True` (`HttpOnly`)**: Blocks client-side JavaScript (`document.cookie`) from reading `sessionId` (prevents XSS cookie theft).
- **`samesite="lax"` (`SameSite=Lax`)**: Protects against Cross-Site Request Forgery (CSRF).
- **`secure=False` in local HTTP dev (`True` in production HTTPS)**: Ensures cookies are encrypted in production while working on `http://127.0.0.1:8000` locally.
- **`max_age=1800` (30 minutes)**: Matches the lecture's 30-minute expiry (`30 * 60` seconds). Expired sessions are also removed on the server side so old cookies cannot be reused.
- **Destroy session on logout**: Logout deletes the session from the server's session store *and* clears the browser cookie.
- **No sensitive raw data in sessions**: Passwords are hashed in SQLite (never plaintext) and are **never** stored inside the session object — only `user_id` and `username` are stored.

---

## 3. Backend Implementation (FastAPI)

No extra third-party packages are needed — Python's built-in `secrets` (for random session IDs) and `hashlib` (for password hashing) work out of the box with FastAPI and SQLite.

### A. User Table (`backend/app/database/models.py`)
Add a simple `UserModel` table to store registered accounts in `storage/rag_platform.db`:
- `id`: Primary key (`usr_...`)
- `username`: Unique string (required)
- `password_hash`: Hashed password string (never raw password)
- `created_at`: Timestamp

*(When `init_db()` runs on server startup, SQLAlchemy automatically creates this `users` table.)*

### B. Session Store & Auth Routes (`backend/app/api/v1/auth.py` — New File)
Just like the Express `req.session` example in Lecture 12 (Slide 28), we keep a simple server-side session store and 4 clean routes:

```python
import secrets
from datetime import datetime, timedelta
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database.models import UserModel

router = APIRouter(prefix="/auth", tags=["Authentication"])

# Server-side Session Store: { session_id: { "user_id": ..., "username": ..., "expires_at": ... } }
SESSION_STORE = {}
SESSION_MAX_AGE = 30 * 60  # 30 minutes (in seconds)
```

1. **`POST /api/v1/auth/signup`**
   - Checks that `username` and `password` are provided (otherwise returns **`400 Bad Request`**).
   - Checks if `username` already exists in `UserModel` (if taken, returns **`409 Conflict`**).
   - Hashes the password, saves the new user in SQLite, and returns **`201 Created`**.

2. **`POST /api/v1/auth/login`**
   - Verifies `username` and `password` against `UserModel` (if wrong, returns **`401 Unauthorized`**).
   - Generates a random `session_id = secrets.token_urlsafe(32)`.
   - Stores `{ "user_id": user.id, "username": user.username, "expires_at": now + 30 mins }` in `SESSION_STORE`.
   - Calls `response.set_cookie(...)` with `key="sessionId"`, `httponly=True`, `samesite="lax"`, `secure=False`, `max_age=1800` and returns **`200 OK`**.

3. **`GET /api/v1/auth/me`**
   - Reads `sessionId` from the request cookie, looks it up in `SESSION_STORE`, sets `Cache-Control: no-store`, and returns `{ "user_id": ..., "username": ... }` with **`200 OK`** (or **`401 Unauthorized`** if not logged in).

4. **`POST /api/v1/auth/logout`**
   - Deletes `sessionId` from `SESSION_STORE` on the server (`SESSION_STORE.pop(sessionId, None)`).
   - Clears the cookie in the browser (`response.delete_cookie("sessionId")`) and returns **`200 OK`**.

### C. Protecting Routes (`require_login` Dependency)
A small helper function `require_login` checks the `sessionId` cookie on incoming requests:
- If `sessionId` is missing, not found in `SESSION_STORE`, or past `expires_at`, it deletes any expired entry and returns **`401 Unauthorized`** (`"Please log in first."`).
- If valid, it returns the logged-in user's session dictionary (`user_id`, `username`).

We attach `Depends(require_login)` to the protected workspace routers:
- Knowledge Bases (`backend/app/api/v1/knowledge_bases.py`)
- Sources (`backend/app/api/v1/sources.py`)
- Ingestion Jobs (`backend/app/api/v1/jobs.py`)
- Chat & Conversations (`backend/app/api/v1/chat.py`)

*(Public pages like Home `index.html`, About `about.html`, Feedback, and `/health` remain accessible without logging in.)*

### D. Protecting HTML Pages (`backend/main.py`)
When a browser directly opens `/knowledge-base.html` or `/chat.html` without a valid `sessionId` cookie in `SESSION_STORE`, `serve_frontend_page` will return a **`302 Found`** redirect (`RedirectResponse(url="/login.html", status_code=302)`), sending the user straight to the login page.

---

## 4. Frontend Implementation (HTML & jQuery)

### A. Login & Sign Up Page (`frontend-prototype/src/login.html` & `js/auth.js` — New Files)
- A clean page matching Knowledge Studio's existing theme (`theme.css` + Tailwind).
- Contains a simple toggle between **Login** and **Sign Up** forms (`username`, `password`, and confirm password on Sign Up).
- On submit:
  - **Sign Up** calls `POST /api/v1/auth/signup` -> shows toast `"Account created! Please log in."` (or logs in directly).
  - **Login** calls `POST /api/v1/auth/login` -> browser receives `Set-Cookie` automatically -> redirects user to `knowledge-base.html` or `chat.html`.
  - Displays clear error messages for `400` (missing fields), `401` (invalid credentials), and `409` (username already taken).

### B. API Client Updates (`frontend-prototype/src/js/api.js`)
- Add 4 simple methods to `window.KnowledgeApi`:
  - `signup(username, password)`
  - `login(username, password)`
  - `logout()`
  - `getCurrentUser()`
- In the shared `request()` error handler, if an API call returns **`401 Unauthorized`**, redirect the browser to `/login.html`.

### C. Navbar Login / Logout State (`frontend-prototype/src/js/common.js` & HTML Headers)
- On page load, `common.js` checks `KnowledgeApi.getCurrentUser()`:
  - **If logged out**: Shows a **`Login`** button in the top navbar (`#navActions`).
  - **If logged in**: Shows **`Hi, <username>`** and a **`Logout`** button. Clicking **Logout** sends `POST /api/v1/auth/logout` and redirects to `login.html`.

---

## 5. Summary of Files to Be Added & Changed

### New Files to Create
| File | Purpose |
| :--- | :--- |
| `backend/app/api/v1/auth.py` | `SESSION_STORE`, password hashing helper, `/signup`, `/login`, `/logout`, `/me` routes, and `require_login` check |
| `frontend-prototype/src/login.html` | Simple Login and Sign Up page matching the project's UI |
| `frontend-prototype/src/js/auth.js` | Form submission logic for Login and Sign Up |

### Existing Files to Update
| File | Planned Change |
| :--- | :--- |
| `backend/app/database/models.py` | Add `UserModel` (`id`, `username`, `password_hash`, `created_at`) |
| `backend/app/api/v1/router.py` | Register `auth_router` under `/api/v1` and protect KB, Sources, Jobs, and Chat routers with `Depends(require_login)` |
| `backend/main.py` | Redirect unauthenticated browser visits to `knowledge-base.html` and `chat.html` to `/login.html` (`302 Found`) |
| `frontend-prototype/src/js/api.js` | Add `signup`, `login`, `logout`, `getCurrentUser` methods and handle `401` redirects |
| `frontend-prototype/src/js/common.js` | Check login status on load and render `Login` button or `Username + Logout` button in the navbar |
| `frontend-prototype/src/*.html` | Add a consistent navbar auth container in `index.html`, `knowledge-base.html`, `chat.html`, `about.html`, and `feedback.html` |
