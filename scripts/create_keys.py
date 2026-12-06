import secrets
for team in ("general","hr","finance"):
    print(f"{team}: {secrets.token_urlsafe(32)}")
