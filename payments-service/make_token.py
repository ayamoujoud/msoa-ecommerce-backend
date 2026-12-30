import os
import sys
import time

import jwt

sub, role = sys.argv[1], sys.argv[2]
minutes = int(sys.argv[3]) if len(sys.argv) > 3 else 60
now = int(time.time())
payload = {
    "sub": sub,
    "role": role,
    "email": f"{sub}@example.com",
    "iss": "auth-service",
    "jti": "test",
    "iat": now,
    "exp": now + minutes * 60,
}
print(jwt.encode(payload, os.environ["JWT_SECRET"], algorithm="HS256"))