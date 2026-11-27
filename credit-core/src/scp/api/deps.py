from fastapi import Depends, HTTPException, Request

ROLES = ("client", "analyst")


def current_user(request: Request):
    user = request.session.get("user")
    role = request.session.get("role")
    if not user or role not in ROLES:
        raise HTTPException(status_code=401, detail="Требуется вход")
    return {"user": user, "role": role}


def require_client(user=Depends(current_user)):
    if user["role"] != "client":
        raise HTTPException(status_code=403, detail="Доступно только предпринимателю")
    return user


def require_analyst(user=Depends(current_user)):
    if user["role"] != "analyst":
        raise HTTPException(status_code=403, detail="Доступно только аналитику банка")
    return user
