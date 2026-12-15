"""
"I'm not a robot" check, hosted entirely by this app (no Google or third-party keys).

Flow
1. The browser asks for a challenge. We draw a short distorted code as an SVG,
   and hand back the picture plus a signed token that holds a hash of the answer.
2. The person types what they see. We check the answer against the token.
   A challenge can be tried once; a wrong answer means asking for a new picture.
3. A correct answer returns a proof token (valid 10 minutes, usable once).
   Register and Login require that proof, and consume it.

The answer is never sent to the browser, and every token is signed, so it
cannot be forged or edited. Used-token bookkeeping lives in memory, which is
fine for a single local process.
"""
import base64
import hashlib
import hmac
import random
import secrets
import time

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

# No 0/O, 1/I/L, 5/S, 8/B: characters people routinely confuse when distorted.
ALPHABET = "ACDEFGHJKMNPQRTUVWXYZ2346794"
CODE_LENGTH = 5
CHALLENGE_TTL = 120   # seconds to answer a picture
PROOF_TTL = 600       # seconds a solved check stays valid
MIN_SOLVE_SECONDS = 1.2  # answering faster than this is not a person reading a picture

INK = ["#14372A", "#1F7A4D", "#8A3B12", "#2C4A8A", "#6B2D5C", "#3B3B3B"]


class Captcha:
    def __init__(self, secret_key: str):
        self._secret = secret_key.encode()
        self._ser = URLSafeTimedSerializer(secret_key)
        self._used: dict[str, float] = {}   # token id -> time it may be forgotten

    # ---------- bookkeeping ----------
    def _purge(self):
        now = time.time()
        for key in [k for k, until in self._used.items() if until < now]:
            del self._used[key]

    def _consume(self, token_id: str, ttl: int) -> bool:
        """Mark a token id as used. False if it was already used."""
        self._purge()
        if token_id in self._used:
            return False
        self._used[token_id] = time.time() + ttl + 5
        return True

    def _answer_hash(self, token_id: str, code: str) -> str:
        msg = f"{token_id}:{code.upper()}".encode()
        return hmac.new(self._secret, msg, hashlib.sha256).hexdigest()

    # ---------- step 1: issue a picture ----------
    def new_challenge(self) -> dict:
        code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
        token_id = secrets.token_urlsafe(9)
        token = self._ser.dumps(
            {"id": token_id, "h": self._answer_hash(token_id, code), "t": time.time()},
            salt="captcha-challenge",
        )
        svg = self._draw(code)
        image = "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
        return {"challenge": token, "image": image, "expires_in": CHALLENGE_TTL}

    # ---------- step 2: check the answer ----------
    def check_answer(self, challenge: str, answer: str):
        """Returns (proof_token, None) on success or (None, message) on failure."""
        try:
            data = self._ser.loads(challenge, salt="captcha-challenge", max_age=CHALLENGE_TTL)
        except SignatureExpired:
            return None, "That picture expired. Here is a new one."
        except BadSignature:
            return None, "That check is not valid. Here is a new picture."

        if not self._consume(data["id"], CHALLENGE_TTL):
            return None, "That picture was already used. Here is a new one."

        if time.time() - data["t"] < MIN_SOLVE_SECONDS:
            return None, "That was very fast. Look at the picture and try again."

        answer = (answer or "").strip().replace(" ", "")
        if not hmac.compare_digest(self._answer_hash(data["id"], answer), data["h"]):
            return None, "The characters did not match. Try this new picture."

        proof = self._ser.dumps({"id": secrets.token_urlsafe(9)}, salt="captcha-proof")
        return proof, None

    # ---------- step 3: Register / Login spend the proof ----------
    def spend_proof(self, proof: str) -> bool:
        if not proof:
            return False
        try:
            data = self._ser.loads(proof, salt="captcha-proof", max_age=PROOF_TTL)
        except (BadSignature, SignatureExpired):
            return False
        return self._consume(data["id"], PROOF_TTL)

    # ---------- drawing ----------
    @staticmethod
    def _draw(code: str) -> str:
        rnd = random.SystemRandom()
        w, h = 230, 76
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
            f'<rect width="{w}" height="{h}" rx="8" fill="#F1F4EC"/>',
        ]
        # background speckle
        for _ in range(70):
            parts.append(
                f'<circle cx="{rnd.uniform(0, w):.1f}" cy="{rnd.uniform(0, h):.1f}" '
                f'r="{rnd.uniform(0.6, 1.8):.1f}" fill="{rnd.choice(INK)}" opacity="0.18"/>'
            )
        # wavy strike-through lines drawn behind the letters
        for _ in range(3):
            y1, y2 = rnd.uniform(10, h - 10), rnd.uniform(10, h - 10)
            c1, c2 = rnd.uniform(0, h), rnd.uniform(0, h)
            parts.append(
                f'<path d="M0 {y1:.1f} C {w * 0.3:.0f} {c1:.1f}, {w * 0.65:.0f} {c2:.1f}, {w} {y2:.1f}" '
                f'stroke="{rnd.choice(INK)}" stroke-width="{rnd.uniform(1, 1.8):.1f}" fill="none" opacity="0.45"/>'
            )
        # the letters: own size, tilt, colour and baseline
        step = (w - 36) / CODE_LENGTH
        for i, ch in enumerate(code):
            x = 20 + i * step + rnd.uniform(-3, 3)
            y = h / 2 + rnd.uniform(10, 18)
            size = rnd.uniform(34, 44)
            tilt = rnd.uniform(-24, 24)
            skew = rnd.uniform(-12, 12)
            parts.append(
                f'<text x="{x:.1f}" y="{y:.1f}" font-family="Georgia, \'Times New Roman\', serif" '
                f'font-weight="700" font-size="{size:.0f}" fill="{rnd.choice(INK)}" '
                f'transform="rotate({tilt:.1f} {x:.1f} {y:.1f}) skewX({skew:.1f})">{ch}</text>'
            )
        # a couple of short strokes over the top
        for _ in range(2):
            x1, x2 = rnd.uniform(0, w), rnd.uniform(0, w)
            parts.append(
                f'<line x1="{x1:.1f}" y1="{rnd.uniform(0, h):.1f}" x2="{x2:.1f}" y2="{rnd.uniform(0, h):.1f}" '
                f'stroke="{rnd.choice(INK)}" stroke-width="1.2" opacity="0.35"/>'
            )
        parts.append("</svg>")
        return "".join(parts)
