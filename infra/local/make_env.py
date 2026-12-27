"""Create infra/local/.env with throwaway development secrets. Existing files are kept."""
import base64, hashlib, hmac, json, pathlib, secrets, time, uuid
from cryptography.hazmat.primitives.asymmetric import ec

out = pathlib.Path(__file__).with_name(".env")
if out.exists():
    raise SystemExit("infra/local/.env already exists")

b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
secret = secrets.token_hex(32)


def hs256(role):
    now = int(time.time())
    body = {"role": role, "iss": "supabase", "iat": now, "exp": now + 10 * 365 * 86400}
    signing = b64(b'{"alg":"HS256","typ":"JWT"}') + "." + b64(json.dumps(body).encode())
    return signing + "." + b64(hmac.new(secret.encode(), signing.encode(), hashlib.sha256).digest())


key = ec.generate_private_key(ec.SECP256R1()).private_numbers()
pub = {"kty": "EC", "crv": "P-256", "alg": "ES256", "kid": str(uuid.uuid4()),
       "x": b64(key.public_numbers.x.to_bytes(32, "big")), "y": b64(key.public_numbers.y.to_bytes(32, "big"))}
private = {**pub, "d": b64(key.private_value.to_bytes(32, "big")), "key_ops": ["sign", "verify"], "use": "sig"}
symmetric = {"kty": "oct", "alg": "HS256", "k": b64(secret.encode())}
values = {
    "POSTGRES_PASSWORD": secrets.token_hex(16), "JWT_SECRET": secret,
    "JWT_KEYS": json.dumps([private], separators=(",", ":")),
    "JWT_JWKS": json.dumps({"keys": [{**pub, "key_ops": ["verify"], "use": "sig"}, symmetric]}, separators=(",", ":")),
    "ANON_KEY": hs256("anon"), "SERVICE_KEY": hs256("service_role"),
}
out.write_text("".join(f"{k}='{v}'\n" for k, v in values.items()))
out.chmod(0o600)
